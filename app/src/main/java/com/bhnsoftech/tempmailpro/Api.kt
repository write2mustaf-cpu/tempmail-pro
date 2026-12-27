package com.bhnsoftech.tempmailpro

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.time.LocalDateTime
import java.time.OffsetDateTime
import java.time.ZoneId

class ApiException(
    val status: Int,
    val body: String,
    /** Seconds the server asked us to wait, taken from `Retry-After` on a 429 or 503. */
    val retryAfterSeconds: Int? = null,
) : Exception("HTTP $status")

data class CreatedAccount(
    val address: String,
    val provider: String,
)

data class ProviderStatus(
    val id: String,
    val name: String,
    val status: String,
    val active: Boolean,
    val latencyMs: Long?,
    val error: String?,
    val domains: List<String>,
)

data class MailSummary(
    val id: String,
    val senderName: String,
    val senderAddress: String,
    val subject: String,
    val intro: String,
    val seen: Boolean,
    val hasAttachments: Boolean,
    val createdAt: Long,
)

data class AttachmentInfo(
    val id: String,
    val filename: String,
    val size: Long,
    val downloadUrl: String,
)

data class MailDetail(
    val id: String,
    val senderName: String,
    val senderAddress: String,
    val to: String,
    val subject: String,
    val createdAt: Long,
    val html: String,
    val text: String,
    val attachments: List<AttachmentInfo>,
)

object Api {
    @Volatile
    private var base = BuildConfig.MAIL_API_BASE

    @Volatile
    private var fallback: String? = null

    /** Tests replace this with a fake; production always uses a real socket. */
    @Volatile
    internal var transport: HttpTransport = UrlConnectionTransport()

    private val fallbackLock = Any()

    /** Takes the fallback once. The old `fallback!!` could race with another request clearing it. */
    private fun switchToFallback(): Boolean =
        synchronized(fallbackLock) {
            val next = fallback ?: return false
            base = next
            fallback = null
            true
        }

    private const val USER_AGENT = "TempMailPro/" + BuildConfig.VERSION_NAME + " (Android)"
    private const val MAX_DOWNLOAD_BYTES = 25L * 1024 * 1024
    private const val MAX_RESPONSE_CHARS = 4_000_000
    private const val MAX_BODY_CHARS = 1_000_000

    internal fun currentBase(): String = base

    internal fun setBase(value: String) {
        base = value
    }

    internal fun setFallback(value: String?) {
        fallback = value
    }

    private fun request(
        method: String,
        pathOrUrl: String,
        token: String?,
        body: String?,
        contentType: String,
    ): String {
        var attempt = 0
        var usingFallback = false
        while (true) {
            val url = if (pathOrUrl.startsWith("http")) pathOrUrl else base + pathOrUrl
            val headers =
                buildMap {
                    put("Accept", "application/json")
                    put("User-Agent", USER_AGENT)
                    if (token != null) put("Authorization", "Bearer $token")
                }
            try {
                val response =
                    transport.execute(
                        HttpRequest(
                            method = method,
                            url = url,
                            headers = headers,
                            body = body,
                            contentType = contentType,
                            connectTimeoutMs = ConfigStore.current.connectTimeoutMs,
                            readTimeoutMs = ConfigStore.current.readTimeoutMs,
                        ),
                    )
                if (response.status in 200..299) {
                    // A delete answers 204 with no body; every read must return a body.
                    if (method != "DELETE" && response.body.isBlank()) {
                        throw UnexpectedResponseException("$method $pathOrUrl returned an empty body")
                    }
                    return response.body
                }
                val error = ApiException(response.status, response.body.take(500), retryAfter(response.headers["retry-after"]))
                // A 5xx means this endpoint is unhealthy; the configured fallback may still answer.
                if (!usingFallback && error.status in 500..599 && switchToFallback()) {
                    usingFallback = true
                    attempt = 0
                    continue
                }
                if (!RetryPolicy.retryable(error) || attempt >= RetryPolicy.DELAYS_MS.size) throw error
                RetryPolicy.pause(RetryPolicy.delayMillis(attempt, error.retryAfterSeconds))
                attempt++
            } catch (e: IOException) {
                if (!usingFallback && switchToFallback()) {
                    usingFallback = true
                    attempt = 0
                    continue
                }
                // A dropped connection or a timeout is transient: retry, then let the caller classify it.
                if (attempt >= RetryPolicy.DELAYS_MS.size) throw e
                RetryPolicy.pause(RetryPolicy.delayMillis(attempt, null))
                attempt++
            }
        }
    }

