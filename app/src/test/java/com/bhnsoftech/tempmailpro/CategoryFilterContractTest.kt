package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/** Locks the chip row: it exists, it is hidden until there is mail, it filters, and it resets cleanly. */
class CategoryFilterContractTest {
    private val res = File("src/main/res")
    private val main = File("src/main/java/com/bhnsoftech/tempmailpro/MainActivity.kt").readText()

    private fun parse(file: File): Element =
        DocumentBuilderFactory
            .newInstance()
            .newDocumentBuilder()
            .parse(file)
            .documentElement

    private fun byId(id: String): Element {
        val layout = parse(File(res, "layout/activity_main.xml"))
        val nodes = layout.getElementsByTagName("*")
        return (0 until nodes.length)
            .map { nodes.item(it) as Element }
            .single { it.getAttribute("android:id") == "@+id/$id" }
    }

    @Test
    fun theInboxCarriesAHorizontalChipRow() {
        val row = byId("categoryFilters")
        assertEquals("HorizontalScrollView", row.tagName)
        assertEquals("gone", row.getAttribute("android:visibility"))
        assertEquals("false", row.getAttribute("android:clipToPadding"))

        val group = byId("categoryChips")
        assertEquals("LinearLayout", group.tagName)
        assertEquals("horizontal", group.getAttribute("android:orientation"))
    }

    @Test
    fun chipsAreBuiltFromTheInboxCounts() {
        assertTrue(main.contains("Categories.counts(all)"))
        assertTrue(main.contains("addCategoryChip(getString(R.string.category_all), null, all.size)"))
        assertTrue(main.contains("if (count > 0) addCategoryChip"))
        assertTrue(main.contains("R.string.category_chip_label"))
        assertTrue("the selected chip must look selected", main.contains("colorPrimaryContainer"))
        assertTrue("the chip label needs its own text size", main.contains("TextAppearance_TempMailPro_FilterChip"))
    }

    @Test
    fun theSelectionFiltersTheListAndScrollsUp() {
        assertTrue(main.contains("Categories.filter(all, selectedCategory)"))
        assertTrue(main.contains("selectedCategory = category"))
        assertTrue(main.contains("listView.scrollToPosition(0)"))
    }

    @Test
    fun theRowDisappearsWithTheFeatureAndWithAnEmptyInbox() {
        assertTrue(main.contains("if (!prefs.categories || all.isEmpty())"))
        assertTrue(main.contains("categoryFilters.visibility = View.GONE"))
        assertTrue(main.contains("categoryChips.removeAllViews()"))
        assertTrue("a stale selection must be dropped", main.contains("selectedCategory = null"))
    }

    @Test
    fun aCategoryThatDisappearsClearsItsSelection() {
        assertTrue(main.contains("if (selectedCategory != null && counts[selectedCategory] == 0) selectedCategory = null"))
    }

    @Test
    fun theLabelIsTranslatedEverywhere() {
        listOf("values", "values-ar", "values-ru").forEach { locale ->
            val text = File(res, "$locale/strings.xml").readText()
            assertTrue("$locale missing category_all", text.contains("name=\"category_all\""))
            assertTrue("$locale missing category_chip_label", text.contains("name=\"category_chip_label\""))
        }
    }

    @Test
    fun theRowFollowsEveryRefreshAndTheMenuSwitch() {
        assertTrue(main.contains("bindCategoryFilters()"))
        val refreshes = Regex("bindCategoryFilters\\(\\)").findAll(main).count()
        assertTrue("call sites: $refreshes", refreshes >= 3)
    }
}
