package com.bhnsoftech.tempmailpro

import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.fragment.app.FragmentManager
import com.google.android.material.bottomsheet.BottomSheetDialogFragment
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import java.util.concurrent.Executors

/**
 * The addresses the app remembers, with an unread count each. Tapping one makes it active; removing an
 * entry only forgets it locally, so the account stays alive on the server.
 */
class AccountsSheet : BottomSheetDialogFragment() {
    private lateinit var prefs: Prefs
    private lateinit var accountsView: LinearLayout
    private val io = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private var accounts: List<SavedAccount> = emptyList()

    override fun getTheme(): Int = R.style.ThemeOverlay_TempMailPro_BottomSheet

    override fun onCreateView(
        inflater: LayoutInflater,
        container: ViewGroup?,
        savedInstanceState: Bundle?,
    ): View = inflater.inflate(R.layout.sheet_accounts, container, false)

    override fun onViewCreated(
        view: View,
        savedInstanceState: Bundle?,
    ) {
        prefs = Prefs(requireContext())
        accountsView = view.findViewById(R.id.accounts)
        accounts = prefs.accounts
        view.findViewById<View>(R.id.newAddressButton).setOnClickListener {
            notify(RESULT_NEW)
            dismiss()
        }
        render()
        loadUnread()
    }

    override fun onDestroyView() {
        main.removeCallbacksAndMessages(null)
        io.shutdownNow()
        super.onDestroyView()
    }

    private fun render() {
        accountsView.removeAllViews()
        val active = prefs.address
        accounts.forEach { account ->
            accountsView.addView(row(account, account.address == active))
        }
    }

    private fun row(
        account: SavedAccount,
        isActive: Boolean,
    ): View {
        val row = layoutInflater.inflate(R.layout.item_saved_account, accountsView, false)
        row.findViewById<ImageView>(R.id.activeCheck).visibility = if (isActive) View.VISIBLE else View.INVISIBLE
        row.findViewById<TextView>(R.id.accountAddress).text = account.address
        val badge = row.findViewById<TextView>(R.id.unreadBadge)
        if (account.dead) {
            badge.text = getString(R.string.address_expired_badge)
            badge.visibility = View.VISIBLE
        } else if (account.unread > 0) {
            badge.text = getString(R.string.unread_badge, account.unread)
            badge.visibility = View.VISIBLE
        }
        val forget = row.findViewById<View>(R.id.forgetAddress)
        forget.visibility = if (isActive) View.GONE else View.VISIBLE
        forget.setOnClickListener { confirmForget(account) }
        row.setOnClickListener {
            when {
                isActive -> dismiss()
                account.dead ->
                    Toast.makeText(requireContext(), R.string.address_expired_hint, Toast.LENGTH_LONG).show()
                else -> switchTo(account)
            }
        }
        return row
    }

    private fun switchTo(account: SavedAccount) {
        prefs.saveAccount(account.address, account.password, account.accountId, account.token, account.domain)
        notify(RESULT_SWITCHED)
        dismiss()
    }

    private fun confirmForget(account: SavedAccount) {
        val dialog =
            MaterialAlertDialogBuilder(requireContext())
                .setTitle(account.address)
                .setMessage(R.string.forget_address_hint)
                .setNegativeButton(R.string.cancel, null)
                .setPositiveButton(R.string.forget_address) { _, _ ->
                    accounts = SavedAccounts.remove(accounts, account.address)
                    prefs.accounts = accounts
                    render()
                }.create()
        dialog.show()
    }

    private fun loadUnread() {
        val snapshot = accounts
        if (snapshot.isEmpty()) return
        io.execute {
            var current = snapshot
            snapshot.forEach { account ->
                val onFresh: (String) -> Unit = { fresh -> current = SavedAccounts.withToken(current, account.address, fresh) }
                val unread = runCatching { unreadFor(account, onFresh) }
                current =
                    if (unread.isSuccess) {
                        SavedAccounts.withDead(
                            SavedAccounts.withUnread(current, account.address, unread.getOrDefault(0)),
                            account.address,
                            false,
                        )
                    } else {
                        val dead = SessionRecovery.isDeadSession(unread.exceptionOrNull() ?: RuntimeException())
                        SavedAccounts.withDead(current, account.address, dead)
                    }
            }
            prefs.accounts = current
            main.post {
                if (isAdded && view != null) {
                    accounts = current
                    render()
                }
            }
        }
    }

    private fun unreadFor(
        account: SavedAccount,
        onFresh: (String) -> Unit,
    ): Int =
        withFreshToken(
            token = account.token,
            reLogin = { Api.login(account.address, account.password) },
            onFresh = onFresh,
        ) { token -> Api.messages(token).count { !it.seen } }

    private fun notify(result: String) {
        parentFragmentManager.setFragmentResult(
            RESULT_KEY,
            Bundle().apply { putString(RESULT, result) },
        )
    }

    companion object {
        const val RESULT_KEY = "accounts_sheet"
        const val RESULT = "result"
        const val RESULT_SWITCHED = "switched"
        const val RESULT_NEW = "new"

        fun show(manager: FragmentManager) {
            AccountsSheet().show(manager, "accounts")
        }
    }
}
