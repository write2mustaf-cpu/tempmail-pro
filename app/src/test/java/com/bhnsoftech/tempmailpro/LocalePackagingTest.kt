package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** A language only reaches users when its resources are packaged in the APK. */
class LocalePackagingTest {
    private val root = File(".")
    private val gradle = File(root, "build.gradle").readText()
    private val settings = File(root, "src/main/java/com/bhnsoftech/tempmailpro/LocaleSettings.kt").readText()

    private val supported: Set<String> =
        Regex("""val supported = listOf\(([^)]*)\)""")
            .find(settings)!!
            .groupValues[1]
            .let { Regex("\"([a-z]{2})\"").findAll(it).map { match -> match.groupValues[1] }.toSet() }

    @Test
    fun everyOfferedLanguageIsInTheResourceConfiguration() {
        val configured =
            Regex("""resourceConfigurations \+=\s*\[([^\]]*)]""")
                .find(gradle)!!
                .groupValues[1]
                .let { Regex("\"([a-z]{2})\"").findAll(it).map { match -> match.groupValues[1] }.toSet() }
        assertEquals(supported, configured)
    }

    @Test
    fun everyOfferedLanguageHasItsResourceDirectory() {
        supported.forEach { language ->
            val folder = if (language == "en") "values" else "values-$language"
            assertTrue("missing src/main/res/$folder", File(root, "src/main/res/$folder").isDirectory)
        }
    }

    @Test
    fun theUnreadFilterIsTranslatedEverywhere() {
        supported.forEach { language ->
            val folder = if (language == "en") "values" else "values-$language"
            val strings = File(root, "src/main/res/$folder/strings.xml").readText()
            listOf("filter_unread", "no_unread", "no_unread_hint").forEach { key ->
                assertTrue("$folder missing $key", strings.contains("name=\"$key\""))
            }
        }
    }
}
