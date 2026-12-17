package com.bhnsoftech.tempmailpro

import android.annotation.SuppressLint
import android.app.Notification
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationChannelCompat
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat

/** One quiet notification when a new build is published; the dialog itself waits for the app to be opened. */
internal object UpdateNotifications {
    private const val CHANNEL = "app_updates"
    const val ID = 4201
    const val PROGRESS_ID = 4202
    const val READY_ID = 4203
    const val STALLED_ID = 4204
    const val EXTRA_CHECK_UPDATES = "check_updates"

    fun ensureChannel(context: Context) {
        val manager = NotificationManagerCompat.from(context)
        if (manager.getNotificationChannelCompat(CHANNEL) != null) return
        manager.createNotificationChannel(
            NotificationChannelCompat
                .Builder(CHANNEL, NotificationManagerCompat.IMPORTANCE_DEFAULT)
                .setName(context.getString(R.string.update_channel_name))
                .setDescription(context.getString(R.string.update_channel_desc))
                .build(),
        )
    }

    /** The prompt is answered or obsolete, so it must not outlive the version it announced. */
    fun cancel(context: Context) {
        runCatching { NotificationManagerCompat.from(context).cancel(ID) }
    }

    /** The download's own two faces: a quiet progress bar, then a tap that opens the installer. */
    fun clear(context: Context) {
        val manager = NotificationManagerCompat.from(context)
        runCatching {
            manager.cancel(PROGRESS_ID)
            manager.cancel(READY_ID)
            manager.cancel(STALLED_ID)
        }
    }

    /**
     * The foreground service's own notification: it must exist even when the user denied notifications, because
     * Android requires one for the process to keep the transfer alive.
     */
    fun progressNotification(
        context: Context,
        percent: Int,
    ): Notification {
        ensureChannel(context)
        val stop =
            PendingIntent.getService(
                context,
                2,
                Intent(context, UpdateDownloadService::class.java).setAction(UpdateDownloadService.ACTION_CANCEL),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
            )
        return NotificationCompat
            .Builder(context, CHANNEL)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(context.getString(R.string.update_notification_downloading))
            .setContentText(context.getString(R.string.update_notification_progress, percent))
            .setProgress(100, percent, false)
            .setOngoing(true)
            .setSilent(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(open(context))
            .addAction(0, context.getString(R.string.update_cancel), stop)
            .build()
    }

    @SuppressLint("MissingPermission")
    fun ready(
        context: Context,
        versionCode: Int,
        apk: java.io.File,
    ) {
        if (!MailNotifications.allowed(context)) return
        ensureChannel(context)
        clear(context)
        val install =
            PendingIntent.getActivity(
                context,
                versionCode,
                UpdateInstaller.installIntent(context, apk),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
            )
        val notification =
            NotificationCompat
                .Builder(context, CHANNEL)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(context.getString(R.string.update_notification_ready_title))
                .setContentText(context.getString(R.string.update_notification_ready_text))
                .setContentIntent(install)
                .setAutoCancel(true)
                .setOnlyAlertOnce(true)
                .build()
        runCatching { NotificationManagerCompat.from(context).notify(READY_ID, notification) }
    }

    /**
     * A transfer that died leaves nothing behind unless it says so, and "retry" is the only useful answer. The tap
     * starts the service on purpose: sending the user to a screen first would only add a step to a retry.
     */
    @SuppressLint("MissingPermission", "LaunchActivityFromNotification")
    fun stalled(
        context: Context,
        versionName: String,
    ) {
        ensureChannel(context)
        val retry =
            PendingIntent.getService(
                context,
                3,
                Intent(context, UpdateDownloadService::class.java).setAction(UpdateDownloadService.ACTION_RETRY),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
            )
        val notification =
            NotificationCompat
                .Builder(context, CHANNEL)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(context.getString(R.string.update_notification_stalled_title))
                .setContentText(context.getString(R.string.update_notification_stalled_text, versionName))
                .setContentIntent(retry)
                .addAction(0, context.getString(R.string.update_retry), retry)
                .setAutoCancel(true)
                .setSilent(true)
                .setOnlyAlertOnce(true)
                .build()
        runCatching { NotificationManagerCompat.from(context).notify(STALLED_ID, notification) }
    }

    private fun open(context: Context): PendingIntent =
        PendingIntent.getActivity(
            context,
            0,
            Intent(context, MainActivity::class.java)
                .putExtra(EXTRA_CHECK_UPDATES, true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )

    // allowed() gates the call, but lint cannot follow it across the early return.
    @SuppressLint("MissingPermission")
    fun show(
        context: Context,
        info: UpdateInfo,
    ) {
        if (!MailNotifications.allowed(context)) return
        ensureChannel(context)
        val notification =
            NotificationCompat
                .Builder(context, CHANNEL)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(context.getString(R.string.update_notification_title))
                .setContentText(context.getString(R.string.update_notification_text, info.versionName))
                .setContentIntent(open(context))
                .setAutoCancel(true)
                .setOnlyAlertOnce(true)
                .build()
        runCatching { NotificationManagerCompat.from(context).notify(ID, notification) }
    }
}