    /** `Retry-After` is either a number of seconds or an HTTP date; only the first form is worth honouring. */
    internal fun retryAfter(header: String?): Int? = header?.trim()?.toIntOrNull()?.takeIf { it > 0 }

    // mail.tm returns a plain JSON array for Accept: application/json and a Hydra
    // collection for application/ld+json, so both shapes have to be accepted.
    private fun members(text: String): JSONArray = Json.members(text, "messages")

    fun domains(): List<String> = parseDomains(request("GET", "/domains?page=1", null, null, "application/json"))

    fun providers(): List<ProviderStatus> = parseProviders(request("GET", "/providers", null, null, "application/json"))

    internal fun parseProviders(text: String): List<ProviderStatus> {
        val root = Json.objectOf(text, "providers")
        val result = ArrayList<ProviderStatus>()
        val multi = root.optJSONArray("multiProviders")
        if (multi != null && multi.length() > 0) {
            for (i in 0 until multi.length()) {
                val item = multi.optJSONObject(i) ?: continue
                val id = item.optString("id")
                if (id.isBlank()) continue
                result.add(
                    ProviderStatus(
                        id = id,
                        name = item.optString("name").ifBlank { id },
                        status = item.optString("status").ifBlank { "unchecked" },
                        active = item.optBoolean("active", false),
                        latencyMs = if (item.has("latencyMs") && !item.isNull("latencyMs")) item.optLong("latencyMs") else null,
                        error = item.optString("error").takeIf { it.isNotBlank() },
                        domains = strings(item.optJSONArray("domains")),
                    ),
                )
            }
            return result
        }
        val simple = root.optJSONArray("providers") ?: return result
        for (i in 0 until simple.length()) {
            val item = simple.optJSONObject(i) ?: continue
            val id = item.optString("id")
            if (id.isBlank()) continue
            val active = item.optBoolean("active", false)
            result.add(
                ProviderStatus(
                    id = id,
                    name = item.optString("name").ifBlank { id },
                    status = if (active) "healthy" else "unhealthy",
                    active = active,
                    latencyMs = null,
                    error = null,
                    domains = strings(item.optJSONArray("domains")),
                ),
            )
        }
        return result
    }

    private fun strings(array: JSONArray?): List<String> {
        if (array == null) return emptyList()
        return (0 until array.length()).mapNotNull { index -> array.optString(index).takeIf { it.isNotBlank() } }
    }

    internal fun parseDomains(text: String): List<String> {
        val items = members(text)
        val result = ArrayList<String>(items.length())
        for (i in 0 until items.length()) {
            val item = items.getJSONObject(i)
            if (!item.optBoolean("isActive", true)) continue
            if (item.optBoolean("isPrivate", false)) continue
            val domain = item.optString("domain")
            if (domain.isNotBlank()) result.add(domain)
        }
        return result
    }

    fun createAccount(
        address: String,
        password: String,
    ): String = createAccountInfo(address, password).address

    /**
     * Creates the mailbox and returns the provider the server bound it to, so the address keeps that
     * provider for every later request instead of being replayed against a different one.
     */
    fun createAccountInfo(
        address: String,
        password: String,
    ): CreatedAccount {
        val payload = JSONObject().put("address", address).put("password", password).toString()
        val json = Json.objectOf(request("POST", "/accounts", null, payload, "application/json"), "account")
        val created = json.optString("id").ifBlank { json.optString("address") }
        if (created.isBlank()) throw UnexpectedResponseException("account creation returned no address")
        return CreatedAccount(
            address = created,
            provider = json.optString("provider"),
        )
    }

