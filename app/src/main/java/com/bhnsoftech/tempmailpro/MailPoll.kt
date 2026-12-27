package com.bhnsoftech.tempmailpro

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import java.util.concurrent.TimeUnit

/** Keeps the background poll in step with the setting: one unique periodic job, cancelled when switched off. */
object MailPoll {
    private const val WORK = "mail_poll"
    private const val NOW = "mail_poll_now"

    fun sync(context: Context) {
        val manager = runCatching { WorkManager.getInstance(context.applicationContext) }.getOrNull() ?: return
        val prefs = Prefs(context)
        val enabled = prefs.autoRefresh || prefs.notifyMail
        if (!enabled) {
            runCatching { manager.cancelUniqueWork(WORK) }
            runCatching { manager.cancelUniqueWork(NOW) }
            MailWatchService.stop(context)
            return
        }
        val minutes = ConfigStore.current.backgroundMinutes
        val request =
            PeriodicWorkRequestBuilder<MailPollWorker>(minutes, TimeUnit.MINUTES)
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
                .setConstraints(
                    Constraints
                        .Builder()
                        .setRequiredNetworkType(NetworkType.CONNECTED)
                        .setRequiresBatteryNotLow(true)
                        .build(),
                ).build()
        runCatching { manager.enqueueUniquePeriodicWork(WORK, ExistingPeriodicWorkPolicy.UPDATE, request) }
        MailWatchService.start(context)
    }

    /** Runs one poll immediately, e.g. the moment connectivity returns. */
    fun pollNow(context: Context) {
        val prefs = Prefs(context)
        if (!prefs.autoRefresh && !prefs.notifyMail) return
        val request =
            OneTimeWorkRequestBuilder<MailPollWorker>()
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
                .build()
        runCatching {
            WorkManager
                .getInstance(context.applicationContext)
                .enqueueUniqueWork(NOW, ExistingWorkPolicy.KEEP, request)
        }
    }
}
