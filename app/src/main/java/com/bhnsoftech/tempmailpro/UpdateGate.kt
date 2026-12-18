package com.bhnsoftech.tempmailpro

/**
 * When the check may run and when a postponed release may be shown again. Both rules are pure arithmetic so they can
 * be read and tested without a device.
 */
internal object UpdateGate {
    const val INTERVAL_MS = 6L * 60L * 60L * 1000L
    const val HOLD_MS = 24L * 60L * 60L * 1000L

    /** A failed attempt is remembered for a shorter while, so a dead network is not retried on every resume. */
    const val RETRY_MS = 15L * 60L * 1000L

    fun due(
        lastCheckedAt: Long,
        now: Long,
    ): Boolean = now - lastCheckedAt >= INTERVAL_MS

    fun snoozed(
        version: String,
        snoozedVersion: String?,
        snoozedAt: Long,
        now: Long,
    ): Boolean = snoozedVersion == version && now - snoozedAt < HOLD_MS
}
