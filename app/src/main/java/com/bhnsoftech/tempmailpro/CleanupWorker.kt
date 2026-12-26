package com.bhnsoftech.tempmailpro

import android.content.Context
import androidx.work.Worker
import androidx.work.WorkerParameters

/**
 * Deletes the messages that outlived the chosen window in every saved inbox, then refreshes the unread
 * counts so the switcher badges do not keep counting mail that is gone.
 */
class CleanupWorker(
    context: Context,
    params: WorkerParameters,
) : Worker(context, params) {
    override fun doWork(): Result = runCatching { cleanup() }.getOrDefault(Result.retry())

    private fun cleanup(): Result {
        val context = applicationContext
        val prefs = Prefs(context)
        val hours = prefs.autoDeleteHours
        if (hours <= AutoDelete.OFF) return Result.success()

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
            val due = AutoDelete.due(messages, System.currentTimeMillis(), hours)
            due.forEach { message -> runCatching { Api.deleteMessage(account.token, message.id) } }
            val left = messages.filterNot { message -> due.any { it.id == message.id } }
            current = SavedAccounts.withUnread(current, account.address, MailAlerts.unread(left))
            accounts = current
        }
        prefs.accounts = accounts
        return Result.success()
    }
}
