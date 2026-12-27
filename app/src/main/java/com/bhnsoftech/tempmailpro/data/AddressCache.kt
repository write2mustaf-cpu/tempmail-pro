package com.bhnsoftech.tempmailpro.data

import android.content.Context
import com.bhnsoftech.tempmailpro.SavedAccount
import kotlinx.coroutines.runBlocking
import java.util.concurrent.Executors

/**
 * Room mirror of the address list, so the account switcher still has something to show if preferences
 * are lost. Only non-secret fields are copied; tokens and passwords never enter this table.
 */
object AddressCache {
    private val writer = Executors.newSingleThreadExecutor()

    fun save(
        context: Context,
        accounts: List<SavedAccount>,
    ) {
        val rows =
            accounts.map {
                CachedAccount(
                    address = it.address,
                    domain = it.domain,
                    provider = it.provider,
                    transport = it.transport,
                    unread = it.unread,
                    addedAt = it.addedAt,
                    cachedAt = System.currentTimeMillis(),
                )
            }
        val app = context.applicationContext
        writer.execute {
            val dao = runCatching { MailDatabase.get(app).accounts() }.getOrNull() ?: return@execute
            runCatching {
                runBlocking {
                    if (rows.isNotEmpty()) dao.upsertAll(rows)
                    dao.keepOnly(rows.map { it.address })
                }
            }
        }
    }

    fun load(context: Context): List<SavedAccount> =
        runCatching {
            val dao = MailDatabase.get(context.applicationContext).accounts()
            runBlocking { dao.all() }.map { it.toSavedAccount() }
        }.getOrDefault(emptyList())
}
