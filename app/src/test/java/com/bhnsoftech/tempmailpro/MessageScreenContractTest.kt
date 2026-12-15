package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * Guards the message screen itself: every id the activity looks up exists in the layout, the corners
 * match the agreed 28dp/20dp scale, the buttons are pills and the address lines stay LTR.
 */
class MessageScreenContractTest {
    private val res = File("src/main/res")
    private val layout = File(res, "layout/activity_message.xml")

    private fun parse(file: File): Element =
        DocumentBuilderFactory
            .newInstance()
            .newDocumentBuilder()
            .parse(file)
            .documentElement

    private fun idsOf(file: File): Set<String> {
        val nodes =
            DocumentBuilderFactory
                .newInstance()
                .newDocumentBuilder()
                .parse(file)
                .getElementsByTagName("*")
        return (0 until nodes.length)
            .map { (nodes.item(it) as Element).getAttribute("android:id") }
            .filter { it.startsWith("@+id/") }
            .map { it.removePrefix("@+id/") }
            .toSet()
    }

    private fun Element.find(id: String): Element? {
        val nodes = getElementsByTagName("*")
        return (0 until nodes.length)
            .map { nodes.item(it) as Element }
            .firstOrNull { it.getAttribute("android:id") == "@+id/$id" }
    }

    private fun styles(): Map<String, Element> {
        val nodes =
            DocumentBuilderFactory
                .newInstance()
                .newDocumentBuilder()
                .parse(File(res, "values/styles.xml"))
                .getElementsByTagName("style")
        return (0 until nodes.length).map { nodes.item(it) as Element }.associateBy { it.getAttribute("name") }
    }

    private fun Element.item(name: String): String? {
        val nodes = getElementsByTagName("item")
        return (0 until nodes.length)
            .map { nodes.item(it) as Element }
            .firstOrNull { it.getAttribute("name") == name }
            ?.textContent
            ?.trim()
    }

    private fun dimens(): Map<String, String> {
        val nodes =
            DocumentBuilderFactory
                .newInstance()
                .newDocumentBuilder()
                .parse(File(res, "values/dimens.xml"))
                .getElementsByTagName("dimen")
        return (0 until nodes.length).map { nodes.item(it) as Element }.associate {
            it.getAttribute("name") to it.textContent.trim()
        }
    }

    @Test
    fun everyViewTheScreenLooksUpExists() {
        val available =
            idsOf(layout) +
                idsOf(File(res, "layout/item_attachment.xml")) +
                idsOf(File(res, "menu/menu_message.xml"))
        val source = File("src/main/java/com/bhnsoftech/tempmailpro/MessageActivity.kt").readText()
        val used = Regex("""R\.id\.(\w+)""").findAll(source).map { it.groupValues[1] }.toSet()
        val missing = used - available - setOf("content", "home")

        assertEquals("ids missing from the layout", emptySet<String>(), missing)
    }

    @Test
    fun theCardScaleIsTwentyEightAndTwenty() {
        val tokens = dimens()
        assertEquals("28dp", tokens["corner_message"])
        assertEquals("20dp", tokens["corner_inner"])

        val styles = styles()
        assertEquals("@dimen/corner_message", styles.getValue("Widget.TempMailPro.Card.Message").item("cardCornerRadius"))
        assertEquals("@dimen/corner_inner", styles.getValue("Widget.TempMailPro.Card.Inner").item("cardCornerRadius"))
        assertEquals(
            "@style/ShapeAppearance.TempMailPro.Card.Message",
            styles.getValue("Widget.TempMailPro.Card.Message").item("shapeAppearance"),
        )
    }

    @Test
    fun buttonsAreFullPills() {
        assertEquals("50%", styles().getValue("ShapeAppearance.TempMailPro.Pill").item("cornerSize"))
        listOf(
            "Widget.TempMailPro.Button.Pill.Filled",
            "Widget.TempMailPro.Button.Pill.Outlined",
            "Widget.TempMailPro.Button.Pill.OnContainer",
        ).forEach { name ->
            assertTrue("$name must be a pill", styles().getValue(name).getAttribute("parent").startsWith("Widget.TempMailPro.Button.Pill"))
        }
    }

    @Test
    fun theCodeCardIsHiddenUntilACodeExists() {
        val codeCard = parse(layout).find("codeCard")

        assertEquals("gone", codeCard?.getAttribute("android:visibility"))
    }

    @Test
    fun addressesAndTheCodeAreForcedLeftToRight() {
        val root = parse(layout)

        listOf("senderLine", "to", "codeValue").forEach { id ->
            assertEquals("$id direction", "ltr", root.find(id)?.getAttribute("android:textDirection"))
        }
    }

    @Test
    fun theHeaderIsCollapsible() {
        val root = parse(layout)
        val toggle = root.find("headerToggle")

        assertTrue("header toggle must be clickable", toggle?.getAttribute("android:clickable") == "true")
        assertEquals("gone", root.find("headerDetails")?.getAttribute("android:visibility"))
    }

    @Test
    fun translationAndToolbarActionsAreWired() {
        val source = File("src/main/java/com/bhnsoftech/tempmailpro/MessageActivity.kt").readText()

        listOf("action_share", "action_copy_text", "action_delete").forEach {
            assertTrue("$it missing from the activity", source.contains("R.id.$it"))
        }
        assertTrue("translation must go through ML Kit", source.contains("MessageTranslator"))
    }
}
