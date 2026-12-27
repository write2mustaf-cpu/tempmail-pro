package com.bhnsoftech.tempmailpro.provider

import com.bhnsoftech.tempmailpro.ConfigStore
import com.bhnsoftech.tempmailpro.SavedAccount

/**
 * The provider registry. The order comes from config.json, so moving a provider or disabling a dead
 * one is a config change, not a new APK. An address keeps the transport it was created with.
 */
object Providers {
    private val names =
        mapOf(
            "platform" to "TempMail Pro Platform",
            "guerrilla" to "Guerrilla Mail",
            "mail.tm" to "Mail.tm",
            "tempm.email" to "tempm.email",
            "linshi" to "Linshi",
            "tempfastmail" to "Temp Fast Mail",
            "temp-mail.plus" to "Temp-Mail.plus",
            "custom" to "Custom domains",
            "1timetech" to "1Time Mail",
            "temp-mail.io" to "Temp-Mail.io",
            "dropmail" to "DropMail",
            "mailsac" to "Mailsac",
            "yelmail" to "YelMail",
        )

    fun all(): List<MailProvider> = ConfigStore.current.orderedProviders.map { it.toProvider() }

    fun byId(id: String?): MailProvider? = all().firstOrNull { it.id == id }

    fun displayName(id: String?): String {
        val key = id.orEmpty()
        return names[key] ?: byId(key)?.displayName ?: names["platform"]!!
    }

    fun forDomain(domain: String?): MailProvider? {
        val clean = domain?.trim()?.lowercase()?.trimEnd('.') ?: return null
        return all().firstOrNull { clean in it.domains } ?: byId("platform")
    }

    fun forAddress(address: String?): MailProvider? = forDomain(address?.substringAfterLast('@', ""))

    /** The transport that owns an address: explicit first, then the shape of the token for old data. */
    fun transportOf(account: SavedAccount?): String {
        val explicit = account?.transport.orEmpty()
        if (explicit.isNotBlank() && byId(explicit) != null) return explicit
        val token = account?.token.orEmpty()
        if (token.startsWith("mp.") || token.startsWith("guerrilla:") || token.startsWith("linshi:") || token.startsWith("custom:")) {
            return "platform"
        }
        // Before the transport field existed every account came from the platform proxy.
        return "platform"
    }

    fun of(account: SavedAccount?): MailProvider =
        byId(transportOf(account)) ?: byId("platform") ?: all().first()

    fun selectable(): List<MailProvider> = all().filter { it.id != "custom" }

    fun nextAfter(providerId: String): MailProvider? {
        val ordered = selectable()
        val index = ordered.indexOfFirst { it.id == providerId }
        return ordered.drop(index + 1).firstOrNull()
    }
}

internal object DisplayNames {
    fun ofDomain(domain: String): String =
        Providers.forDomain(domain)?.let { if (it.id == "platform") Providers.displayName(domain) else it.displayName }
            ?: Providers.displayName(domain)
}
