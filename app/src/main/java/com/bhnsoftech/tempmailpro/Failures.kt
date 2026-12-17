package com.bhnsoftech.tempmailpro

import java.io.IOException

/**
 * One place that decides what a failed request means, so every screen tells the user the same story: the address
 * is gone, the message itself is gone, we are being throttled, the network is down, or it is simply unexpected.
 */
internal enum class FailureKind { DEAD, GONE, THROTTLED, OFFLINE, GENERIC }

internal object Failures {
    fun kind(t: Throwable): FailureKind =
        when {
            SessionRecovery.isDeadSession(t) -> FailureKind.DEAD
            t is ApiException && t.status == 404 -> FailureKind.GONE
            RateLimit.isThrottled(t) -> FailureKind.THROTTLED
            t is IOException -> FailureKind.OFFLINE
            else -> FailureKind.GENERIC
        }

    /** The label for the action button: only a message that no longer exists is not worth retrying. */
    fun actionRes(kind: FailureKind): Int = if (kind == FailureKind.GONE) R.string.back else R.string.retry
}
