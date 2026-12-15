package com.bhnsoftech.tempmailpro

import org.json.JSONArray

/**
 * Domains the account can live on. The list is cached for a day so the sheet opens instantly, and a
 * small local list keeps the flow usable when the API is unreachable.
 */
internal object DomainStore {
    private const val TTL_MS = 24L * 60 * 60 * 1000

    val fallback = listOf("mail.tm", "punkproof.com", "deltajohnsons.com")

    fun cached(prefs: Prefs): List<String> {
        val raw = prefs.domainCacheJson ?: return emptyList()
        return runCatching {
            val array = JSONArray(raw)
            (0 until array.length()).map { array.optString(it) }.filter { it.isNotBlank() }
        }.getOrDefault(emptyList())
    }

    fun isFresh(prefs: Prefs): Boolean = cached(prefs).isNotEmpty() && System.currentTimeMillis() - prefs.domainCacheAt < TTL_MS

    /** Fetches and stores the active public domains; throws when the network call fails. */
    fun refresh(prefs: Prefs): List<String> {
        RateGate.acquire()
        val domains = Api.domains()
        if (domains.isEmpty()) return cached(prefs).ifEmpty { fallback }
        val array = JSONArray().apply { domains.forEach { put(it) } }
        prefs.domainCacheJson = array.toString()
        prefs.domainCacheAt = System.currentTimeMillis()
        return domains
    }
}
