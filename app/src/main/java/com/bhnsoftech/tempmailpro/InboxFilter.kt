package com.bhnsoftech.tempmailpro

/**
 * One place for the inbox's category, unread and text filters, so the chip row and the search field
 * can never disagree about what is visible.
 */
internal object InboxFilter {
    fun scope(
        messages: List<MailSummary>,
        category: Category?,
        unreadOnly: Boolean,
    ): List<MailSummary> {
        val unread = if (unreadOnly) messages.filter { !it.seen } else messages
        return Categories.filter(unread, category)
    }

    fun apply(
        messages: List<MailSummary>,
        category: Category?,
        unreadOnly: Boolean,
        query: String,
        categoriesEnabled: Boolean,
        categoryLabel: (Category) -> String = { "" },
    ): List<MailSummary> {
        val scoped = scope(messages, category, unreadOnly)
        if (query.isBlank()) return scoped
        return scoped.filter { matches(it, query, categoriesEnabled, categoryLabel) }
    }

    fun matches(
        message: MailSummary,
        query: String,
        categoriesEnabled: Boolean,
        categoryLabel: (Category) -> String = { "" },
    ): Boolean {
        val code = MessageInsights.code(message.subject, message.intro)
        return message.subject.contains(query, true) ||
            message.senderName.contains(query, true) ||
            message.senderAddress.contains(query, true) ||
            message.intro.contains(query, true) ||
            (code != null && code.contains(query, true)) ||
            (categoriesEnabled && categoryLabel(Categories.of(message)).contains(query, true))
    }
}
