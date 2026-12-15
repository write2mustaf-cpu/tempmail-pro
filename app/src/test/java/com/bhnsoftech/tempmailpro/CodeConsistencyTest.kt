package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/**
 * The inbox chip and the message screen must name the same code. The chip reads subject plus intro,
 * the screen reads subject plus the whole body, so both go through the same strict pass first.
 */
class CodeConsistencyTest {
    private data class Mail(
        val subject: String,
        val intro: String,
        val body: String,
    )

    private val mails =
        listOf(
            Mail(
                "رمز التحقق الخاص بك",
                "استخدم الرمز 482913 لإكمال الدخول.",
                "مرحبًا،\n\nاستخدم الرمز 482913 لإكمال الدخول.\n\nفريق GitHub",
            ),
            Mail(
                "Your verification code",
                "Use 771204 to sign in.",
                "Use 771204 to sign in.\n\nIf this was not you, ignore this mail.",
            ),
            Mail(
                "Confirm your email",
                "Your code is 5599.",
                "Confirm your address with 5599. The link expires in 15 minutes.",
            ),
            Mail(
                "Order #8844221 shipped",
                "Tracking number 4411.",
                "Your order 8844221 shipped today. Verification code: 665544.",
            ),
            Mail(
                "تأكيد الحساب",
                "الكود 123456 صالح لمدة 10 دقائق.",
                "أهلًا بك، الكود 123456 صالح لمدة 10 دقائق.",
            ),
            Mail(
                "Bank login attempt",
                "Do not share your OTP with anyone.",
                "Login attempt from Riyadh on 2026-12-12. Your OTP is 908172.",
            ),
            Mail(
                "Newsletter",
                "Top stories of the week.",
                "Read the five stories everyone is talking about.",
            ),
        )

    @Test
    fun theChipAndTheMessageScreenNameTheSameCode() {
        mails.forEach { mail ->
            val chip = CodeExtractor.extractCode(mail.subject, mail.intro) ?: return@forEach
            assertEquals(
                "inbox chip and message screen disagree for ${mail.subject}",
                chip,
                MessageInsights.code(mail.subject, mail.body),
            )
        }
    }

    @Test
    fun theChipAppearsForTheMailsThatCarryACode() {
        val withCode = mails.filter { CodeExtractor.extractCode(it.subject, it.intro) != null }
        assertEquals(4, withCode.size)
        // an order number next to no verification wording never earns a chip in the list
        assertNull(CodeExtractor.extractCode("Order #8844221 shipped", "Tracking number 4411."))
    }
}
