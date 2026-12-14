package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class QuickActionsTest {

    @Test
    fun findsCodeInArabicBody() {
        val body = "مرحبًا،\n\nاستخدم الرمز التالي لإكمال تسجيل الدخول:\n\n482913\n\nالرمز صالح 10 دقائق."
        assertEquals("482913", QuickActions.code(body))
    }

    @Test
    fun findsCodeAtSentenceEnd() {
        assertEquals("7731", QuickActions.code("رمزك هو 7731."))
    }

    @Test
    fun ignoresNumbersEmbeddedInLongerRuns() {
        assertNull(QuickActions.code("رقم الطلب 1234567890 غير صالح"))
        assertNull(QuickActions.code("السعر 12"))
    }

    @Test
    fun returnsFirstCodeWhenSeveralExist() {
        assertEquals("2024", QuickActions.code("2024 ثم 998877"))
    }

    @Test
    fun findsLinkAndTrimsTrailingPunctuation() {
        val body = "أكّد بريدك من (https://example.com/verify?t=abc)."
        assertEquals("https://example.com/verify?t=abc", QuickActions.link(body))
    }

    @Test
    fun ignoresPlainTextWithoutLink() {
        assertNull(QuickActions.link("لا يوجد رابط هنا"))
        assertNull(QuickActions.link("www.example.com بدون بروتوكول"))
    }
}
