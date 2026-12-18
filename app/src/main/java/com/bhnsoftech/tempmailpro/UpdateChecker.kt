package com.bhnsoftech.tempmailpro

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * Decides whether a newer release exists. Every failure — no network, 403, 404, unreadable JSON — ends as `null`
 * without a message, because an update check is not worth a single error dialog.
 */
internal class UpdateChecker(
    private val context: Context,
    private val prefs: Prefs,
) {
    suspend fun check(force: Boolean = false): UpdateRelease? =
        withContext(Dispatchers.IO) {
            val now = System.currentTimeMillis()
            if (!force && !UpdateGate.due(prefs.updateCheckedAt, now)) return@withContext null
            val answer =
                try {
                    UpdateApi.latest(prefs.updateEtag)
                } catch (t: Throwable) {
                    // remember the attempt, but let a later resume try again before the six hours are up
                    prefs.updateCheckedAt = now - UpdateGate.INTERVAL_MS + UpdateGate.RETRY_MS
                    return@withContext null
                }
            prefs.updateCheckedAt = now
            answer.etag?.let { prefs.updateEtag = it }
            val release = answer.release ?: return@withContext null
            if (!Version.isNewer(release.version, currentVersion())) return@withContext null
            if (UpdateGate.snoozed(release.version, prefs.updateSnoozedVersion, prefs.updateSnoozedAt, now)) {
                return@withContext null
            }
            release
        }

    /** The installed version name is the yardstick; BuildConfig is the fallback when the package manager balks. */
    fun currentVersion(): String =
        runCatching { context.packageManager.getPackageInfo(context.packageName, 0).versionName }
            .getOrNull()
            ?: BuildConfig.VERSION_NAME
}
