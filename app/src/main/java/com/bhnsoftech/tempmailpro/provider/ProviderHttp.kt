package com.bhnsoftech.tempmailpro.provider

import com.bhnsoftech.tempmailpro.ApiException
import com.bhnsoftech.tempmailpro.BuildConfig
import com.bhnsoftech.tempmailpro.ConfigStore
import com.bhnsoftech.tempmailpro.HttpRequest
import com.bhnsoftech.tempmailpro.HttpResponse
import com.bhnsoftech.tempmailpro.HttpTransport
import com.bhnsoftech.tempmailpro.RetryPolicy
import com.bhnsoftech.tempmailpro.UnexpectedResponseException
import com.bhnsoftech.tempmailpro.UrlConnectionTransport
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException

/**
 * The one HTTP loop used by the direct providers. It is deliberately the same policy as the platform
 * client: 2s/5s/10s for a network error or 5xx, Retry-After for a 429, and 401/404 are final.
 */
internal class ProviderHttp(
    private val providerId: String,
    private val transport: HttpTransport = UrlConnectionTransport(),
    private val connectTimeoutMs: Int = ConfigStore.current.connectTimeoutMs,
    private val readTimeoutMs: Int = ConfigStore.current.readTimeoutMs,
    private val delaysMs: List<Long> = ConfigStore.current.retryDelaysMs,
    private val maxRetryAfterMs: Long = ConfigStore.current.maxRetryAfterMs,
) {
    fun execute(
        method: String,
        url: String,
        headers: Map<String, String> = emptyMap(),
        body: String? = null,
        contentType: String = "application/json",
        allowEmpty: Boolean = method == "DELETE",
    ): HttpResponse {
        var attempt = 0
        while (true) {
            val request =
                HttpRequest(
                    method = method,
                    url = url,
                    headers = mapOf("Accept" to "application/json", "User-Agent" to USER_AGENT) + headers,
                    body = body,
                    contentType = contentType,
                    connectTimeoutMs = connectTimeoutMs,
                    readTimeoutMs = readTimeoutMs,
                )
            val response =
                try {
                    transport.execute(request)
                } catch (e: IOException) {
                    if (attempt >= delaysMs.size) throw e
                    RetryPolicy.pause(delaysMs[attempt])
                    attempt++
                    continue
                }
            if (response.status in 200..299) {
                if (!allowEmpty && response.body.isBlank()) {
                    throw UnexpectedResponseException("$providerId returned an empty body for $method $url")
                }
                return response
            }
            val error = error(response)
            if (error.status == 429 || error.status >= 500) {
                if (attempt < delaysMs.size) {
                    val wait = error.retryAfterSeconds?.times(1_000L)?.coerceAtMost(maxRetryAfterMs) ?: delaysMs[attempt]
                    RetryPolicy.pause(wait)
                    attempt++
                    continue
                }
            }
            throw error
        }
    }

    private fun error(response: HttpResponse): ApiException {
        val body = response.body
        val safe =
            if (body.isBlank() || !(body.trimStart().startsWith("{") || body.trimStart().startsWith("["))) {
                JSONObject().put("detail", body.take(200).ifBlank { "HTTP ${response.status}" }).put("provider", providerId).toString()
            } else {
                body
            }
        return ApiException(response.status, safe.take(500), retryAfter(response.headers["retry-after"]))
    }

    private fun retryAfter(header: String?): Int? = header?.trim()?.toIntOrNull()?.takeIf { it > 0 }

    fun json(
        response: HttpResponse,
        what: String,
    ): JSONObject =
        runCatching { JSONObject(response.body) }.getOrElse {
            throw UnexpectedResponseException("$providerId returned a non-JSON $what", response.body.take(300))
        }

    fun members(
        response: HttpResponse,
        what: String,
    ): JSONArray {
        val text = response.body.trim()
        if (text.startsWith("[")) {
            return runCatching { JSONArray(text) }.getOrElse {
                throw UnexpectedResponseException("$providerId returned a malformed $what", text.take(300))
            }
        }
        val root = json(response, what)
        return root.optJSONArray("hydra:member")
            ?: throw UnexpectedResponseException("$providerId returned no $what", text.take(300))
    }

    companion object {
        val USER_AGENT: String = "TempMailPro/" + BuildConfig.VERSION_NAME + " (Android)"
    }
}

internal fun parseSender(raw: String): Pair<String, String> {
    val value = raw.trim()
    val match = Regex("^\\s*\"?([^\"<]+)\"?\\s*<([^>]+)>\\s*$").find(value)
    return if (match != null) {
        match.groupValues[1].trim() to match.groupValues[2].trim()
    } else {
        "" to value
    }
}

internal fun stripHtml(html: String): String =
    html
        .replace(Regex("(?is)<(script|style).*?</\\1>"), " ")
        .replace(Regex("(?s)<[^>]+>"), " ")
        .replace(Regex("\\s+"), " ")
        .trim()

internal fun missingMessage(providerId: String): ApiException =
    ApiException(404, JSONObject().put("detail", "message not found").put("provider", providerId).toString())
