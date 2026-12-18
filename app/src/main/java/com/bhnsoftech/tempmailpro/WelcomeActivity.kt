package com.bhnsoftech.tempmailpro

import android.content.Intent
import android.os.Bundle
import android.widget.LinearLayout
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.app.AppCompatDelegate
import com.google.android.material.button.MaterialButton

/**
 * The first launch, explained in three steps. It is an introduction, not a gate: "start" records that it was seen
 * and opens the inbox, and every later launch goes straight there. Backing out of it leaves the app, since the
 * inbox is not behind it yet.
 */
class WelcomeActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        val prefs = Prefs(this)
        AppCompatDelegate.setDefaultNightMode(prefs.nightMode)
        super.onCreate(savedInstanceState)
        if (prefs.welcomeSeen) {
            openInbox()
            return
        }
        setContentView(R.layout.activity_welcome)
        EdgeToEdge.setup(this)

        fillNumberedSteps(this, findViewById<LinearLayout>(R.id.welcomeSteps), STEPS)
        findViewById<MaterialButton>(R.id.welcomeStart).setOnClickListener {
            prefs.welcomeSeen = true
            openInbox()
        }
    }

    private fun openInbox() {
        startActivity(Intent(this, MainActivity::class.java))
        finish()
    }

    private companion object {
        val STEPS =
            listOf(
                R.string.welcome_step_1,
                R.string.welcome_step_2,
                R.string.welcome_step_3,
            )
    }
}
