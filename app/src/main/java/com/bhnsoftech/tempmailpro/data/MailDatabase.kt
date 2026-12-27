package com.bhnsoftech.tempmailpro.data

import android.content.Context
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase

@Database(entities = [CachedMessage::class, CachedAccount::class], version = 2, exportSchema = false)
abstract class MailDatabase : RoomDatabase() {
    abstract fun messages(): MessageDao

    abstract fun accounts(): AccountDao

    companion object {
        @Volatile private var instance: MailDatabase? = null

        fun get(context: Context): MailDatabase =
            instance ?: synchronized(this) {
                instance ?: Room
                    .databaseBuilder(context.applicationContext, MailDatabase::class.java, "mail-cache.db")
                    .fallbackToDestructiveMigration(dropAllTables = true)
                    .build()
                    .also { instance = it }
            }
    }
}
