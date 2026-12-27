package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * Locks the backup flow: a menu row, an explicit warning about what the file holds, the system file pickers
 * instead of storage permissions, and a restore that re-signs the address in.
 */
class BackupContractTest {
    private val main = File("src/main/java/com/bhnsoftech/tempmailpro/MainActivity.kt").readText()

    @Test
    fun theRowWarnsBeforeAnythingIsWritten() {
        assertTrue(main.contains("R.id.action_backup -> chooseBackup()"))
        assertTrue(main.contains("R.drawable.ic_menu_backup"))
        assertTrue(main.contains("R.string.backup"))
        assertTrue("the dialog says the file holds passwords", main.contains("R.string.backup_warning"))
        assertTrue(main.contains("R.string.backup_export"))
        assertTrue(main.contains("R.string.backup_import"))
    }

    @Test
    fun theFilePickersReplaceStoragePermissions() {
        assertTrue(main.contains("ActivityResultContracts.CreateDocument(\"application/json\")"))
        assertTrue(main.contains("ActivityResultContracts.OpenDocument()"))
        assertTrue(main.contains("Backup.fileName(System.currentTimeMillis())"))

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

    @Test
    fun aShortPassphraseIsRefusedBeforeThePicker() {
        assertTrue(main.contains("if (passphrase.size < Backup.MIN_PASSPHRASE)"))
        assertTrue(main.contains("R.string.backup_short"))
        assertTrue("the field hides what is typed", main.contains("InputType.TYPE_TEXT_VARIATION_PASSWORD"))
    }

    @Test
    fun theWorkHappensOffTheMainThreadAndReportsBack() {
        assertTrue(main.contains("Thread {"))
        assertTrue(main.contains("Backup.seal(payload, passphrase)"))
        assertTrue(main.contains("Backup.open(text.orEmpty(), passphrase)"))
        assertTrue(main.contains("runOnUiThread"))
        assertTrue(main.contains("R.string.backup_failed"))
    }

    @Test
    fun aRestoreMergesThenSignsTheAddressInAgain() {
        assertTrue(main.contains("Backup.mergeAccounts(prefs.accounts, payload.accounts)"))
        assertTrue(main.contains("applySettings(payload.settings)"))
        assertTrue("the jobs follow the restored settings", main.contains("MailPoll.sync(this)"))
        assertTrue(main.contains("Cleanup.sync(this)"))
        assertTrue(main.contains("private fun signIn(account: SavedAccount)"))
        assertTrue(main.contains("prefs.saveAccount("))
        assertTrue("the restored transport is kept", main.contains("account.transport,"))
    }

    @Test
    fun everySettingTravelsWithTheBackup() {
        listOf("language", "nightMode", "autoRefresh", "autoCopyCode", "notifyMail", "appLock", "autoDeleteHours").forEach {
            assertTrue("$it must be exported", main.contains("put(\"$it\""))
        }
    }
}
