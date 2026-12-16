package com.bhnsoftech.tempmailpro

import android.content.Context
import androidx.work.Worker
import androidx.work.WorkerParameters

/**
 * Reads every saved inbox, refreshes its unread count and alerts the addresses that got mail since the last
 * run. The first run only records the watermark, so switching alerts on never replays an old inbox.
 */
class MailPollWorker(
    context: Context,
    params: WorkerParameters,
) : Worker(context, params) {
    override fun doWork(): Result {
        val context = applicationContext
        val prefs = Prefs(context)
        if (!prefs.notifyMail || !MailNotifications.allowed(context)) return Result.success()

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
            val since = account.notifiedAt
            val fresh = MailAlerts.fresh(messages, since)
            if (since > 0L) MailNotifications.show(context, account, fresh)
            current = SavedAccounts.withUnread(current, account.address, MailAlerts.unread(messages))
            current = SavedAccounts.withNotifiedAt(current, account.address, MailAlerts.watermark(since, messages))
            accounts = current
        }
        prefs.accounts = accounts
        return Result.success()
    }
}
