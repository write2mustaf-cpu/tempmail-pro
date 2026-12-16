package com.bhnsoftech.tempmailpro

/**
 * The rule behind "delete old mail": a message goes once it is older than the chosen window, measured from
 * its own arrival time, so the setting applies to every saved address without extra bookkeeping.
 */
object AutoDelete {
    const val OFF = 0
    const val HOUR_MS = 3_600_000L

    val windows = listOf(OFF, 1, 24, 168)

    fun windowMs(hours: Int): Long = hours.coerceAtLeast(OFF) * HOUR_MS

    fun due(
        messages: List<MailSummary>,
        now: Long,
        hours: Int,
    ): List<MailSummary> {
        val window = windowMs(hours)
        if (hours <= OFF) return emptyList()
        return messages.filter { now - it.createdAt > window }.sortedBy { it.createdAt }
    }
}
