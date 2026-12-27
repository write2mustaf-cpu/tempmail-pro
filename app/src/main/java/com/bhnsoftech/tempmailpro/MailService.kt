package com.bhnsoftech.tempmailpro

import android.os.Looper
import com.bhnsoftech.tempmailpro.provider.MailProvider
import com.bhnsoftech.tempmailpro.provider.ProviderSession
import com.bhnsoftech.tempmailpro.provider.Providers
import com.bhnsoftech.tempmailpro.provider.session
import java.io.File
import java.util.Locale

class ProviderFailoverException(
    val fromId: String,
    val fromName: String,
    val toId: String,
    val toName: String,
    val address: String,
    cause: Throwable,
) : Exception("$fromName is unavailable; $toName can continue", cause)

class AllProvidersFailedException(
    val attempts: List<String>,
    cause: Throwable? = null,
) : Exception(attempts.firstOrNull() ?: "all providers failed", cause)

/**
 * The only entry point the UI and the workers use. It owns provider selection, re-login, failover and
 * the "never on the main thread" rule. A provider failure never deletes an address: the address is
 * bound to its transport, so the next read still goes to the mailbox that owns it.
 */
object MailService {
    @Volatile
    var lastFailures: List<String> = emptyList()
        private set

    fun providers(): List<MailProvider> = Providers.selectable()

    fun providerFor(account: SavedAccount?): MailProvider = Providers.of(account)

    fun requireBackground() {
        check(Looper.myLooper() != Looper.getMainLooper()) {
            "network work must run off the main thread"
        }
    }

    /**
     * Domains offered for a new address. Direct providers come first and need no server; the platform
     * list is merged last only when that provider is still enabled.
     */
    fun domains(prefs: Prefs): List<String> {
        requireBackground()
        val direct =
            Providers
                .selectable()
                .filter { it.id != "platform" }
                .flatMap { it.domains }
                .map { it.lowercase(Locale.ROOT).trimEnd('.') }
        val platform =
            if (Providers.byId("platform") == null) {
                emptyList()
            } else {
                runCatching { DomainStore.refresh(prefs) }.getOrDefault(DomainStore.live(prefs))
            }
        return (direct + platform).distinct().filter { it.isNotBlank() }
    }

    fun createAccount(
        prefs: Prefs,
        preferredDomain: String? = null,
        forceNew: Boolean = false,
        onlyProviderId: String? = null,
        autoFailover: Boolean = false,
    ): SavedAccount {
        requireBackground()
        RateGate.acquire()
        val providers =
            if (onlyProviderId == null) {
                Providers.selectable()
            } else {
                listOfNotNull(Providers.byId(onlyProviderId))
            }
        if (providers.isEmpty()) throw AllProvidersFailedException(listOf("no provider is enabled"))
        val failures = ArrayList<String>()
        var last: Throwable? = null
        providers.forEach { provider ->
            val next = if (autoFailover || onlyProviderId != null) null else Providers.nextAfter(provider.id)
            val domainsResult = runCatching { provider.availableDomains() }
            val domainsFailure = domainsResult.exceptionOrNull()
            if (domainsFailure != null) {
                last = domainsFailure
                failures.add("${provider.displayName}: ${domainsFailure.message}")
                if (next != null) throw failoverFor(prefs, provider, next, domainsFailure)
                return@forEach
            }
            val offered = domainsResult.getOrDefault(emptyList())
            if (provider.id == "platform" && offered.isEmpty()) {
                val reason = ApiException(503, "the platform published no usable domain")
                last = reason
                failures.add("${provider.displayName}: no domain")
                if (next != null) throw failoverFor(prefs, provider, next, reason)
                return@forEach
            }
            val candidates = candidateAddresses(provider, offered, preferredDomain)
            if (candidates.isEmpty()) {
                failures.add("${provider.displayName}: no domain")
                return@forEach
            }
            var moveOn = false
            candidates.forEach { candidate ->
                try {
                    val created = provider.create(candidate, SessionRecovery.randomPassword())
                    if (created.address.isBlank() || created.token.isBlank()) {
                        throw UnexpectedResponseException("${provider.displayName} returned an incomplete account")
                    }
                    val saved =
                        SavedAccount(
                            address = created.address,
                            password = created.password,
                            accountId = created.accountId,
                            token = created.token,
                            domain = created.domain.ifBlank { created.address.substringAfterLast('@', "") },
                            unread = 0,
                            addedAt = System.currentTimeMillis(),
                            provider = created.providerId.ifBlank { provider.id },
                            transport = created.transportId.ifBlank { provider.id },
                        )
                    prefs.saveAccount(
                        saved.address,
                        saved.password,
                        saved.accountId,
                        saved.token,
                        saved.domain,
                        saved.provider,
                        saved.transport,
                    )
                    lastFailures = failures
                    return saved
                } catch (e: Exception) {
                    last = e
                    failures.add("${provider.displayName} ${candidate ?: "(allocated)"}: ${e.message}")
                    moveOn = ProviderFailures.unavailable(e) || (e is ApiException && e.status == 429)
                    if (moveOn) {
                        if (next != null) throw failoverFor(prefs, provider, next, e)
                        return@forEach
                    }
                }
            }
            if (moveOn) return@forEach
        }
        lastFailures = failures
        throw AllProvidersFailedException(failures.ifEmpty { listOf("no provider produced an address") }, last)
    }

