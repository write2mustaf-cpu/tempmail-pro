package com.bhnsoftech.tempmailpro

import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.fragment.app.FragmentManager
import com.google.android.material.bottomsheet.BottomSheetDialogFragment
import com.google.android.material.button.MaterialButton
import java.text.DateFormat
import java.util.Date
import java.util.concurrent.Executors

/**
 * The settings section: what is installed, when it was last checked, a button that checks on demand, and the
 * official links — the same cards the update dialog shows.
 */
class UpdatesSheet : BottomSheetDialogFragment() {
    private lateinit var prefs: Prefs
    private val io = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private lateinit var installed: TextView
    private lateinit var lastCheck: TextView
    private lateinit var result: TextView
    private lateinit var checkButton: MaterialButton
    private lateinit var progress: View

    override fun getTheme(): Int = R.style.ThemeOverlay_TempMailPro_BottomSheet

    override fun onCreateView(
        inflater: LayoutInflater,
        container: ViewGroup?,
        savedInstanceState: Bundle?,
    ): View = inflater.inflate(R.layout.sheet_updates, container, false)

    override fun onViewCreated(
        view: View,
        savedInstanceState: Bundle?,
    ) {
        prefs = Prefs(requireContext())
        installed = view.findViewById(R.id.updatesInstalled)
        lastCheck = view.findViewById(R.id.updatesLastCheck)
        result = view.findViewById(R.id.updatesResult)
        checkButton = view.findViewById(R.id.updatesCheck)
        progress = view.findViewById(R.id.updatesProgress)
        SupportLinksView.render(
            requireContext(),
            view.findViewById<LinearLayout>(R.id.supportLinks),
        ) { Toast.makeText(requireContext(), R.string.copied_to_clipboard, Toast.LENGTH_SHORT).show() }

        if (arguments?.getBoolean(ARG_LINKS_ONLY) == true) {
            view.findViewById<View>(R.id.updatesCheck).visibility = View.GONE
            view.findViewById<View>(R.id.updatesResult).visibility = View.GONE
            view.findViewById<View>(R.id.updatesInstalled).visibility = View.GONE
            view.findViewById<View>(R.id.updatesLastCheck).visibility = View.GONE
        }
        checkButton.setOnClickListener { check(manual = true) }
        render()
    }

    override fun onDestroyView() {
        main.removeCallbacksAndMessages(null)
        io.shutdownNow()
        super.onDestroyView()
    }

    private fun render() {
        val context = requireContext()
        installed.text =
            context.getString(
                R.string.updates_installed,
                UpdateChecker.installedVersionName(context),
                UpdateChecker.installedVersionCode(context),
            )
        lastCheck.text =
            if (prefs.updateCheckedAt <= 0L) {
                context.getString(R.string.updates_never)
            } else {
                context.getString(
                    R.string.updates_last_check,
                    DateFormat
                        .getDateTimeInstance(DateFormat.MEDIUM, DateFormat.SHORT)
                        .format(Date(prefs.updateCheckedAt)),
                )
            }
        result.text =
            when (prefs.updateResult) {
                null -> context.getString(R.string.update_result_unknown)
                UpdateChecker.RESULT_CURRENT -> context.getString(R.string.update_result_current)
                UpdateChecker.RESULT_FAILED -> context.getString(R.string.update_result_failed)
                else -> context.getString(R.string.update_result_available, prefs.updateResult.orEmpty())
            }
    }

    private fun check(manual: Boolean) {
        checkButton.isEnabled = false
        progress.visibility = View.VISIBLE
        io.execute {
            val outcome = UpdateChecker.check(requireContext(), prefs)
            main.post {
                if (!isAdded) return@post
                checkButton.isEnabled = true
                progress.visibility = View.GONE
                render()
                when {
                    outcome.newer -> UpdateDialog(requireContext(), outcome.info!!, outcome.mandatory).show()
                    outcome.info == null ->
                        Toast.makeText(requireContext(), R.string.update_result_failed, Toast.LENGTH_LONG).show()
                    manual -> Toast.makeText(requireContext(), R.string.update_result_current, Toast.LENGTH_SHORT).show()
                }
            }
        }
    }

    companion object {
        private const val ARG_LINKS_ONLY = "links_only"

        fun show(
            manager: FragmentManager,
            linksOnly: Boolean = false,
        ) {
            UpdatesSheet()
                .apply { arguments = Bundle().apply { putBoolean(ARG_LINKS_ONLY, linksOnly) } }
                .show(manager, "updates")
        }
    }
}
