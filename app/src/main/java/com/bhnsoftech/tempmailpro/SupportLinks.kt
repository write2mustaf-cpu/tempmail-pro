package com.bhnsoftech.tempmailpro

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import androidx.core.net.toUri

/**
 * The official ways to reach the project, kept in one list so the update dialog and the settings section can never
 * drift apart. Values are the real ones: only the labels are translated.
 */
internal data class SupportEntry(
    val icon: String,
    val labelRes: Int,
    val value: String,
    val kind: Kind,
) {
    enum class Kind { TEXT, EMAIL, LINK, PAYMENT }
}

internal object SupportLinks {
    const val SHAM_CASH = "963793dbb5e910b81683981b2c8fd9f6"

    fun all(): List<SupportEntry> =
        listOf(
            SupportEntry("👤", R.string.support_name_label, "مصطفى أبو محمد", SupportEntry.Kind.TEXT),
            SupportEntry("📧", R.string.support_email_label, "mwings740@gmail.com", SupportEntry.Kind.EMAIL),
            SupportEntry("📨", R.string.support_email2_label, "mstfyrla9@gmail.com", SupportEntry.Kind.EMAIL),
            SupportEntry(
                "📢",
                R.string.support_channel_label,
                "https://t.me/SourceForging",
                SupportEntry.Kind.LINK,
            ),
            SupportEntry(
                "📣",
                R.string.support_telegram_label,
                "https://t.me/+SiOMr4JAU8thZDFk",
                SupportEntry.Kind.LINK,
            ),
            SupportEntry(
                "👥",
                R.string.support_group_label,
                "https://t.me/+ZXt8aHvs5ok2ZjM0",
                SupportEntry.Kind.LINK,
            ),
            SupportEntry(
                "📘",
                R.string.support_facebook_label,
                "https://www.facebook.com/share/1DuqpyXuTa/",
                SupportEntry.Kind.LINK,
            ),
            SupportEntry("💳", R.string.support_sham_cash_label, SHAM_CASH, SupportEntry.Kind.PAYMENT),
        )

    /** Where a card leads, kept free of Android types so the mapping stays unit-testable. */
    data class Target(
        val action: String,
        val uri: String,
    )

    fun target(entry: SupportEntry): Target? =
        when (entry.kind) {
            SupportEntry.Kind.LINK -> Target(Intent.ACTION_VIEW, entry.value)
            SupportEntry.Kind.EMAIL -> Target(Intent.ACTION_SENDTO, "mailto:" + entry.value)
            else -> null
        }

    /** Tapping a card opens it: a browser for links, the mail app for addresses. Text values only copy. */
    fun openIntent(entry: SupportEntry): Intent? = target(entry)?.let { Intent(it.action, it.uri.toUri()) }

    fun copy(
        context: Context,
        entry: SupportEntry,
    ) {
        val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        clipboard.setPrimaryClip(ClipData.newPlainText(context.getString(entry.labelRes), entry.value))
    }
}
