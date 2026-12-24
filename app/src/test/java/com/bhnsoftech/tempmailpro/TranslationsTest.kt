package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

class TranslationsTest {
    private val locales = listOf("values", "values-ar", "values-ru")

    private fun entries(locale: String): Map<String, String> {
        val file = File("src/main/res/$locale/strings.xml")
        assertTrue("missing $file", file.exists())
        val document = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(file)
        val nodes = document.getElementsByTagName("*")
        val result = LinkedHashMap<String, String>()
        for (i in 0 until nodes.length) {
            val element = nodes.item(i) as? Element ?: continue
            val name = element.getAttribute("name")
            if (name.isEmpty()) continue
            result[element.tagName + "/" + name] = element.textContent
        }
        return result
    }

    @Test
    fun everyLocaleDefinesTheSameKeys() {
        val base = entries("values").keys
        assertTrue(base.size > 40)
        for (locale in locales.drop(1)) {
            val keys = entries(locale).keys
            assertEquals("$locale is missing keys", emptySet<String>(), base - keys)
            assertEquals("$locale has extra keys", emptySet<String>(), keys - base)
        }
    }

    /** Placeholder-only values such as "%1$d" are identical in every language by design. */
    private fun hasTranslatableText(value: String): Boolean = value.replace(Regex("%\\d+\\$[a-zA-Z]|%[a-zA-Z]"), "").any { it.isLetter() }

    @Test
    fun noLocaleContainsUntranslatedEnglishPlaceholder() {
        val base = entries("values")
        for (locale in locales.drop(1)) {
            val translated = entries(locale)
            val identical =
                base
                    .filterKeys { it.startsWith("string/") }
                    .filter { (_, value) -> hasTranslatableText(value) }
                    .filter { (key, value) ->
                        key !in
                            setOf(
                                "string/app_name",
                                "string/language_ar",
                                "string/language_en",
                                "string/language_ru",
                                "string/language_tr",
                                "string/language_de",
                                "string/language_zh",
                                "string/language_ja",
                                "string/language_hi",
                                "string/label_facebook",
                            ) &&
                            translated[key] == value
                    }.keys
            assertEquals("$locale still holds English text", emptySet<String>(), identical)
        }
    }

    @Test
    fun russianAndArabicPluralsCoverTheirQuantities() {
        val ru = File("src/main/res/values-ru/strings.xml").readText()
        listOf("unread_count", "messages_count", "attachment_count").forEach { name ->
            listOf("one", "few", "many", "other").forEach { quantity ->
                assertTrue("$name missing $quantity", ru.contains("quantity=\"$quantity\""))
            }
        }
        val ar = File("src/main/res/values-ar/strings.xml").readText()
        listOf("zero", "one", "two", "few", "many", "other").forEach { quantity ->
            assertTrue("arabic plurals missing $quantity", ar.contains("quantity=\"$quantity\""))
        }
    }
}
