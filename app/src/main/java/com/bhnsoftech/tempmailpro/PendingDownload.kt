package com.bhnsoftech.tempmailpro

import java.util.Locale

/** What a started-but-unverified transfer needs to be found and resumed later. */
data class PendingDownload(
    val versionCode: Int,
    val versionName: String,
    val sizeBytes: Long,
) {
    fun encode(): String = "$versionCode|$versionName|$sizeBytes"

    companion object {
        fun decode(raw: String?): PendingDownload? {
            val parts = raw?.split('|') ?: return null
            if (parts.size != 3) return null
            val code = parts[0].toIntOrNull() ?: return null
            val size = parts[2].toLongOrNull() ?: return null
            if (code <= 0 || size <= 0 || parts[1].isBlank()) return null
            return PendingDownload(code, parts[1], size)
        }
    }
}

/** Short, system-style sizes: the same numbers the release page shows. */
internal object ByteSize {
    fun format(bytes: Long): String =
        when {
            bytes < 1_000 -> "$bytes B"
            bytes < 1_000_000 -> String.format(Locale.US, "%.1f KB", bytes / 1_000.0)
            bytes < 1_000_000_000 -> String.format(Locale.US, "%.1f MB", bytes / 1_000_000.0)
            else -> String.format(Locale.US, "%.1f GB", bytes / 1_000_000_000.0)
        }
}
