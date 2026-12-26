package com.bhnsoftech.tempmailpro

import android.content.Context
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import java.util.concurrent.TimeUnit

/** One unique periodic cleanup, kept in step with the chosen window and cancelled when it is off. */
object Cleanup {
    private const val WORK = "auto_delete"

    fun sync(context: Context) {
        val manager = runCatching { WorkManager.getInstance(context.applicationContext) }.getOrNull() ?: return
        val enabled = runCatching { Prefs(context).autoDeleteHours > AutoDelete.OFF }.getOrDefault(false)
        if (!enabled) {
            runCatching { manager.cancelUniqueWork(WORK) }
            return
        }
        val request =
            PeriodicWorkRequestBuilder<CleanupWorker>(MailAlerts.INTERVAL_MINUTES, TimeUnit.MINUTES)
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .build()
        runCatching { manager.enqueueUniquePeriodicWork(WORK, ExistingPeriodicWorkPolicy.UPDATE, request) }
    }
}
