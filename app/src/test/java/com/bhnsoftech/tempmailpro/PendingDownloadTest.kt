package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** The pending marker is a single string in preferences, so its shape must be forgiving and exact. */
class PendingDownloadTest {
    @Test
    fun aRecordSurvivesTheRoundTrip() {
        val pending = PendingDownload(41, "1.6.24", 36_548_907)
        assertEquals(pending, PendingDownload.decode(pending.encode()))
    }

    @Test
    fun nothingPendingDecodesToNothing() {
        assertNull(PendingDownload.decode(null))
        assertNull(PendingDownload.decode(""))
    }

    @Test
    fun aCorruptMarkerIsIgnoredRatherThanCrashing() {
        assertNull(PendingDownload.decode("41|1.6.24"))
        assertNull(PendingDownload.decode("x|1.6.24|100"))
        assertNull(PendingDownload.decode("41|1.6.24|big"))
        assertNull(PendingDownload.decode("0|1.6.24|100"))
        assertNull(PendingDownload.decode("41||100"))
        assertNull(PendingDownload.decode("41|1.6.24|0"))
    }

    @Test
    fun sizesReadTheWayTheReleasePageWritesThem() {
        assertEquals("900 B", ByteSize.format(900))
        assertEquals("1.5 KB", ByteSize.format(1_500))
        assertEquals("36.5 MB", ByteSize.format(36_548_907))
        assertEquals("2.0 GB", ByteSize.format(2_000_000_000))
    }
}
