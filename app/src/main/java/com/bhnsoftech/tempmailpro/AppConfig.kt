package com.bhnsoftech.tempmailpro

import org.json.JSONArray
import org.json.JSONObject

/**
 * One provider entry from config.json. Only HTTPS URLs are accepted and no field can carry a secret,
 * because the same file is published on GitHub Pages and bundled inside the APK.
 */
data class ProviderConfig(
    val id: String,
    val kind: String,
    val name: String,
    val enabled: Boolean,
    val priority: Int,
    val baseUrl: String,
    val docs: String,
    val domains: List<String>,
)

data class AppConfig(
    val schemaVersion: Int,
    val configUrls: List<String>,
    val apiBases: List<String>,
    val providers: List<ProviderConfig>,
    val connectTimeoutMs: Int,
    val readTimeoutMs: Int,
    val configTimeoutMs: Int,
    val healthTimeoutMs: Int,
    val retryDelaysMs: List<Long>,
    val maxRetryAfterMs: Long,
    val foregroundSeconds: Int,
    val backgroundMinutes: Long,
) {
    val orderedProviders: List<ProviderConfig>
        get() =
            providers
                .filter { it.enabled }
                // Standalone first: the inbox must work when our platform is gone. The platform stays
                // available as the last fallback for legacy accounts and its custom domains.
                .sortedWith(compareBy({ it.kind == "platform" }, { it.priority }, { it.id }))

    companion object {
        private const val MAX_TIMEOUT_MS = 60_000
        private const val MIN_TIMEOUT_MS = 1_000
        private const val MAX_PROVIDERS = 12
        const val DEFAULT_SCHEMA = 2

        fun default(): AppConfig =
            AppConfig(
                schemaVersion = DEFAULT_SCHEMA,
                configUrls =
                    listOf(
                        "https://write2mustaf-cpu.github.io/tempmail-pro/config.json",
                        "https://raw.githubusercontent.com/write2mustaf-cpu/tempmail-pro/main/config.json",
                    ),
                apiBases = emptyList(),
                providers = defaultProviders(),
                connectTimeoutMs = 15_000,
                readTimeoutMs = 15_000,
                configTimeoutMs = 8_000,
                healthTimeoutMs = 5_000,
                retryDelaysMs = listOf(2_000L, 5_000L, 10_000L),
                maxRetryAfterMs = 30_000L,
                foregroundSeconds = 30,
                backgroundMinutes = 15L,
            )

        private fun defaultProviders(): List<ProviderConfig> =
            listOf(
                ProviderConfig(
                    "guerrilla",
                    "guerrilla",
                    "Guerrilla Mail",
                    true,
                    10,
                    "https://api.guerrillamail.com/ajax.php",
                    "https://www.guerrillamail.com/GuerrillaMailAPI.html",
                    listOf(
                        "guerrillamail.com",
                        "grr.la",
                        "sharklasers.com",
                        "guerrillamailblock.com",
                        "guerrillamail.net",
                        "guerrillamail.org",
                        "guerrillamail.biz",
                        "guerrillamail.de",
                        "spam4.me",
                        "pokemail.net",
                        "guerrillamail.info",
                    ),
                ),
                ProviderConfig(
                    "mail.tm",
                    "mailtm",
                    "Mail.tm",
                    true,
                    20,
                    "https://api.mail.tm",
                    "https://docs.mail.tm/",
                    emptyList(),
                ),
                ProviderConfig("platform", "platform", "TempMail Pro Platform", true, 30, "", "", emptyList()),
            )

        /**
         * Parses a repository/bundled config. The bundled copy is the fallback, so a bad remote file
         * disables nothing: fields that fail validation keep the bundled value.
         */
        fun parse(
            text: String,
            bundled: AppConfig = default(),
        ): AppConfig? {
            val root = runCatching { JSONObject(text) }.getOrNull() ?: return null
            val remoteBases = httpsList(root.optJSONArray("apiBases")).filter(::isPlatformBase)
            val remoteUrls = httpsList(root.optJSONArray("configUrls"))
            val remoteProviders = providerList(root.optJSONArray("providers"))
            val timeouts = root.optJSONObject("timeouts")
            val retry = root.optJSONObject("retry")
            val refresh = root.optJSONObject("refresh")
            val schema = root.optInt("schemaVersion", bundled.schemaVersion).takeIf { it > 0 } ?: bundled.schemaVersion
            return AppConfig(
                schemaVersion = schema,
                configUrls = (bundled.configUrls + remoteUrls).distinct(),
                apiBases = (bundled.apiBases + remoteBases).distinct(),
                providers = mergeProviders(bundled.providers, remoteProviders),
                connectTimeoutMs = timeout(timeouts, "connectMs", bundled.connectTimeoutMs),
                readTimeoutMs = timeout(timeouts, "readMs", bundled.readTimeoutMs),
                configTimeoutMs = timeout(timeouts, "configMs", bundled.configTimeoutMs),
                healthTimeoutMs = timeout(timeouts, "healthMs", bundled.healthTimeoutMs),
                retryDelaysMs = delays(retry, bundled.retryDelaysMs),
                maxRetryAfterMs =
                    retry
                        ?.optLong("maxRetryAfterMs", bundled.maxRetryAfterMs)
                        ?.coerceIn(1_000L, 120_000L) ?: bundled.maxRetryAfterMs,
                foregroundSeconds =
                    refresh
                        ?.optInt("foregroundSeconds", bundled.foregroundSeconds)
                        ?.coerceIn(10, 600) ?: bundled.foregroundSeconds,
                backgroundMinutes =
                    refresh
                        ?.optLong("backgroundMinutes", bundled.backgroundMinutes)
                        ?.coerceIn(15L, 1_440L) ?: bundled.backgroundMinutes,
            )
        }

        /** A remote entry can tune a bundled provider, but it can never remove one or add a non-HTTPS URL. */
        private fun mergeProviders(
            bundled: List<ProviderConfig>,
            remote: List<ProviderConfig>,
        ): List<ProviderConfig> {
            val byId = LinkedHashMap<String, ProviderConfig>()
            bundled.forEach { byId[it.id] = it }
            remote.forEach { candidate ->
                val old = byId[candidate.id]
                byId[candidate.id] =
                    if (old == null) {
                        candidate
                    } else {
                        old.copy(
                            kind = candidate.kind.ifBlank { old.kind },
                            name = candidate.name.ifBlank { old.name },
                            enabled = candidate.enabled,
                            priority = candidate.priority,
                            baseUrl = candidate.baseUrl.ifBlank { old.baseUrl },
                            docs = candidate.docs.ifBlank { old.docs },
                            domains = if (candidate.domains.isEmpty()) old.domains else candidate.domains,
                        )
                    }
            }
            return byId.values.take(MAX_PROVIDERS)
        }

        private fun providerList(array: JSONArray?): List<ProviderConfig> {
            if (array == null) return emptyList()
            val result = ArrayList<ProviderConfig>()
            for (index in 0 until array.length()) {
                val item = array.optJSONObject(index) ?: continue
                val id = item.optString("id").trim()
                val kind = item.optString("kind").trim().lowercase()
                if (id.isBlank() || kind !in setOf("platform", "guerrilla", "mailtm")) continue
                val base = item.optString("baseUrl").trim().trimEnd('/')
                if (kind != "platform" && !isHttps(base)) continue
                result.add(
                    ProviderConfig(
                        id = id,
                        kind = kind,
                        name = item.optString("name").ifBlank { id },
                        enabled = item.optBoolean("enabled", true),
                        priority = item.optInt("priority", 100).coerceIn(0, 1_000),
                        baseUrl = base,
                        docs = item.optString("docs").takeIf(::isHttps).orEmpty(),
                        domains = domainList(item.optJSONArray("domains")),
                    ),
                )
            }
            return result
        }

        private fun httpsList(array: JSONArray?): List<String> {
            if (array == null) return emptyList()
            return (0 until array.length())
                .mapNotNull {
                    array
                        .optString(it)
                        .trim()
                        .trimEnd('/')
                        .takeIf(::isHttps)
                }.distinct()
        }

        private fun domainList(array: JSONArray?): List<String> {
            if (array == null) return emptyList()
            return (0 until array.length())
                .mapNotNull { index ->
                    array
                        .optString(index)
                        .trim()
                        .lowercase()
                        .trimEnd('.')
                        .takeIf { it.matches(Regex("^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)+[a-z]{2,63}$")) }
                }.distinct()
        }

        private fun timeout(
            objectValue: JSONObject?,
            key: String,
            fallback: Int,
        ): Int = objectValue?.optInt(key, fallback)?.coerceIn(MIN_TIMEOUT_MS, MAX_TIMEOUT_MS) ?: fallback

        private fun delays(
            retry: JSONObject?,
            fallback: List<Long>,
        ): List<Long> {
            val array = retry?.optJSONArray("delaysMs") ?: return fallback
            val values =
                (0 until array.length())
                    .map { array.optLong(it) }
                    .filter { it in 100L..60_000L }
                    .take(6)
            return if (values.isEmpty()) fallback else values
        }

        fun isHttps(value: String?): Boolean =
            value != null && value.trim().startsWith("https://") && !value.contains(' ') && !value.contains("\n")

        /** The Android client only talks to the platform under /api/v1/mail. */
        fun isPlatformBase(value: String): Boolean = isHttps(value) && value.trimEnd('/').endsWith("/api/v1/mail")
    }
}

/** The config currently in force. Read by the provider registry and by the transport. */
internal object ConfigStore {
    @Volatile
    var current: AppConfig = AppConfig.default()
}