    /** Custom addresses must be exact; silently creating a different address would be a broken promise. */
    fun createCustomAddress(
        prefs: Prefs,
        address: String,
        password: String,
    ): SavedAccount {
        requireBackground()
        RateGate.acquire()
        val domain = address.substringAfterLast('@', "").lowercase(Locale.ROOT)
        val provider = Providers.forDomain(domain) ?: throw AllProvidersFailedException(listOf("no provider owns $domain"))
        if (provider.id == "platform" && Providers.byId("platform") == null) {
            throw AllProvidersFailedException(listOf("the platform provider is disabled"))
        }
        val created = provider.create(address, password)
        if (!created.address.equals(address, ignoreCase = true)) {
            throw ApiException(409, "requested address is not available")
        }
        prefs.saveAccount(
            created.address,
            created.password,
            created.accountId,
            created.token,
            created.domain,
            created.providerId,
            created.transportId,
        )
        return prefs.currentAccount() ?: throw UnexpectedResponseException("account was not saved")
    }

    /** Keep every old address: recover creates a new one and leaves the dead one in the account list. */
    fun recover(prefs: Prefs): String {
        val old = prefs.currentAccount()
        // Recovering a dead session may use another provider, but the dead address stays in the list.
        val replacement = createAccount(prefs, preferredDomain = old?.domain, forceNew = true, autoFailover = true)
        return replacement.address
    }

    fun switchTo(
        prefs: Prefs,
        providerId: String,
    ): SavedAccount = createAccount(prefs, preferredDomain = null, forceNew = true, onlyProviderId = providerId)

    fun messages(
        prefs: Prefs,
        account: SavedAccount,
    ): List<MailSummary> {
        requireBackground()
        val provider = Providers.of(account)
        val result =
            runCatching { withProviderAuth(prefs, provider, account) { provider.messages(it) } }
        result.getOrNull()?.let { return it }
        val failure = result.exceptionOrNull() ?: ApiException(0, "empty answer")
        throw failoverOrOriginal(provider, account, failure)
    }

    fun message(
        prefs: Prefs,
        account: SavedAccount,
        id: String,
    ): MailDetail {
        requireBackground()
        val provider = Providers.of(account)
        val result = runCatching { withProviderAuth(prefs, provider, account) { provider.message(it, id) } }
        result.getOrNull()?.let { return it }
        throw result.exceptionOrNull() ?: ApiException(0, "empty answer")
    }

