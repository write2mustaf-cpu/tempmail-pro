package com.bhnsoftech.tempmailpro

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.widget.RemoteViews

/**
 * The home-screen card: the active address, the unread count of every saved address, a copy button and a
 * refresh button. It reads the stored state only — the refresh runs a worker, never the widget itself.
 */
object MailWidget {
    const val ACTION_REFRESH = "com.bhnsoftech.tempmailpro.action.WIDGET_REFRESH"

    fun update(context: Context) {
        val manager = runCatching { AppWidgetManager.getInstance(context) }.getOrNull() ?: return
        val ids =
            runCatching {
                manager.getAppWidgetIds(ComponentName(context, MailWidgetProvider::class.java))
            }.getOrDefault(IntArray(0))
        if (ids.isEmpty()) return
        val views = runCatching { render(context) }.getOrNull() ?: return
        ids.forEach { id -> runCatching { manager.updateAppWidget(id, views) } }
    }

    fun render(context: Context): RemoteViews {
        val prefs = Prefs(context)
        val views = RemoteViews(context.packageName, R.layout.widget_address)
        views.setTextViewText(R.id.widgetAddress, prefs.address ?: context.getString(R.string.widget_no_address))
        views.setTextViewText(R.id.widgetUnread, unreadLabel(context, SavedAccounts.totalUnread(prefs.accounts)))
        views.setOnClickPendingIntent(R.id.widgetAddress, openApp(context))
        views.setOnClickPendingIntent(R.id.widgetCopy, copyAddress(context))
        views.setOnClickPendingIntent(R.id.widgetRefresh, refresh(context))
        return views
    }

    fun unreadLabel(
        context: Context,
        unread: Int,
    ): String =
        if (unread <= 0) {
            context.getString(R.string.widget_no_mail)
        } else {
            context.getString(R.string.widget_unread, unread)
        }

    private fun openApp(context: Context): PendingIntent =
        PendingIntent.getActivity(
            context,
            REQUEST_OPEN,
            Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

    /** The clipboard is only writable from a foreground screen, so the copy button opens a silent one. */
    private fun copyAddress(context: Context): PendingIntent =
        PendingIntent.getActivity(
            context,
            REQUEST_COPY,
            Intent(context, WidgetCopyActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

    private fun refresh(context: Context): PendingIntent =
        PendingIntent.getBroadcast(
            context,
            REQUEST_REFRESH,
            Intent(context, MailWidgetProvider::class.java).setAction(ACTION_REFRESH),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

    private const val REQUEST_OPEN = 1
    private const val REQUEST_COPY = 2
    private const val REQUEST_REFRESH = 3
}
