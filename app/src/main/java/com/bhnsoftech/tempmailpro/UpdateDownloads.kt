package com.bhnsoftech.tempmailpro

import android.content.Context
import android.os.Handler
import android.os.Looper
import java.io.File
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

/**
 * The download lives here, not in the dialog: closing the sheet, rotating the screen or opening the app again must
 * not throw away 36 MB of progress. Anyone can watch the same run, and the notification reports it while the app is
 * out of sight.
 */
internal object UpdateDownloads {
    sealed interface State {
        data object Idle : State

        data class Running(
            val versionCode: Int,
            val bytes: Long,
            val total: Long,
        ) : State {
            val percent: Int get() = if (total <= 0) 0 else ((bytes * 100) / total).toInt().coerceIn(0, 100)
        }

        data class Ready(
            val versionCode: Int,
            val file: File,
        ) : State

        data class Failed(
            val versionCode: Int,
            val error: Throwable,
        ) : State
    }

    private val listeners = CopyOnWriteArrayList<(State) -> Unit>()
    private val executor = Executors.newSingleThreadExecutor()
    private val cancelled = AtomicBoolean(false)
    private val main = Handler(Looper.getMainLooper())

    @Volatile private var current: State = State.Idle
    private var lastPercent = -1

    fun state(): State = current

    /** Replays the current state at once, so a view that opens mid-download shows the progress it missed. */
    fun observe(listener: (State) -> Unit): () -> Unit {
        listeners += listener
        listener(current)
        return { listeners -= listener }
    }

    /** Starts the download, or joins the one already running for this version. */
    fun start(
        context: Context,
        info: UpdateInfo,
    ) {
        val state = current
        if (state is State.Running && state.versionCode == info.versionCode) return
        if (state is State.Ready && state.versionCode == info.versionCode) return
        val app = context.applicationContext
        readyFile(app, info)?.let {
            publish(app, State.Ready(info.versionCode, it))
            return
        }
        cancelled.set(false)
        lastPercent = -1
        publish(app, State.Running(info.versionCode, 0, info.sizeBytes))
        executor.execute { run(app, info) }
    }

    fun cancel(context: Context) {
        cancelled.set(true)
        publish(context.applicationContext, State.Idle)
    }

    /** A verified file already on disk, so the sheet can offer the installer without downloading again. */
    fun readyFile(
        context: Context,
        info: UpdateInfo,
    ): File? {
        val cached = UpdateDownloader.file(context, info)
        val complete = cached.exists() && cached.length() == info.sizeBytes
        return cached.takeIf { complete && UpdateDownloader.digestMatches(cached, info.sha256) }
    }

    private fun run(
        app: Context,
        info: UpdateInfo,
    ) {
        val outcome =
            UpdateDownloader.download(
                app,
                info,
                onProgress = { publish(app, State.Running(info.versionCode, it.bytes, it.total)) },
                isCancelled = { cancelled.get() },
            )
        val next =
            when (outcome) {
                is UpdateDownloader.Outcome.Ready -> State.Ready(info.versionCode, outcome.file)
                is UpdateDownloader.Outcome.Failed ->
                    if (cancelled.get()) State.Idle else State.Failed(info.versionCode, outcome.error)
            }
        publish(app, next)
    }

    private fun publish(
        context: Context,
        state: State,
    ) {
        current = state
        notify(context, state)
        main.post { listeners.forEach { it(state) } }
    }

    private fun notify(
        context: Context,
        state: State,
    ) {
        when (state) {
            is State.Running -> {
                // one notification per percent would flood the shade, and the shade is not the only reader
                if (state.percent == lastPercent && state.bytes > 0) return
                lastPercent = state.percent
                UpdateNotifications.progress(context, state.percent)
            }
            is State.Ready -> UpdateNotifications.ready(context, state.versionCode, state.file)
            is State.Failed, State.Idle -> UpdateNotifications.clear(context)
        }
    }
}
