package com.bhnsoftech.tempmailpro

/**
 * Runs [block] with a token and re-authenticates once when the server rejects it, so an expired JWT never
 * surfaces as an error. [onFresh] receives the replacement token so the caller can store it.
 */
fun <T> withFreshToken(
    token: String,
    reLogin: () -> String,
    onFresh: (String) -> Unit,
    block: (String) -> T,
): T =
    try {
        block(token)
    } catch (e: ApiException) {
        if (e.status != 401) throw e
        val fresh = reLogin()
        if (fresh.isBlank()) throw e
        onFresh(fresh)
        block(fresh)
    }

/** Same, for the account stored in [prefs]. */
fun <T> withFreshToken(
    prefs: Prefs,
    block: (String) -> T,
): T {
    val token = prefs.token ?: throw ApiException(401, "no token")
    val address = prefs.address ?: throw ApiException(401, "no address")
    val password = prefs.password ?: throw ApiException(401, "no password")
    return withFreshToken(
        token = token,
        reLogin = { Api.login(address, password) },
        onFresh = { prefs.token = it },
        block = block,
    )
}
