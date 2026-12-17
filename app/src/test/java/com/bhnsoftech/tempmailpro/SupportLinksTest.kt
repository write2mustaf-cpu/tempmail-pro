package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** The official contact list is data the app ships, so it is pinned here value by value. */
class SupportLinksTest {
    private val entries = SupportLinks.all()

    @Test
    fun everyGivenValueIsPresentVerbatim() {
        val values = entries.map { it.value }
        assertEquals(
            listOf(
                "مصطفى أبو محمد",
                "mwings740@gmail.com",
                "mstfyrla9@gmail.com",
                "https://t.me/SourceForging",
                "https://t.me/+SiOMr4JAU8thZDFk",
                "https://t.me/+ZXt8aHvs5ok2ZjM0",
                "https://www.facebook.com/share/1DuqpyXuTa/",
                "963793dbb5e910b81683981b2c8fd9f6",
            ),
            values,
        )
    }

    @Test
    fun linksOpenInTheBrowserAndAddressesInTheMailApp() {
        val channel = entries.first { it.value == "https://t.me/SourceForging" }
        assertEquals("android.intent.action.VIEW", SupportLinks.target(channel)?.action)
        assertEquals("https://t.me/SourceForging", SupportLinks.target(channel)?.uri)

        val mail = entries.first { it.value == "mwings740@gmail.com" }
        assertEquals("android.intent.action.SENDTO", SupportLinks.target(mail)?.action)
        assertEquals("mailto:mwings740@gmail.com", SupportLinks.target(mail)?.uri)

        assertNull(SupportLinks.target(entries.first { it.kind == SupportEntry.Kind.TEXT }))
        assertNull(SupportLinks.target(entries.first { it.kind == SupportEntry.Kind.PAYMENT }))
    }

    @Test
    fun thePaymentAddressIsTheGivenOne() {
        assertEquals("963793dbb5e910b81683981b2c8fd9f6", SupportLinks.SHAM_CASH)
        assertTrue(entries.any { it.kind == SupportEntry.Kind.PAYMENT && it.value == SupportLinks.SHAM_CASH })
    }

    @Test
    fun everyEntryHasAnIconAndALabel() {
        assertTrue(entries.all { it.icon.isNotBlank() })
        assertTrue(entries.all { it.labelRes != 0 })
    }

    @Test
    fun theThanksLineAndLabelsExistInEveryLocale() {
        val keys =
            listOf(
                "support_title",
                "support_subtitle",
                "support_thanks",
                "support_name_label",
                "support_email_label",
                "support_email2_label",
                "support_channel_label",
                "support_telegram_label",
                "support_group_label",
                "support_facebook_label",
                "support_sham_cash_label",
                "copied_to_clipboard",
            )
        listOf("values", "values-ar", "values-ru").forEach { folder ->
            val text = File("src/main/res/$folder/strings.xml").readText()
            keys.forEach { key ->
                assertTrue("$folder is missing $key", text.contains("name=\"$key\""))
            }
        }
    }
}
