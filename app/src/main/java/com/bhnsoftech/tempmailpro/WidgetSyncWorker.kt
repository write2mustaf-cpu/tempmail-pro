package com.bhnsoftech.tempmailpro

import android.content.Context
import androidx.work.Worker
import androidx.work.WorkerParameters

/** Reads the saved inboxes once, stores their unread counts and redraws the widget with the fresh numbers. */
class WidgetSyncWorker(
    context: Context,
    params: WorkerParameters,
) : Worker(context, params) {
    override fun doWork(): Result {
        val context = applicationContext
        val prefs = Prefs(context)
        var accounts = prefs.accounts
        accounts.forEach { account ->
            var current = accounts
            val messages =
                runCatching {
                    withFreshToken(
                        token = account.token,
                        reLogin = { Api.login(account.address, account.password) },
                        onFresh = { fresh -> current = SavedAccounts.withToken(current, account.address, fresh) },
                    ) { token -> Api.messages(token) }
                }.getOrNull() ?: run {
                    accounts = current
                    return@forEach
                }
            current = SavedAccounts.withUnread(current, account.address, MailAlerts.unread(messages))
            current = SavedAccounts.withNotifiedAt(current, account.address, MailAlerts.watermark(account.notifiedAt, messages))
            accounts = current
        }
        prefs.accounts = accounts
        MailWidget.update(context)
        return Result.success()
    }
}
