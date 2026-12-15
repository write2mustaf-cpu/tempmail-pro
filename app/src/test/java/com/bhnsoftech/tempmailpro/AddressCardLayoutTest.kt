package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * Locks the address card to the agreed structure: label, one-line auto-fitting address + 48dp copy button,
 * then two equal buttons below. Guards the three problems the card used to have (wrapped ".com", no gap
 * under the address, small copy target).
 */
class AddressCardLayoutTest {
    private val layout: Element by lazy {
        DocumentBuilderFactory
            .newInstance()
            .newDocumentBuilder()
            .parse(File("src/main/res/layout/activity_main.xml"))
            .documentElement
    }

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

    private fun Element.parent(): Element = parentNode as Element

    @Test
    fun addressIsOneAutoFittingLtrLine() {
        val address = byId("address")
        assertEquals("com.bhnsoftech.tempmailpro.AutoFitTextView", address.tagName)
        assertEquals("1", address.attr("android:maxLines"))
        assertEquals("end", address.attr("android:ellipsize"))
        assertEquals("ltr", address.attr("android:textDirection"))
        assertEquals("0dp", address.attr("android:layout_width"))
        assertEquals("1", address.attr("android:layout_weight"))
        assertEquals("12dp", address.attr("android:layout_marginEnd"))
        assertTrue("missing auto-fit floor", address.attr("app:autoFitMinTextSize").isNotEmpty())
    }

    @Test
    fun copyButtonIsAFortyEightDpIconTarget() {
        val copy = byId("copyButton")
        assertEquals("com.google.android.material.button.MaterialButton", copy.tagName)
        assertEquals("@style/Widget.TempMailPro.Button.Icon", copy.attr("style"))
        assertEquals("@dimen/touch_target", copy.attr("android:layout_width"))
        assertEquals("@dimen/touch_target", copy.attr("android:layout_height"))
        assertTrue("copy button needs an icon", copy.attr("app:icon").isNotEmpty())
    }

    @Test
    fun actionsSitInTheirOwnRowWithEqualWidths() {
        val newAddress = byId("newAddressButton")
        val share = byId("shareButton")
        assertEquals("Widget.TempMailPro.Button.Tonal", newAddress.attr("style").removePrefix("@style/"))
        assertEquals("Widget.TempMailPro.Button.Outlined", share.attr("style").removePrefix("@style/"))
        listOf(newAddress, share).forEach { button ->
            assertEquals("0dp", button.attr("android:layout_width"))
            assertEquals("1", button.attr("android:layout_weight"))
            // wrap_content so the label can grow instead of being clipped at large font scales
            assertEquals("wrap_content", button.attr("android:layout_height"))
            assertTrue("button needs an icon", button.attr("app:icon").isNotEmpty())
            assertEquals("@dimen/space_button_compact", button.attr("android:paddingStart"))
        }
        assertEquals("12dp", share.attr("android:layout_marginStart"))
        val row = newAddress.parent()
        assertEquals("horizontal", row.attr("android:orientation"))
        assertEquals("center_vertical", row.attr("android:gravity"))
        assertEquals("@dimen/space_row", row.attr("android:layout_marginTop"))
    }

    @Test
    fun cardKeepsItsInnerPadding() {
        val padding = layout.getElementsByTagName("LinearLayout")
        val card =
            (0 until padding.length)
                .map { padding.item(it) as Element }
                .firstOrNull { it.attr("android:padding") == "@dimen/space_card" }
        assertNotNull("card content needs the shared padding", card)
    }
}
