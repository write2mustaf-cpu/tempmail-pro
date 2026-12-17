package com.bhnsoftech.tempmailpro

/**
 * One line of the update history. It is stored as text rather than as objects because it outlives the process, and
 * it is deliberately small: five entries answer "what happened last time" without becoming a log file.
 */
data class UpdateAttempt(
    val at: Long,
    val version: String,
    val result: Result,
    val detail: String? = null,
    val detailArg: String? = null,
) {
    enum class Result { STARTED, RESUMED, READY, FAILED, CANCELLED }

    fun encode(): String =
        listOf(at.toString(), clean(version), result.name, clean(detail.orEmpty()), clean(detailArg.orEmpty()))
            .joinToString("|")

    companion object {
        const val MAX = 5

        fun append(
            existing: List<UpdateAttempt>,
            entry: UpdateAttempt,
        ): List<UpdateAttempt> = (listOf(entry) + existing).take(MAX)

        fun decode(raw: String?): UpdateAttempt? {
            val parts = raw?.split('|') ?: return null
            if (parts.size != 5) return null
            val at = parts[0].toLongOrNull() ?: return null
            val result = Result.entries.firstOrNull { it.name == parts[2] } ?: return null
            if (at <= 0L || parts[1].isBlank()) return null
            return UpdateAttempt(at, parts[1], result, parts[3].ifBlank { null }, parts[4].ifBlank { null })
        }

        private fun clean(value: String): String = value.replace('|', ' ').replace('\n', ' ')
    }
}
