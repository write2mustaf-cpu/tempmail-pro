package com.bhnsoftech.tempmailpro

import android.content.res.ColorStateList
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
import com.google.android.material.color.MaterialColors
import java.text.DateFormat
import java.util.Date
import java.util.concurrent.Executors
import com.google.android.material.R as MaterialR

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
    private lateinit var status: TextView
    private lateinit var checkButton: MaterialButton
    private lateinit var progress: View
    private lateinit var pendingBox: View
    private lateinit var pendingText: TextView
    private lateinit var resumeButton: MaterialButton
    private lateinit var deleteButton: MaterialButton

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
        status = view.findViewById(R.id.updatesStatus)
        checkButton = view.findViewById(R.id.updatesCheck)
        progress = view.findViewById(R.id.updatesProgress)
        pendingBox = view.findViewById(R.id.updatesPendingBox)
        pendingText = view.findViewById(R.id.updatesPendingText)
        resumeButton = view.findViewById(R.id.updatesResume)
        deleteButton = view.findViewById(R.id.updatesDelete)
        SupportLinksView.render(
            requireContext(),
            view.findViewById<LinearLayout>(R.id.supportLinks),
            grouped = true,
        ) { Toast.makeText(requireContext(), R.string.copied_to_clipboard, Toast.LENGTH_SHORT).show() }

        if (arguments?.getBoolean(ARG_LINKS_ONLY) == true) {
            checkButton.visibility = View.GONE
            status.visibility = View.GONE
            installed.visibility = View.GONE
            lastCheck.visibility = View.GONE
        }
        checkButton.setOnClickListener { check(manual = true) }
        resumeButton.setOnClickListener { resume() }
        deleteButton.setOnClickListener { discard() }
        render()
        renderPending()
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
                R.string.updates_version_value,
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
        val state = UpdateStates.of(prefs.updateResult)
        status.text =
            when (state) {
                UpdateState.UNKNOWN -> context.getString(R.string.updates_status_unknown)
                UpdateState.CURRENT -> context.getString(R.string.updates_status_current)
                UpdateState.FAILED -> context.getString(R.string.updates_status_failed)
                UpdateState.AVAILABLE ->
                    context.getString(R.string.updates_status_available, prefs.updateResult.orEmpty())
            }
        val (background, foreground) =
            when (state) {
                UpdateState.CURRENT -> MaterialR.attr.colorSecondaryContainer to MaterialR.attr.colorOnSecondaryContainer
                UpdateState.AVAILABLE -> MaterialR.attr.colorPrimaryContainer to MaterialR.attr.colorOnPrimaryContainer
                UpdateState.FAILED -> MaterialR.attr.colorErrorContainer to MaterialR.attr.colorOnErrorContainer
                UpdateState.UNKNOWN -> MaterialR.attr.colorSurfaceContainerHighest to MaterialR.attr.colorOnSurfaceVariant
            }
        status.backgroundTintList = ColorStateList.valueOf(MaterialColors.getColor(status, background))
        status.setTextColor(MaterialColors.getColor(status, foreground))
    }

    /** A file left half downloaded is worth showing: the user can finish it or throw it away. */
    private fun renderPending() {
        val pending = prefs.updatePending
        if (pending == null) {
            pendingBox.visibility = View.GONE
            return
        }
        val context = requireContext()
        io.execute {
            val size = UpdateDownloader.file(context, pending.versionName).length()
            main.post {
                if (!isAdded) return@post
                if (size <= 0L) {
                    pendingBox.visibility = View.GONE
                    return@post
                }
                pendingText.text =
                    context.getString(
                        R.string.updates_pending_line,
                        pending.versionName,
                        ByteSize.format(size),
                        ByteSize.format(pending.sizeBytes),
                    )
                pendingBox.visibility = View.VISIBLE
            }
        }
    }

    private fun resume() {
        Toast.makeText(requireContext(), R.string.updates_pending_resumed, Toast.LENGTH_SHORT).show()
        io.execute { UpdateDownloads.resumeInterrupted(requireContext()) }
        dismissAllowingStateLoss()
    }

    private fun discard() {
        io.execute {
            discardPending(requireContext())
            main.post {
                if (!isAdded) return@post
                Toast.makeText(requireContext(), R.string.updates_pending_deleted, Toast.LENGTH_SHORT).show()
                renderPending()
            }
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
                renderPending()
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
