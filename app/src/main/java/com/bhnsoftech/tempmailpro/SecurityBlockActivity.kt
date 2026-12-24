package com.bhnsoftech.tempmailpro

import android.os.Bundle
import androidx.activity.addCallback
import androidx.appcompat.app.AppCompatActivity
import com.google.android.material.button.MaterialButton

/** The only screen a modified or unofficial build is allowed to reach. */
class SecurityBlockActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_security_block)
        EdgeToEdge.setup(this)
        onBackPressedDispatcher.addCallback(this) { finishAffinity() }
        findViewById<MaterialButton>(R.id.securityClose).setOnClickListener { finishAffinity() }
    }

    companion object {
        const val EXTRA_REASON = "reason"
    }
}
