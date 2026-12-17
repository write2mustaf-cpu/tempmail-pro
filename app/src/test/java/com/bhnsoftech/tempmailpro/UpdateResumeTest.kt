package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

/** Resuming must only fire for a transfer that is genuinely half done. */
class UpdateResumeTest {
    @get:Rule
    val folder = TemporaryFolder()

    private fun file(size: Long): File = folder.newFile("update.apk").apply { writeBytes(ByteArray(size.toInt())) }

    @Test
    fun aMissingFileIsNotATransfer() {
        assertFalse(isPartialDownload(File(folder.root, "absent.apk"), 100))
    }

    @Test
    fun anEmptyFileIsNotWorthResuming() {
        assertFalse(isPartialDownload(file(0), 100))
    }

    @Test
    fun aHalfDownloadedFileIsResumed() {
        assertTrue(isPartialDownload(file(40), 100))
    }

    @Test
    fun aCompleteFileIsNotResumed() {
        assertFalse(isPartialDownload(file(100), 100))
    }

    @Test
    fun anOversizedLeftoverIsNotResumed() {
        assertFalse(isPartialDownload(file(120), 100))
    }
}
