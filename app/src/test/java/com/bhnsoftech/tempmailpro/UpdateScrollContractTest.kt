package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Document
import org.w3c.dom.Element
import org.w3c.dom.Node
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * The updates section must move with one gesture: one scroll container, no fixed height, and nothing to press.
 * Every rule here failed at least once on a real device.
 */
class UpdateScrollContractTest {
    private val layouts = File("src/main/res/layout")

    private fun doc(name: String): Document = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(File(layouts, name))

    private fun all(root: Element): List<Element> {
        val found = mutableListOf<Element>()

        fun walk(node: Node) {
            if (node is Element) {
                found += node
                for (i in 0 until node.childNodes.length) walk(node.childNodes.item(i))
            }
        }
        walk(root)
        return found
    }

    private fun scrollables(name: String): List<Element> {
        val doc = doc(name)
        return all(doc.documentElement).filter {
            it.tagName.endsWith("ScrollView") || it.tagName.endsWith("RecyclerView") || it.tagName.endsWith("ListView")
        }
    }

    private fun ancestorsOf(
        name: String,
        id: String,
    ): List<Element> {
        val root = doc(name).documentElement
        val parents = mutableMapOf<Node, Node>()
        all(root).forEach { element ->
            for (i in 0 until element.childNodes.length) parents[element.childNodes.item(i)] = element
        }
        val target =
            all(root).firstOrNull { it.getAttribute("android:id") == "@+id/$id" }
                ?: throw AssertionError("$name has no @id/$id")
        val chain = mutableListOf<Element>()
        var current: Node? = parents[target]
        while (current is Element) {
            chain += current
            current = parents[current]
        }
        return chain
    }

    @Test
    fun theSectionScrollsInOnePlace() {
        val sheet = scrollables("sheet_updates.xml")
        assertEquals("exactly one scroll container", 1, sheet.size)
        val tag = sheet.single().tagName
        assertEquals("it must be a NestedScrollView so the sheet sees the scroll", "androidx.core.widget.NestedScrollView", tag)
    }

    @Test
    fun theChangelogIsNotTrappedInItsOwnBox() {
        val dialog = scrollables("dialog_update.xml")
        assertEquals("exactly one scroll container", 1, dialog.size)
        val chain = ancestorsOf("dialog_update.xml", "updateChangelog")
        val scrollAncestors = chain.filter { it.tagName.endsWith("ScrollView") }
        assertTrue(
            "the changelog grows inside the dialog's single scroll, with no box of its own",
            scrollAncestors.size == 1 && chain.last() === scrollAncestors.single(),
        )
    }

    @Test
    fun theDialogKeepsItsActionsInTheDialogFrame() {
        val root = doc("dialog_update.xml").documentElement
        val ids = all(root).map { it.getAttribute("android:id") }
        assertTrue("the two actions are dialog buttons, not part of the scrolling body", "@+id/updateNow" !in ids)
        assertTrue("@+id/updateLater" !in ids)
        val fallback = all(root).single { it.getAttribute("android:id") == "@+id/updateManual" }
        assertEquals("the release page stays hidden until a failure needs it", "gone", fallback.getAttribute("android:visibility"))
    }

    @Test
    fun theSectionHasNoUpdateButton() {
        val buttons = all(doc("sheet_updates.xml").documentElement).filter { it.tagName.endsWith("Button") }
        assertEquals("the section only reports; the update shows itself", 0, buttons.size)
    }

    @Test
    fun theScrollingAreaFillsTheSheetInsteadOfAFixedHeight() {
        val scroll = scrollables("sheet_updates.xml").single()
        assertEquals("it takes the leftover height", "0dp", scroll.getAttribute("android:layout_height"))
        assertEquals("with weight", "1", scroll.getAttribute("android:layout_weight"))
        val root = doc("sheet_updates.xml").documentElement
        assertEquals("the sheet itself is full height", "match_parent", root.getAttribute("android:layout_height"))
    }

    @Test
    fun theSheetDragsOnlyFromTheTop() {
        val sheet = src("src/main/java/com/bhnsoftech/tempmailpro/UpdatesSheet.kt")
        assertTrue("the fragment binds the rule on start", sheet.contains("UpdateSheetScroll.bind(behavior, scroll)"))
        assertTrue("it opens expanded", sheet.contains("behavior.state = BottomSheetBehavior.STATE_EXPANDED"))
        assertTrue("without a collapsed stop", sheet.contains("behavior.skipCollapsed = true"))
        assertTrue("and without a top offset", sheet.contains("behavior.expandedOffset = 0"))
        assertTrue("dragging follows the scroll position", sheet.contains("behavior.isDraggable = !scroll.canScrollVertically(-1)"))
        assertTrue("the footer keeps clear of the system bars", sheet.contains("WindowInsetsCompat.Type.navigationBars()"))
    }

    private fun src(path: String): String = File(path).readText()
}
