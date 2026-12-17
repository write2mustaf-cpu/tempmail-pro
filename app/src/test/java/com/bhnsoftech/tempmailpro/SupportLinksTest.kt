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
    fun everyEntryHasAVectorIconAndALabel() {
        assertTrue(entries.all { it.iconRes != 0 })
        assertTrue(entries.all { it.labelRes != 0 })
    }

    @Test
    fun theRowShowsAShortFormWhileTheFullValueIsWhatGetsCopied() {
        assertEquals("t.me/SourceForging", entries.first { it.value == "https://t.me/SourceForging" }.display)
        assertEquals(
            "facebook.com/share/1DuqpyXuTa",
            entries.first { it.value == "https://www.facebook.com/share/1DuqpyXuTa/" }.display,
        )
        assertEquals("mwings740@gmail.com", entries.first { it.value == "mwings740@gmail.com" }.display)
        assertEquals(SupportLinks.SHAM_CASH, entries.first { it.kind == SupportEntry.Kind.PAYMENT }.display)
        assertTrue("no display form keeps a scheme", entries.none { it.display.startsWith("http") })
    }

    @Test
    fun theListIsSplitIntoContactChannelsAndFundingInThatOrder() {
        val sections = SupportLinks.grouped()
        assertEquals(
            listOf(
                SupportEntry.Group.CONTACT,
                SupportEntry.Group.CHANNELS,
                SupportEntry.Group.FUNDING,
            ),
            sections.map { it.group },
        )
        assertEquals(entries.size, sections.sumOf { it.rows.size })
        val contact = sections.first { it.group == SupportEntry.Group.CONTACT }.rows
        assertTrue(contact.all { it.kind == SupportEntry.Kind.EMAIL || it.kind == SupportEntry.Kind.TEXT })
        val channels = sections.first { it.group == SupportEntry.Group.CHANNELS }.rows
        assertTrue(channels.all { it.kind == SupportEntry.Kind.LINK })
        assertEquals(
            listOf(SupportEntry.Kind.PAYMENT),
            sections.first { it.group == SupportEntry.Group.FUNDING }.rows.map { it.kind },
        )
    }

    @Test
    fun everyGroupHasItsOwnHeaderText() {
        assertEquals(
            3,
            SupportEntry.Group.entries
                .map { it.labelRes }
                .distinct()
                .size,
        )
        assertTrue(SupportEntry.Group.entries.all { it.labelRes != 0 })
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
                "support_group_contact",
                "support_group_channels",
                "support_group_funding",
                "updates_status_current",
                "updates_status_available",
                "updates_status_failed",
                "updates_status_unknown",
                "updates_installed_label",
                "updates_version_value",
                "copy_named",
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
