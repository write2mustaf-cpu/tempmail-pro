package com.bhnsoftech.tempmailpro

import org.json.JSONArray

/**
 * Domains the account can live on. The list is cached for a day so the sheet opens instantly, and a
 * small local list keeps the flow usable when the API is unreachable.
 */
internal object DomainStore {
    private const val TTL_MS = 24L * 60 * 60 * 1000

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
        )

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

    fun cached(prefs: Prefs): List<String> {
        val raw = prefs.domainCacheJson ?: return emptyList()
        return runCatching {
            val array = JSONArray(raw)
            (0 until array.length())
                .map { array.optString(it) }
                .filter { it.isNotBlank() && it.lowercase() !in retired }
        }.getOrDefault(emptyList())
    }

    fun live(prefs: Prefs): List<String> = (cached(prefs) + fallback).distinct()

    fun isFresh(prefs: Prefs): Boolean = cached(prefs).isNotEmpty() && System.currentTimeMillis() - prefs.domainCacheAt < TTL_MS

    /** Fetches and stores the active public domains; throws when the network call fails. */
    fun refresh(prefs: Prefs): List<String> {
        RateGate.acquire()
        val domains = Api.domains()
        if (domains.isEmpty()) return live(prefs)
        val array = JSONArray().apply { domains.forEach { put(it) } }
        prefs.domainCacheJson = array.toString()
        prefs.domainCacheAt = System.currentTimeMillis()
        return domains
    }
}
