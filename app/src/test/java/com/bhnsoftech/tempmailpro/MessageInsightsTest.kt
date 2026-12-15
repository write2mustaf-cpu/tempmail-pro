package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class MessageInsightsTest {
    @Test
    fun prefersTheCodeNextToAKeyword() {
        val body = "Your order 1234 shipped. Appteka verification code: 482913"

        assertEquals("482913", MessageInsights.code("", body))
    }

    @Test
    fun findsTheArabicCodeAfterTheKeyword() {
        val body = "مرحبًا،\n\nرمز التحقق الخاص بك هو 90210. صالح لمدة 10 دقائق."

        assertEquals("90210", MessageInsights.code("", body))
    }

    @Test
    fun fallsBackToTheFirstCodeWhenNoKeywordExists() {
        assertEquals("2024", MessageInsights.code("", "2024 ثم 998877"))
    }

    @Test
    fun returnsNullWithoutDigits() {
        assertNull(MessageInsights.code("", "no numbers here"))
    }

    @Test
    fun readsEnglishValidity() {
        assertEquals(10, MessageInsights.validityMinutes("This code expires in 10 minutes."))
        assertEquals(5, MessageInsights.validityMinutes("Valid for 5 min"))
        assertEquals(60, MessageInsights.validityMinutes("The code is valid for 1 hour"))
    }

    @Test
    fun readsArabicValidity() {
        assertEquals(10, MessageInsights.validityMinutes("الرمز صالح لمدة 10 دقائق."))
        assertEquals(5, MessageInsights.validityMinutes("ينتهي بعد 5 دقائق"))
    }

    @Test
    fun ignoresSentencesWithoutAWindow() {
        assertNull(MessageInsights.validityMinutes("Your code is 482913"))
    }

    @Test
    fun masksLinksAddressesAndTheCodeThenRestoresThem() {
        val body = "Visit https://example.com/verify?t=1 or mail help@appteka.com, code 482913."
        val masked = MessageInsights.mask(body, "482913")

        assertFalse(masked.text.contains("https://"))
        assertFalse(masked.text.contains("help@appteka.com"))
        assertFalse(masked.text.contains("482913"))
        assertEquals(body, MessageInsights.unmask(masked.text, masked.values))
    }

    @Test
    fun unmaskToleratesSpacesAddedByTheTranslator() {
        val masked = MessageInsights.mask("code 482913 at https://x.dev/a", "482913")
        val spaced = masked.text.replace("[[", "[ [").replace("]]", "] ]")

        assertEquals("code 482913 at https://x.dev/a", MessageInsights.unmask(spaced, masked.values))
    }

    @Test
    fun unmaskFailsWhenATokenWasDropped() {
        val masked = MessageInsights.mask("see https://x.dev/a", null)

        assertNull(MessageInsights.unmask("see", masked.values))
    }

    @Test
    fun measuresArabicShare() {
        assertEquals(1.0, MessageInsights.arabicRatio("مرحبا بالعالم"), 0.001)
        assertEquals(0.0, MessageInsights.arabicRatio("hello world"), 0.001)
        assertTrue(MessageInsights.arabicRatio("مرحبا hello") in 0.4..0.6)
        assertEquals(0.0, MessageInsights.arabicRatio("12345"), 0.001)
    }

    @Test
    fun knowsWhichLanguagesRunRightToLeft() {
        assertTrue(MessageInsights.isRtl("ar"))
        assertTrue(MessageInsights.isRtl("ar-SA"))
        assertTrue(MessageInsights.isRtl("fa"))
        assertFalse(MessageInsights.isRtl("en"))
        assertFalse(MessageInsights.isRtl("tr"))
    }

    @Test
    fun isolatesAddressesForBidi() {
        val isolated = MessageInsights.isolate("a@b.com")

        assertEquals("\u2066a@b.com\u2069", isolated)
    }

    @Test
    fun formatsTheCountdown() {
        assertEquals("00:09", MessageInsights.clock(9_400))
        assertEquals("04:32", MessageInsights.clock(272_000))
        assertEquals("1:01:01", MessageInsights.clock(3_661_000))
        assertEquals("00:00", MessageInsights.clock(-5_000))
    }
}
