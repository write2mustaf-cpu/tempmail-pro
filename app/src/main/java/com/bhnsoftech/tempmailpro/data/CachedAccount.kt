package com.bhnsoftech.tempmailpro.data

import androidx.room.ColumnInfo
import androidx.room.Entity
import androidx.room.PrimaryKey
import com.bhnsoftech.tempmailpro.SavedAccount

/** The non-secret half of a saved address; passwords and tokens stay in the encrypted preferences. */
@Entity(tableName = "cached_accounts")
data class CachedAccount(
    @PrimaryKey @ColumnInfo(name = "address") val address: String,
    @ColumnInfo(name = "domain") val domain: String,
    @ColumnInfo(name = "provider") val provider: String,
    @ColumnInfo(name = "transport") val transport: String,
    @ColumnInfo(name = "unread") val unread: Int,
    @ColumnInfo(name = "addedAt") val addedAt: Long,
    @ColumnInfo(name = "cachedAt") val cachedAt: Long,
) {
    fun toSavedAccount(): SavedAccount =
        SavedAccount(
            address = address,
            password = "",
            accountId = "",
            token = "",
            domain = domain,
            unread = unread,
            addedAt = addedAt,
            provider = provider,
            transport = transport,
            dead = true,
        )
}
