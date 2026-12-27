package com.bhnsoftech.tempmailpro.data

import androidx.room.Dao
import androidx.room.Query
import androidx.room.Upsert

@Dao
interface AccountDao {
    @Query("SELECT * FROM cached_accounts ORDER BY addedAt DESC")
    suspend fun all(): List<CachedAccount>

    @Upsert
    suspend fun upsertAll(accounts: List<CachedAccount>)

    @Query("DELETE FROM cached_accounts WHERE address NOT IN (:addresses)")
    suspend fun keepOnly(addresses: List<String>)
}
