package com.bhnsoftech.tempmailpro

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.ConnectivityManager
import android.net.Network
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat

/**
 * Keeps the inbox poll alive around the clock. The notification is permanent so Android does not kill the
 * service, and a network callback polls the moment connectivity comes back instead of waiting for the next
 * periodic run.
 */
class MailWatchService : Service() {
    private var network: ConnectivityManager.NetworkCallback? = null
    private val pollHandler = Handler(Looper.getMainLooper())

    /**
     * WorkManager is the durable path, but Android may defer it for minutes. While the foreground service
     * lives, this loop asks for a poll every minute so mail arrives promptly even when the screen is off.
     */
    private val pollTask =
        object : Runnable {
            override fun run() {
                val enabled = runCatching { Prefs(this@MailWatchService).notifyMail }.getOrDefault(false)
                if (!enabled) return
                runCatching { MailPoll.pollNow(this@MailWatchService) }
                pollHandler.postDelayed(this, POLL_INTERVAL_MS)
            }
        }

    override fun onCreate() {
        super.onCreate()
        runCatching { createChannel() }
        if (!startInForeground()) stopSelf()
    }

    override fun onStartCommand(
        intent: Intent?,
        flags: Int,
        startId: Int,
    ): Int {
        if (!runCatching { Prefs(this).notifyMail }.getOrDefault(false)) {
            stopSelf()
            return START_NOT_STICKY
        }
        if (!startInForeground()) {
            stopSelf()
            return START_NOT_STICKY
        }
        runCatching { watchConnectivity() }
        runCatching { MailPoll.pollNow(this) }
        pollHandler.removeCallbacks(pollTask)
        pollHandler.postDelayed(pollTask, POLL_INTERVAL_MS)
        return START_STICKY
    }

    override fun onTaskRemoved(rootIntent: Intent?) {
        runCatching { MailPoll.pollNow(this) }
        super.onTaskRemoved(rootIntent)
    }

    override fun onDestroy() {
        pollHandler.removeCallbacksAndMessages(null)
        network?.let { callback ->
            runCatching { getSystemService(ConnectivityManager::class.java)?.unregisterNetworkCallback(callback) }
        }
        network = null
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun startInForeground(): Boolean =
        runCatching {
            val type =
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
                } else {
                    0
                }
            ServiceCompat.startForeground(this, NOTIFICATION_ID, notification(), type)
            true
        }.getOrDefault(false)

    private fun watchConnectivity() {
        if (network != null) return
        val manager = getSystemService(ConnectivityManager::class.java) ?: return
        val callback =
            object : ConnectivityManager.NetworkCallback() {
                override fun onAvailable(network: Network) {
                    runCatching { MailPoll.pollNow(this@MailWatchService) }
                }
            }
        runCatching { manager.registerDefaultNetworkCallback(callback) }
        network = callback
    }

    private fun notification(): Notification {
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        return NotificationCompat
            .Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(getString(R.string.watch_title))
            .setContentText(getString(R.string.watch_text))
            .setContentIntent(open)
            .setOngoing(true)
            .setSilent(true)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .build()
    }

    private fun createChannel() {
        val manager = getSystemService(NotificationManager::class.java) ?: return
        if (manager.getNotificationChannel(CHANNEL) != null) return
        manager.createNotificationChannel(
            NotificationChannel(CHANNEL, getString(R.string.watch_channel_name), NotificationManager.IMPORTANCE_LOW).apply {
                description = getString(R.string.watch_channel_desc)
                setShowBadge(false)
            },
        )
    }

    companion object {
        private const val CHANNEL = "inbox_watch"
        private const val NOTIFICATION_ID = 7
        private const val POLL_INTERVAL_MS = 60_000L

        fun start(context: Context) {
            val intent = Intent(context, MailWatchService::class.java)
            runCatching { ContextCompat.startForegroundService(context, intent) }
        }

        fun stop(context: Context) {
            runCatching { context.stopService(Intent(context, MailWatchService::class.java)) }
        }
    }
}
