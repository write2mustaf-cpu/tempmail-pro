package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** The history is one string per attempt, so its encoding has to survive a restart and refuse garbage. */
class UpdateAttemptTest {
    @Test
    fun anAttemptSurvivesTheRoundTrip() {
        val attempt = UpdateAttempt(1_700_000_000_000L, "1.6.28", UpdateAttempt.Result.READY)
        assertEquals(attempt, UpdateAttempt.decode(attempt.encode()))
    }

    @Test
    fun theDetailFieldsAreOptional() {
        val attempt = UpdateAttempt(1L, "1.6.28", UpdateAttempt.Result.FAILED, "update_failed_http", "500")
        val decoded = UpdateAttempt.decode(attempt.encode())!!
        assertEquals("update_failed_http", decoded.detail)
        assertEquals("500", decoded.detailArg)

        val plain = UpdateAttempt(2L, "1.6.28", UpdateAttempt.Result.STARTED)
        assertNull(UpdateAttempt.decode(plain.encode())!!.detail)
    }

    @Test
    fun separatorsInsideAValueCannotBreakTheRecord() {
        val attempt = UpdateAttempt(3L, "1.6.2|8", UpdateAttempt.Result.READY)
        assertEquals("1.6.2 8", UpdateAttempt.decode(attempt.encode())!!.version)
    }

    @Test
    fun garbageIsDroppedInsteadOfCrashing() {
        assertNull(UpdateAttempt.decode(null))
        assertNull(UpdateAttempt.decode(""))
        assertNull(UpdateAttempt.decode("1|1.6.28|READY"))
        assertNull(UpdateAttempt.decode("x|1.6.28|READY||"))
        assertNull(UpdateAttempt.decode("1|1.6.28|DONE||"))
        assertNull(UpdateAttempt.decode("0|1.6.28|READY||"))
    }

    @Test
    fun theNewestEntryComesFirstAndTheListStaysShort() {
        val existing = (1..UpdateAttempt.MAX).map { UpdateAttempt(it.toLong(), "1.6.2$it", UpdateAttempt.Result.STARTED) }
        val newest = UpdateAttempt(99L, "1.6.29", UpdateAttempt.Result.READY)
        val log = UpdateAttempt.append(existing, newest)
        assertEquals(UpdateAttempt.MAX, log.size)
        assertEquals(newest, log.first())
        assertEquals("1.6.24", log.last().version)
    }
}
