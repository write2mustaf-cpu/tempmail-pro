package com.bhnsoftech.tempmailpro

import android.content.ClipData
import android.content.ClipboardManager
import android.os.Bundle
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity

/** Invisible hop from the widget's copy button: the clipboard only accepts writes from a foreground app. */
class WidgetCopyActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val address = Prefs(this).address
        if (!address.isNullOrBlank()) {
            val clipboard = getSystemService(ClipboardManager::class.java)
            clipboard?.setPrimaryClip(ClipData.newPlainText(getString(R.string.address_label), address))
            Toast.makeText(this, R.string.widget_copied, Toast.LENGTH_SHORT).show()
        }
        finish()
    }
}
