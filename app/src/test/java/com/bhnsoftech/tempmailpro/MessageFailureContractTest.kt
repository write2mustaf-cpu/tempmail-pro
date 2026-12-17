package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/** The message screen keeps its reason on screen and offers the right action, in every locale. */
class MessageFailureContractTest {
    private fun src(path: String): String = File(path).readText()

    private fun strings(folder: String): Map<String, String> {
        val file = File("src/main/res/$folder/strings.xml")
        val doc = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(file)
        val nodes = doc.getElementsByTagName("string")
        return (0 until nodes.length).associate { i ->
            val node = nodes.item(i)
            node.attributes.getNamedItem("name").nodeValue to node.textContent
        }
    }

    @Test
    fun theScreenShowsAReasonAndAnActionInsteadOfASnackbar() {
        val activity = src("src/main/java/com/bhnsoftech/tempmailpro/MessageActivity.kt")
        assertTrue(activity.contains("private fun showFailure(t: Throwable)"))
        assertTrue(activity.contains("Failures.kind(t)"))
        assertTrue(activity.contains("Failures.actionRes(kind)"))
        assertTrue(activity.contains("errorView.visibility = View.VISIBLE"))
        assertTrue(activity.contains("private fun retry()"))
    }

    @Test
    fun theLayoutHasTheErrorBlock() {
        val layout = src("src/main/res/layout/activity_message.xml")
        listOf("@+id/errorView", "@+id/errorText", "@+id/retryButton", "@+id/content").forEach {
            assertTrue("layout is missing $it", layout.contains(it))
        }
    }

    @Test
    fun aGoneMessageDoesNotOfferARetry() {
        val activity = src("src/main/java/com/bhnsoftech/tempmailpro/MessageActivity.kt")
        assertTrue(activity.contains("if (kind == FailureKind.GONE) finish() else retry()"))
    }

    @Test
    fun theDownloadTellsTheRealReason() {
        val activity = src("src/main/java/com/bhnsoftech/tempmailpro/MessageActivity.kt")
        assertTrue(activity.contains("private fun describeFailure(t: Throwable)"))
        assertTrue(activity.contains("R.string.error_too_large"))
        assertTrue(activity.contains("error_rate_limited_seconds"))
        assertTrue(activity.contains("R.string.error_network"))
    }

    @Test
    fun theGoneMessageExistsInEveryLocale() {
        listOf("values", "values-ar", "values-ru").forEach { folder ->
            assertTrue("$folder is missing error_message_gone", strings(folder)["error_message_gone"] != null)
        }
    }
}
