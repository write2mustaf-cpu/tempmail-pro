package com.bhnsoftech.tempmailpro

import android.content.Context
import androidx.core.content.edit
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

/**
 * Reads the repository-hosted config so an API move, a provider order change or a timeout change does
 * not require a new APK. Three copies are always available, in this order:
 *
 * 1. the bundled `assets/config.json` (works with no network and cannot be poisoned),
 * 2. the last merged config saved on the device,
 * 3. the remote copy from GitHub Pages / raw GitHub.
 *
 * Remote values are merged into the bundled ones and every URL is forced to HTTPS. An unreachable or
 * malformed remote file therefore changes nothing. A base is used only after `/health` answers.
 */
object RemoteConfig {
    private const val MAX_CONFIG_BYTES = 64 * 1024
    private const val PREFS = "remote-config"
    private const val KEY_BASE = "appApiBase"
    private const val KEY_FALLBACK = "fallbackAppApiBase"
    private const val KEY_REMOTE = "remoteConfigText"
    private const val KEY_CHECKED_AT = "checkedAt"

    /** The legacy shape kept for old config files and for the existing unit tests. */
    data class Config(
        val appApiBase: String,
        val fallbackAppApiBase: String?,
        val message: String?,
    )

    @Volatile
    var message: String? = null
        private set

    @Volatile
    var lastError: String? = null
        private set

    /**
     * Called from Application.onCreate. It reads only the bundled asset and the last good base, so it
     * never blocks on the network. The remote refresh starts immediately afterwards.
     */
    fun ensure(context: Context) {
        val bundled = readAsset(context)?.let { AppConfig.parse(it) } ?: AppConfig.default()
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val remote = prefs.getString(KEY_REMOTE, null)?.let { AppConfig.parse(it, bundled) }
        ConfigStore.current = remote ?: bundled
        // A cached base is a hint, never an authority: refresh() health-checks it before switching.
        // Until then the build-time base stays in force, so a retired host cannot be restored blindly.
        message = legacyMessage(prefs.getString(KEY_REMOTE, null))
    }

    fun refresh(context: Context) {
        thread(isDaemon = true, name = "remote-config") {
            try {
                val bundled = readAsset(context)?.let { AppConfig.parse(it) } ?: AppConfig.default()
                val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                val remoteText = fetchFirst(bundled.configUrls)
                val merged = remoteText?.let { AppConfig.parse(it, bundled) } ?: bundled
                ConfigStore.current = merged
                message = remoteText?.let(::legacyMessage)
                if (remoteText != null) prefs.edit { putString(KEY_REMOTE, remoteText) }
                prefs.edit { putLong(KEY_CHECKED_AT, System.currentTimeMillis()) }

                val candidates =
                    buildList {
                        validBase(prefs.getString(KEY_BASE, null))?.let(::add)
                        addAll(merged.apiBases)
                        validBase(Api.currentBase())?.let(::add)
                    }.distinct()
                val healthy = candidates.filter { healthy(it, merged.healthTimeoutMs) }
                val primary = healthy.firstOrNull() ?: return@thread
                val fallback = healthy.firstOrNull { it != primary }
                prefs.edit {
                    putString(KEY_BASE, primary)
                    putString(KEY_FALLBACK, fallback.orEmpty())
                }
                apply(primary, fallback)
                lastError = null
            } catch (e: Exception) {
                // The bundled values and the build-time base stay in force.
                lastError = e.message
            }
        }
    }

    private fun healthy(
        base: String,
        timeoutMs: Int,
    ): Boolean =
        runCatching {
            if (!base.startsWith("https://")) return false
            val connection = URL("$base/health").openConnection() as HttpURLConnection
            connection.requestMethod = "GET"
            connection.connectTimeout = timeoutMs
            connection.readTimeout = timeoutMs
            try {
                connection.responseCode in 200..299
            } finally {
                connection.disconnect()
            }
        }.getOrDefault(false)

    private fun fetchFirst(urls: List<String>): String? {
        val transport = UrlConnectionTransport()
        urls.forEach { url ->
            if (!AppConfig.isHttps(url)) return@forEach
            val text =
                runCatching {
                    val response =
                        transport.execute(
                            HttpRequest(
                                method = "GET",
                                url = url,
                                headers = mapOf("Accept" to "application/json"),
                                connectTimeoutMs = ConfigStore.current.configTimeoutMs,
                                readTimeoutMs = ConfigStore.current.configTimeoutMs,
                            ),
                        )
                    if (response.status !in 200..299) return@runCatching null
                    response.body.takeIf { it.length <= MAX_CONFIG_BYTES }
                }.getOrNull()
            if (text != null) return text
        }
        return null
    }

    private fun readAsset(context: Context): String? =
        runCatching {
            context.assets
                .open("config.json")
                .bufferedReader()
                .use { it.readText().take(MAX_CONFIG_BYTES) }
        }.getOrNull()

    private fun legacyMessage(text: String?): String? =
        runCatching { JSONObject(text.orEmpty()).optString("message").takeIf { it.isNotBlank() } }.getOrNull()

    private fun apply(
        base: String?,
        fallback: String?,
    ) {
        val primary = validBase(base) ?: return
        Api.setBase(primary)
        Api.setFallback(validBase(fallback))
        SecurityApi.setBase(primary)
    }

    /** The old parser is still used by old `{appApiBase: ...}` files and by the existing unit tests. */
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

    /** A live build-time host is authoritative; the feed only rescues an install whose host is gone. */
    internal fun shouldSwitch(
        current: String,
        next: String,
        currentHealthy: Boolean,
    ): Boolean = current == next || !currentHealthy
}
