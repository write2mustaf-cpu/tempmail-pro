package com.bhnsoftech.tempmailpro

import com.bhnsoftech.tempmailpro.provider.Providers
import org.json.JSONArray

/**
 * Canonical domain inventory shared by the app.
 *
 * The API list is cached, but the cache is never the only source: the bundled fallback keeps the
 * account flow alive offline, retired domains are removed on read, and every refresh merges the
 * server answer with the local list instead of replacing it with a shorter one.
 */
internal object DomainStore {
    private const val TTL_MS = 30L * 60 * 1000
    private val DOMAIN_RE =
        Regex("^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)+[a-z]{2,63}$")

    val fallback =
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
            "linshi.xyz",
        )

    private val clean = setOf("linshi.xyz")

    private val retired =
        setOf(
            "mail.tm",
            "punkproof.com",
            "deltajohnsons.com",
            "telegmail.com",
            "wireconnected.com",
            "laafd.com",
            "tidissajiiu.com",
            "bltiwd.com",
            "ozelgun.com",
        )

    fun normalize(value: String?): String? {
        val domain =
            value
                .orEmpty()
                .trim()
                .lowercase()
                .trimEnd('.')
        if (!DOMAIN_RE.matches(domain) || domain in retired) return null
        return domain
    }

    fun normalizeAll(values: Iterable<String?>): List<String> {
        val result = LinkedHashSet<String>()
        values.forEach { value -> normalize(value)?.let(result::add) }
        return result.toList()
    }

    fun cached(prefs: Prefs): List<String> {
        val raw = prefs.domainCacheJson ?: return emptyList()
        return runCatching {
            val array = JSONArray(raw)
            normalizeAll((0 until array.length()).map { array.optString(it) })
        }.getOrDefault(emptyList())
    }

    fun live(prefs: Prefs): List<String> = normalizeAll(cached(prefs) + fallback)

    fun isFresh(prefs: Prefs): Boolean =
        cached(prefs).isNotEmpty() &&
            System.currentTimeMillis() - prefs.domainCacheAt < TTL_MS

    /** Fetches and stores active domains; returns the local inventory if the network is down. */
    fun refresh(prefs: Prefs): List<String> {
        if (Providers.byId("platform") == null) return live(prefs)
        RateGate.acquire()
        val fetched = runCatching { normalizeAll(Api.domains()) }.getOrDefault(emptyList())
        if (fetched.isEmpty()) return live(prefs)
        prefs.domainCacheJson = JSONArray().apply { fetched.forEach { put(it) } }.toString()
        prefs.domainCacheAt = System.currentTimeMillis()
        return normalizeAll(fetched + live(prefs))
    }

    /**
     * Ordered candidates for a new account: an explicit pick first, then the current domain when
     * allowed, then clean domains in server order, then other domains in random order. This lets
     * the caller rotate away from a rejected domain without repeating it four times.
     */
    fun candidates(
        domains: List<String>,
        preferred: String?,
        current: String?,
        forceNew: Boolean,
    ): List<String> {
        val pool = normalizeAll(domains)
        if (pool.isEmpty()) return emptyList()
        val result = LinkedHashSet<String>()
        normalize(preferred)?.takeIf { it in pool }?.let(result::add)
        if (!forceNew) normalize(current)?.takeIf { it in pool }?.let(result::add)
        val currentDomain = normalize(current)
        val cleanPool = pool.filter { it in clean }
        val rest = pool.filter { it !in clean && it != currentDomain }.shuffled()
        result.addAll(cleanPool)
        result.addAll(rest)
        if (result.isEmpty()) result.addAll(pool)
        return result.toList()
    }
}
