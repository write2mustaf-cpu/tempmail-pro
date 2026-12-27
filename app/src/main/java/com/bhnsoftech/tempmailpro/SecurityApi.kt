package com.bhnsoftech.tempmailpro

import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/** Small client for the platform's security endpoints; shares the API host with the mail proxy. */
internal object SecurityApi {
    @Volatile
    private var base = BuildConfig.MAIL_API_BASE.removeSuffix("/mail") + "/security"
    private const val TIMEOUT_MS = 8_000
    private const val MAX_RESPONSE_BYTES = 64 * 1024

    internal fun setBase(mailBase: String) {
        base = mailBase.removeSuffix("/mail") + "/security"
    }

    data class Answer(
        val status: Int,
        val body: String,
    )

    fun nonce(): String? =
        post("/nonce", JSONObject().toString())
            ?.takeIf { it.status in 200..299 }
            ?.let { runCatching { JSONObject(it.body).optString("nonce") }.getOrNull() }
            ?.takeIf { it.isNotBlank() }

    fun verifyIntegrity(
        nonce: String,
        token: String,
    ): JSONObject? =
        post(
            "/integrity",
            JSONObject()
                .put("nonce", nonce)
                .put("token", token)
                .put("version", BuildConfig.VERSION_NAME)
                .toString(),
        )?.takeIf { it.status in 200..299 }
            ?.let { runCatching { JSONObject(it.body) }.getOrNull() }

    fun sendEvents(events: List<JSONObject>): Int? {
        if (events.isEmpty()) return 200
        val payload = JSONObject().put("events", JSONArray(events)).toString()
        return post("/events", payload)?.status
    }

    private fun post(
        path: String,
        body: String,
    ): Answer? =
        runCatching {
            val target = base + path
            if (!target.startsWith("https://")) throw IllegalArgumentException("insecure security endpoint")
            val connection = URL(target).openConnection() as HttpURLConnection
            connection.requestMethod = "POST"
            connection.connectTimeout = TIMEOUT_MS
            connection.readTimeout = TIMEOUT_MS
            connection.instanceFollowRedirects = false
            connection.doOutput = true
            connection.setRequestProperty("Accept", "application/json")
            connection.setRequestProperty("Content-Type", "application/json")
            connection.setRequestProperty("User-Agent", "TempMailPro/" + BuildConfig.VERSION_NAME + " (Android)")
            connection.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
            try {
                val status = connection.responseCode
                val stream = if (status in 200..299) connection.inputStream else connection.errorStream
                Answer(status, stream?.let { BoundedStream.readUtf8(it, MAX_RESPONSE_BYTES) }.orEmpty())
            } finally {
                connection.disconnect()
            }
        }.getOrNull()
}
