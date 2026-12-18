package com.bhnsoftech.tempmailpro

import android.content.Intent
import android.os.Bundle
import android.view.View
import androidx.appcompat.app.AppCompatActivity
import com.google.android.material.button.MaterialButton

/**
 * Shown instead of the inbox while the app is locked. Unlocking opens the inbox; backing out leaves the app.
 */
class LockActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val prefs = Prefs(this)
        if (!prefs.appLock) {
            openInbox()
            return
        }
        // The screen lock the app relied on can be removed later; asking for it then fails, and the user would be
        // shut out of their own mail with no way back in.
        if (!AppLock.available(this)) {
            prefs.appLock = false
            openInbox()
            return
        }
        setContentView(R.layout.activity_lock)
        findViewById<MaterialButton>(R.id.unlockButton).setOnClickListener { ask() }
        ask()
    }

    private fun ask() {
        findViewById<View>(R.id.unlockButton).isEnabled = false
        AppLock.prompt(this) { openInbox() }
    }

    override fun onResume() {
        super.onResume()
        findViewById<View>(R.id.unlockButton)?.isEnabled = true
    }

    private fun openInbox() {
        startActivity(Intent(this, MainActivity::class.java))
        finish()
    }
}
