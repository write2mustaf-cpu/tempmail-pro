package com.bhnsoftech.tempmailpro

/**
 * The inbox read shared by the background workers. A dead address is replaced once — but only when it is the
 * address the user is looking at; the other saved addresses are marked dead and left alone.
 */
internal object InboxFetch {
    /** [messages] is null when the account could not be read, and the caller should skip it. */
    class Result(
        val messages: List<MailSummary>?,
        val accounts: List<SavedAccount>,
    )

    fun fetch(
        prefs: Prefs,
        accounts: List<SavedAccount>,
        account: SavedAccount,
    ): Result {
        var current = accounts
        val onFresh: (String) -> Unit = { fresh -> current = SavedAccounts.withToken(current, account.address, fresh) }
        val messages =
            runCatching {
                withFreshToken(
                    token = account.token,
                    reLogin = { Api.login(account.address, account.password) },
                    onFresh = onFresh,
                ) { token -> Api.messages(token) }
            }.getOrNull()
        if (messages != null) return Result(messages, SavedAccounts.withDead(current, account.address, false))

        if (!SessionRecovery.isActive(prefs.address, account)) {
            return Result(null, SavedAccounts.withDead(current, account.address, true))
        }
        val recovered =
            runCatching { SessionRecovery.recover(prefs) }.getOrNull()
                ?: return Result(null, SavedAccounts.withDead(current, account.address, true))
        val token = prefs.token ?: return Result(null, current)
        val retried = runCatching { Api.messages(token) }.getOrNull() ?: return Result(null, current)
        return Result(retried, SavedAccounts.withDead(prefs.accounts, recovered, false))
    }
}
