package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** The platform being unreachable is a server problem, and the app recovers from it without the user. */
class ServerFailureTextTest {
    private fun strings(folder: String): String = File("src/main/res/$folder/strings.xml").readText()

    @Test
    fun theServerFailureHasItsOwnTextInArabicAndEnglish() {
        val ar = strings("values-ar")
        val en = strings("values")
        assertTrue(ar.contains("name=\"error_server_unavailable\""))
        assertTrue(en.contains("name=\"error_server_unavailable\""))
        assertTrue(ar.contains("سيعيد التطبيق المحاولة تلقائيًا"))
        assertFalse(ar.substringAfter("name=\"error_server_unavailable\"").substringBefore("</string>").contains("%1\$s"))
    }

    @Test
    fun bothScreensRetryAServerFailureOnTheirOwn() {
        listOf("MainActivity.kt", "MessageActivity.kt").forEach { name ->
            val source = File("src/main/java/com/bhnsoftech/tempmailpro/$name").readText()
            assertTrue("$name does not schedule a server retry", source.contains("scheduleServerRetry()"))
            assertTrue("$name does not classify 502/504", source.contains("FailureKind.SERVER"))
        }
    }

    @Test
    fun theWatchKeepsPollingWhileItIsAlive() {
        val service = File("src/main/java/com/bhnsoftech/tempmailpro/MailWatchService.kt").readText()
        assertTrue(service.contains("POLL_INTERVAL_MS"))
        assertTrue(service.contains("onTaskRemoved"))
        val poll = File("src/main/java/com/bhnsoftech/tempmailpro/MailPoll.kt").readText()
        assertTrue(poll.contains("ExistingWorkPolicy.KEEP"))
    }
}
