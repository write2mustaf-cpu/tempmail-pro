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
        val manager = WorkManager.getInstance(context.applicationContext)
        if (Prefs(context).autoDeleteHours <= AutoDelete.OFF) {
            manager.cancelUniqueWork(WORK)
            return
        }
        val request =
            PeriodicWorkRequestBuilder<CleanupWorker>(MailAlerts.INTERVAL_MINUTES, TimeUnit.MINUTES)
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .build()
        manager.enqueueUniquePeriodicWork(WORK, ExistingPeriodicWorkPolicy.UPDATE, request)
    }
}
