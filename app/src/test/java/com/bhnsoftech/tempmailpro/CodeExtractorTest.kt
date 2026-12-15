package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class CodeExtractorTest {
    @Test
    fun findsTheCodeAfterAnEnglishKeyword() {
        assertEquals("482913", CodeExtractor.extractCode("Your verification code", "Use 482913 to sign in."))
        assertEquals("482913", CodeExtractor.extractCode("", "Verification code: 482913"))
    }

    @Test
    fun findsTheCodeBeforeTheKeyword() {
        assertEquals("778812", CodeExtractor.extractCode("", "Enter 778812 to verify your login."))
    }

    @Test
    fun readsArabicIndicDigits() {
        assertEquals("482913", CodeExtractor.extractCode("رمز التحقق", "استخدم الرمز ٤٨٢٩١٣ لإكمال الدخول"))
        assertEquals("482913", CodeExtractor.extractCode("", "كود الدخول: ۴۸۲۹۱۳"))
    }

    @Test
    fun joinsCodesSplitByASeparator() {
        assertEquals("123456", CodeExtractor.extractCode("", "Your code is 123-456"))
        assertEquals("12345678", CodeExtractor.extractCode("", "OTP: 1234 5678"))
    }

    @Test
    fun ignoresNumbersInsideLinksAndAddresses() {
        val body =
            "Confirm at https://example.com/verify/48291312 or write to help4829@example.com. " +
                "Your verification code is 55120."

        assertEquals("55120", CodeExtractor.extractCode("", body))
    }

    @Test
    fun ignoresPhoneNumbers() {
        val body = "Call +1 (415) 555-0132 if needed. Your code: 908172."

        assertEquals("908172", CodeExtractor.extractCode("", body))
    }

    @Test
    fun prefersTheRealCodeOverAYear() {
        val body = "Invoice from 2024. Your verification code is 661209."

        assertEquals("661209", CodeExtractor.extractCode("", body))
    }

    @Test
    fun returnsNullWithoutAKeyword() {
        assertNull(CodeExtractor.extractCode("Order 1234 shipped", "Tracking 998877"))
        assertNull(CodeExtractor.extractCode("", "Your subscription renews in 2025"))
        assertNull(CodeExtractor.extractCode("", "No digits here"))
    }

    @Test
    fun ignoresADistantNumber() {
        val body =
            "Your verification is pending. " +
                "Unrelated footer text that goes on and on for a while, then 445566 finally."

        assertNull(CodeExtractor.extractCode("", body))
    }

    @Test
    fun picksTheCandidateClosestToTheKeyword() {
        val body = "Order 1234 was placed. Your verification code is 90210."

        assertEquals("90210", CodeExtractor.extractCode("", body))
    }

    @Test
    fun keepsAKeywordYearAsTheCode() {
        assertEquals("2024", CodeExtractor.extractCode("", "Your code is 2024"))
    }

    @Test
    fun rejectsRunsOutsideTheLengthRange() {
        assertNull(CodeExtractor.extractCode("", "code 123"))
        assertNull(CodeExtractor.extractCode("", "code 1234567890"))
    }

    @Test
    fun normalizesDigitsWithoutTouchingTheRest() {
        assertEquals("code 123 and 456", CodeExtractor.normalizeDigits("code ١٢٣ and ۴۵۶"))
    }
}
