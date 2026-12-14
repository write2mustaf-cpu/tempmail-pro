package com.bhnsoftech.tempmailpro

/** Pulls the two things people actually need out of a message body: a verification code and a link. */
internal object QuickActions {

    private val CODE = Regex("""(?<!\d)\d{4,8}(?!\d)""")
    private val LINK = Regex("""https?://[^\s<>"]+""")
    private const val TRAILING = ".,)]}>\"'"

    fun code(text: String): String? = CODE.find(text)?.value

    fun link(text: String): String? =
        LINK.find(text)?.value?.trimEnd(*TRAILING.toCharArray())
}
