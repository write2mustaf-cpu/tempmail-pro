package com.bhnsoftech.tempmailpro

/**
 * mail.tm allows eight requests per second per IP. Requests that create accounts or refresh domains go
 * through here so a fast finger on "create" can never burst past that budget.
 */
internal object RateGate {
    private const val MIN_GAP_MS = 140L
    private var last = 0L

    @Synchronized
    fun acquire() {
        val now = System.currentTimeMillis()
        val wait = MIN_GAP_MS - (now - last)
        if (wait > 0) {
            runCatching { Thread.sleep(wait) }
        }
        last = System.currentTimeMillis()
    }
}
