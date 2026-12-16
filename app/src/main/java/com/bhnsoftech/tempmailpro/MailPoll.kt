package com.bhnsoftech.tempmailpro

import android.content.Context
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import java.util.concurrent.TimeUnit

/** Keeps the background poll in step with the setting: one unique periodic job, cancelled when switched off. */
object MailPoll {
    private const val WORK = "mail_poll"

    fun sync(context: Context) {
        val manager = WorkManager.getInstance(context.applicationContext)
        if (!Prefs(context).notifyMail) {
            manager.cancelUniqueWork(WORK)
            return
        }
        val request =
            PeriodicWorkRequestBuilder<MailPollWorker>(MailAlerts.INTERVAL_MINUTES, TimeUnit.MINUTES)
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .build()
        manager.enqueueUniquePeriodicWork(WORK, ExistingPeriodicWorkPolicy.UPDATE, request)
    }
}