    fun login(
        address: String,
        password: String,
    ): String {
        val payload = JSONObject().put("address", address).put("password", password).toString()
        val json = Json.objectOf(request("POST", "/token", null, payload, "application/json"), "token")
        return json.optString("token").takeIf { it.isNotBlank() }
            ?: throw UnexpectedResponseException("token endpoint returned no token")
    }

    fun messages(token: String): List<MailSummary> = parseMessages(request("GET", "/messages?page=1", token, null, "application/json"))

    internal fun parseMessages(text: String): List<MailSummary> {
        val items = members(text)
        val result = ArrayList<MailSummary>(items.length())
        for (i in 0 until items.length()) {
            val item = items.getJSONObject(i)
            val from = item.optJSONObject("from")
            result.add(
                MailSummary(
                    id = item.optString("id"),
                    senderName = from?.optString("name").orEmpty(),
                    senderAddress = from?.optString("address").orEmpty(),
                    subject = item.optString("subject"),
                    intro = item.optString("intro"),
                    seen = item.optBoolean("seen", false),
                    hasAttachments = item.optBoolean("hasAttachments", false),
                    createdAt = parseTime(item.optString("createdAt")),
                ),
            )
        }
        result.sortByDescending { it.createdAt }
        return result
    }

    fun message(
        token: String,
        id: String,
    ): MailDetail = parseDetail(request("GET", "/messages/$id", token, null, "application/json"))

