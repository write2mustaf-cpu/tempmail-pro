package com.bhnsoftech.tempmailpro

/** The stable name of a failure, so it can be stored and read back in any language. */
internal enum class UpdateReason { SIGNATURE, CORRUPT, INCOMPLETE, RATE_LIMIT, MISSING, NO_SPACE, HTTP, OFFLINE, UNKNOWN }

/** A message the update dialog can show as-is: a string resource, plus the one value it may need. */
internal data class UpdateFailure(
    val res: Int,
    val arg: String? = null,
    val reason: UpdateReason = UpdateReason.UNKNOWN,
)

/**
 * Turns a download failure into something the user can act on. "Something went wrong" is the one answer that
 * helps nobody, so every case names its cause: a truncated file, a corrupted one, a foreign signature, or the
 * status the server actually returned.
 */
internal object UpdateFailures {
    private const val INCOMPLETE = 416
    private const val CORRUPT = 422
    private const val FOREIGN_KEY = 423

    fun of(error: Throwable): UpdateFailure =
        when {
            error is ApiException && error.status == FOREIGN_KEY ->
                UpdateFailure(R.string.update_failed_signature, reason = UpdateReason.SIGNATURE)
            error is ApiException && error.status == CORRUPT ->
                UpdateFailure(R.string.update_failed_corrupt, reason = UpdateReason.CORRUPT)
            error is ApiException && error.status == INCOMPLETE ->
                UpdateFailure(R.string.update_failed_incomplete, reason = UpdateReason.INCOMPLETE)
            error is ApiException && error.status == UpdateSpace.INSUFFICIENT ->
                UpdateFailure(R.string.update_failed_space, error.body, UpdateReason.NO_SPACE)
            RateLimit.isThrottled(error) ->
                UpdateFailure(
                    R.string.error_rate_limited_seconds,
                    RateLimit.seconds(error).toString(),
                    UpdateReason.RATE_LIMIT,
                )
            error is ApiException && error.status == 404 ->
                UpdateFailure(R.string.update_failed_missing, reason = UpdateReason.MISSING)
            error is ApiException ->
                UpdateFailure(R.string.update_failed_http, error.status.toString(), UpdateReason.HTTP)
            Failures.kind(error) == FailureKind.OFFLINE ->
                UpdateFailure(R.string.error_network, reason = UpdateReason.OFFLINE)
            else -> UpdateFailure(R.string.update_failed_unknown)
        }
}
