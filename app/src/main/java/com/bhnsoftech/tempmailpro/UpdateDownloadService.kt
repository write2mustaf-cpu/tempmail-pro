package com.bhnsoftech.tempmailpro

import android.annotation.SuppressLint
import android.app.Service
import android.content.Context
import android.content.Intent
import android.os.IBinder
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat

/**
 * Keeps the process alive for the length of the transfer. Without it Android may reclaim the app the moment the
 * user leaves, which used to make "the download continues" a promise the app could not keep.
 */
class UpdateDownloadService : Service() {
    private var detach: (() -> Unit)? = null
    private var pendingName: String = ""

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(
        intent: Intent?,
        flags: Int,
        startId: Int,
    ): Int {
        if (intent?.action == ACTION_CANCEL) {
            UpdateDownloads.cancel(this)
            stopEverything()
            return START_NOT_STICKY
        }
        if (intent?.action == ACTION_RETRY) {
            // this entry point came from startForegroundService, so the contract must be honoured even on failure
            startForeground(UpdateNotifications.PROGRESS_ID, UpdateNotifications.progressNotification(this, 0))
            if (!retryPending(this)) stopEverything()
            return START_NOT_STICKY
        }
        val info = UpdateDownloads.pending
        UpdateDownloads.pending = null
        if (info == null) {
            stopEverything()
            return START_NOT_STICKY
        }
        pendingName = info.versionName
        startForeground(UpdateNotifications.PROGRESS_ID, UpdateNotifications.progressNotification(this, 0))
        detach?.invoke()
        detach = null
        // start first, then watch: observing before the transfer begins would replay "idle" and stop the service
        UpdateDownloads.start(this, info)
        detach =
            UpdateDownloads.observe { state ->
                render(state)
            }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        detach?.invoke()
        detach = null
        super.onDestroy()
    }

    // the progress notification is the service's own; a denied permission only hides it, it cannot fail the call
    @SuppressLint("MissingPermission")
    private fun render(state: UpdateDownloads.State) {
        when (state) {
            is UpdateDownloads.State.Running -> {
                if (state.percent == lastPercent) return
                lastPercent = state.percent
                runCatching {
                    NotificationManagerCompat
                        .from(this)
                        .notify(UpdateNotifications.PROGRESS_ID, UpdateNotifications.progressNotification(this, state.percent))
                }
            }
            is UpdateDownloads.State.Ready -> {
                UpdateNotifications.ready(this, state.versionCode, state.file)
                stopEverything()
            }
            is UpdateDownloads.State.Failed -> {
                // the progress bar is gone but the failure is not: leave a quiet way to try again
                runCatching { stopForeground(STOP_FOREGROUND_REMOVE) }
                UpdateNotifications.stalled(this, pendingName)
                stopEverything()
            }
            UpdateDownloads.State.Idle -> stopEverything()
        }
    }

    private fun stopEverything() {
        runCatching { stopForeground(STOP_FOREGROUND_REMOVE) }
        detach?.invoke()
        detach = null
        stopSelf()
    }

    private var lastPercent = -1

    companion object {
        const val ACTION_CANCEL = "com.bhnsoftech.tempmailpro.CANCEL_UPDATE_DOWNLOAD"
        const val ACTION_RETRY = "com.bhnsoftech.tempmailpro.RETRY_UPDATE_DOWNLOAD"

        /** Starts the transfer under a foreground service; a second call joins the run already in flight. */
        fun start(
            context: Context,
            info: UpdateInfo,
        ) {
            UpdateDownloads.pending = info
            runCatching {
                ContextCompat.startForegroundService(
                    context,
                    Intent(context, UpdateDownloadService::class.java),
                )
            }
        }
    }
}
