package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * Locks the auto-delete setting: a value in the menu, a chooser with four windows, a unique cleanup job that
 * only runs when a window is set, and a worker that deletes through the API and refreshes the badges.
 */
class CleanupContractTest {
    private val source = File("src/main/java/com/bhnsoftech/tempmailpro")

    private fun text(name: String) = File(source, name).readText()

    @Test
    fun theRowShowsTheChosenWindow() {
        val main = text("MainActivity.kt")
        assertTrue(main.contains("R.id.action_auto_delete"))
        assertTrue(main.contains("R.drawable.ic_menu_broom"))
        assertTrue(main.contains("R.string.auto_delete"))
        assertTrue("the row carries the current choice", main.contains("detail = autoDeleteLabel()"))
        assertTrue(main.contains("R.id.action_auto_delete -> chooseAutoDelete()"))

        val layout =
            DocumentBuilderFactory
                .newInstance()
                .newDocumentBuilder()
                .parse(File("src/main/res/layout/item_home_menu.xml"))
                .documentElement
        val ids =
            (0 until layout.getElementsByTagName("*").length)
                .map { (layout.getElementsByTagName("*").item(it) as Element).getAttribute("android:id") }
        assertTrue("the row can show a value", ids.contains("@+id/menuDetail"))
    }

    @Test
    fun theChooserOffersEveryWindowAndStartsFromTheStoredOne() {
        val main = text("MainActivity.kt")
        assertTrue(main.contains("AutoDelete.windows"))
        assertTrue(main.contains("setSingleChoiceItems(labels, windows.indexOf(prefs.autoDeleteHours))"))
        assertTrue(main.contains("prefs.autoDeleteHours = windows[which]"))
        assertTrue("changing the window reschedules the job", main.contains("Cleanup.sync(this)"))
        assertTrue(main.contains("R.string.auto_delete_hint"))

        val strings = File("src/main/res/values/strings.xml").readText()
        listOf("auto_delete_off", "auto_delete_1h", "auto_delete_24h", "auto_delete_7d").forEach {
            assertTrue("$it must exist", strings.contains("name=\"$it\""))
        }
    }

    @Test
    fun theJobIsUniqueAndOnlyExistsWhileAWindowIsSet() {
        val cleanup = text("Cleanup.kt")
        assertTrue(cleanup.contains("Prefs(context).autoDeleteHours"))
        assertTrue(cleanup.contains("cancelUniqueWork(WORK)"))
        assertTrue(cleanup.contains("enqueueUniquePeriodicWork(WORK, ExistingPeriodicWorkPolicy.UPDATE, request)"))
        assertTrue(cleanup.contains("NetworkType.CONNECTED"))
    }

    @Test
    fun theWorkerDeletesThroughTheApiAndRefreshesTheBadges() {
        val worker = text("CleanupWorker.kt")
        assertTrue(worker.contains("if (hours <= AutoDelete.OFF) return Result.success()"))
        assertTrue(worker.contains("AutoDelete.due(messages, System.currentTimeMillis(), hours)"))
        assertTrue(worker.contains("MailService.deleteMessage(prefs, account, message.id)"))
        assertTrue(worker.contains("SavedAccounts.withUnread("))
        assertTrue("a failing message must not abort the run", worker.contains("runCatching { MailService.deleteMessage"))
        val service = text("MailService.kt")
        assertTrue("the service refreshes the token", service.contains("prefs.updateToken(account.address, fresh)"))
    }

    @Test
    fun cleanupRunsOnStartAndAsksForNoNewPermission() {
        val main = text("MainActivity.kt")
        assertTrue("the schedule is restored on every launch", main.contains("Cleanup.sync(this)"))

        val manifest =
            DocumentBuilderFactory
                .newInstance()
                .newDocumentBuilder()
                .parse(File("src/main/AndroidManifest.xml"))
                .documentElement
        val declared = manifest.getElementsByTagName("uses-permission")
        val permissions = (0 until declared.length).map { (declared.item(it) as Element).getAttribute("android:name") }
        val storage = permissions.filter { it.contains("STORAGE") }
        assertEquals("no storage permission", emptyList<String>(), storage)
    }
}
