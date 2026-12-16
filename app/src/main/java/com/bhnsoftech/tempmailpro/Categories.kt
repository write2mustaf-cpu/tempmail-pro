package com.bhnsoftech.tempmailpro

import java.util.Locale

/**
 * Local, ordered keyword rules: the first bucket that matches wins, so a Facebook "verification code" is a
 * code and not a social notice. Nothing leaves the device and no model is involved.
 */
enum class Category(
    val labelRes: Int,
    val colorRes: Int,
) {
    CODE(R.string.category_code, R.color.category_code),
    SECURITY(R.string.category_security, R.color.category_security),
    MONEY(R.string.category_money, R.color.category_money),
    SOCIAL(R.string.category_social, R.color.category_social),
    PROMOTION(R.string.category_promotion, R.color.category_promotion),
    OTHER(R.string.category_other, R.color.category_other),
}

object Categories {
    private val RULES =
        listOf(
            Category.CODE to
                listOf(
                    "verification code",
                    "one-time",
                    "one time pass",
                    "otp",
                    "your code",
                    "code:",
                    "رمز التحقق",
                    "رمز الدخول",
                    "رمز التأكيد",
                    "كود التحقق",
                    "تأكيد الحساب",
                    "код подтверждения",
                ),
            Category.SECURITY to
                listOf(
                    "password",
                    "sign-in",
                    "sign in attempt",
                    "new login",
                    "security alert",
                    "two-factor",
                    "كلمة المرور",
                    "تسجيل الدخول",
                    "تنبيه أمني",
                    "التحقق بخطوتين",
                    "пароль",
                ),
            Category.MONEY to
                listOf(
                    "invoice",
                    "receipt",
                    "payment",
                    "order",
                    "refund",
                    "billing",
                    "فاتورة",
                    "إيصال",
                    "دفع",
                    "طلبك",
                    "استرداد",
                    "счёт",
                    "заказ",
                ),
            Category.SOCIAL to
                listOf(
                    "facebook",
                    "instagram",
                    "twitter",
                    "x.com",
                    "linkedin",
                    "tiktok",
                    "snapchat",
                    "فيسبوك",
                    "انستقرام",
                    "تويتر",
                    "لينكدإن",
                ),
            Category.PROMOTION to
                listOf(
                    "sale",
                    "offer",
                    "discount",
                    "newsletter",
                    "unsubscribe",
                    "خصم",
                    "عرض خاص",
                    "تخفيض",
                    "النشرة",
                    "акция",
                ),
        )

    /** How many messages land in each bucket, in the order the buckets are declared. */
    fun counts(messages: List<MailSummary>): Map<Category, Int> {
        val tally = messages.groupingBy { of(it) }.eachCount()
        return Category.entries.associateWith { tally[it] ?: 0 }
    }

    fun filter(
        messages: List<MailSummary>,
        category: Category?,
    ): List<MailSummary> = if (category == null) messages else messages.filter { of(it) == category }

    fun of(message: MailSummary): Category {
        val haystack =
            listOf(message.subject, message.intro, message.senderName, message.senderAddress)
                .joinToString(" ")
                .lowercase(Locale.ROOT)
        return RULES.firstOrNull { (_, keywords) -> keywords.any { haystack.contains(it) } }?.first
            ?: Category.OTHER
    }
}
