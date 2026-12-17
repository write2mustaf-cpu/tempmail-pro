package com.bhnsoftech.tempmailpro

/** A message the update dialog can show as-is: a string resource, plus the one value it may need. */
internal data class UpdateFailure(
    val res: Int,
    val arg: String? = null,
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
            error is ApiException && error.status == FOREIGN_KEY -> UpdateFailure(R.string.update_failed_signature)
            error is ApiException && error.status == CORRUPT -> UpdateFailure(R.string.update_failed_corrupt)
            error is ApiException && error.status == INCOMPLETE -> UpdateFailure(R.string.update_failed_incomplete)
            RateLimit.isThrottled(error) ->
                UpdateFailure(R.string.error_rate_limited_seconds, RateLimit.seconds(error).toString())
            error is ApiException && error.status == 404 -> UpdateFailure(R.string.update_failed_missing)
            error is ApiException -> UpdateFailure(R.string.update_failed_http, error.status.toString())
            Failures.kind(error) == FailureKind.OFFLINE -> UpdateFailure(R.string.error_network)
            else -> UpdateFailure(R.string.update_failed_unknown)
        }
}
