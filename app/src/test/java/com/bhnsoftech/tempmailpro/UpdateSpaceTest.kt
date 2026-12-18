package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.IOException

class UpdateSpaceTest {
    private val mb = 1_000_000L

    @Test
    fun aRoomyDeviceProceeds() {
        assertTrue(UpdateSpace.enough(freeBytes = 500 * mb, sizeBytes = 37 * mb))
    }

    @Test
    fun aDeviceThatWouldRunOutMidWriteIsRefused() {
        assertFalse(UpdateSpace.enough(freeBytes = 36 * mb, sizeBytes = 37 * mb))
        assertFalse("no headroom left for the cache", UpdateSpace.enough(freeBytes = 37 * mb, sizeBytes = 37 * mb))
        assertFalse(UpdateSpace.enough(freeBytes = 38 * mb, sizeBytes = 37 * mb))
    }

    @Test
    fun aTruncatedWriteIsRecognisedHoweverItIsWrapped() {
        val enospc = IOException("write failed: ENOSPC (No space left on device)")
        assertTrue(UpdateSpace.isOutOfSpace(enospc))
        assertTrue(UpdateSpace.isOutOfSpace(RuntimeException("io", enospc)))
    }

    @Test
    fun anOrdinaryNetworkFailureIsNotBlamedOnTheDisk() {
        assertFalse(UpdateSpace.isOutOfSpace(IOException("Connection reset by peer")))
        assertFalse(UpdateSpace.isOutOfSpace(IOException()))
    }

    @Test
    fun theDialogIsToldTheSizeAndTheReason() {
        val failure = UpdateFailures.of(ApiException(UpdateSpace.INSUFFICIENT, ByteSize.format(36_567_863)))
        assertEquals(R.string.update_failed_space, failure.res)
        assertEquals("36.6 MB", failure.arg)
        assertEquals(UpdateReason.NO_SPACE, failure.reason)
    }
}
