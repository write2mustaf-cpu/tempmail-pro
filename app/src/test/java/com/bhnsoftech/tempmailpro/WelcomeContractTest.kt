package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * The welcome screen is an introduction offered once, not a second gate: it explains the app in three steps, it
 * never blocks a returning user, and the lock screen still has the last word before the inbox.
 */
class WelcomeContractTest {
    private val root = File(".")

    private fun src(name: String) = File(root, "src/main/java/com/bhnsoftech/tempmailpro/$name").readText()

    private fun res(name: String) = File(root, "src/main/res/$name")

    private fun parse(file: File): Element =
        DocumentBuilderFactory
            .newInstance()
            .newDocumentBuilder()
            .parse(file)
            .documentElement

    @Test
    fun onlyAFreshInstallIsWelcomed() {
        val main = src("MainActivity.kt")
        assertTrue(
            "an address on the device means the app is already known",
            main.contains("if (!prefs.welcomeSeen && prefs.address == null)"),
        )
        val welcome = src("WelcomeActivity.kt")
        assertTrue(
            "and the screen agrees when it is opened by hand",
            welcome.contains("if (!replay && (prefs.welcomeSeen || prefs.address != null))"),
        )
    }

    @Test
    fun theInboxHandsTheFirstLaunchToTheWelcome() {
        val main = src("MainActivity.kt")
        val welcome = main.indexOf("if (!prefs.welcomeSeen && prefs.address == null)")
        assertTrue("the redirect exists", welcome > 0)
        assertTrue("it starts the welcome screen", main.contains("WelcomeActivity::class.java"))
        assertTrue("and leaves the inbox for it", main.contains("startActivity(Intent(this, WelcomeActivity::class.java))"))
        assertTrue(
            "a returning user reaches the inbox before any welcome work",
            welcome < main.indexOf("MailNotifications.ensureChannel(this)"),
        )
        assertTrue(
            "the lock still guards the inbox",
            welcome < main.indexOf("if (AppLock.isLocked(this))"),
        )
        assertTrue(
            "the inbox is not even inflated before the hand-off",
            welcome < main.indexOf("setContentView(R.layout.activity_main)"),
        )
        assertTrue(
            "and a handed-off screen does not resume the inbox",
            main.contains("if (isFinishing) return"),
        )
    }

    @Test
    fun theWelcomeIsShownOnceAndThenNeverAgain() {
        val welcome = src("WelcomeActivity.kt")
        assertTrue("the flag is read on entry", welcome.contains("prefs.welcomeSeen"))
        assertTrue("and written when the user starts", welcome.contains("prefs.welcomeSeen = true"))
        assertTrue("the inbox opens after it", welcome.contains("Intent(this, MainActivity::class.java)"))
        val prefs = src("Prefs.kt")
        assertTrue(prefs.contains("KEY_WELCOME_SEEN"))
        assertTrue("the default is unseen", prefs.contains("getBoolean(KEY_WELCOME_SEEN, false)"))
    }

    @Test
    fun theWelcomeExplainsThreeStepsAndOnePromise() {
        val layout = parse(res("layout/activity_welcome.xml"))
        val texts = all(layout).map { it.getAttribute("android:text") }
        assertTrue(texts.contains("@string/welcome_title"))
        assertTrue(texts.contains("@string/welcome_subtitle"))
        assertTrue(texts.contains("@string/welcome_privacy"))
        val privacy = all(layout).single { it.getAttribute("android:text") == "@string/welcome_privacy" }
        assertEquals(
            "the promise carries a lock, drawn as part of the text",
            "@drawable/ic_menu_lock",
            privacy.getAttribute("android:drawableStart"),
        )
        assertTrue(
            "the steps are filled from code",
            all(layout).any { it.getAttribute("android:id") == "@+id/welcomeSteps" },
        )
        val welcome = src("WelcomeActivity.kt")
        assertEquals(
            "three numbered steps, like the about screen",
            listOf("welcome_step_1", "welcome_step_2", "welcome_step_3"),
            Regex("welcome_step_\\d").findAll(welcome).map { it.value }.toList(),
        )
        assertTrue("they are rendered by the shared helper", welcome.contains("fillNumberedSteps("))
    }

    @Test
    fun theMenuCanAskForItAgainWithoutReplayingTheFirstRun() {
        val main = src("MainActivity.kt")
        assertTrue("the row exists", main.contains("R.id.action_welcome"))
        assertTrue("and opens the screen in replay", main.contains("putExtra(WelcomeActivity.EXTRA_REPLAY, true)"))
        val welcome = src("WelcomeActivity.kt")
        assertTrue("the flag is honoured", welcome.contains("getBooleanExtra(EXTRA_REPLAY, false)"))
        assertTrue(
            "a replay never bounces to the inbox",
            welcome.contains("if (!replay && (prefs.welcomeSeen || prefs.address != null))"),
        )
        assertTrue("the once-only line is dropped", welcome.contains("isVisible = !replay"))
        assertTrue("the button closes instead of opening", welcome.contains("if (replay) finish() else openInbox()"))
        assertTrue("and reads close, not start", welcome.contains("if (replay) setText(R.string.close)"))
    }

    @Test
    fun theScreenHasOneWayForward() {
        val layout = parse(res("layout/activity_welcome.xml"))
        val buttons = all(layout).filter { it.tagName.endsWith("MaterialButton") }
        assertEquals("start, and nothing else", 1, buttons.size)
        assertEquals("@string/welcome_start", buttons[0].getAttribute("android:text"))
        assertTrue("the button is finger-sized", buttons[0].getAttribute("android:minHeight") == "52dp")
        assertTrue(
            "the content scrolls, so a 200% font has somewhere to go",
            layout.tagName == "ScrollView",
        )
    }

    @Test
    fun theWelcomeIsPrivateAndUndeclaredFromOutside() {
        val manifest = parse(File(root, "src/main/AndroidManifest.xml"))
        val activity =
            all(manifest)
                .filter { it.tagName == "activity" }
                .single { it.getAttribute("android:name") == ".WelcomeActivity" }
        assertEquals("only the app itself may open it", "false", activity.getAttribute("android:exported"))
        val launcher =
            all(manifest)
                .filter { it.tagName == "activity" }
                .single { it.getAttribute("android:name") == ".MainActivity" }
        assertTrue(
            "the launcher stays the inbox",
            all(launcher).any { it.tagName == "category" && it.getAttribute("android:name").endsWith("LAUNCHER") },
        )
        assertFalse(
            "the welcome has no parent, it is not part of the back stack",
            activity.hasAttribute("android:parentActivityName"),
        )
    }

    @Test
    fun theStringsExistInEveryLanguage() {
        listOf("values", "values-ar", "values-ru").forEach { folder ->
            val strings = res("$folder/strings.xml").readText()
            (1..3).forEach { assertTrue("$folder keeps step $it", strings.contains("name=\"welcome_step_$it\"")) }
            listOf("welcome_title", "welcome_subtitle", "welcome_privacy", "welcome_start", "welcome_once")
                .forEach { assertTrue("$folder keeps $it", strings.contains("name=\"$it\"")) }
        }
    }

    private fun all(element: Element): List<Element> {
        val found = mutableListOf<Element>()

        fun walk(node: org.w3c.dom.Node) {
            if (node is Element) {
                found += node
                for (i in 0 until node.childNodes.length) walk(node.childNodes.item(i))
            }
        }
        walk(element)
        return found
    }
}
