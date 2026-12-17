package com.bhnsoftech.tempmailpro

/**
 * mail.tm answers 429 when a client polls too fast and 503 while it is overloaded. Both carry `Retry-After`, so
 * the app waits as long as the server asked instead of knocking again on the next fifteen-second tick.
 */
internal object RateLimit {
    const val DEFAULT_SECONDS = 30
    private const val MIN_SECONDS = 5
    private const val MAX_SECONDS = 15 * 60

    fun isThrottled(t: Throwable): Boolean = t is ApiException && (t.status == 429 || t.status == 503)

    fun seconds(t: Throwable): Int = ((t as? ApiException)?.retryAfterSeconds ?: DEFAULT_SECONDS).coerceIn(MIN_SECONDS, MAX_SECONDS)

    fun delayMillis(t: Throwable): Long = seconds(t) * 1000L
}
