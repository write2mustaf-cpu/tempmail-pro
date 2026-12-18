package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * Locks the screen-lock gate: a toggle, a dedicated screen that asks the system for the device credential, an
 * inbox that never opens behind it, and no extra permission or keyguard bypass.
 */
class LockContractTest {
    private val source = File("src/main/java/com/bhnsoftech/tempmailpro")
    private val res = File("src/main/res")

    private fun text(name: String) = File(source, name).readText()

    private fun document(path: String): Element =
        DocumentBuilderFactory
            .newInstance()
            .newDocumentBuilder()
            .parse(if (path.startsWith("src/")) File(path) else File(res, path))
            .documentElement

    @Test
    fun theLockScreenExplainsItselfAndOffersOneButton() {
        val layout = document("layout/activity_lock.xml")
        assertEquals("LinearLayout", layout.tagName)
        val texts = layout.getElementsByTagName("TextView")
        assertEquals("@string/lock_title", (texts.item(0) as Element).getAttribute("android:text"))
        assertEquals("@string/lock_hint", (texts.item(1) as Element).getAttribute("android:text"))

        val icon =
            (0 until layout.getElementsByTagName("*").length)
                .map { layout.getElementsByTagName("*").item(it) as Element }
                .single { it.tagName.endsWith("ImageView") }
        assertEquals("@drawable/ic_menu_lock", icon.getAttribute("android:src"))
        assertEquals("?attr/colorPrimary", icon.getAttribute("app:tint"))

        val button =
            (0 until layout.getElementsByTagName("*").length)
                .map { layout.getElementsByTagName("*").item(it) as Element }
                .single { it.tagName.endsWith("MaterialButton") }
        assertEquals("unlockButton", button.getAttribute("android:id").substringAfter("/"))
        assertEquals("@string/unlock", button.getAttribute("android:text"))
        assertEquals("match_parent", button.getAttribute("android:layout_width"))
    }

    @Test
    fun theGateUsesTheDeviceCredentialWithNoExtraPermission() {
        val lock = text("AppLock.kt")
        assertTrue(lock.contains("keyguard.isDeviceSecure"))
        assertTrue(lock.contains("BiometricPrompt.PromptInfo"))
        assertTrue(lock.contains("BiometricManager.Authenticators.DEVICE_CREDENTIAL"))
        assertTrue("older devices fall back to the credential sheet", lock.contains("setDeviceCredentialAllowed(true)"))
        assertTrue(lock.contains("R.string.lock_title"))

        val declared = document("src/main/AndroidManifest.xml").getElementsByTagName("uses-permission")
        val permissions =
            (0 until declared.length).map {
                (declared.item(it) as Element).getAttribute("android:name")
            }
        assertEquals("USE_BIOMETRIC is declared for the library", 1, permissions.count { it.endsWith("USE_BIOMETRIC") })
        val keyguardBypass = permissions.filter { it.contains("DISABLE_KEYGUARD") }
        assertEquals("the app never disables the keyguard", emptyList<String>(), keyguardBypass)
    }

    @Test
    fun theLockScreenIsPrivateToTheApp() {
        val manifest = document("src/main/AndroidManifest.xml")
        val lock =
            (0 until manifest.getElementsByTagName("activity").length)
                .map { manifest.getElementsByTagName("activity").item(it) as Element }
                .single { it.getAttribute("android:name") == ".LockActivity" }
        assertEquals("false", lock.getAttribute("android:exported"))
        assertEquals("true", lock.getAttribute("android:excludeFromRecents"))
        assertEquals("true", lock.getAttribute("android:noHistory"))
    }

    @Test
    fun theInboxAndTheMessageScreenBothRespectTheLock() {
        val main = text("MainActivity.kt")
        assertTrue(main.contains("if (AppLock.isLocked(this))"))
        assertTrue(main.contains("startActivity(Intent(this, LockActivity::class.java))"))
        assertTrue("the inbox closes before it loads anything", main.contains("finish()\n            return"))
        assertTrue(
            "and it is not even built for a screen nobody sees",
            main.indexOf("if (AppLock.isLocked(this))") < main.indexOf("setContentView(R.layout.activity_main)"),
        )

        val message = text("MessageActivity.kt")
        assertTrue(message.contains("if (AppLock.isLocked(this))"))
        assertTrue(message.contains("startActivity(Intent(this, MainActivity::class.java))"))
        val messageResume = message.substring(message.indexOf("override fun onResume()"))
        assertTrue(
            "an open message asks again after the minute",
            messageResume.contains("if (AppLock.isLocked(this))"),
        )
        assertTrue("but only when it is not already leaving", messageResume.contains("if (isFinishing) return"))
    }

    @Test
    fun comingBackAfterTheMinuteAsksAgain() {
        val main = text("MainActivity.kt")
        val resume = main.substring(main.indexOf("override fun onResume()"))
        val check = resume.indexOf("if (AppLock.isLocked(this))")
        assertTrue("the inbox re-checks the lock when it comes back", check >= 0)
        assertTrue(
            "and it closes before loading anything",
            check < resume.indexOf("loadMessages(silent = true)"),
        )
        assertTrue(resume.contains("startActivity(Intent(this, LockActivity::class.java))"))
    }

    @Test
    fun aDeviceWithoutAScreenLockDoesNotShutTheUserOut() {
        val lock = text("LockActivity.kt")
        assertTrue("no prompt that can never succeed", lock.contains("if (!AppLock.available(this))"))
        assertTrue("the stale setting is dropped", lock.contains("prefs.appLock = false"))
        assertTrue("and the inbox opens", lock.contains("openInbox()"))
    }

    @Test
    fun theToggleChecksTheDeviceAndRemembersTheChoice() {
        val main = text("MainActivity.kt")
        assertTrue(main.contains("R.id.action_app_lock -> toggleAppLock()"))
        assertTrue(main.contains("R.drawable.ic_menu_lock"))
        assertTrue(main.contains("R.string.app_lock"))
        assertTrue(main.contains("checked = prefs.appLock"))
        assertTrue("a device without a screen lock cannot enable it", main.contains("if (!AppLock.available(this))"))
        assertTrue(main.contains("R.string.app_lock_unavailable"))
        assertTrue("enabling unlocks the current session", main.contains("AppLock.markUnlocked()"))

        val prefs = text("Prefs.kt")
        assertTrue(prefs.contains("var appLock: Boolean"))
        assertTrue(prefs.contains("""KEY_APP_LOCK = "app_lock""""))
    }
}
