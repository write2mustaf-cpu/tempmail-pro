package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * Guards the one-button-look rule: every button must take its geometry from Widget.TempMailPro.Button,
 * so a height, padding or corner can never drift between filled, tonal and outlined variants again.
 */
class ButtonStyleContractTest {
    private val res = File("src/main/res")
    private val styles: Map<String, Element> by lazy { parseStyles() }

    private fun parseStyles(): Map<String, Element> {
        val doc =
            DocumentBuilderFactory
                .newInstance()
                .newDocumentBuilder()
                .parse(File(res, "values/styles.xml"))
        val nodes = doc.getElementsByTagName("style")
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

    private fun style(name: String): Element = assertNotNull("missing style $name", styles[name]).let { styles.getValue(name) }

    @Test
    fun baseButtonOwnsTheGeometry() {
        val base = style("Widget.TempMailPro.Button")
        assertEquals("@style/ShapeAppearance.TempMailPro.Button", base.item("shapeAppearance"))
        assertEquals("@dimen/touch_target", base.item("android:minHeight"))
        assertEquals("@dimen/space_button", base.item("android:paddingStart"))
        assertEquals("@dimen/space_button", base.item("android:paddingEnd"))
        assertEquals("0dp", base.item("android:insetTop"))
        assertEquals("0dp", base.item("android:insetBottom"))
        assertEquals("?attr/textAppearanceLabelLarge", base.item("android:textAppearance"))
    }

    @Test
    fun cornersComeFromTheSharedToken() {
        assertEquals("@dimen/corner_button", style("ShapeAppearance.TempMailPro.Button").item("cornerSize"))
    }

    @Test
    fun variantsOnlyChangeColours() {
        listOf("Widget.TempMailPro.Button.Tonal", "Widget.TempMailPro.Button.Outlined").forEach { name ->
            val variant = style(name)
            assertEquals("$name must inherit the shared geometry", "Widget.TempMailPro.Button", variant.getAttribute("parent"))
            listOf(
                "android:minHeight",
                "android:minWidth",
                "android:paddingStart",
                "android:paddingEnd",
                "android:insetTop",
                "android:insetBottom",
                "shapeAppearance",
                "android:textAppearance",
            ).forEach { attr ->
                assertTrue("$name must not override $attr", variant.item(attr) == null)
            }
        }
    }

    @Test
    fun everyLayoutButtonUsesTheSharedStyle() {
        val layouts = res.resolve("layout").listFiles { f -> f.extension == "xml" } ?: emptyArray()
        val buttons =
            layouts.mapNotNull { file ->
                val doc = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(file)
                val nodes = doc.getElementsByTagName("com.google.android.material.button.MaterialButton")
                if (nodes.length == 0) null else file.name to (0 until nodes.length).map { nodes.item(it) as Element }
            }
        assertTrue("no MaterialButton found in layouts", buttons.isNotEmpty())
        buttons.forEach { (layout, elements) ->
            elements.forEach { button ->
                val styleAttr = button.getAttribute("style")
                assertTrue(
                    "$layout has a button with style '$styleAttr'",
                    styleAttr.startsWith("@style/Widget.TempMailPro.Button"),
                )
            }
        }
    }
}
