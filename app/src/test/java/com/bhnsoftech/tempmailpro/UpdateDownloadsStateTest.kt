package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Test

/** The progress the sheet draws comes straight from this arithmetic, so it has to survive every edge. */
class UpdateDownloadsStateTest {
    @Test
    fun progressIsAPercentageOfWhatIsKnown() {
        assertEquals(0, UpdateDownloads.State.Running(38, 0, 200).percent)
        assertEquals(25, UpdateDownloads.State.Running(38, 50, 200).percent)
        assertEquals(100, UpdateDownloads.State.Running(38, 200, 200).percent)
    }

    @Test
    fun anUnknownTotalDoesNotDivideByZero() {
        assertEquals(0, UpdateDownloads.State.Running(38, 1024, 0).percent)
        assertEquals(0, UpdateDownloads.State.Running(38, 1024, -1).percent)
    }

    @Test
    fun aResumedTotalBeyondTheSizeIsClamped() {
        assertEquals(100, UpdateDownloads.State.Running(38, 500, 200).percent)
    }
}
