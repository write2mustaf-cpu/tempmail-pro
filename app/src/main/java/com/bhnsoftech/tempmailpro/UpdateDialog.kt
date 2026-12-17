package com.bhnsoftech.tempmailpro

import android.content.Context
import android.content.Intent
import android.view.LayoutInflater
import android.view.View
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.core.net.toUri
import com.google.android.material.button.MaterialButton
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.progressindicator.LinearProgressIndicator

/**
 * The update sheet: everything scrolls, the buttons never do. "Later" is hidden when the release is mandatory,
 * and the download keeps its progress, so a retry resumes instead of starting over.
 */
internal class UpdateDialog(
    private val context: Context,
    private val info: UpdateInfo,
    private val mandatory: Boolean,
    private val onLater: () -> Unit = {},
) {
    private var dialog: android.app.Dialog? = null
    private var manualButton: MaterialButton? = null
    private var detach: (() -> Unit)? = null
    private var installLaunched = false

    fun show() {
        val view = LayoutInflater.from(context).inflate(R.layout.dialog_update, null)
        val progressBox = view.findViewById<View>(R.id.updateProgressBox)
        val progress = view.findViewById<LinearProgressIndicator>(R.id.updateProgress)
        val status = view.findViewById<TextView>(R.id.updateStatus)
        val nowButton = view.findViewById<MaterialButton>(R.id.updateNow)
        val laterButton = view.findViewById<MaterialButton>(R.id.updateLater)
        manualButton = view.findViewById(R.id.updateManual)

        view.findViewById<TextView>(R.id.updateVersion).text =
            context.getString(
                R.string.update_version_line,
                info.versionName,
                UpdateJson.sizeLabel(info.sizeBytes),
            )
        renderChangelog(view.findViewById(R.id.updateChangelog), view.findViewById(R.id.updateChangelogTitle))
        SupportLinksView.render(
            context,
            view.findViewById<LinearLayout>(R.id.updateLinks),
        ) { Toast.makeText(context, R.string.copied_to_clipboard, Toast.LENGTH_SHORT).show() }

        if (mandatory) laterButton.visibility = View.GONE

        dialog =
            MaterialAlertDialogBuilder(context, R.style.ThemeOverlay_TempMailPro_Dialog)
                .setView(view)
                .setCancelable(!mandatory)
                .create()
        dialog?.setOnDismissListener {
            detach?.invoke()
            detach = null
        }

        manualButton?.setOnClickListener { openReleasePage() }
        laterButton.setOnClickListener {
            onLater()
            dialog?.dismiss()
        }
        nowButton.setOnClickListener {
            progressBox.visibility = View.VISIBLE
            progress.isIndeterminate = true
            status.setText(R.string.update_downloading_start)
            UpdateDownloadService.start(context, info)
        }
        detach =
            UpdateDownloads.observe { state ->
                render(state, status, progress, progressBox)
            }
        dialog?.show()
    }

    private fun renderChangelog(
        container: LinearLayout,
        title: View,
    ) {
        container.removeAllViews()
        if (info.changelog.isEmpty()) {
            title.visibility = View.GONE
            return
        }
        info.changelog.forEach { line ->
            val row = TextView(context)
            row.text = context.getString(R.string.update_bullet, line)
            row.setTextAppearance(com.google.android.material.R.style.TextAppearance_Material3_BodyMedium)
            row.setTextColor(
                com.google.android.material.color.MaterialColors
                    .getColor(row, com.google.android.material.R.attr.colorOnSurface),
            )
            val pad = (6 * context.resources.displayMetrics.density).toInt()
            row.setPadding(0, pad / 2, 0, pad / 2)
            row.textDirection = View.TEXT_DIRECTION_LOCALE
            container.addView(row)
        }
    }

    private fun render(
        state: UpdateDownloads.State,
        status: TextView,
        progress: LinearProgressIndicator,
        progressBox: View,
    ) {
        when (state) {
            UpdateDownloads.State.Idle -> {
                progressBox.visibility = View.GONE
                status.setText(R.string.update_downloading_start)
            }
            is UpdateDownloads.State.Running -> {
                progressBox.visibility = View.VISIBLE
                progress.isIndeterminate = false
                progress.progress = state.percent
                status.text = context.getString(R.string.update_downloading, state.percent)
            }
            is UpdateDownloads.State.Ready -> {
                progressBox.visibility = View.VISIBLE
                progress.isIndeterminate = false
                progress.progress = 100
                status.setText(R.string.update_verified)
                if (!installLaunched) {
                    installLaunched = true
                    install(state.file, status)
                }
            }
            is UpdateDownloads.State.Failed -> {
                progressBox.visibility = View.VISIBLE
                progress.isIndeterminate = false
                progress.progress = 0
                status.text = context.getString(R.string.update_failed, failureLabel(state.error))
                manualButton?.visibility = View.VISIBLE
            }
        }
    }

    private fun failureLabel(error: Throwable): String {
        val failure = UpdateFailures.of(error)
        return failure.arg?.let { context.getString(failure.res, it) } ?: context.getString(failure.res)
    }

    private fun openReleasePage() {
        val intent =
            Intent(Intent.ACTION_VIEW, UpdateApi.RELEASE_PAGE_URL.toUri())
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        runCatching { context.startActivity(intent) }
            .onFailure { Toast.makeText(context, R.string.update_failed_open_page, Toast.LENGTH_SHORT).show() }
    }

    private fun install(
        file: java.io.File,
        status: TextView,
    ) {
        status.setText(R.string.update_verified)
        if (!UpdateInstaller.canInstall(context)) {
            status.setText(R.string.update_need_permission)
            runCatching { context.startActivity(UpdateInstaller.permissionIntent(context)) }
            return
        }
        val started = runCatching { UpdateInstaller.install(context, file) }
        if (started.isSuccess) {
            UpdateNotifications.cancel(context)
            UpdateNotifications.clear(context)
        } else {
            status.setText(R.string.update_failed_install)
        }
    }
}
