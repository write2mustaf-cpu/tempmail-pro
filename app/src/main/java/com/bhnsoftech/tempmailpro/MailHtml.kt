package com.bhnsoftech.tempmailpro

import androidx.core.text.HtmlCompat

/**
 * Android's HTML parser keeps the *text* of `<style>`, `<script>` and `<head>` and renders it, which is
 * why some mail arrived showing its own CSS before the message. Those blocks carry nothing a reader
 * needs, so they are removed before parsing and the inline styles are left to do the work.
 */
internal object MailHtml {
    private val COMMENT = Regex("""(?s)<!--.*?-->""")
    private val BLOCK = Regex("""(?is)<(style|script|head|title)\b[^>]*>.*?</\1\s*>""")
    private val UNCLOSED_TAIL = Regex("""(?is)<(style|script|head|title)\b[^>]*>[^<]*$""")
    private val STRAY_TAG = Regex("""(?is)</?(style|script|head|title|meta|link)\b[^>]*>""")

    fun clean(html: String): String =
        html
            .replace(COMMENT, " ")
            .replace(BLOCK, " ")
            .replace(UNCLOSED_TAIL, " ")
            .replace(STRAY_TAG, " ")
            .trim()

    fun toSpanned(html: String): CharSequence = HtmlCompat.fromHtml(clean(html), HtmlCompat.FROM_HTML_MODE_COMPACT)

    fun toPlainText(html: String): String = toSpanned(html).toString()
}
