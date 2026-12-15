package com.bhnsoftech.tempmailpro

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.annotation.StringRes
import androidx.appcompat.app.AppCompatActivity
import androidx.core.net.toUri
import com.google.android.material.appbar.MaterialToolbar
import com.google.android.material.dialog.MaterialAlertDialogBuilder

class AboutActivity : AppCompatActivity() {
    private data class Row(
        @param:StringRes val title: Int,
        val subtitle: String,
        val badge: String,
        val link: String? = null,
        val copyValue: String? = null,
    )

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_about)
        EdgeToEdge.setup(this)

        findViewById<MaterialToolbar>(R.id.toolbar).setNavigationOnClickListener { finish() }
        findViewById<TextView>(R.id.version).text =
            getString(R.string.version_format, BuildConfig.VERSION_NAME)

        fillSteps(findViewById(R.id.steps))
        fillRows(findViewById(R.id.links), LINKS)
        fillRows(findViewById(R.id.support), SUPPORT)

        findViewById<View>(R.id.licenseButton).setOnClickListener { showLicense() }
    }

    private fun fillSteps(container: LinearLayout) {
        val inflater = LayoutInflater.from(this)
        STEPS.forEachIndexed { index, textRes ->
            val row = inflater.inflate(R.layout.item_about_step, container, false)
            row.findViewById<TextView>(R.id.number).text =
                getString(R.string.about_step_number, index + 1)
            row.findViewById<TextView>(R.id.text).setText(textRes)
            container.addView(row)
        }
    }

    private fun fillRows(
        container: LinearLayout,
        rows: List<Row>,
    ) {
        val inflater = LayoutInflater.from(this)
        rows.forEach { row ->
            val view = inflater.inflate(R.layout.item_about_row, container, false)
            view.findViewById<TextView>(R.id.badge).text = row.badge
            view.findViewById<TextView>(R.id.title).setText(row.title)
            view.findViewById<TextView>(R.id.subtitle).text = row.subtitle
            if (row.copyValue != null) {
                view.findViewById<ImageView>(R.id.trailing).setImageResource(R.drawable.ic_copy)
            }
            view.setOnClickListener {
                val copy = row.copyValue
                if (copy != null) copyToClipboard(copy) else open(row.link.orEmpty())
            }
            container.addView(view)
        }
    }

    private fun open(url: String) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, url.toUri()))
        } catch (e: Exception) {
            Toast.makeText(this, R.string.link_open_failed, Toast.LENGTH_SHORT).show()
        }
    }

    private fun copyToClipboard(value: String) {
        val clipboard = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        clipboard.setPrimaryClip(ClipData.newPlainText("value", value))
        Toast.makeText(this, R.string.shamcash_copied, Toast.LENGTH_SHORT).show()
    }

    private fun showLicense() {
        MaterialAlertDialogBuilder(this)
            .setTitle(R.string.about_license_title)
            .setMessage(R.string.about_license_text)
            .setPositiveButton(R.string.close, null)
            .show()
    }

    private companion object {
        const val EMAIL = "mwings740@gmail.com"
        const val SHAM_CASH = "963793dbb5e910b81683981b2c8fd9f6"

        val STEPS =
            listOf(
                R.string.about_how_step_1,
                R.string.about_how_step_2,
                R.string.about_how_step_3,
            )

        val LINKS =
            listOf(
                Row(R.string.label_updates, "t.me/SourceForging", "TG", link = "https://t.me/SourceForging"),
                Row(R.string.label_telegram, "t.me/+SiOMr4JAU8thZDFk", "TG", link = "https://t.me/+SiOMr4JAU8thZDFk"),
                Row(R.string.label_support, "t.me/+ZXt8aHvs5ok2ZjM0", "SP", link = "https://t.me/+ZXt8aHvs5ok2ZjM0"),
                Row(
                    R.string.label_facebook,
                    "facebook.com/share/1DuqpyXuTa",
                    "FB",
                    link = "https://www.facebook.com/share/1DuqpyXuTa/",
                ),
            )

        val SUPPORT =
            listOf(
                Row(R.string.label_email, EMAIL, "@", link = "mailto:$EMAIL"),
                Row(R.string.label_shamcash, SHAM_CASH, "$", copyValue = SHAM_CASH),
            )
    }
}
