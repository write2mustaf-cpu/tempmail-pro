package com.bhnsoftech.tempmailpro

/**
 * The inbox read shared by the background workers. Only a 401 means the address itself is gone: a timeout, a
 * 429 or a 503 says nothing about it, so those leave every saved account untouched and are retried later.
 */
internal object InboxFetch {
    enum class Outcome { REPLACE, MARK_DEAD, SKIP }

    /** [messages] is null when the account could not be read, and the caller should skip it. */
    class Result(
        val messages: List<MailSummary>?,
        val accounts: List<SavedAccount>,
        /** The failure behind an empty [messages], so the caller can decide whether a retry is worth it. */
        val failure: Throwable? = null,
    )

    fun outcome(
        failure: Throwable,
        isActive: Boolean,
    ): Outcome =
        when {
            !SessionRecovery.isDeadSession(failure) -> Outcome.SKIP
            isActive -> Outcome.REPLACE
            else -> Outcome.MARK_DEAD
        }

    fun fetch(
        prefs: Prefs,
        accounts: List<SavedAccount>,
        account: SavedAccount,
    ): Result {
        var current = accounts
        val onFresh: (String) -> Unit = { fresh -> current = SavedAccounts.withToken(current, account.address, fresh) }
        val attempt =
            runCatching {
                withFreshToken(
                    token = account.token,
                    reLogin = { Api.login(account.address, account.password) },
                    onFresh = onFresh,
                ) { token -> Api.messages(token) }
            }
        attempt.getOrNull()?.let { messages ->
            return Result(messages, SavedAccounts.withDead(current, account.address, false))
        }
        val failure = attempt.exceptionOrNull() ?: ApiException(0, "empty answer")

        when (outcome(failure, SessionRecovery.isActive(prefs.address, account))) {
            Outcome.SKIP -> return Result(null, current, failure)
            Outcome.MARK_DEAD -> return Result(null, SavedAccounts.withDead(current, account.address, true), failure)
            Outcome.REPLACE -> Unit
        }

        val recovered =
            runCatching { SessionRecovery.recover(prefs) }.getOrNull()
                ?: return Result(null, SavedAccounts.withDead(current, account.address, true), failure)
        val token = prefs.token ?: return Result(null, current, failure)
        val retried = runCatching { Api.messages(token) }.getOrNull() ?: return Result(null, current, failure)
        return Result(retried, SavedAccounts.withDead(prefs.accounts, recovered, false))
    }
}
