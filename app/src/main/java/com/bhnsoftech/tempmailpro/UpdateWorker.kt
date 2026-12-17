package com.bhnsoftech.tempmailpro

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters

/** The periodic check: cheap, quiet, and it only speaks when there is something newer to install. */
class UpdateWorker(
    context: Context,
    params: WorkerParameters,
) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val prefs = Prefs(applicationContext)
        val outcome = UpdateChecker.check(applicationContext, prefs)
        if (outcome.newer) {
            val info = outcome.info ?: return Result.success()
            UpdateNotifications.show(applicationContext, info)
        }
        return if (outcome.info == null && runAttemptCount < 2) Result.retry() else Result.success()
    }
}
