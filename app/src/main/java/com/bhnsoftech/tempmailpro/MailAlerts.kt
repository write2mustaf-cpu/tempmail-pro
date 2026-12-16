package com.bhnsoftech.tempmailpro

/**
 * The rules behind "new mail" alerts, kept free of Android so they can be tested directly: a message counts
 * once it is unseen and newer than the watermark of its address.
 */
object MailAlerts {
    const val INTERVAL_MINUTES = 15L

    fun fresh(
        messages: List<MailSummary>,
        since: Long,
    ): List<MailSummary> = messages.filter { !it.seen && it.createdAt > since }.sortedByDescending { it.createdAt }

    fun newest(messages: List<MailSummary>): Long = messages.maxOfOrNull { it.createdAt } ?: 0L

    fun unread(messages: List<MailSummary>): Int = messages.count { !it.seen }

    /** The watermark never moves backwards, so a late or replayed page cannot re-arm an old alert. */
    fun watermark(
        previous: Long,
        messages: List<MailSummary>,
    ): Long = maxOf(previous, newest(messages))
}
