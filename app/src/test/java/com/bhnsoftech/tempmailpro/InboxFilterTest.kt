package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class InboxFilterTest {
    private fun message(
        id: String,
        subject: String,
        intro: String,
        seen: Boolean,
        sender: String = "GitHub <noreply@github.com>",
    ) = MailSummary(
        id = id,
        senderName = sender.substringBefore(" <"),
        senderAddress = sender.substringAfter("<").substringBefore(">"),
        subject = subject,
        intro = intro,
        seen = seen,
        hasAttachments = false,
        createdAt = 1_700_000_000_000,
    )

    private val messages =
        listOf(
            message("1", "Your GitHub verification code", "Use 482913 to sign in.", seen = false),
            message("2", "Spotify receipt", "Your payment was received.", seen = true, sender = "Spotify <no-reply@spotify.com>"),
            message("3", "Welcome", "A security alert for your account.", seen = false),
        )

    @Test
    fun unreadOnlyKeepsUnreadMessages() {
        val result = InboxFilter.scope(messages, category = null, unreadOnly = true)
        assertEquals(listOf("1", "3"), result.map { it.id })
    }

    @Test
    fun categoryAndUnreadCanBeCombined() {
        val result = InboxFilter.scope(messages, category = Category.SECURITY, unreadOnly = true)
        assertEquals(listOf("3"), result.map { it.id })
    }

    @Test
    fun searchFindsAVerificationCodeInsideThePreview() {
        val result = InboxFilter.apply(messages, category = null, unreadOnly = false, query = "482913", categoriesEnabled = false)
        assertEquals(listOf("1"), result.map { it.id })
    }

    @Test
    fun searchStillMatchesSenderAndSubject() {
        assertEquals(listOf("2"), InboxFilter.apply(messages, null, false, "spotify", false).map { it.id })
        assertEquals(listOf("3"), InboxFilter.apply(messages, null, false, "security", false).map { it.id })
    }

    @Test
    fun searchMatchesATranslatedCategoryOnlyWhenCategoriesAreOn() {
        val labels = { category: Category ->
            if (category == Category.SECURITY) "أمان" else "أخرى"
        }
        assertTrue(InboxFilter.apply(messages, null, false, "أمان", true, labels).isNotEmpty())
        assertTrue(InboxFilter.apply(messages, null, false, "أمان", false, labels).isEmpty())
    }

    @Test
    fun aBlankQueryKeepsTheScopeAndAnUnknownQueryEmptiesIt() {
        assertEquals(3, InboxFilter.apply(messages, null, false, "  ", false).size)
        assertTrue(InboxFilter.apply(messages, null, false, "no-such-mail", false).isEmpty())
    }

    @Test
    fun aNonCodeNumberIsNotSearchableAsACode() {
        assertFalse(InboxFilter.matches(messages[1], "482913", categoriesEnabled = false))
    }
}
