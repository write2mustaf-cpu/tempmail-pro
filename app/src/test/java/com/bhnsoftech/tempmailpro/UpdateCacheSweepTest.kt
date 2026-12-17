package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

/** Old builds must not pile up in the cache, but nothing a notification points at may vanish. */
class UpdateCacheSweepTest {
    @get:Rule
    val folder = TemporaryFolder()

    private fun apk(
        name: String,
        age: Long,
    ): File =
        folder.newFile(name).apply {
            writeBytes(ByteArray(4))
            setLastModified(System.currentTimeMillis() - age)
        }

    @Test
    fun anEmptyCacheHasNothingToSweep() {
        assertEquals(emptyList<File>(), staleUpdateFiles(folder.root, null))
    }

    @Test
    fun theOnlyFileIsAlwaysKept() {
        apk("TempMailPro-1.6.26.apk", 60_000)
        assertTrue(staleUpdateFiles(folder.root, null).isEmpty())
    }

    @Test
    fun anOlderBuildIsSwept() {
        val old = apk("TempMailPro-1.6.24.apk", 600_000)
        val newest = apk("TempMailPro-1.6.26.apk", 1_000)
        assertEquals(listOf(old), staleUpdateFiles(folder.root, null))
        assertTrue(newest.exists())
    }

    @Test
    fun thePendingBuildSurvivesEvenWhenItIsNotTheNewest() {
        val pending = apk("TempMailPro-1.6.25.apk", 600_000)
        val newest = apk("TempMailPro-1.6.26.apk", 1_000)
        assertTrue("two files is the cap, so nothing is swept", staleUpdateFiles(folder.root, "1.6.25").isEmpty())
        assertTrue(pending.exists() && newest.exists())
    }

    @Test
    fun onlyTheTwoKeptFilesSurviveASweep() {
        val old = apk("TempMailPro-1.6.23.apk", 900_000)
        val pending = apk("TempMailPro-1.6.25.apk", 600_000)
        val newest = apk("TempMailPro-1.6.26.apk", 1_000)
        assertEquals(listOf(old), staleUpdateFiles(folder.root, "1.6.25"))
        assertTrue(pending.exists() && newest.exists())
    }

    @Test
    fun somethingThatIsNotAnApkIsLeftAlone() {
        val apk = apk("TempMailPro-1.6.26.apk", 1_000)
        val note = folder.newFile("notes.txt")
        assertTrue(staleUpdateFiles(folder.root, null).isEmpty())
        assertTrue(note.exists() && apk.exists())
    }
}
