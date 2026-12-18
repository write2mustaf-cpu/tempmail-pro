package com.bhnsoftech.tempmailpro

/**
 * Decides when an automatic check may run. A session that stays open for days still has to notice a release, so the
 * interval — not a once-per-process flag — is what keeps the network quiet.
 */
internal class UpdateCheckGate(
    private val intervalMs: Long = UpdateChecker.INTERVAL_MS,
) {
    private var running = false

    fun tryStart(
        lastCheckedAt: Long,
        now: Long = System.currentTimeMillis(),
        force: Boolean = false,
    ): Boolean {
        if (running && !force) return false
        if (!force && now - lastCheckedAt <= intervalMs) return false
        running = true
        return true
    }

    fun finish() {
        running = false
    }
}
