package com.bhnsoftech.tempmailpro.provider

import com.bhnsoftech.tempmailpro.ApiException
import com.bhnsoftech.tempmailpro.AttachmentInfo
import com.bhnsoftech.tempmailpro.MailDetail
import com.bhnsoftech.tempmailpro.MailSummary
import com.bhnsoftech.tempmailpro.ProviderConfig
import com.bhnsoftech.tempmailpro.UnexpectedResponseException
import java.net.URLEncoder

/**
 * Direct client for the public Guerrilla Mail API.
 *
 * Verified against https://www.guerrillamail.com/GuerrillaMailAPI.html on 2026-12-27:
 * every call is GET `ajax.php?f=...`; a session is the `sid_token` returned by `get_email_address`.
 * Guerrilla has no password login, so the sid token is the credential and `supportsLogin` is false.
 */
internal class GuerrillaMailProvider(
    private val config: ProviderConfig,
    private val http: ProviderHttp = ProviderHttp("guerrilla"),
) : MailProvider {
    override val id = config.id.ifBlank { "guerrilla" }
    override val displayName = config.name.ifBlank { "Guerrilla Mail" }
    override val baseUrl = config.baseUrl.ifBlank { "https://api.guerrillamail.com/ajax.php" }
    override val docs = config.docs.ifBlank { "https://www.guerrillamail.com/GuerrillaMailAPI.html" }
    override val domains = config.domains
    override val blocklisted = true

    override fun availableDomains(): List<String> = domains

    override fun create(
        preferredAddress: String?,
        password: String,
    ): ProviderAccount {
        val created = call("get_email_address")
        var address = created.optString("email_addr")
        val sid = created.optString("sid_token")
        if (address.isBlank() || sid.isBlank()) {
            throw UnexpectedResponseException("guerrilla returned no address or session")
        }
        val local = preferredAddress?.substringBefore('@')?.lowercase().orEmpty()
        if (local.matches(Regex("[a-z0-9._-]{3,24}"))) {
            runCatching {
                val renamed = call("set_email_user", "email_user" to local, "sid_token" to sid)
                renamed.optString("email_addr").takeIf { it.isNotBlank() }?.let { address = it }
            }
        }
        return ProviderAccount(
            address = address,
            password = password,
            token = sid,
            accountId = address,
            providerId = id,
            domain = address.substringAfterLast('@', ""),
            transportId = id,
        )
    }

    override fun messages(session: ProviderSession): List<MailSummary> {
        val payload = call("get_email_list", "offset" to "0", "limit" to "50", "sid_token" to session.token)
        val list =
            payload.optJSONArray("list")
                ?: throw UnexpectedResponseException("guerrilla returned no message list", payload.toString().take(300))
        val result = ArrayList<MailSummary>(list.length())
        for (index in 0 until list.length()) {
            val item = list.optJSONObject(index) ?: continue
            val id = item.optString("mail_id")
            if (id.isBlank()) continue
            val (name, address) = parseSender(item.optString("mail_from"))
            result.add(
                MailSummary(
                    id = id,
                    senderName = name,
                    senderAddress = address,
                    subject = item.optString("mail_subject").ifBlank { "(no subject)" },
                    intro = item.optString("mail_excerpt"),
                    seen = item.optString("mail_read") !in setOf("0", "", "false", "False"),
                    hasAttachments = item.optInt("att", 0) > 0,
                    createdAt = item.optLong("mail_timestamp", 0L) * 1_000L,
                ),
            )
        }
        return result.sortedByDescending { it.createdAt }
    }

    override fun message(
        session: ProviderSession,
        id: String,
    ): MailDetail {
        val payload = call("fetch_email", "email_id" to id, "sid_token" to session.token)
        val returned = payload.optString("mail_id")
        if (returned.isBlank() || returned != id) throw missingMessage(this.id)
        val (name, address) = parseSender(payload.optString("mail_from"))
        val html = payload.optString("mail_body")
        val attachments = ArrayList<AttachmentInfo>()
        val array = payload.optJSONArray("attachments") ?: payload.optJSONArray("att_info")
        if (array != null) {
            for (index in 0 until array.length()) {
                val item = array.optJSONObject(index) ?: continue
                val attachmentId =
                    item.optString("attachment_id").ifBlank {
                        item.optString("id").ifBlank { "$id:$index" }
                    }
                attachments.add(
                    AttachmentInfo(
                        id = attachmentId,
                        filename = item.optString("filename").ifBlank { item.optString("f").ifBlank { "attachment" } },
                        size = item.optLong("size", 0L),
                        downloadUrl = item.optString("downloadUrl"),
                    ),
                )
            }
        }
        runCatching { markSeen(session, id) }
        return MailDetail(
            id = returned,
            senderName = name,
            senderAddress = address,
            to = session.address,
            subject = payload.optString("mail_subject").ifBlank { "(no subject)" },
            createdAt = payload.optLong("mail_timestamp", 0L) * 1_000L,
            html = html,
            text = if (html.isBlank()) payload.optString("mail_excerpt") else stripHtml(html),
            attachments = attachments,
        )
    }

    override fun markSeen(
        session: ProviderSession,
        id: String,
    ) {
        // Marking read is cosmetic: a failed call must never hide a readable message.
        runCatching { call("mark_email_read", "email_id" to id, "read" to "1", "sid_token" to session.token) }
    }

    override fun deleteMessage(
        session: ProviderSession,
        id: String,
    ) {
        call("del_email", "sid_token" to session.token, "email_ids[]" to id)
    }

    override fun deleteAccount(session: ProviderSession) {
        call("forget_me", "sid_token" to session.token)
    }

    private fun call(
        function: String,
        vararg params: Pair<String, String>,
    ) = http.json(
        http.execute(
            method = "GET",
            url = url(function, params.toMap()),
        ),
        function,
    )

    private fun url(
        function: String,
        params: Map<String, String>,
    ): String {
        val all =
            linkedMapOf(
                "f" to function,
                "lang" to "en",
                "agent" to ProviderHttp.USER_AGENT,
            ) + params
        val query = all.entries.joinToString("&") { (key, value) -> "${encode(key)}=${encode(value)}" }
        return "${baseUrl.trimEnd('/')}?$query"
    }

    private fun encode(value: String): String = URLEncoder.encode(value, "UTF-8")

    companion object {
        fun isUnsupportedStatus(error: ApiException): Boolean = error.status == 405
    }
}
