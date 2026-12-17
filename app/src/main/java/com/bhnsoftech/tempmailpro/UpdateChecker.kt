package com.bhnsoftech.tempmailpro

/**
 * The one place that decides whether a newer build exists, remembering the answer so the settings screen can show
 * when it was last asked and what came back.
 */
internal object UpdateChecker {
    /** How often an automatic check may run; the manual button always runs. */
    const val INTERVAL_MS = 6L * 60L * 60L * 1000L

    class Outcome(
        val info: UpdateInfo?,
        val failure: Throwable?,
        val installedVersionCode: Int,
    ) {
        val newer: Boolean get() = info != null && UpdateJson.isNewer(info, installedVersionCode)
        val mandatory: Boolean get() = info != null && UpdateJson.isMandatory(info, installedVersionCode)
    }

    fun installedVersionCode(context: android.content.Context): Int =
        runCatching {
            context.packageManager.getPackageInfo(context.packageName, 0).let { info ->
                @Suppress("DEPRECATION")
                info.versionCode
            }
        }.getOrDefault(BuildConfig.VERSION_CODE)

    fun installedVersionName(context: android.content.Context): String =
        runCatching { context.packageManager.getPackageInfo(context.packageName, 0).versionName }
            .getOrNull() ?: BuildConfig.VERSION_NAME

    fun due(
        prefs: Prefs,
        now: Long = System.currentTimeMillis(),
    ): Boolean = now - prefs.updateCheckedAt > INTERVAL_MS

    fun check(
        context: android.content.Context,
        prefs: Prefs,
        url: String = UpdateApi.MANIFEST_URL,
    ): Outcome {
        val installed = installedVersionCode(context)
        val outcome =
            runCatching { UpdateApi.manifest(url) }.let { result ->
                Outcome(result.getOrNull(), result.exceptionOrNull(), installed)
            }
        prefs.updateCheckedAt = System.currentTimeMillis()
        prefs.updateResult =
            when {
                outcome.info == null -> RESULT_FAILED
                outcome.newer -> outcome.info.versionName
                else -> RESULT_CURRENT
            }
        // once nothing newer is published the notification for the old release would only mislead
        if (!outcome.newer) UpdateNotifications.cancel(context)
        return outcome
    }

    const val RESULT_CURRENT = "up-to-date"
    const val RESULT_FAILED = "failed"
}
