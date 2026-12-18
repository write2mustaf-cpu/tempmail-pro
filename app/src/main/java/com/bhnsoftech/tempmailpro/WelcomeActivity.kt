package com.bhnsoftech.tempmailpro

import android.content.Intent
import android.os.Bundle
import android.widget.LinearLayout
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.app.AppCompatDelegate
import androidx.core.view.isVisible
import com.google.android.material.button.MaterialButton

/**
 * The first launch, explained in three steps. It is an introduction, not a gate: "start" records that it was seen
 * and opens the inbox, and every later launch goes straight there. Backing out of it leaves the app, since the
 * inbox is not behind it yet.
 *
 * It is for people who have never used the app, so an address already on the device counts as "seen": someone
 * upgrading from a version without this screen keeps their inbox and is not lectured about what they know.
 *
 * The menu can ask for it again with [EXTRA_REPLAY]: then it sits on top of the inbox, the "shown once" line is
 * dropped, and the button closes it instead of opening anything.
 */
class WelcomeActivity : AppCompatActivity() {
    private var replay = false

    override fun onCreate(savedInstanceState: Bundle?) {
        val prefs = Prefs(this)
        AppCompatDelegate.setDefaultNightMode(prefs.nightMode)
        super.onCreate(savedInstanceState)
        replay = intent.getBooleanExtra(EXTRA_REPLAY, false)
        if (!replay && (prefs.welcomeSeen || prefs.address != null)) {
            openInbox()
            return
        }
        setContentView(R.layout.activity_welcome)
        EdgeToEdge.setup(this)

        findViewById<android.view.View>(R.id.welcomeOnce).isVisible = !replay
        fillNumberedSteps(this, findViewById<LinearLayout>(R.id.welcomeSteps), STEPS)
        findViewById<MaterialButton>(R.id.welcomeStart).apply {
            if (replay) setText(R.string.close)
            setOnClickListener {
                prefs.welcomeSeen = true
                if (replay) finish() else openInbox()
            }
        }
    }

    private fun openInbox() {
        startActivity(Intent(this, MainActivity::class.java))
        finish()
    }

    companion object {
        /** Opened from the menu: show it even though it was seen, and return to the inbox when dismissed. */
        const val EXTRA_REPLAY = "replay"

        private val STEPS =
            listOf(
                R.string.welcome_step_1,
                R.string.welcome_step_2,
                R.string.welcome_step_3,
            )
    }
}
