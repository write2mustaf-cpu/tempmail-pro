package com.bhnsoftech.tempmailpro

import android.content.Context
import androidx.work.Worker
import androidx.work.WorkerParameters

/** Reads the saved inboxes once, stores their unread counts and redraws the widget with the fresh numbers. */
class WidgetSyncWorker(
    context: Context,
    params: WorkerParameters,
) : Worker(context, params) {
    override fun doWork(): Result = runCatching { sync() }.getOrDefault(Result.retry())

    private fun sync(): Result {
        val context = applicationContext
        val prefs = Prefs(context)
        var accounts = prefs.accounts
        var retry = false
        accounts.forEach { account ->
            val fetched = InboxFetch.fetch(prefs, accounts, account)
            accounts = fetched.accounts
            val messages = fetched.messages
            if (messages == null) {
                if (!SessionRecovery.isDeadSession(fetched.failure ?: return@forEach)) retry = true
                return@forEach
            }
            accounts = SavedAccounts.withUnread(accounts, account.address, MailAlerts.unread(messages))
            accounts =
                SavedAccounts.withNotifiedAt(accounts, account.address, MailAlerts.watermark(account.notifiedAt, messages))
        }
        prefs.accounts = accounts
        MailWidget.update(context)
        return if (retry) Result.retry() else Result.success()
    }
}
