package com.bhnsoftech.tempmailpro.provider

import com.bhnsoftech.tempmailpro.ApiException
import com.bhnsoftech.tempmailpro.AttachmentInfo
import com.bhnsoftech.tempmailpro.MailDetail
import com.bhnsoftech.tempmailpro.MailSummary
import com.bhnsoftech.tempmailpro.ProviderConfig
import com.bhnsoftech.tempmailpro.UnexpectedResponseException
import org.json.JSONObject
import java.net.URLEncoder

/**
 * Direct client for Mail.tm.
 *
 * Verified against https://docs.mail.tm/ on 2026-12-27: GET /domains, POST /accounts,
 * POST /token, GET /messages (Bearer token). The service currently publishes zero active
 * domains, so `availableDomains` can be empty and the chain must move on instead of guessing
 * a domain.
 */
internal class MailTmProvider(
    private val config: ProviderConfig,
    private val http: ProviderHttp = ProviderHttp("mail.tm"),
) : MailProvider {
    override val id = config.id.ifBlank { "mail.tm" }
    override val displayName = config.name.ifBlank { "Mail.tm" }
    override val baseUrl = config.baseUrl.ifBlank { "https://api.mail.tm" }
    override val docs = config.docs.ifBlank { "https://docs.mail.tm/" }
    override val domains = config.domains
    override val supportsLogin = true

    override fun availableDomains(): List<String> {
        val response = http.execute("GET", "$baseUrl/domains?page=1")
        val array = http.members(response, "domain list")
        val result = ArrayList<String>()
        for (index in 0 until array.length()) {
            val item = array.optJSONObject(index) ?: continue
            if (!item.optBoolean("isActive", true) || item.optBoolean("isPrivate", false)) continue
            item.optString("domain").takeIf { it.isNotBlank() }?.let { result.add(it.lowercase()) }
        }
        return result
    }

    override fun create(
        preferredAddress: String?,
        password: String,
    ): ProviderAccount {
        val available = availableDomains()
        if (available.isEmpty()) throw unavailable()
        val requestedDomain = preferredAddress?.substringAfterLast('@', "")?.lowercase()
        val domain = requestedDomain?.takeIf { it in available } ?: available.first()
        val local =
            preferredAddress
                ?.substringBefore('@')
                ?.lowercase()
                ?.replace(Regex("[^a-z0-9._-]"), "")
                ?.take(64)
                ?.takeIf { it.isNotBlank() }
                ?: "user" + System.nanoTime().toString().takeLast(8)
        val address = "$local@$domain"
        val created =
            http.json(
                http.execute(
                    "POST",
                    "$baseUrl/accounts",
                    body = JSONObject().put("address", address).put("password", password).toString(),
                ),
                "account",
            )
        val token =
            http
                .json(
                    http.execute(
                        "POST",
                        "$baseUrl/token",
                        body = JSONObject().put("address", address).put("password", password).toString(),
                    ),
                    "token",
                ).optString("token")
        if (token.isBlank()) throw UnexpectedResponseException("mail.tm returned no token")
        val finalAddress = created.optString("address").ifBlank { address }
        return ProviderAccount(
            address = finalAddress,
            password = password,
            token = token,
            accountId = created.optString("id").ifBlank { finalAddress },
            providerId = id,
            domain = finalAddress.substringAfterLast('@', ""),
            transportId = id,
        )
    }

    override fun login(
        address: String,
        password: String,
    ): String {
        val token =
            http
                .json(
                    http.execute(
                        "POST",
                        "$baseUrl/token",
                        body = JSONObject().put("address", address).put("password", password).toString(),
                    ),
                    "token",
                ).optString("token")
        if (token.isBlank()) throw UnexpectedResponseException("mail.tm returned no token")
        return token
    }

    override fun messages(session: ProviderSession): List<MailSummary> {
        val response = http.execute("GET", "$baseUrl/messages?page=1", headers = bearer(session.token))
        val array = http.members(response, "message list")
        val result = ArrayList<MailSummary>(array.length())
        for (index in 0 until array.length()) {
            val item = array.optJSONObject(index) ?: continue
            val id = item.optString("id")
            if (id.isBlank()) continue
            val from = item.optJSONObject("from")
            result.add(
                MailSummary(
                    id = id,
                    senderName = from?.optString("name").orEmpty(),
                    senderAddress = from?.optString("address").orEmpty(),
                    subject = item.optString("subject").ifBlank { "(no subject)" },
                    intro = item.optString("intro"),
                    seen = item.optBoolean("seen", false),
                    hasAttachments = item.optBoolean("hasAttachments", false),
                    createdAt =
                        com.bhnsoftech.tempmailpro.Api
                            .parseTime(item.optString("createdAt")),
                ),
            )
        }
        return result.sortedByDescending { it.createdAt }
    }

    override fun message(
        session: ProviderSession,
        id: String,
    ): MailDetail {
        val response =
            http.execute(
                "GET",
                "$baseUrl/messages/${URLEncoder.encode(id, "UTF-8")}",
                headers = bearer(session.token),
            )
        val json = http.json(response, "message")
        val returned = json.optString("id")
        if (returned.isBlank()) throw missingMessage(this.id)
        val from = json.optJSONObject("from")
        val html = StringBuilder()
        val htmlArray = json.optJSONArray("html")
        if (htmlArray != null) {
            for (index in 0 until htmlArray.length()) {
                if (html.isNotEmpty()) html.append('\n')
                html.append(htmlArray.optString(index))
            }
        }
        val recipients = json.optJSONArray("to")
        val to = if (recipients != null && recipients.length() > 0) recipients.getJSONObject(0).optString("address") else session.address
        val attachments = ArrayList<AttachmentInfo>()
        val attachmentArray = json.optJSONArray("attachments")
        if (attachmentArray != null) {
            for (index in 0 until attachmentArray.length()) {
                val item = attachmentArray.optJSONObject(index) ?: continue
                attachments.add(
                    AttachmentInfo(
                        id = item.optString("id"),
                        filename = item.optString("filename").ifBlank { "attachment" },
                        size = item.optLong("size", 0L),
                        downloadUrl = item.optString("downloadUrl"),
                    ),
                )
            }
        }
        return MailDetail(
            id = returned,
            senderName = from?.optString("name").orEmpty(),
            senderAddress = from?.optString("address").orEmpty(),
            to = to,
            subject = json.optString("subject").ifBlank { "(no subject)" },
            createdAt =
                com.bhnsoftech.tempmailpro.Api
                    .parseTime(json.optString("createdAt")),
            html = html.toString(),
            text = json.optString("text").ifBlank { stripHtml(html.toString()) },
            attachments = attachments,
        )
    }

    override fun markSeen(
        session: ProviderSession,
        id: String,
    ) {
        runCatching {
            http.execute(
                "PATCH",
                "$baseUrl/messages/${URLEncoder.encode(id, "UTF-8")}",
                headers = bearer(session.token),
                body = """{"seen":true}""",
                contentType = "application/merge-patch+json",
                allowEmpty = true,
            )
        }
    }

    override fun deleteMessage(
        session: ProviderSession,
        id: String,
    ) {
        http.execute("DELETE", "$baseUrl/messages/${URLEncoder.encode(id, "UTF-8")}", headers = bearer(session.token))
    }

    override fun deleteAccount(session: ProviderSession) {
        val me = http.json(http.execute("GET", "$baseUrl/me", headers = bearer(session.token)), "account")
        val accountId = me.optString("id").ifBlank { me.optString("address") }
        if (accountId.isNotBlank()) {
            http.execute("DELETE", "$baseUrl/accounts/${URLEncoder.encode(accountId, "UTF-8")}", headers = bearer(session.token))
        }
    }

    private fun bearer(token: String) = mapOf("Authorization" to "Bearer $token")

    private fun unavailable(): ApiException =
        ApiException(503, JSONObject().put("detail", "mail.tm publishes no active domain").put("provider", id).toString())
}
