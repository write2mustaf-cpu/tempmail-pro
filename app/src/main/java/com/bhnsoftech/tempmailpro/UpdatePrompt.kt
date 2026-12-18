package com.bhnsoftech.tempmailpro

import android.app.Activity
import android.content.Intent
import android.text.method.ScrollingMovementMethod
import android.view.LayoutInflater
import android.view.View
import android.view.animation.DecelerateInterpolator
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.core.net.toUri
import com.google.android.material.dialog.MaterialAlertDialogBuilder

/**
 * The one place an update is announced. "Update now" opens the release page in the browser — the app never downloads
 * or installs anything itself — and every other way out of the dialog postpones that version for a day.
 */
internal class UpdatePrompt(
    private val activity: Activity,
    private val release: UpdateRelease,
    private val onLater: () -> Unit,
) {
    private var dialog: AlertDialog? = null
    private var answered = false

    val isShowing: Boolean get() = dialog?.isShowing == true

    fun show() {
        val view = LayoutInflater.from(activity).inflate(R.layout.dialog_update, null)
        view.findViewById<TextView>(R.id.updateCurrent).text = BuildConfig.VERSION_NAME
        view.findViewById<TextView>(R.id.updateNew).text = release.version
        // The chevron is drawn for left-to-right; a mirrored row needs it turned around. The activity's resolved
        // configuration is the only direction that is already known before the dialog is attached.
        if (activity.resources.configuration.layoutDirection == View.LAYOUT_DIRECTION_RTL) {
            view.findViewById<View>(R.id.updateArrow).rotation = 180f
        }

        val notes = view.findViewById<TextView>(R.id.updateNotes)
        if (release.notes.isBlank()) {
            notes.visibility = View.GONE
            view.findViewById<View>(R.id.updateNotesTitle).visibility = View.GONE
        } else {
            notes.text = release.notes
            notes.movementMethod = ScrollingMovementMethod()
        }

        view.findViewById<View>(R.id.updateNow).setOnClickListener { openPage() }
        view.findViewById<View>(R.id.updateLater).setOnClickListener { later() }

        dialog =
            MaterialAlertDialogBuilder(activity, R.style.ThemeOverlay_TempMailPro_Dialog)
                .setView(view)
                .create()
        dialog?.setOnCancelListener { later() }
        dialog?.show()
        fadeIn(view)
    }

    private fun fadeIn(view: View) {
        view.alpha = 0f
        view.scaleX = START_SCALE
        view.scaleY = START_SCALE
        view
            .animate()
            .alpha(1f)
            .scaleX(1f)
            .scaleY(1f)
            .setDuration(ANIMATION_MS)
            .setInterpolator(DecelerateInterpolator())
            .start()
    }

    /** The browser is the whole update path: if no activity can take the link, say so instead of doing nothing. */
    private fun openPage() {
        val intent = Intent(Intent.ACTION_VIEW, release.pageUrl.toUri())
        val opened = runCatching { activity.startActivity(intent) }.isSuccess
        if (!opened) Toast.makeText(activity, R.string.update_failed_open_page, Toast.LENGTH_SHORT).show()
        answered = true
        dialog?.dismiss()
    }

    private fun later() {
        if (!answered) onLater()
        answered = true
        dialog?.dismiss()
    }

    private companion object {
        const val ANIMATION_MS = 220L
        const val START_SCALE = 0.92f
    }
}
