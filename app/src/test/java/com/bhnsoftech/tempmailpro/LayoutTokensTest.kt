package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Document
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * Keeps the screens on one grid: shared corner tokens, shared card styles, 48dp touch targets and no
 * hardcoded text sizes. Anything that bypasses the tokens fails here instead of shipping as a visual drift.
 */
class LayoutTokensTest {
    private val res = File("src/main/res")
    private val layouts: List<File> =
        res.resolve("layout").listFiles { f -> f.extension == "xml" }?.sortedBy { it.name } ?: emptyList()

    private fun parse(file: File): Document = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(file)

    private fun Document.elements(tag: String): List<Element> {
        val nodes = getElementsByTagName(tag)
        return (0 until nodes.length).map { nodes.item(it) as Element }
    }

    private fun styles(): Map<String, Element> =
        parse(File(res, "values/styles.xml"))
            .elements("style")
            .associateBy { it.getAttribute("name") }

    private fun Element.item(name: String): String? {
        val nodes = getElementsByTagName("item")
        return (0 until nodes.length)
            .map { nodes.item(it) as Element }
            .firstOrNull { it.getAttribute("name") == name }
            ?.textContent
            ?.trim()
    }

    private fun dimens(): Map<String, String> =
        parse(File(res, "values/dimens.xml")).elements("dimen").associate { it.getAttribute("name") to it.textContent.trim() }

    @Test
    fun designTokensHaveTheAgreedValues() {
        val tokens = dimens()
        assertEquals("48dp", tokens["touch_target"])
        assertEquals("28dp", tokens["corner_card"])
        assertEquals("16dp", tokens["corner_button"])
        assertEquals("20dp", tokens["space_card"])
        assertEquals("16dp", tokens["space_row"])
    }

    @Test
    fun shapesAndCardsShareTheSameCornerToken() {
        val styles = styles()
        assertEquals("@dimen/corner_card", styles.getValue("ShapeAppearance.TempMailPro.Card").item("cornerSize"))
        assertEquals("@dimen/corner_button", styles.getValue("ShapeAppearance.TempMailPro.Button").item("cornerSize"))
        listOf("Widget.TempMailPro.Card", "Widget.TempMailPro.Card.Outlined").forEach { name ->
            assertEquals("$name corner", "@dimen/corner_card", styles.getValue(name).item("cardCornerRadius"))
            assertEquals("$name shape", "@style/ShapeAppearance.TempMailPro.Card", styles.getValue(name).item("shapeAppearance"))
        }
    }

    @Test
    fun everyCardUsesASharedCardStyle() {
        val cards =
            layouts.flatMap { file ->
                parse(file).elements("com.google.android.material.card.MaterialCardView").map {
                    file.name to
                        it
                }
            }
        assertTrue("no MaterialCardView found", cards.isNotEmpty())
        cards.forEach { (layout, card) ->
            val style = card.getAttribute("style")
            assertTrue("$layout card style '$style'", style.startsWith("@style/Widget.TempMailPro.Card"))
        }
    }

    @Test
    fun textSizesComeFromTextAppearance() {
        val offenders =
            layouts.flatMap { file ->
                parse(file).elements("TextView").mapNotNull { view ->
                    view.getAttribute("android:textSize").takeIf { it.isNotEmpty() }?.let { "${file.name}: $it" }
                }
            }
        assertTrue("hardcoded text sizes: $offenders", offenders.isEmpty())
    }

    @Test
    fun iconButtonsAreAtLeastTheTouchTarget() {
        val offenders =
            layouts.flatMap { file ->
                parse(file)
                    .elements("*")
                    .filter { it.tagName.endsWith("ImageButton") }
                    .mapNotNull { button ->
                        val id = button.getAttribute("android:id").substringAfter("/")
                        val w = button.getAttribute("android:layout_width")
                        val h = button.getAttribute("android:layout_height")
                        if (w == "@dimen/touch_target" && h == "@dimen/touch_target") null else "${file.name}: $id ($w x $h)"
                    }
            }
        assertTrue("icon buttons below the touch target: $offenders", offenders.isEmpty())
    }
}