    fun markSeen(
        prefs: Prefs,
        account: SavedAccount,
        id: String,
    ) {
        requireBackground()
        val provider = Providers.of(account)
        runCatching { withProviderAuth(prefs, provider, account) { provider.markSeen(it, id) } }
    }

    fun deleteMessage(
        prefs: Prefs,
        account: SavedAccount,
        id: String,
    ) {
        requireBackground()
        val provider = Providers.of(account)
        withProviderAuth(prefs, provider, account) { provider.deleteMessage(it, id) }
    }

    fun deleteAccount(
        prefs: Prefs,
        account: SavedAccount,
    ) {
        requireBackground()
        val provider = Providers.of(account)
        withProviderAuth(prefs, provider, account) { provider.deleteAccount(it) }
        prefs.forgetAccount(account.address)
        if (prefs.address == account.address) prefs.clearAccount()
    }

    fun download(
        prefs: Prefs,
        account: SavedAccount,
        url: String,
        destination: File,
    ) {
        requireBackground()
        if (Providers.of(account).id != "platform") {
            throw ApiException(404, "this provider does not expose attachment downloads")
        }
        withProviderAuth(prefs, Providers.of(account), account) { session ->
            Api.download(session.token, url, destination)
        }
    }

    fun unread(
        prefs: Prefs,
        account: SavedAccount,
    ): Int = messages(prefs, account).count { !it.seen }

    private fun candidateAddresses(
        provider: MailProvider,
        offered: List<String>,
        preferredDomain: String?,
    ): List<String?> {
        if (offered.isEmpty()) return listOf(null)
        val preferred = preferredDomain?.trim()?.lowercase(Locale.ROOT)?.trimEnd('.')
        val ordered =
            buildList {
                if (preferred != null && (preferred in offered || provider.id == "platform")) add(preferred)
                addAll(offered.filter { it != preferred })
            }.distinct()
                .take(3)
        return ordered.map { SessionRecovery.randomName() + "@" + it }
    }

    private fun <T> withProviderAuth(
        prefs: Prefs,
        provider: MailProvider,
        account: SavedAccount,
        block: (ProviderSession) -> T,
    ): T {
        var session = account.session()
        return try {
            block(session)
        } catch (e: ApiException) {
            if (e.status != 401 || !provider.supportsLogin || account.password.isBlank()) throw e
            val fresh = provider.login(account.address, account.password)
            if (fresh.isBlank()) throw e
            prefs.updateToken(account.address, fresh)
            session = session.copy(token = fresh)
            block(session)
        }
    }

    private fun failoverOrOriginal(
        provider: MailProvider,
        account: SavedAccount,
        failure: Throwable,
    ): Throwable {
        if (failure is ProviderFailoverException) return failure
        val next = ProviderFailures.targetAfter(provider.id, failure) ?: return failure
        return ProviderFailoverException(
            fromId = provider.id,
            fromName = provider.displayName,
            toId = next.id,
            toName = next.displayName,
            address = account.address,
            cause = failure,
        )
    }

    private fun failoverFor(
        prefs: Prefs,
        provider: MailProvider,
        next: MailProvider,
        failure: Throwable,
    ) = ProviderFailoverException(
        fromId = provider.id,
        fromName = provider.displayName,
        toId = next.id,
        toName = next.displayName,
        address = prefs.address.orEmpty(),
        cause = failure,
    )
}

internal object ProviderFailures {
    fun targetAfter(
        providerId: String,
        t: Throwable,
    ): MailProvider? = if (unavailable(t)) Providers.nextAfter(providerId) else null

    fun unavailable(t: Throwable): Boolean =
        when (t) {
            is UnexpectedResponseException -> true
            is java.io.IOException -> true
            is ApiException -> t.status == 0 || t.status == 404 || t.status == 408 || t.status == 429 || t.status >= 500
            else -> false
        }
}
