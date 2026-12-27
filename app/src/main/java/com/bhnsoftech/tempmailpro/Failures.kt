package com.bhnsoftech.tempmailpro

import android.content.Context
import java.io.IOException

/**
 * One place that decides what a failed request means, so every screen tells the user the same story: the address
 * is gone, the message itself is gone, we are being throttled, the network is down, or it is simply unexpected.
 */
internal enum class FailureKind { DEAD, GONE, THROTTLED, OFFLINE, SERVER, GENERIC }

internal object Failures {
    fun kind(t: Throwable): FailureKind =
        when {
            SessionRecovery.isDeadSession(t) -> FailureKind.DEAD
            t is ApiException && t.status == 404 && looksLikeProviderJson(t.body) -> FailureKind.GONE
            RateLimit.isThrottled(t) -> FailureKind.THROTTLED
            // A gateway/proxy answered HTML or plain text: that is the platform, not the mailbox.
            t is ApiException && t.status == 404 -> FailureKind.SERVER
            t is ApiException && (t.status == 502 || t.status == 504) && !t.body.contains("\"provider\"") -> FailureKind.SERVER
            t is UnexpectedResponseException -> FailureKind.GENERIC
            t is IOException -> FailureKind.OFFLINE
            else -> FailureKind.GENERIC
        }

    private fun looksLikeProviderJson(body: String): Boolean {
        val text = body.trimStart()
        return text.startsWith("{") || text.startsWith("[")
    }

    /** The label for the action button: only a message that no longer exists is not worth retrying. */
    fun actionRes(kind: FailureKind): Int = if (kind == FailureKind.GONE) R.string.back else R.string.retry

    /**
     * A sentence that names the provider instead of showing a bare status code. The retry button belongs to the
     * caller, so the text only has to explain what happened and what the user can do.
     */
    fun message(
        context: Context,
        t: Throwable,
        provider: String,
    ): String {
        val raw = provider.trim()
        val name = raw.ifBlank { context.getString(R.string.provider_unknown) }
        return when (kind(t)) {
            FailureKind.DEAD -> context.getString(R.string.error_provider_session, name)
            FailureKind.GONE ->
                if (raw.isBlank()) {
                    context.getString(R.string.error_message_gone)
                } else {
                    context.getString(R.string.error_provider_not_found, name)
                }
            FailureKind.THROTTLED -> context.getString(R.string.error_provider_busy, name, RateLimit.seconds(t))
            FailureKind.SERVER -> context.getString(R.string.error_server_unavailable, (t as ApiException).status)
            FailureKind.OFFLINE -> context.getString(R.string.error_provider_offline, name)
            FailureKind.GENERIC ->
                if (t is ApiException) {
                    context.getString(R.string.error_provider_status, name, t.status)
                } else {
                    context.getString(R.string.error_provider_generic, name)
                }
        }
    }
}
