package com.bhnsoftech.tempmailpro

/**
 * Finds the verification code inside a message. Strict on purpose: a number only counts when a
 * verification keyword sits right next to it, so the inbox never offers to copy an order number or a
 * year. Links, addresses and phone numbers are removed before the search so their digits can't win.
 */
internal object CodeExtractor {
    private const val MIN_LEN = 4
    private const val MAX_LEN = 8

    /** How many characters may separate a keyword from the digits and still count as "next to it". */
    private const val WINDOW = 24

    private const val DIGITS = "0-9\u0660-\u0669\u06F0-\u06F9"

    private val KEYWORDS =
        listOf(
            "verification code",
            "verify code",
            "security code",
            "one-time code",
            "one time code",
            "code",
            "verify",
            "verification",
            "otp",
            "pin",
            "passcode",
            "رمز",
            "كود",
            "تحقق",
            "التحقق",
            "تأكيد",
            "التأكيد",
        )

    private val URL = Regex("""(?i)(?:https?://|www\.)\S+""")
    private val EMAIL = Regex("""[\w.+-]+@[\w-]+\.[\w.-]+""")

    /** Nine digits or more, with the separators phone numbers use, e.g. +1 (415) 555-0132. */
    private val PHONE = Regex("""(?:\+|00)?[$DIGITS](?:[\s\-().]*[$DIGITS]){8,}""")

    private val PLAIN = Regex("""(?<![$DIGITS])[$DIGITS]{$MIN_LEN,$MAX_LEN}(?![$DIGITS])""")
    private val GROUPED = Regex("""(?<![$DIGITS])[$DIGITS]{3,4}[\s\-–][$DIGITS]{3,5}(?![$DIGITS])""")

    private val ARABIC_INDIC = '\u0660'..'\u0669'
    private val EXTENDED_ARABIC_INDIC = '\u06F0'..'\u06F9'

    fun normalizeDigits(text: String): String =
        buildString(text.length) {
            text.forEach { char ->
                append(
                    when (char) {
                        in ARABIC_INDIC -> '0' + (char - '\u0660')
                        in EXTENDED_ARABIC_INDIC -> '0' + (char - '\u06F0')
                        else -> char
                    },
                )
            }
        }

    fun extractCode(
        subject: String,
        body: String,
    ): String? {
        val text = normalizeDigits("$subject\n$body")
        if (text.isBlank()) return null
        val searchable = maskNoise(text)
        val keywords = keywordRanges(searchable)
        if (keywords.isEmpty()) return null

        val found =
            (PLAIN.findAll(searchable) + GROUPED.findAll(searchable))
                .map { it.range to it.value.filter { char -> char.isDigit() } }
                .filter { (_, digits) -> digits.length in MIN_LEN..MAX_LEN }
                .toList()
        // "1234 5678" also matches two plain runs; the wider grouped match has to win.
        val candidates =
            found.filter { (range, _) ->
                found.none { other ->
                    other.first != range &&
                        other.first.first <= range.first &&
                        other.first.last >= range.last
                }
            }
        if (candidates.isEmpty()) return null

        val scored =
            candidates.map { (range, digits) ->
                Scored(digits, distance(range, keywords), looksLikeYear(digits))
            }

        // A year is only a code when it is the only thing next to a keyword; otherwise it loses.
        val inWindow = scored.filter { it.distance <= WINDOW }
        if (inWindow.isEmpty()) return null
        val preferred = inWindow.filter { !it.year }.ifEmpty { inWindow }
        return preferred.minWith(compareBy<Scored>({ it.distance }, { -it.digits.length })).digits
    }

    private data class Scored(
        val digits: String,
        val distance: Int,
        val year: Boolean,
    )

    private fun looksLikeYear(digits: String): Boolean = digits.length == 4 && digits.toInt() in 1900..2099

    private fun maskNoise(text: String): String {
        fun blank(
            source: String,
            pattern: Regex,
        ) = pattern.replace(source) { match -> " ".repeat(match.value.length) }

        var masked = blank(text, URL)
        masked = blank(masked, EMAIL)
        masked = blank(masked, PHONE)
        return masked
    }

    private fun keywordRanges(text: String): List<IntRange> {
        val lower = text.lowercase()
        return KEYWORDS.flatMap { word ->
            Regex(Regex.escape(word)).findAll(lower).map { it.range }
        }
    }

    private fun distance(
        match: IntRange,
        keywords: List<IntRange>,
    ): Int =
        keywords.minOf { span ->
            when {
                span.last < match.first -> match.first - span.last - 1
                span.first > match.last -> span.first - match.last - 1
                else -> 0
            }
        }
}
