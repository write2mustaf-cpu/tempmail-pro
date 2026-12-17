package com.bhnsoftech.tempmailpro

/** What the last check left behind, as the settings card shows it. */
internal enum class UpdateState { UNKNOWN, CURRENT, AVAILABLE, FAILED }

internal object UpdateStates {
    fun of(result: String?): UpdateState =
        when (result) {
            null -> UpdateState.UNKNOWN
            UpdateChecker.RESULT_CURRENT -> UpdateState.CURRENT
            UpdateChecker.RESULT_FAILED -> UpdateState.FAILED
            else -> UpdateState.AVAILABLE
        }
}
