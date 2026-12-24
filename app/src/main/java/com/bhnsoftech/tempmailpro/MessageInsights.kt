package com.bhnsoftech.tempmailpro

/**
 * Text analysis behind the message screen: which digits are the verification code, how long it stays
 * valid, which spans must survive translation untouched, and which way the text runs.
 */
internal object MessageInsights {
    private val CODE = Regex("""(?<!\d)\d{4,8}(?!\d)""")
    private val KEYWORDS =
        listOf("code", "verification", "verify", "otp", "passcode", "pin", "رمز", "كود", "تحقق")
    private const val CONTEXT = 48

    /**
     * Same strict pass as the inbox chip, so both screens name the same code, then a loose fallback so
     * a code card can still appear for messages that phrase things oddly.
     */
    fun code(
        subject: String,
        body: String,
    ): String? = CodeExtractor.extractCode(subject, body) ?: looseCode(body)

    private fun looseCode(text: String): String? {
        val candidates = CODE.findAll(text).toList()
        if (candidates.isEmpty()) return null
        val lower = text.lowercase()
        val keywords =
            KEYWORDS.flatMap { word ->
                Regex(Regex.escape(word)).findAll(lower).map { it.range }
            }
        if (keywords.isEmpty()) return candidates.first().value

        fun distance(match: IntRange): Int =
            keywords.minOf { span ->
                when {
                    span.last < match.first -> match.first - span.last
                    span.first > match.last -> span.first - match.last
                    else -> 0
                }
            }

        val ranked = candidates.map { it to distance(it.range) }.sortedBy { it.second }
        val best = ranked.first()
        return if (best.second <= CONTEXT) best.first.value else candidates.first().value
    }

    private val VALIDITY =
        listOf(
            Regex(
                """(?i)\b(?:valid|expires?|expiry|expire)\b[^\d]{0,24}?(\d{1,3})\s*""" +
                    """(second|sec|minute|min|hour|hr)s?""",
            ),
            Regex(
                """(?i)\b(\d{1,3})\s*(second|sec|minute|min|hour|hr)s?\b[^\d]{0,24}?""" +
                    """(?:valid|expires?|expiry|left|remaining)""",
            ),
            Regex(
                """(?:صالح|صالحة|صلاحية|ينتهي|تنتهي|متبقٍ|متبقي)[^\d]{0,24}?(\d{1,3})\s*""" +
                    """(ثانية|ثوان|دقيقة|دقائق|ساعة|ساعات)""",
            ),
            Regex(
                """(\d{1,3})\s*(ثانية|ثوان|دقيقة|دقائق|ساعة|ساعات)[^\d]{0,24}?""" +
                    """(?:صالح|صالحة|صلاحية|ينتهي|تنتهي)""",
            ),
        )

    fun validityMinutes(text: String): Int? {
        for (pattern in VALIDITY) {
            val match = pattern.find(text) ?: continue
            val amount = match.groupValues[1].toIntOrNull() ?: continue
            val unit = match.groupValues[2].lowercase()
            return when {
                unit.startsWith("hour") || unit.startsWith("hr") || unit.startsWith("ساعة") -> amount * 60
                unit.startsWith("second") ||
                    unit.startsWith("sec") ||
                    unit.startsWith("ثانية") ||
                    unit.startsWith("ثوان") -> (amount / 60).coerceAtLeast(1)
                else -> amount
            }
        }
        return null
    }

    data class Masked(
        val text: String,
        val values: List<String>,
    )

    private val URL = Regex("""https?://\S+""")
    private val EMAIL = Regex("""[\w.+-]+@[\w-]+\.[\w.-]+""")

    /** Hides links, addresses and the code behind tokens so a translator cannot rewrite them. */
    fun mask(
        text: String,
        code: String?,
    ): Masked {
        val values = mutableListOf<String>()

        fun hide(
            source: String,
            pattern: Regex,
        ): String =
            pattern.replace(source) { match ->
                values += match.value
                "[[${values.lastIndex}]]"
            }

        var masked = hide(text, URL)
        masked = hide(masked, EMAIL)
        if (!code.isNullOrBlank() && masked.contains(code)) {
            values += code
            masked = masked.replace(code, "[[${values.lastIndex}]]")
        }
        return Masked(masked, values)
    }

    /** Returns null when the translator dropped a token, so the caller keeps the original text. */
    fun unmask(
        text: String,
        values: List<String>,
    ): String? {
        val restoredIndexes = mutableSetOf<Int>()
        val restored =
            Regex("""\[\s*\[\s*(\d+)\s*\]\s*\]""").replace(text) { match ->
                val index = match.groupValues[1].toIntOrNull()
                if (index != null && index in values.indices) {
                    restoredIndexes += index
                    values[index]
                } else {
                    match.value
                }
            }
        return if (restoredIndexes.size == values.size) restored else null
    }

    private val ARABIC = Regex("""[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]""")
    private val LETTER = Regex("""\p{L}""")

    fun arabicRatio(text: String): Double {
        val letters = LETTER.findAll(text).count()
        if (letters == 0) return 0.0
        return ARABIC.findAll(text).count().toDouble() / letters
    }

    fun isRtl(languageTag: String): Boolean {
        val language = languageTag.substringBefore('-').lowercase()
        return language in setOf("ar", "he", "fa", "ur", "ps", "sd", "ug", "yi")
    }

    /** Bidi isolation keeps an address from flipping the punctuation around it. */
    fun isolate(text: String): String = "\u2066$text\u2069"

    /** Languages the on-device model can translate into; the first one is the fallback. */
    val TRANSLATION_TARGETS = listOf("ar", "en", "tr", "fr", "es", "de", "ru", "zh", "ja", "hi")

    fun clock(remainingMs: Long): String {
        val total = (remainingMs.coerceAtLeast(0) / 1000).toInt()
        val hours = total / 3600
        val minutes = (total % 3600) / 60
        val seconds = total % 60
        return if (hours > 0) {
            "%d:%02d:%02d".format(hours, minutes, seconds)
        } else {
            "%02d:%02d".format(minutes, seconds)
        }
    }
}
