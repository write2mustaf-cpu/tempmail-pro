package com.bhnsoftech.tempmailpro

import org.json.JSONObject

/**
 * The manifest a release publishes as `version.json`. Nothing here trusts the server: an entry without a proper
 * https URL and a 64-character digest is rejected, because the download is only as safe as its checksum.
 */
data class UpdateInfo(
    val versionCode: Int,
    val versionName: String,
    val sizeBytes: Long,
    val sha256: String,
    val apkUrl: String,
    val mandatory: Boolean,
    val minSupportedVersionCode: Int,
    val changelog: List<String>,
    val publishedAt: String,
)

internal object UpdateJson {
    private val DIGEST = Regex("^[0-9a-f]{64}$")

    fun parse(text: String): UpdateInfo? =
        runCatching {
            val json = JSONObject(text)
            val info =
                UpdateInfo(
                    versionCode = json.optInt("versionCode", 0),
                    versionName = json.optString("versionName").trim(),
                    sizeBytes = json.optLong("sizeBytes", 0L),
                    sha256 = json.optString("sha256").trim().lowercase(),
                    apkUrl = json.optString("apkUrl").trim(),
                    mandatory = json.optBoolean("mandatory", false),
                    minSupportedVersionCode = json.optInt("minSupportedVersionCode", 0),
                    changelog = bullets(json.optJSONArray("changelog")),
                    publishedAt = json.optString("publishedAt").trim(),
                )
            if (!isUsable(info)) null else info
        }.getOrNull()

    private fun bullets(array: org.json.JSONArray?): List<String> {
        if (array == null) return emptyList()
        return (0 until array.length()).mapNotNull { i ->
            array.optString(i).trim().takeIf { it.isNotEmpty() }
        }
    }

    private fun isUsable(info: UpdateInfo): Boolean =
        info.versionCode > 0 &&
            info.versionName.isNotEmpty() &&
            info.apkUrl.startsWith("https://") &&
            DIGEST.matches(info.sha256) &&
            info.sizeBytes > 0

    fun isNewer(
        info: UpdateInfo,
        installedVersionCode: Int,
    ): Boolean = info.versionCode > installedVersionCode

    /** A release can force the update either by flagging itself or by raising the floor the app still accepts. */
    fun isMandatory(
        info: UpdateInfo,
        installedVersionCode: Int,
    ): Boolean = info.mandatory || (info.minSupportedVersionCode > 0 && installedVersionCode < info.minSupportedVersionCode)

    fun sizeLabel(bytes: Long): String =
        when {
            bytes >= 1024L * 1024 -> String.format(java.util.Locale.US, "%.1f MB", bytes / (1024.0 * 1024.0))
            bytes >= 1024L -> String.format(java.util.Locale.US, "%.0f KB", bytes / 1024.0)
            else -> "$bytes B"
        }
}
