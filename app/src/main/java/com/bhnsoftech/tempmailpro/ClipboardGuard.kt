package com.bhnsoftech.tempmailpro

import android.content.ClipData
import android.content.ClipDescription
import android.content.ClipboardManager
import android.content.Context
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.PersistableBundle

/**
 * Writes mailbox addresses and one-time codes without leaving them readable forever.
 * Android 13 marks the clip as sensitive so the system avoids showing it in the
 * clipboard preview; every copy is cleared after [CLEAR_AFTER_MS] when it is still ours.
 */
internal object ClipboardGuard {
    const val CLEAR_AFTER_MS = 120_000L

    private val handler = Handler(Looper.getMainLooper())

    fun copy(
        context: Context,
        label: String,
        value: String,
    ) {
        val manager = context.getSystemService(ClipboardManager::class.java) ?: return
        val clip = ClipData.newPlainText(label, value)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            clip.description.extras =
                PersistableBundle().apply { putBoolean(ClipDescription.EXTRA_IS_SENSITIVE, true) }
        }
        manager.setPrimaryClip(clip)
        val app = context.applicationContext
        handler.postDelayed({
            val current = runCatching { manager.primaryClip }.getOrNull()
            val text =
                current
                    ?.takeIf { it.itemCount > 0 }
                    ?.getItemAt(0)
                    ?.coerceToText(app)
                    ?.toString()
            if (text == value) {
                runCatching {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                        manager.clearPrimaryClip()
                    } else {
                        manager.setPrimaryClip(ClipData.newPlainText("", ""))
                    }
                }
            }
        }, CLEAR_AFTER_MS)
    }
}
