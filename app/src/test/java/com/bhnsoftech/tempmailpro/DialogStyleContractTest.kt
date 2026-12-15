package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/** Dialogs must wear the app theme: Material builder, shared overlay, one button style. */
class DialogStyleContractTest {
    private val res = File("src/main/res")
    private val overlay = "ThemeOverlay.TempMailPro.Dialog"
    private val buttonStyle = "Widget.TempMailPro.Button.Dialog"

    private fun parse(file: File): Element =
        DocumentBuilderFactory
            .newInstance()
            .newDocumentBuilder()
            .parse(file)
            .documentElement

    private fun styles(): Map<String, Element> =
        parse(File(res, "values/styles.xml")).childElements("style").associateBy { it.getAttribute("name") }

    private fun Element.childElements(tag: String): List<Element> {
        val nodes = getElementsByTagName(tag)
        return (0 until nodes.length).map { nodes.item(it) as Element }
    }

    private fun Element.item(name: String): String? =
        childElements("item").firstOrNull { it.getAttribute("name") == name }?.textContent?.trim()

    @Test
    fun theAppThemePointsAtTheDialogOverlay() {
        val theme = parse(File(res, "values/themes.xml")).childElements("style").single { it.getAttribute("name") == "Theme.TempMailPro" }
        assertEquals("@style/$overlay", theme.item("materialAlertDialogTheme"))
    }

    @Test
    fun overlaySharesCornersAndButtonStyles() {
        val style = styles().getValue(overlay)
        assertEquals("ThemeOverlay.Material3.MaterialAlertDialog", style.getAttribute("parent"))
        assertEquals("@style/ShapeAppearance.TempMailPro.Dialog", style.item("shapeAppearanceOverlay"))
        listOf("buttonBarPositiveButtonStyle", "buttonBarNegativeButtonStyle", "buttonBarNeutralButtonStyle")
            .forEach { assertEquals("@style/$buttonStyle", style.item(it)) }
    }

    @Test
    fun dialogButtonsUseTheSharedGeometry() {
        val style = styles().getValue(buttonStyle)
        assertEquals("@style/ShapeAppearance.TempMailPro.Button", style.item("shapeAppearance"))
        assertEquals("@dimen/touch_target", style.item("android:minHeight"))
        assertEquals("?attr/textAppearanceLabelLarge", style.item("android:textAppearance"))
        assertEquals("false", style.item("android:textAllCaps"))
    }

    @Test
    fun noDialogUsesTheAppCompatBuilder() {
        val sources = File("src/main/java").walkTopDown().filter { it.extension == "kt" }.toList()
        assertTrue("no Kotlin sources found", sources.isNotEmpty())
        val offenders = sources.filter { it.readText().contains("AlertDialog.Builder(") }.map { it.name }
        assertTrue("dialogs bypassing MaterialAlertDialogBuilder: $offenders", offenders.isEmpty())
    }
}
