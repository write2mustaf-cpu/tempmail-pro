package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Test

class MailAlertsTest {
    private fun message(
        id: String,
        at: Long,
        seen: Boolean = false,
    ) = MailSummary(
        id = id,
        senderName = "Sender $id",
        senderAddress = "s$id@x.com",
        subject = "Subject $id",
        intro = "",
        seen = seen,
        hasAttachments = false,
        createdAt = at,
    )

    @Test
    fun onlyUnseenMessagesPastTheWatermarkCount() {
        val messages = listOf(message("a", 100), message("b", 200, seen = true), message("c", 300))
        assertEquals(listOf("c"), MailAlerts.fresh(messages, 150).map { it.id })
        assertEquals(listOf("c", "a"), MailAlerts.fresh(messages, 0).map { it.id })
        assertEquals(emptyList<String>(), MailAlerts.fresh(messages, 300).map { it.id })
    }

    @Test
    fun newestIsTheHighestTimestampOrZero() {
        assertEquals(300L, MailAlerts.newest(listOf(message("a", 100), message("c", 300))))
        assertEquals(0L, MailAlerts.newest(emptyList()))
    }

    @Test
    fun theWatermarkNeverMovesBackwards() {
        assertEquals(500L, MailAlerts.watermark(500, listOf(message("a", 100))))
        assertEquals(900L, MailAlerts.watermark(500, listOf(message("a", 900))))
        assertEquals(500L, MailAlerts.watermark(500, emptyList()))
    }

    @Test
    fun unreadCountsOnlyUnseenMessages() {
        assertEquals(2, MailAlerts.unread(listOf(message("a", 1), message("b", 2, seen = true), message("c", 3))))
        assertEquals(0, MailAlerts.unread(emptyList()))
    }

    @Test
    fun thePollRunsEveryQuarterOfAnHour() {
        assertEquals(15L, MailAlerts.INTERVAL_MINUTES)
    }
}
