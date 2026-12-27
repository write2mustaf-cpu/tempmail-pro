package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * Locks the widget: a declared provider with a preview, RemoteViews-safe views only, a refresh that runs in a
 * worker, and a copy button that hops through an invisible activity because the clipboard needs a foreground app.
 */
class WidgetContractTest {
    private val res = File("src/main/res")
    private val source = File("src/main/java/com/bhnsoftech/tempmailpro")

    private fun parse(file: File): Element =
        DocumentBuilderFactory
            .newInstance()
            .newDocumentBuilder()
            .parse(file)
            .documentElement

    private fun elements(
        root: Element,
        tag: String,
    ) = (0 until root.getElementsByTagName(tag).length).map { root.getElementsByTagName(tag).item(it) as Element }

    @Test
    fun theProviderIsDeclaredWithAPreviewAndASize() {
        val info = parse(File(res, "xml/widget_info.xml"))
        assertEquals("@layout/widget_address", info.getAttribute("android:initialLayout"))
        assertEquals("@layout/widget_address", info.getAttribute("android:previewLayout"))
        assertEquals("1800000", info.getAttribute("android:updatePeriodMillis"))
        assertEquals("horizontal|vertical", info.getAttribute("android:resizeMode"))
        assertEquals("home_screen", info.getAttribute("android:widgetCategory"))
        assertTrue(info.getAttribute("android:minWidth").endsWith("dp"))
        assertTrue(info.getAttribute("android:minHeight").endsWith("dp"))

        val manifest = parse(File("src/main/AndroidManifest.xml"))
        val receivers = elements(manifest, "receiver").filter { it.getAttribute("android:name") == ".MailWidgetProvider" }
        assertEquals(1, receivers.size)
        assertEquals("false", receivers.single().getAttribute("android:exported"))
        val actions = elements(receivers.single(), "action").map { it.getAttribute("android:name") }
        assertTrue(actions.contains("android.appwidget.action.APPWIDGET_UPDATE"))
        assertTrue(actions.contains(MailWidget.ACTION_REFRESH))
        val meta = elements(receivers.single(), "meta-data").single()
        assertEquals("@xml/widget_info", meta.getAttribute("android:resource"))
    }

    @Test
    fun theLayoutOnlyUsesViewsRemoteViewsCanInflate() {
        val allowed = setOf("LinearLayout", "FrameLayout", "RelativeLayout", "TextView", "ImageView", "ImageButton", "Button")
        val tags = elements(parse(File(res, "layout/widget_address.xml")), "*").map { it.tagName }.toSet()
        val offenders = tags.filterNot { it in allowed }
        assertTrue("views outside the RemoteViews whitelist: $offenders", offenders.isEmpty())
        assertTrue("a Material view would crash the launcher", tags.none { it.startsWith("com.google") })
    }

    @Test
    fun theWidgetShowsTheAddressAndTheUnreadCount() {
        val layout = parse(File(res, "layout/widget_address.xml"))
        val ids = elements(layout, "*").map { it.getAttribute("android:id") }
        listOf("@+id/widgetAddress", "@+id/widgetUnread", "@+id/widgetCopy", "@+id/widgetRefresh").forEach {
            assertTrue("$it must exist", ids.contains(it))
        }

        val widget = File(source, "MailWidget.kt").readText()
        assertTrue(widget.contains("prefs.address ?: context.getString(R.string.widget_no_address)"))
        assertTrue(widget.contains("SavedAccounts.totalUnread(prefs.accounts)"))
        assertTrue(widget.contains("R.id.widgetAddress, openApp(context)"))
        assertTrue(widget.contains("R.id.widgetCopy, copyAddress(context)"))
        assertTrue(widget.contains("R.id.widgetRefresh, refresh(context)"))
        assertTrue("pending intents must be immutable", widget.contains("PendingIntent.FLAG_IMMUTABLE"))
    }

    @Test
    fun theCopyButtonHopsThroughAnInvisibleActivity() {
        val widget = File(source, "MailWidget.kt").readText()
        assertTrue(widget.contains("Intent(context, WidgetCopyActivity::class.java)"))
        val copy = File(source, "WidgetCopyActivity.kt").readText()
        assertTrue(copy.contains("ClipboardGuard.copy"))
        assertTrue(copy.contains("R.string.widget_copied"))
        assertTrue("the hop must not linger in recents", copy.contains("finish()"))

        val manifest = parse(File("src/main/AndroidManifest.xml"))
        val activity = elements(manifest, "activity").single { it.getAttribute("android:name") == ".WidgetCopyActivity" }
        assertEquals("false", activity.getAttribute("android:exported"))
        assertEquals("true", activity.getAttribute("android:noHistory"))
    }

    @Test
    fun theRefreshRunsInAWorkerNotOnTheMainThread() {
        val sync = File(source, "WidgetSync.kt").readText()
        assertTrue(sync.contains("OneTimeWorkRequestBuilder<WidgetSyncWorker>()"))
        assertTrue(sync.contains("ExistingWorkPolicy.REPLACE"))
        assertTrue(sync.contains("NetworkType.CONNECTED"))

        val worker = File(source, "WidgetSyncWorker.kt").readText()
        assertTrue(worker.contains("InboxFetch.fetch(prefs, accounts, account)"))
        assertTrue(File(source, "InboxFetch.kt").readText().contains("MailService.messages(prefs, account)"))
        assertTrue(worker.contains("SavedAccounts.withUnread("))
        assertTrue(worker.contains("MailWidget.update(context)"))

        val provider = File(source, "MailWidgetProvider.kt").readText()
        assertTrue(provider.contains("MailWidget.update(context)"))
        assertTrue(provider.contains("WidgetSync.enqueue(context)"))
    }

    @Test
    fun theUnreadLabelReadsAsASentence() {
        val widget = File(source, "MailWidget.kt").readText()
        assertTrue(widget.contains("R.string.widget_no_mail"))
        assertTrue(widget.contains("R.string.widget_unread"))
        val strings = File(res, "values/strings.xml").readText()
        assertTrue(strings.contains("name=\"widget_unread\""))
        assertTrue(strings.contains("name=\"widget_description\""))
    }

    @Test
    fun everyLocaleCarriesTheWidgetStrings() {
        listOf("values", "values-ar", "values-ru").forEach { locale ->
            val text = File(res, "$locale/strings.xml").readText()
            val names =
                listOf(
                    "widget_description",
                    "widget_no_address",
                    "widget_no_mail",
                    "widget_unread",
                    "widget_copy",
                    "widget_refresh",
                    "widget_copied",
                )
            names.forEach { assertTrue("$locale missing $it", text.contains("name=\"$it\"")) }
        }
    }
}
