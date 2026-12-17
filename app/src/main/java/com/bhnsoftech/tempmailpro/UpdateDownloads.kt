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
            val versionName: String,
            val file: File,
        ) : State

        data class Failed(
            val versionCode: Int,
            val versionName: String,
            val error: Throwable,
        ) : State
    }

    private val listeners = CopyOnWriteArrayList<(State) -> Unit>()
    private val executor = Executors.newSingleThreadExecutor()
    private val cancelled = AtomicBoolean(false)
    private val main = Handler(Looper.getMainLooper())

    @Volatile private var current: State = State.Idle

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
        Prefs(app).updatePending = PendingDownload(info.versionCode, info.versionName, info.sizeBytes)
        record(app, info.versionName, UpdateAttempt.Result.STARTED)
        readyFile(app, info)?.let {
            publish(app, State.Ready(info.versionCode, info.versionName, it))
            return
        }
        cancelled.set(false)
        publish(app, State.Running(info.versionCode, 0, info.sizeBytes))
        executor.execute { run(app, info) }
    }

    fun cancel(context: Context) {
        cancelled.set(true)
        val app = context.applicationContext
        pending?.versionName?.let { record(app, it, UpdateAttempt.Result.CANCELLED) }
        Prefs(app).updatePending = null
        publish(app, State.Idle)
    }

    /** The service reads this instead of parceling the whole manifest entry through an Intent. */
    @Volatile var pending: UpdateInfo? = null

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
                is UpdateDownloader.Outcome.Ready -> State.Ready(info.versionCode, info.versionName, outcome.file)
                is UpdateDownloader.Outcome.Failed ->
                    if (cancelled.get()) State.Idle else State.Failed(info.versionCode, info.versionName, outcome.error)
            }
        publish(app, next)
    }

    /**
     * Picks up a transfer the process did not finish: only a file that is still short of the published size counts,
     * so a run that failed for a reason the downloader already cleaned up is not restarted on every launch.
     */
    fun resumeInterrupted(context: Context) {
        val prefs = Prefs(context)
        val pending = prefs.updatePending ?: return
        val info = runCatching { UpdateApi.manifest() }.getOrNull()
        if (info == null || info.versionCode != pending.versionCode) {
            // the published version moved on: the bytes on disk belong to a build nobody will be offered again
            runCatching { UpdateDownloader.file(context, pending.versionName).delete() }
            prefs.updatePending = null
            return
        }
        if (!isPartialDownload(UpdateDownloader.file(context, info), info.sizeBytes)) {
            prefs.updatePending = null
            return
        }
        record(context, info.versionName, UpdateAttempt.Result.RESUMED)
        UpdateDownloadService.start(context, info)
    }

    /** The reason is stored as the resource name it was shown with, so the history reads the same as the dialog. */
    private fun recordFailure(
        context: Context,
        state: State.Failed,
    ) {
        val failure = UpdateFailures.of(state.error)
        val prefs = Prefs(context)
        val entry =
            UpdateAttempt(
                System.currentTimeMillis(),
                state.versionName,
                UpdateAttempt.Result.FAILED,
                failure.reason.name,
                failure.arg,
            )
        prefs.updateLog = UpdateAttempt.append(prefs.updateLog, entry)
    }

    private fun record(
        context: Context,
        versionName: String,
        result: UpdateAttempt.Result,
    ) {
        if (versionName.isBlank()) return
        val prefs = Prefs(context)
        val entry = UpdateAttempt(System.currentTimeMillis(), versionName, result)
        prefs.updateLog = UpdateAttempt.append(prefs.updateLog, entry)
    }

    /** Frees the cache of builds that can no longer be installed; the newest file is kept for a pending install. */
    fun sweep(context: Context) {
        if (current is State.Running) return
        val dir = File(context.cacheDir, "update")
        staleUpdateFiles(dir, Prefs(context).updatePending?.versionName).forEach { runCatching { it.delete() } }
    }

    private fun publish(
        context: Context,
        state: State,
    ) {
        current = state
        when (state) {
            is State.Ready -> {
                Prefs(context).updatePending = null
                record(context, state.versionName, UpdateAttempt.Result.READY)
            }
            is State.Failed -> recordFailure(context, state)
            else -> Unit
        }
        main.post { listeners.forEach { it(state) } }
    }
}

/** Anything between nothing and the whole file is a transfer worth continuing. */
internal fun isPartialDownload(
    file: File,
    size: Long,
): Boolean = file.exists() && file.length() in 1 until size

/** Drops the leftover file and the marker, so nothing offers to resume it again. */
internal fun discardPending(context: Context): Boolean {
    val pending = Prefs(context).updatePending ?: return false
    val file = UpdateDownloader.file(context, pending.versionName)
    Prefs(context).updatePending = null
    return runCatching { !file.exists() || file.delete() }.getOrDefault(false)
}

/**
 * A retry after a failure: the bytes on disk are kept when they are still a partial file, and thrown away when the
 * download completed but failed verification — resuming those would fail again for the same reason.
 */
internal fun retryPending(context: Context): Boolean {
    val pending = Prefs(context).updatePending ?: return false
    val info = runCatching { UpdateApi.manifest() }.getOrNull() ?: return false
    if (info.versionCode != pending.versionCode) {
        runCatching { UpdateDownloader.file(context, pending.versionName).delete() }
        Prefs(context).updatePending = null
        return false
    }
    val file = UpdateDownloader.file(context, info)
    if (!isPartialDownload(file, info.sizeBytes)) runCatching { file.delete() }
    UpdateDownloadService.start(context, info)
    return true
}

/**
 * Every cached build except the newest one and the pending one. The newest is the file a "ready to install"
 * notification may still be pointing at, so it survives even after its marker is gone.
 */
internal fun staleUpdateFiles(
    dir: File,
    pendingName: String?,
): List<File> {
    val files = dir.listFiles { file -> file.isFile && file.name.endsWith(".apk") }?.toList().orEmpty()
    if (files.size <= 1) return emptyList()
    val newest = files.maxByOrNull { it.lastModified() } ?: return emptyList()
    val keep = "TempMailPro-$pendingName.apk"
    return files.filter { it != newest && it.name != keep }
}
