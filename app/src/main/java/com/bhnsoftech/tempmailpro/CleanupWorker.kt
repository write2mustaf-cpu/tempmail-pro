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
            val messages = runCatching { MailService.messages(prefs, account) }.getOrNull() ?: return@forEach
            val due = AutoDelete.due(messages, System.currentTimeMillis(), hours)
            due.forEach { message -> runCatching { MailService.deleteMessage(prefs, account, message.id) } }
            val left = messages.filterNot { message -> due.any { it.id == message.id } }
            // MailService may have refreshed the token, so merge into the latest list.
            accounts = SavedAccounts.withUnread(prefs.accounts, account.address, MailAlerts.unread(left))
        }
        prefs.accounts = accounts
        return Result.success()
    }
}
