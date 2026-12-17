package com.bhnsoftech.tempmailpro

import android.annotation.SuppressLint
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

    // allowed() gates the call, but lint cannot follow it across the early return.
    @SuppressLint("MissingPermission")
    fun show(
        context: Context,
        info: UpdateInfo,
    ) {
        if (!MailNotifications.allowed(context)) return
        ensureChannel(context)
        val open =
            PendingIntent.getActivity(
                context,
                0,
                Intent(context, MainActivity::class.java)
                    .putExtra(EXTRA_CHECK_UPDATES, true)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
            )
        val notification =
            NotificationCompat
                .Builder(context, CHANNEL)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(context.getString(R.string.update_notification_title))
                .setContentText(context.getString(R.string.update_notification_text, info.versionName))
                .setContentIntent(open)
                .setAutoCancel(true)
                .setOnlyAlertOnce(true)
                .build()
        runCatching { NotificationManagerCompat.from(context).notify(ID, notification) }
    }
}
