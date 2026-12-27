package com.bhnsoftech.tempmailpro.provider

import com.bhnsoftech.tempmailpro.MailDetail
import com.bhnsoftech.tempmailpro.MailSummary
import com.bhnsoftech.tempmailpro.ProviderConfig
import com.bhnsoftech.tempmailpro.SavedAccount

/** The credentials and identity of one mailbox, in the shape a provider needs. */
data class ProviderAccount(
    val address: String,
    val password: String,
    val token: String,
    val accountId: String,
    val providerId: String,
    val domain: String,
    val transportId: String,
)

data class ProviderSession(
    val address: String,
    val password: String,
    val token: String,
    val accountId: String,
    val providerId: String,
    val domain: String,
)

fun SavedAccount.session(transport: String): ProviderSession =
    ProviderSession(
        address = address,
        password = password,
        token = token,
        accountId = accountId,
        providerId = provider,
        domain = domain,
    )

/**
 * One way to reach a temporary-mail backend.
 *
 * The UI never opens a socket and never knows which implementation is in use: it calls this contract
 * through `MailService`, always on a background thread. Every implementation must turn HTTP status
 * codes into `ApiException`, must retry transient failures with the shared backoff, and must never
 * return an empty inbox for a body it could not parse.
 */
interface MailProvider {
    /** Stable client id from config.json: `platform`, `guerrilla` or `mail.tm`. */
    val id: String
    val displayName: String
    val baseUrl: String
    val docs: String
    val domains: List<String>
    val blocklisted: Boolean get() = false

    /** True when the provider can exchange address+password for a fresh token. */
    val supportsLogin: Boolean get() = false

    fun availableDomains(): List<String>

    fun create(
        preferredAddress: String?,
        password: String,
    ): ProviderAccount

    fun login(
        address: String,
        password: String,
    ): String = throw com.bhnsoftech.tempmailpro.ApiException(405, "login is not supported by $displayName")

    fun messages(session: ProviderSession): List<MailSummary>

    fun message(
        session: ProviderSession,
        id: String,
    ): MailDetail

    fun markSeen(
        session: ProviderSession,
        id: String,
    ) = Unit

    fun deleteMessage(
        session: ProviderSession,
        id: String,
    )

    fun deleteAccount(session: ProviderSession)
}

fun ProviderConfig.toProvider(): MailProvider =
    when (kind) {
        "guerrilla" -> GuerrillaMailProvider(this)
        "mailtm" -> MailTmProvider(this)
        else -> PlatformMailProvider(this)
    }
