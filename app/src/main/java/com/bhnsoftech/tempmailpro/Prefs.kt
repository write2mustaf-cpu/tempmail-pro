package com.bhnsoftech.tempmailpro

import android.content.Context
import androidx.appcompat.app.AppCompatDelegate
import androidx.core.content.edit

class Prefs(
    context: Context,
) {
    private val sp = context.applicationContext.getSharedPreferences(NAME, Context.MODE_PRIVATE)

    var address: String?
        get() = sp.getString(KEY_ADDRESS, null)
        set(value) {
            sp.edit { putString(KEY_ADDRESS, value) }
        }

    var password: String?
        get() = secret(KEY_PASSWORD)
        set(value) {
            putSecret(KEY_PASSWORD, value)
        }

    var accountId: String?
        get() = sp.getString(KEY_ACCOUNT_ID, null)
        set(value) {
            sp.edit { putString(KEY_ACCOUNT_ID, value) }
        }

    var token: String?
        get() = secret(KEY_TOKEN)
        set(value) {
            putSecret(KEY_TOKEN, value)
        }

    var domain: String?
        get() = sp.getString(KEY_DOMAIN, null)
        set(value) {
            sp.edit { putString(KEY_DOMAIN, value) }
        }

    var domainCacheJson: String?
        get() = sp.getString(KEY_DOMAIN_CACHE, null)
        set(value) {
            sp.edit { putString(KEY_DOMAIN_CACHE, value) }
        }

    var domainCacheAt: Long
        get() = sp.getLong(KEY_DOMAIN_CACHE_AT, 0L)
        set(value) {
            sp.edit { putLong(KEY_DOMAIN_CACHE_AT, value) }
        }

    /** Every address the app remembers, newest first; the active one is mirrored in the single keys above. */
    var accounts: List<SavedAccount>
        get() = SavedAccounts.parse(accountsJson)
        set(value) {
            accountsJson = SavedAccounts.encode(value)
        }

    var accountsJson: String?
        get() = secret(KEY_ACCOUNTS)
        set(value) {
            putSecret(KEY_ACCOUNTS, value)
        }

    var autoRefresh: Boolean
        get() = sp.getBoolean(KEY_AUTO_REFRESH, true)
        set(value) {
            sp.edit { putBoolean(KEY_AUTO_REFRESH, value) }
        }

    var autoDeleteHours: Int
        get() = sp.getInt(KEY_AUTO_DELETE, AutoDelete.OFF)
        set(value) {
            sp.edit { putInt(KEY_AUTO_DELETE, value) }
        }

    var categories: Boolean
        get() = sp.getBoolean(KEY_CATEGORIES, true)
        set(value) {
            sp.edit { putBoolean(KEY_CATEGORIES, value) }
        }

    var appLock: Boolean
        get() = sp.getBoolean(KEY_APP_LOCK, false)
        set(value) {
            sp.edit { putBoolean(KEY_APP_LOCK, value) }
        }

    var notifyMail: Boolean
        get() = sp.getBoolean(KEY_NOTIFY, false)
        set(value) {
            sp.edit { putBoolean(KEY_NOTIFY, value) }
        }

    var autoCopyCode: Boolean
        get() = sp.getBoolean(KEY_AUTO_COPY, true)
        set(value) {
            sp.edit { putBoolean(KEY_AUTO_COPY, value) }
        }

    var language: String
        get() = sp.getString(KEY_LANGUAGE, "") ?: ""
        set(value) {
            sp.edit { putString(KEY_LANGUAGE, value) }
        }

    var translateTarget: String
        get() = sp.getString(KEY_TRANSLATE_TARGET, null) ?: defaultTranslateTarget()
        set(value) {
            sp.edit { putString(KEY_TRANSLATE_TARGET, value) }
        }

    /** When the update check last ran, and what it found ("1.6.18", "up-to-date", "failed"). */
    var updateCheckedAt: Long
        get() = sp.getLong(KEY_UPDATE_CHECKED_AT, 0L)
        set(value) {
            sp.edit { putLong(KEY_UPDATE_CHECKED_AT, value) }
        }

    var updateResult: String?
        get() = sp.getString(KEY_UPDATE_RESULT, null)
        set(value) {
            sp.edit { putString(KEY_UPDATE_RESULT, value) }
        }

    /** A version the user dismissed with "later"; the dialog stays quiet until a newer one shows up. */
    var updateSkippedVersion: Int
        get() = sp.getInt(KEY_UPDATE_SKIPPED, 0)
        set(value) {
            sp.edit { putInt(KEY_UPDATE_SKIPPED, value) }
        }

    /** The last few attempts, newest first, so the user can see what happened without guessing. */
    var updateLog: List<UpdateAttempt>
        get() =
            sp
                .getString(KEY_UPDATE_LOG, null)
                ?.lineSequence()
                ?.mapNotNull { UpdateAttempt.decode(it) }
                ?.toList()
                .orEmpty()
        set(value) {
            sp.edit { putString(KEY_UPDATE_LOG, value.joinToString("\n") { it.encode() }) }
        }

    /** The transfer that was started but not verified yet; null when nothing is pending. */
    var updatePending: PendingDownload?
        get() = PendingDownload.decode(sp.getString(KEY_UPDATE_DOWNLOAD, null))
        set(value) {
            sp.edit { putString(KEY_UPDATE_DOWNLOAD, value?.encode()) }
        }

    var nightMode: Int
        get() = sp.getInt(KEY_NIGHT_MODE, AppCompatDelegate.MODE_NIGHT_FOLLOW_SYSTEM)
        set(value) {
            sp.edit { putInt(KEY_NIGHT_MODE, value) }
        }

    /** App language first, then the device language, then Arabic. */
    private fun defaultTranslateTarget(): String {
        val app = language
        if (app.isNotBlank() && app in MessageInsights.TRANSLATION_TARGETS) return app
        val device =
            java.util.Locale
                .getDefault()
                .language
        return if (device in MessageInsights.TRANSLATION_TARGETS) device else MessageInsights.TRANSLATION_TARGETS.first()
    }

    val hasAccount: Boolean
        get() = !address.isNullOrBlank() && !password.isNullOrBlank()

    fun saveAccount(
        address: String,
        password: String,
        accountId: String,
        token: String,
        domain: String,
    ) {
        sp.edit {
            putString(KEY_ADDRESS, address)
            putString(KEY_PASSWORD, Crypto.encrypt(password) ?: password)
            putString(KEY_ACCOUNT_ID, accountId)
            putString(KEY_TOKEN, Crypto.encrypt(token) ?: token)
            putString(KEY_DOMAIN, domain)
        }
        val known = SavedAccounts.find(accounts, address)
        accounts =
            SavedAccounts.upsert(
                accounts,
                SavedAccount(
                    address = address,
                    password = password,
                    accountId = accountId,
                    token = token,
                    domain = domain,
                    unread = known?.unread ?: 0,
                    addedAt = known?.addedAt ?: System.currentTimeMillis(),
                ),
            )
    }

    fun forgetAccount(address: String) {
        accounts = SavedAccounts.remove(accounts, address)
    }

    fun clearAccount() {
        val address = this.address
        sp.edit {
            remove(KEY_ADDRESS)
            remove(KEY_PASSWORD)
            remove(KEY_ACCOUNT_ID)
            remove(KEY_TOKEN)
        }
        if (address != null) forgetAccount(address)
    }

    private fun secret(key: String): String? {
        val stored = sp.getString(key, null) ?: return null
        return Crypto.decrypt(stored) ?: stored
    }

    private fun putSecret(
        key: String,
        value: String?,
    ) {
        sp.edit {
            if (value == null) remove(key) else putString(key, Crypto.encrypt(value) ?: value)
        }
    }

    private companion object {
        const val NAME = "tempmail_pro"
        const val KEY_ADDRESS = "address"
        const val KEY_PASSWORD = "password"
        const val KEY_ACCOUNT_ID = "account_id"
        const val KEY_TOKEN = "token"
        const val KEY_DOMAIN = "domain"
        const val KEY_ACCOUNTS = "accounts"
        const val KEY_AUTO_REFRESH = "auto_refresh"
        const val KEY_AUTO_COPY = "auto_copy_code"
        const val KEY_NOTIFY = "notify_mail"
        const val KEY_APP_LOCK = "app_lock"
        const val KEY_AUTO_DELETE = "auto_delete_hours"
        const val KEY_CATEGORIES = "categories"
        const val KEY_LANGUAGE = "language"
        const val KEY_NIGHT_MODE = "night_mode"
        const val KEY_TRANSLATE_TARGET = "translate_target"
        const val KEY_UPDATE_CHECKED_AT = "update_checked_at"
        const val KEY_UPDATE_RESULT = "update_result"
        const val KEY_UPDATE_SKIPPED = "update_skipped_version"
        const val KEY_UPDATE_DOWNLOAD = "update_download_version"
        const val KEY_UPDATE_LOG = "update_attempts"
        const val KEY_DOMAIN_CACHE = "domain_cache"
        const val KEY_DOMAIN_CACHE_AT = "domain_cache_at"
    }
}
