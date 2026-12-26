package com.bhnsoftech.tempmailpro

import android.Manifest
import android.annotation.SuppressLint
import android.app.Notification
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationChannelCompat
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat

/**
 * One quiet notification per address that received mail, opening the inbox on that address.
 */
object MailNotifications {
    const val CHANNEL = "new_mail"
    const val EXTRA_SWITCH_TO = "switch_to"

    fun ensureChannel(context: Context) {
        val manager = NotificationManagerCompat.from(context)
        if (manager.getNotificationChannelCompat(CHANNEL) != null) return
        manager.createNotificationChannel(
            NotificationChannelCompat
                .Builder(CHANNEL, NotificationManagerCompat.IMPORTANCE_DEFAULT)
                .setName(context.getString(R.string.channel_new_mail))
                .setDescription(context.getString(R.string.channel_new_mail_desc))
                .build(),
        )
    }

    fun allowed(context: Context): Boolean {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) {
            return NotificationManagerCompat.from(context).areNotificationsEnabled()
        }
        return ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) ==
            PackageManager.PERMISSION_GRANTED
    }

    // allowed() gates every call, but lint cannot follow it across the early return.
    @SuppressLint("MissingPermission")
    fun show(
        context: Context,
        account: SavedAccount,
        messages: List<MailSummary>,
    ) {
        if (messages.isEmpty() || !allowed(context)) return
        ensureChannel(context)
        val latest = messages.first()
        val text =
            if (messages.size == 1) {
                context.getString(R.string.mail_alert, latest.senderName.ifBlank { latest.senderAddress }, latest.subject)
            } else {
                context.getString(
                    R.string.mail_alert_more,
                    latest.senderName.ifBlank { latest.senderAddress },
                    latest.subject,
                    messages.size - 1,
                )
            }
        val open =
            PendingIntent.getActivity(
                context,
                account.address.hashCode(),
                Intent(context, MainActivity::class.java)
                    .putExtra(EXTRA_SWITCH_TO, account.address)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP),
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
        val notification =
            NotificationCompat
                .Builder(context, CHANNEL)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(account.address)
                .setContentText(text)
                .setStyle(NotificationCompat.BigTextStyle().bigText(text))
                .setContentIntent(open)
                .setAutoCancel(true)
                .setCategory(NotificationCompat.CATEGORY_EMAIL)
                .setOnlyAlertOnce(false)
                .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
                .setPublicVersion(privateVersion(context, open))
                .build()
        runCatching { NotificationManagerCompat.from(context).notify(account.address.hashCode(), notification) }
    }

    /** Lock-screen and wearable copies cannot show the sender or subject. */
    private fun privateVersion(
        context: Context,
        open: PendingIntent,
    ): Notification =
        NotificationCompat
            .Builder(context, CHANNEL)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(context.getString(R.string.app_name))
            .setContentText(context.getString(R.string.mail_private))
            .setContentIntent(open)
            .setAutoCancel(true)
            .setCategory(NotificationCompat.CATEGORY_EMAIL)
            .build()
}
