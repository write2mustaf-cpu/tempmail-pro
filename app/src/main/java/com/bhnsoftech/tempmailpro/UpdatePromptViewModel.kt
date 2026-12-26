package com.bhnsoftech.tempmailpro

import android.content.Context
import androidx.lifecycle.ViewModel
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch

/**
 * Holds the found release for as long as the screen lives, so a rotation re-opens the same prompt instead of losing
 * it or asking GitHub twice. The check runs here rather than in the activity for the same reason.
 */
internal class UpdatePromptViewModel : ViewModel() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var checking = false
    private var listener: (() -> Unit)? = null

    var release: UpdateRelease? = null
        private set

    /** Called by the screen that is on top right now; the previous one is dropped with [unlisten]. */
    fun listen(onFound: () -> Unit) {
        listener = onFound
        if (release != null) onFound()
    }

    fun unlisten() {
        listener = null
    }

    fun check(
        context: Context,
        force: Boolean = false,
    ) {
        if (checking) return
        checking = true
        val app = context.applicationContext
        scope.launch {
            try {
                val found = UpdateChecker(app, Prefs(app)).check(force)
                if (found != null) {
                    release = found
                    listener?.invoke()
                }
            } catch (e: Exception) {
                // The release feed is optional; a failed check never interrupts the inbox.
            } finally {
                checking = false
            }
        }
    }

    /** The prompt has been answered or shown; a later check may set it again. */
    fun consume() {
        release = null
    }

    override fun onCleared() {
        scope.cancel()
        super.onCleared()
    }
}
