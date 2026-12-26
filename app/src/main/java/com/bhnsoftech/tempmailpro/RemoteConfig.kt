package com.bhnsoftech.tempmailpro

import android.content.Context
import androidx.core.content.edit
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

/**
 * Reads the API address from the repository-hosted website so a server move does not require a new APK.
 * The last good value is cached; an unreachable or malformed config leaves the build-time address alone.
 */
object RemoteConfig {
    private const val CONFIG_URL = "https://write2mustaf-cpu.github.io/tempmail-pro/config.json"
    private const val MAX_CONFIG_BYTES = 64 * 1024
    private const val PREFS = "remote-config"
    private const val KEY_BASE = "appApiBase"
    private const val KEY_FALLBACK = "fallbackAppApiBase"

    data class Config(
        val appApiBase: String,
        val fallbackAppApiBase: String?,
        val message: String?,
    )

    @Volatile
    var message: String? = null
        private set

    fun refresh(context: Context) {
        thread(isDaemon = true, name = "remote-config") {
            try {
                val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                val current = Api.currentBase()
                val cached = validBase(prefs.getString(KEY_BASE, null))
                if (cached != null && maySwitch(current, cached) && healthy(cached)) {
                    apply(cached, prefs.getString(KEY_FALLBACK, null))
                }
                val text = fetch() ?: return@thread
                val config = parse(text) ?: return@thread
                // Never let a stale or poisoned repository config pull a live install onto another host.
                if (!maySwitch(Api.currentBase(), config.appApiBase)) {
                    message = config.message
                    return@thread
                }
                // An old Pages copy can outlive a backend move; never switch to an address that does not answer.
                if (!healthy(config.appApiBase)) return@thread
                prefs.edit {
                    putString(KEY_BASE, config.appApiBase)
                    putString(KEY_FALLBACK, config.fallbackAppApiBase.orEmpty())
                }
                apply(config.appApiBase, config.fallbackAppApiBase)
                message = config.message
            } catch (e: Exception) {
                // The build-time API stays in place when the config cannot be read.
            }
        }
    }

    private fun maySwitch(
        current: String,
        next: String,
    ): Boolean = shouldSwitch(current, next, healthy(current))

    /** A live build-time host is authoritative; the feed only rescues an install whose host is gone. */
    internal fun shouldSwitch(
        current: String,
        next: String,
        currentHealthy: Boolean,
    ): Boolean = current == next || !currentHealthy

    private fun healthy(base: String): Boolean =
        runCatching {
            val connection = URL("$base/health").openConnection() as HttpURLConnection
            connection.requestMethod = "GET"
            connection.connectTimeout = 4_000
            connection.readTimeout = 4_000
            try {
                connection.responseCode in 200..299
            } finally {
                connection.disconnect()
            }
        }.getOrDefault(false)

    internal fun parse(text: String): Config? =
        runCatching {
            val root = JSONObject(text)
            val base = validBase(root.optString("appApiBase")) ?: return null
            Config(
                appApiBase = base,
                fallbackAppApiBase = validBase(root.optString("fallbackAppApiBase")),
                message = root.optString("message").takeIf { it.isNotBlank() },
            )
        }.getOrNull()

    internal fun validBase(value: String?): String? {
        val text = value?.trim()?.trimEnd('/') ?: return null
        if (!text.startsWith("https://")) return null
        if (!text.endsWith("/api/v1/mail")) return null
        return text
    }

    private fun apply(
        base: String?,
        fallback: String?,
    ) {
        val primary = validBase(base) ?: return
        Api.setBase(primary)
        Api.setFallback(validBase(fallback))
        SecurityApi.setBase(primary)
    }

    private fun fetch(): String? =
        runCatching {
            val connection = URL(CONFIG_URL).openConnection() as HttpURLConnection
            connection.requestMethod = "GET"
            connection.connectTimeout = 8_000
            connection.readTimeout = 8_000
            connection.instanceFollowRedirects = true
            connection.setRequestProperty("Accept", "application/json")
            connection.setRequestProperty("User-Agent", "TempMailPro/" + BuildConfig.VERSION_NAME + " (Android)")
            try {
                if (connection.responseCode != 200) return null
                BoundedStream.readUtf8(connection.inputStream, MAX_CONFIG_BYTES)
            } finally {
                connection.disconnect()
            }
        }.getOrNull()
}
