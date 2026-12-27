package com.bhnsoftech.tempmailpro.provider

import com.bhnsoftech.tempmailpro.Api
import com.bhnsoftech.tempmailpro.MailDetail
import com.bhnsoftech.tempmailpro.MailSummary
import com.bhnsoftech.tempmailpro.ProviderConfig

/**
 * The project's own proxy. It aggregates many upstream providers and normalises each reply to the
 * mail.tm shape. It is the last choice: a direct provider must keep the inbox usable when this is gone.
 */
internal class PlatformMailProvider(
    private val config: ProviderConfig,
) : MailProvider {
    override val id = config.id.ifBlank { "platform" }
    override val displayName = config.name.ifBlank { "TempMail Pro Platform" }
    override val baseUrl get() = Api.currentBase()
    override val docs = config.docs
    override val domains = emptyList<String>()
    override val supportsLogin = true

    override fun availableDomains(): List<String> = Api.domains()

    override fun create(
        preferredAddress: String?,
        password: String,
    ): ProviderAccount {
        val address = preferredAddress ?: throw com.bhnsoftech.tempmailpro.ApiException(422, "an address is required")
        val created = Api.createAccountInfo(address, password)
        val token = Api.login(address, password)
        val domain = created.address.substringAfterLast('@', "")
        return ProviderAccount(
            address = created.address,
            password = password,
            token = token,
            accountId = created.address,
            providerId = created.provider.ifBlank { DisplayNames.ofDomain(domain) },
            domain = domain,
            transportId = id,
        )
    }

    override fun login(
        address: String,
        password: String,
    ): String = Api.login(address, password)

    override fun messages(session: ProviderSession): List<MailSummary> = Api.messages(session.token)

    override fun message(
        session: ProviderSession,
        id: String,
    ): MailDetail = Api.message(session.token, id)

    override fun markSeen(
        session: ProviderSession,
        id: String,
    ) {
        Api.markSeen(session.token, id)
    }

    override fun deleteMessage(
        session: ProviderSession,
        id: String,
    ) {
        Api.deleteMessage(session.token, id)
    }

    override fun deleteAccount(session: ProviderSession) {
        Api.deleteAccount(session.token, session.accountId)
    }
}
