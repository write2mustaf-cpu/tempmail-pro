package com.bhnsoftech.tempmailpro

import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

/** One HTTP exchange, with every value already resolved so it can be faked in tests. */
data class HttpRequest(
    val method: String,
    val url: String,
    val headers: Map<String, String> = emptyMap(),
    val body: String? = null,
    val contentType: String = "application/json",
    val connectTimeoutMs: Int = 15_000,
    val readTimeoutMs: Int = 15_000,
    val followRedirects: Boolean = false,
)

data class HttpResponse(
    val status: Int,
    val body: String,
    val headers: Map<String, String> = emptyMap(),
)

/** The only place the app opens a socket. Providers receive one of these, so tests never need a network. */
interface HttpTransport {
    fun execute(request: HttpRequest): HttpResponse
}

/**
 * A 2xx answer with no body, or a body that is not the JSON shape the caller expects,
 * is a server problem: it must be reported instead of being read as an empty inbox.
 */
class UnexpectedResponseException(
    message: String,
    val body: String = "",
) : IOException(message)

internal object Json {
    fun objectOf(
        text: String,
        what: String,
    ) = runCatching { org.json.JSONObject(text) }.getOrElse {
        throw UnexpectedResponseException("$what returned an unexpected body", text.take(300))
    }

    fun arrayOf(
        text: String,
        what: String,
    ) = runCatching { org.json.JSONArray(text) }.getOrElse {
        throw UnexpectedResponseException("$what returned an unexpected body", text.take(300))
    }

    /** mail.tm answers a plain array for JSON and a Hydra collection for LD+JSON. */
    fun members(
        text: String,
        what: String,
    ): org.json.JSONArray {
        val trimmed = text.trim()
        if (trimmed.isEmpty()) throw UnexpectedResponseException("$what returned an empty body")
        if (trimmed.startsWith("[")) return arrayOf(trimmed, what)
        val root = objectOf(trimmed, what)
        return root.optJSONArray("hydra:member")
            ?: throw UnexpectedResponseException("$what returned no message list", trimmed.take(300))
    }
}

/** The production transport. It bounds every read so a hostile or broken proxy cannot exhaust memory. */
class UrlConnectionTransport(
    private val maxResponseChars: Int = 4_000_000,
) : HttpTransport {
    override fun execute(request: HttpRequest): HttpResponse {
        // Every caller validates its own base, but the socket layer is the last line of defence: a
        // config or redirect mistake must fail closed instead of sending a bearer token over HTTP.
        if (!request.url.startsWith("https://")) throw IOException("refusing a non-HTTPS request")
        val connection = URL(request.url).openConnection() as HttpURLConnection
        try {
            connection.requestMethod = request.method
            connection.connectTimeout = request.connectTimeoutMs
            connection.readTimeout = request.readTimeoutMs
            connection.instanceFollowRedirects = request.followRedirects
            request.headers.forEach { (key, value) -> connection.setRequestProperty(key, value) }
            if (request.body != null) {
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", request.contentType)
                connection.outputStream.use { it.write(request.body.toByteArray(Charsets.UTF_8)) }
            }
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val body =
                stream?.bufferedReader()?.use { reader ->
                    val builder = StringBuilder()
                    val buffer = CharArray(8 * 1024)
                    var total = 0
                    while (true) {
                        val count = reader.read(buffer)
                        if (count < 0) break
                        total += count
                        if (total > maxResponseChars) throw IOException("response is too large")
                        builder.append(buffer, 0, count)
                    }
                    builder.toString()
                } ?: ""
            val headers =
                connection.headerFields
                    .orEmpty()
                    .mapNotNull { (key, values) -> key?.lowercase()?.let { it to values.orEmpty().joinToString(",") } }
                    .toMap()
            return HttpResponse(status, body, headers)
        } finally {
            connection.disconnect()
        }
    }
}
