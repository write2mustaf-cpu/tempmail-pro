package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Test

class CategoriesTest {
    private fun message(
        subject: String = "",
        intro: String = "",
        senderName: String = "",
        senderAddress: String = "no-reply@example.com",
    ) = MailSummary(
        id = "id",
        senderName = senderName,
        senderAddress = senderAddress,
        subject = subject,
        intro = intro,
        seen = false,
        hasAttachments = false,
        createdAt = 0L,
    )

    @Test
    fun verificationCodesComeFirst() {
        assertEquals(Category.CODE, Categories.of(message(subject = "Your verification code is 123456")))
        assertEquals(Category.CODE, Categories.of(message(subject = "رمز التحقق الخاص بك")))
        assertEquals(Category.CODE, Categories.of(message(intro = "Use the one-time pass to continue")))
    }

    @Test
    fun securityNoticesAreNotCodes() {
        assertEquals(Category.SECURITY, Categories.of(message(subject = "Security alert: new login")))
        assertEquals(Category.SECURITY, Categories.of(message(subject = "تغيير كلمة المرور")))
        assertEquals(Category.SECURITY, Categories.of(message(subject = "Two-factor authentication enabled")))
    }

    @Test
    fun moneyIsRecognisedInBothLanguages() {
        assertEquals(Category.MONEY, Categories.of(message(subject = "Invoice 8841 is ready")))
        assertEquals(Category.MONEY, Categories.of(message(subject = "فاتورة شهر ديسمبر")))
        assertEquals(Category.MONEY, Categories.of(message(subject = "Your receipt from the store")))
    }

    @Test
    fun socialMailIsRecognisedByDomainOrName() {
        assertEquals(Category.SOCIAL, Categories.of(message(senderAddress = "notice@facebook.com")))
        assertEquals(Category.SOCIAL, Categories.of(message(subject = "لديك إشعار جديد", senderName = "تويتر")))
    }

    @Test
    fun promotionsAreLastBeforeOther() {
        assertEquals(Category.PROMOTION, Categories.of(message(subject = "Big sale: 50% discount")))
        assertEquals(Category.PROMOTION, Categories.of(message(subject = "عرض خاص لفترة محدودة")))
        assertEquals(Category.OTHER, Categories.of(message(subject = "See you tomorrow")))
    }

    @Test
    fun theMostActionableBucketWins() {
        // A social sender that sends a code is a code: the user needs the digits, not the network.
        val fromFacebook = message(subject = "Your verification code", senderAddress = "security@facebook.com")
        assertEquals(Category.CODE, Categories.of(fromFacebook))
        // A password reset that mentions a discount stays a security notice.
        val reset = message(subject = "Reset your password", intro = "Enjoy 10% discount next time")
        assertEquals(Category.SECURITY, Categories.of(reset))
    }

    @Test
    fun matchingIgnoresCaseAndAccentsOfTheHaystack() {
        assertEquals(Category.CODE, Categories.of(message(subject = "YOUR OTP IS 90210")))
        assertEquals(Category.MONEY, Categories.of(message(intro = "PAYMENT RECEIVED")))
    }

    @Test
    fun anEmptyMessageIsSimplyOther() {
        assertEquals(Category.OTHER, Categories.of(message()))
    }

    @Test
    fun countsCoverEveryBucketInDeclarationOrder() {
        val counts =
            Categories.counts(
                listOf(
                    message(subject = "Your verification code"),
                    message(subject = "فاتورة"),
                    message(subject = "نراك غدًا"),
                ),
            )
        assertEquals(Category.entries, counts.keys.toList())
        assertEquals(1, counts[Category.CODE])
        assertEquals(1, counts[Category.MONEY])
        assertEquals(1, counts[Category.OTHER])
        assertEquals(0, counts[Category.SECURITY])
    }

    @Test
    fun filteringKeepsOnlyTheChosenBucket() {
        val messages =
            listOf(
                message(subject = "Your verification code"),
                message(subject = "Invoice 12"),
                message(subject = "Hello"),
            )
        assertEquals(1, Categories.filter(messages, Category.CODE).size)
        assertEquals("Invoice 12", Categories.filter(messages, Category.MONEY).single().subject)
        assertEquals(messages, Categories.filter(messages, null))
    }

    @Test
    fun everyCategoryHasItsOwnLabelAndColour() {
        val labels = Category.entries.map { it.labelRes }
        val colours = Category.entries.map { it.colorRes }
        assertEquals(Category.entries.size, labels.distinct().size)
        assertEquals(Category.entries.size, colours.distinct().size)
    }
}
