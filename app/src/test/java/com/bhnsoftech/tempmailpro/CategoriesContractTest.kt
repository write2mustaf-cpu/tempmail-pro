package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * Locks the auto-sort switch: a toggle in the menu, a chip on every row, a stored preference, labels in all
 * three languages, colours for both themes, and a search that also matches the label.
 */
class CategoriesContractTest {
    private val res = File("src/main/res")
    private val main = File("src/main/java/com/bhnsoftech/tempmailpro/MainActivity.kt").readText()
    private val adapter = File("src/main/java/com/bhnsoftech/tempmailpro/MessageAdapter.kt").readText()

    private fun parse(file: File): Element =
        DocumentBuilderFactory
            .newInstance()
            .newDocumentBuilder()
            .parse(file)
            .documentElement

    @Test
    fun theMenuCarriesAToggleThatStartsWithTheStoredValue() {
        assertTrue(main.contains("R.id.action_categories"))
        assertTrue(main.contains("R.drawable.ic_menu_category"))
        assertTrue(main.contains("checked = prefs.categories"))
        assertTrue(main.contains("R.id.action_categories -> toggleCategories()"))
        assertTrue(main.contains("prefs.categories = !prefs.categories"))
        assertTrue("the rows must be redrawn", main.contains("adapter.showCategories = prefs.categories"))
    }

    @Test
    fun thePreferenceDefaultsToOn() {
        val prefs = File("src/main/java/com/bhnsoftech/tempmailpro/Prefs.kt").readText()
        assertTrue(prefs.contains("sp.getBoolean(KEY_CATEGORIES, true)"))
        assertTrue(prefs.contains("const val KEY_CATEGORIES = \"categories\""))
    }

    @Test
    fun everyRowCanShowItsChip() {
        val layout = parse(File(res, "layout/item_message.xml"))
        val ids =
            (0 until layout.getElementsByTagName("*").length)
                .map { (layout.getElementsByTagName("*").item(it) as Element).getAttribute("android:id") }
        assertTrue(ids.contains("@+id/categoryChip"))

        assertTrue(adapter.contains("private val categoryChip: TextView = view.findViewById(R.id.categoryChip)"))
        assertTrue(adapter.contains("bindCategory(item)"))
        assertTrue(adapter.contains("if (!showCategories)"))
        assertTrue(adapter.contains("ContextCompat.getColor(context, category.colorRes)"))
    }

    @Test
    fun theChipIsTintedRatherThanAPlainColour() {
        assertTrue(adapter.contains("ColorUtils.setAlphaComponent(tint, CATEGORY_CHIP_ALPHA)"))
        assertTrue(adapter.contains("categoryChip.setTextColor(tint)"))
    }

    @Test
    fun everyCategoryHasATranslatedLabel() {
        listOf("values", "values-ar", "values-ru").forEach { locale ->
            val text = File(res, "$locale/strings.xml").readText()
            listOf(
                "categories",
                "categories_on",
                "categories_off",
                "category_code",
                "category_security",
                "category_money",
                "category_social",
                "category_promotion",
                "category_other",
            ).forEach { assertTrue("$locale missing $it", text.contains("name=\"$it\"")) }
        }
    }

    @Test
    fun bothThemesDefineEveryCategoryColour() {
        val names =
            listOf(
                "category_code",
                "category_security",
                "category_money",
                "category_social",
                "category_promotion",
                "category_other",
            )
        listOf("values/categories.xml", "values-night/categories.xml").forEach { file ->
            val text = File(res, file).readText()
            names.forEach { assertTrue("$file missing $it", text.contains("name=\"$it\"")) }
        }
        val light = File(res, "values/categories.xml").readText()
        val dark = File(res, "values-night/categories.xml").readText()
        assertEquals("night colours must differ", false, light == dark)
    }

    @Test
    fun searchAlsoFindsTheLabel() {
        val filter = File("src/main/java/com/bhnsoftech/tempmailpro/InboxFilter.kt").readText()
        assertTrue(filter.contains("categoryLabel(Categories.of(message)).contains(query, true)"))
        assertTrue(main.contains("categoriesEnabled = prefs.categories"))
    }
}
