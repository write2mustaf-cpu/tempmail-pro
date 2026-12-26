package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * Locks the inbox row to the new shape: a coloured initial instead of the envelope, an unread dot,
 * and a pill chip that carries the verification code next to its own copy button.
 */
class InboxItemContractTest {
    private val res = File("src/main/res")
    private val layout: Element by lazy { parse(File(res, "layout/item_message.xml")) }

    private fun parse(file: File): Element =
        DocumentBuilderFactory
            .newInstance()
            .newDocumentBuilder()
            .parse(file)
            .documentElement

    private fun byId(id: String): Element {
        val nodes = layout.getElementsByTagName("*")
        val found =
            (0 until nodes.length)
                .map { nodes.item(it) as Element }
                .firstOrNull { it.getAttribute("android:id") == "@+id/$id" }
        assertNotNull("view @id/$id not found", found)
        return found!!
    }

    private fun Element.attr(name: String): String = getAttribute(name)

    @Test
    fun senderShowsAColouredInitial() {
        val avatar = byId("avatar")
        assertEquals("TextView", avatar.tagName)
        assertEquals("@drawable/bg_avatar", avatar.attr("android:background"))
        assertEquals("@style/TextAppearance.TempMailPro.Avatar", avatar.attr("android:textAppearance"))
        assertEquals("center", avatar.attr("android:gravity"))
    }

    @Test
    fun unreadStateHasItsOwnDot() {
        val dot = byId("unreadDot")
        assertEquals("@drawable/bg_unread_dot", dot.attr("android:background"))
        assertEquals("@dimen/unread_dot", dot.attr("android:layout_width"))
        assertEquals("gone", dot.attr("android:visibility"))
    }

    @Test
    fun codeChipIsAPillWithACopyButton() {
        val chip = byId("codeChip")
        assertEquals("com.google.android.material.card.MaterialCardView", chip.tagName)
        assertEquals("@style/Widget.TempMailPro.Card.Chip", chip.attr("style"))
        assertEquals("gone", chip.attr("android:visibility"))

        val copy = byId("copyCode")
        assertEquals("@style/Widget.TempMailPro.Button.Icon", copy.attr("style"))
        assertEquals("@dimen/touch_target", copy.attr("android:layout_width"))
        assertEquals("@dimen/touch_target", copy.attr("android:layout_height"))
        assertTrue("copy needs an icon", copy.attr("app:icon").isNotEmpty())

        val code = byId("codeValue")
        assertEquals("ltr", code.attr("android:textDirection"))
        assertEquals("@style/TextAppearance.TempMailPro.CodeChip", code.attr("android:textAppearance"))
    }

    @Test
    fun theEnvelopeIsGoneFromTheRow() {
        val ids =
            (0 until layout.getElementsByTagName("ImageView").length)
                .map { (layout.getElementsByTagName("ImageView").item(it) as Element).getAttribute("android:id") }

        assertTrue("the mail icon belongs to the empty state only", ids.none { it == "@+id/icon" })
    }

    @Test
    fun copyMarksTheClipAsSensitiveOnAndroid13() {
        val source = File("src/main/java/com/bhnsoftech/tempmailpro/MessageAdapter.kt").readText()

        val guard = File("src/main/java/com/bhnsoftech/tempmailpro/ClipboardGuard.kt").readText()
        assertTrue(guard.contains("EXTRA_IS_SENSITIVE"))
        assertTrue(guard.contains("putBoolean(ClipDescription.EXTRA_IS_SENSITIVE, true)"))
        assertTrue("the clip expires", guard.contains("clearPrimaryClip"))
        assertTrue(guard.contains("CLEAR_AFTER_MS"))
        assertTrue(source.contains("ClipboardGuard.copy(context, \"code\", code)"))
    }
}
