package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Test

class AutoDeleteTest {
    private val now = 1_000 * AutoDelete.HOUR_MS

    private fun message(
        id: String,
        hoursAgo: Long,
    ) = MailSummary(
        id = id,
        senderName = "S",
        senderAddress = "s@x.com",
        subject = "T",
        intro = "",
        seen = false,
        hasAttachments = false,
        createdAt = now - hoursAgo * AutoDelete.HOUR_MS,
    )

    @Test
    fun offDeletesNothing() {
        assertEquals(emptyList<MailSummary>(), AutoDelete.due(listOf(message("a", 1000)), now, AutoDelete.OFF))
    }

    @Test
    fun onlyMessagesOlderThanTheWindowGo() {
        val messages = listOf(message("new", 0), message("old", 2), message("older", 30))
        assertEquals(listOf("older", "old"), AutoDelete.due(messages, now, 1).map { it.id })
        assertEquals(listOf("older"), AutoDelete.due(messages, now, 24).map { it.id })
        assertEquals(emptyList<String>(), AutoDelete.due(messages, now, 168).map { it.id })
    }

    @Test
    fun theBoundaryItselfSurvives() {
        val exact = listOf(message("exact", 24))
        assertEquals(emptyList<String>(), AutoDelete.due(exact, now, 24).map { it.id })
        assertEquals(listOf("exact"), AutoDelete.due(exact, now + 1, 24).map { it.id })
    }

    @Test
    fun theOldestGoFirst() {
        val messages = listOf(message("mid", 30), message("oldest", 100), message("older", 50))
        assertEquals(listOf("oldest", "older", "mid"), AutoDelete.due(messages, now, 1).map { it.id })
    }

    @Test
    fun theChoicesAreHourDayWeekAndOff() {
        assertEquals(listOf(0, 1, 24, 168), AutoDelete.windows)
        assertEquals(24 * AutoDelete.HOUR_MS, AutoDelete.windowMs(24))
        assertEquals(0L, AutoDelete.windowMs(AutoDelete.OFF))
    }
}
