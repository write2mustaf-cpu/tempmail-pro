package com.bhnsoftech.tempmailpro

/**
 * Runs [block] with the stored token and transparently re-authenticates once
 * if the server rejects it, so an expired JWT never surfaces as an error.
 */
fun <T> withFreshToken(
    prefs: Prefs,
    block: (String) -> T,
): T {
    val token = prefs.token ?: throw ApiException(401, "no token")
    return try {
        block(token)
    } catch (e: ApiException) {
        if (e.status != 401) throw e
        val address = prefs.address ?: throw e
        val password = prefs.password ?: throw e
        val fresh = Api.login(address, password)
        if (fresh.isBlank()) throw e
        prefs.token = fresh
        block(fresh)
    }
}
