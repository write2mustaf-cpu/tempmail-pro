package com.bhnsoftech.tempmailpro

import android.content.Context
import androidx.appcompat.app.AlertDialog
import com.google.android.material.color.MaterialColors
import com.google.android.material.dialog.MaterialAlertDialogBuilder

object Dialogs {
    /** Destructive confirmations paint the positive action in the error colour, not the primary one. */
    fun confirmDelete(
        context: Context,
        messageRes: Int,
        confirmRes: Int,
        onConfirm: () -> Unit,
    ) {
        val dialog =
            MaterialAlertDialogBuilder(context)
                .setMessage(messageRes)
                .setNegativeButton(R.string.cancel, null)
                .setPositiveButton(confirmRes) { _, _ -> onConfirm() }
                .create()
        dialog.setOnShowListener {
            dialog.getButton(AlertDialog.BUTTON_POSITIVE)?.setTextColor(
                MaterialColors.getColor(dialog.window!!.decorView, androidx.appcompat.R.attr.colorError),
            )
        }
        dialog.show()
    }
}
