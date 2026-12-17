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
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.updatePadding
import androidx.core.widget.NestedScrollView
import androidx.fragment.app.FragmentManager
import com.google.android.material.bottomsheet.BottomSheetBehavior
import com.google.android.material.bottomsheet.BottomSheetDialog
import com.google.android.material.bottomsheet.BottomSheetDialogFragment
import com.google.android.material.button.MaterialButton
import com.google.android.material.color.MaterialColors
import java.text.DateFormat
import java.util.Date
import java.util.concurrent.Executors
import com.google.android.material.R as MaterialR

/**
 * The sheet opens at full height and drags away only from the top of the content. Anywhere else the drag belongs to
 * the content, otherwise the sheet swallows the gesture that was meant to scroll back up.
 */
internal object UpdateSheetScroll {
    fun bind(
        behavior: BottomSheetBehavior<*>,
        scroll: NestedScrollView,
    ) {
        behavior.isFitToContents = false
        behavior.skipCollapsed = true
        behavior.expandedOffset = 0
        behavior.state = BottomSheetBehavior.STATE_EXPANDED
        behavior.isDraggable = !scroll.canScrollVertically(-1)
        scroll.setOnScrollChangeListener { _, _, _, _, _ ->
            behavior.isDraggable = !scroll.canScrollVertically(-1)
        }
    }
}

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
    private lateinit var logTitle: View
    private lateinit var log: TextView
    private lateinit var scroll: NestedScrollView
    private lateinit var footer: View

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
        logTitle = view.findViewById(R.id.updatesLogTitle)
        log = view.findViewById(R.id.updatesLog)
        scroll = view.findViewById(R.id.updatesScroll)
        footer = view.findViewById(R.id.updatesFooter)
        keepFooterAboveSystemBars()
        SupportLinksView.render(
            requireContext(),
            view.findViewById<LinearLayout>(R.id.supportLinks),
            grouped = true,
        ) { Toast.makeText(requireContext(), R.string.copied_to_clipboard, Toast.LENGTH_SHORT).show() }

        if (arguments?.getBoolean(ARG_LINKS_ONLY) == true) {
            footer.visibility = View.GONE
            status.visibility = View.GONE
            installed.visibility = View.GONE
            lastCheck.visibility = View.GONE
        }
        checkButton.setOnClickListener { check(manual = true) }
        resumeButton.setOnClickListener { resume() }
        deleteButton.setOnClickListener { discard() }
        render()
        renderPending()
        renderLog()
    }

    override fun onStart() {
        super.onStart()
        val behavior = (dialog as? BottomSheetDialog)?.behavior ?: return
        UpdateSheetScroll.bind(behavior, scroll)
    }

    private fun keepFooterAboveSystemBars() {
        val base = resources.getDimensionPixelSize(R.dimen.space_gap)
        ViewCompat.setOnApplyWindowInsetsListener(footer) { view, insets ->
            view.updatePadding(bottom = base + insets.getInsets(WindowInsetsCompat.Type.navigationBars()).bottom)
            insets
        }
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

    /** Five lines are enough to answer "what happened last time" without turning the sheet into a log viewer. */
    private fun renderLog() {
        val attempts = prefs.updateLog
        if (attempts.isEmpty()) {
            logTitle.visibility = View.GONE
            log.visibility = View.GONE
            return
        }
        val format = DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT)
        log.text =
            attempts.joinToString("\n") { attempt ->
                requireContext().getString(
                    R.string.updates_log_line,
                    attempt.version,
                    format.format(Date(attempt.at)),
                    reason(attempt) ?: requireContext().getString(label(attempt.result)),
                )
            }
        logTitle.visibility = View.VISIBLE
        log.visibility = View.VISIBLE
    }

    private fun reason(attempt: UpdateAttempt): String? {
        if (attempt.result != UpdateAttempt.Result.FAILED) return null
        val reason = UpdateReason.entries.firstOrNull { it.name == attempt.detail } ?: return null
        val res = reasonRes(reason)
        val text = attempt.detailArg?.let { requireContext().getString(res, it) } ?: requireContext().getString(res)
        return requireContext().getString(R.string.updates_log_failed_reason, text)
    }

    private fun reasonRes(reason: UpdateReason): Int =
        when (reason) {
            UpdateReason.SIGNATURE -> R.string.update_failed_signature
            UpdateReason.CORRUPT -> R.string.update_failed_corrupt
            UpdateReason.INCOMPLETE -> R.string.update_failed_incomplete
            UpdateReason.RATE_LIMIT -> R.string.error_rate_limited_seconds
            UpdateReason.MISSING -> R.string.update_failed_missing
            UpdateReason.HTTP -> R.string.update_failed_http
            UpdateReason.OFFLINE -> R.string.error_network
            UpdateReason.UNKNOWN -> R.string.update_failed_unknown
        }

    private fun label(result: UpdateAttempt.Result): Int =
        when (result) {
            UpdateAttempt.Result.STARTED -> R.string.updates_log_started
            UpdateAttempt.Result.RESUMED -> R.string.updates_log_resumed
            UpdateAttempt.Result.READY -> R.string.updates_log_ready
            UpdateAttempt.Result.FAILED -> R.string.updates_log_failed
            UpdateAttempt.Result.CANCELLED -> R.string.updates_log_cancelled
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
                renderLog()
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