    internal fun parseDetail(text: String): MailDetail {
        val json = Json.objectOf(text, "message")
        val id = json.optString("id")
        if (id.isBlank()) throw UnexpectedResponseException("message detail returned no id", text.take(300))
        val from = json.optJSONObject("from")

        val htmlBuilder = StringBuilder()
        val htmlArray = json.optJSONArray("html")
        if (htmlArray != null) {
            for (i in 0 until htmlArray.length()) {
                if (htmlBuilder.isNotEmpty()) htmlBuilder.append('\n')
                htmlBuilder.append(htmlArray.optString(i))
            }
        }

        val recipients = json.optJSONArray("to")
        val toAddress =
            if (recipients != null && recipients.length() > 0) {
                recipients.getJSONObject(0).optString("address")
            } else {
                ""
            }

        val attachments = ArrayList<AttachmentInfo>()
        val attachmentArray = json.optJSONArray("attachments")
        if (attachmentArray != null) {
            for (i in 0 until attachmentArray.length()) {
                val item = attachmentArray.getJSONObject(i)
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
            id = json.optString("id"),
            senderName = from?.optString("name").orEmpty(),
            senderAddress = from?.optString("address").orEmpty(),
            to = toAddress,
            subject = json.optString("subject"),
            createdAt = parseTime(json.optString("createdAt")),
            html = htmlBuilder.toString().take(MAX_BODY_CHARS),
            text = json.optString("text").take(MAX_BODY_CHARS),
            attachments = attachments,
        )
    }

    fun markSeen(
        token: String,
        id: String,
    ) {
        request("PATCH", "/messages/$id", token, "{\"seen\":true}", "application/merge-patch+json")
    }

    fun deleteMessage(
        token: String,
        id: String,
    ) {
        request("DELETE", "/messages/$id", token, null, "application/json")
    }

    fun deleteAccount(
        token: String,
        id: String,
    ) {
        request("DELETE", "/accounts/$id", token, null, "application/json")
    }

    /** Host-only comparison kept for diagnostics; bearer-token reuse must use [sameOrigin]. */
    fun sameHost(
        first: String,
        second: String,
    ): Boolean =
        runCatching {
            URL(first).host.equals(URL(second).host, ignoreCase = true)
        }.getOrDefault(false)

    /** A bearer token is scoped to an HTTPS scheme, host and port, not just a host name. */
    fun sameOrigin(
        first: String,
        second: String,
    ): Boolean =
        runCatching {
            val a = URL(first)
            val b = URL(second)
            a.protocol.equals("https", ignoreCase = true) &&
                b.protocol.equals("https", ignoreCase = true) &&
                a.host.equals(b.host, ignoreCase = true) &&
                effectivePort(a) == effectivePort(b)
        }.getOrDefault(false)

    private fun effectivePort(url: URL): Int = if (url.port == -1) 443 else url.port

    /**
     * Resolves a redirect target, refusing cleartext downgrades so the bearer token
     * can never be sent over plain HTTP.
     */
    fun resolveRedirect(
        currentUrl: String,
        location: String,
    ): String {
        val scheme =
            Regex("^([a-zA-Z][a-zA-Z0-9+.-]*):")
                .find(location)
                ?.groupValues
                ?.get(1)
                ?.lowercase()
        if (scheme != null && scheme != "http" && scheme != "https") {
            throw ApiException(400, "unsupported redirect scheme")
        }
        val resolved =
            when {
                location.startsWith("//") -> "https:$location"
                location.startsWith("https://") || location.startsWith("http://") -> location
                location.startsWith("/") -> {
                    val current = URL(currentUrl)
                    "${current.protocol}://${current.authority}$location"
                }
                else -> currentUrl.substringBeforeLast('/') + "/" + location
            }
        if (!resolved.startsWith("https://")) throw ApiException(400, "insecure redirect")
        return resolved
    }

    /** Attachments stream to disk, so they keep their own connection instead of going through a String transport. */
    private fun open(
        method: String,
        pathOrUrl: String,
        token: String?,
        body: String?,
        contentType: String,
    ): HttpURLConnection {
        val url = if (pathOrUrl.startsWith("http")) pathOrUrl else base + pathOrUrl
        if (!url.startsWith("https://")) throw ApiException(400, "insecure request")
        val connection = URL(url).openConnection() as HttpURLConnection
        connection.requestMethod = method
        connection.connectTimeout = 15_000
        connection.readTimeout = 15_000
        connection.instanceFollowRedirects = false
        connection.setRequestProperty("Accept", "application/json")
        connection.setRequestProperty("User-Agent", USER_AGENT)
        if (token != null) connection.setRequestProperty("Authorization", "Bearer $token")
        if (body != null) {
            connection.doOutput = true
            connection.setRequestProperty("Content-Type", contentType)
            connection.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
        }
        return connection
    }

    fun download(
        token: String,
        url: String,
        destination: File,
    ) {
        var target = url
        var redirects = 0
        while (true) {
            if (!target.startsWith("https://")) throw ApiException(400, "insecure download")
            val hostToken = if (sameOrigin(target, base)) token else null
            val connection = open("GET", target, hostToken, null, "application/json")
            connection.setRequestProperty("Accept", "*/*")
            try {
                val status = connection.responseCode
                if (status in 300..399) {
                    val location = connection.getHeaderField("Location")
                    if (location.isNullOrBlank() || redirects >= 5) throw ApiException(status, "redirect")
                    redirects++
                    target = resolveRedirect(target, location)
                    continue
                }
                if (status !in 200..299) throw ApiException(status, "download")
                writeAtomically(connection, destination)
                return
            } finally {
                connection.disconnect()
            }
        }
    }

    private fun writeAtomically(
        connection: HttpURLConnection,
        destination: File,
    ) {
        val temp = File(destination.absoluteFile.parentFile, destination.name + ".part")
        try {
            connection.inputStream.use { input ->
                temp.outputStream().use { output ->
                    val buffer = ByteArray(8 * 1024)
                    var total = 0L
                    while (true) {
                        val read = input.read(buffer)
                        if (read < 0) break
                        total += read
                        if (total > MAX_DOWNLOAD_BYTES) throw ApiException(413, "attachment too large")
                        output.write(buffer, 0, read)
                    }
                }
            }
            if (!temp.renameTo(destination)) {
                destination.delete()
                if (!temp.renameTo(destination)) throw ApiException(500, "cannot store attachment")
            }
        } catch (t: Throwable) {
            temp.delete()
            throw t
        }
    }

    fun parseTime(value: String): Long {
        if (value.isBlank()) return 0L
        return try {
            OffsetDateTime.parse(value).toInstant().toEpochMilli()
        } catch (e: Exception) {
            try {
                LocalDateTime
                    .parse(value)
                    .atZone(ZoneId.systemDefault())
                    .toInstant()
                    .toEpochMilli()
            } catch (e2: Exception) {
                0L
            }
        }
    }
}
