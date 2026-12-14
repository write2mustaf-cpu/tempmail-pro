package com.bhnsoftech.tempmailpro

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.Html
import android.text.method.LinkMovementMethod
import android.view.Menu
import android.view.MenuItem
import android.view.View
import android.webkit.MimeTypeMap
import android.widget.ImageButton
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.FileProvider
import androidx.core.net.toUri
import com.google.android.material.appbar.MaterialToolbar
import com.google.android.material.button.MaterialButton
import com.google.android.material.snackbar.Snackbar
import java.io.File
import java.util.concurrent.Executors

class MessageActivity : AppCompatActivity() {

    private lateinit var prefs: Prefs
    private lateinit var toolbar: MaterialToolbar
    private lateinit var subjectView: TextView
    private lateinit var fromView: TextView
    private lateinit var toView: TextView
    private lateinit var dateView: TextView
    private lateinit var bodyView: TextView
    private lateinit var actions: LinearLayout
    private lateinit var copyCodeButton: MaterialButton
    private lateinit var openLinkButton: MaterialButton
    private lateinit var attachmentsTitle: TextView
    private lateinit var attachmentsLayout: LinearLayout
    private lateinit var progress: ProgressBar

    private val io = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private var messageId: String = ""
    private var codeToCopy: String = ""
    private var linkToOpen: String = ""

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_message)
        EdgeToEdge.setup(this)
        prefs = Prefs(this)
        messageId = intent.getStringExtra(EXTRA_ID).orEmpty()

        toolbar = findViewById(R.id.toolbar)
        setSupportActionBar(toolbar)
        toolbar.setNavigationOnClickListener { finish() }

        subjectView = findViewById(R.id.subject)
        fromView = findViewById(R.id.from)
        toView = findViewById(R.id.to)
        dateView = findViewById(R.id.date)
        bodyView = findViewById(R.id.body)
        actions = findViewById(R.id.actions)
        copyCodeButton = findViewById(R.id.copyCode)
        openLinkButton = findViewById(R.id.openLink)
        copyCodeButton.setOnClickListener { copyCode() }
        openLinkButton.setOnClickListener { openLink() }
        attachmentsTitle = findViewById(R.id.attachmentsTitle)
        attachmentsLayout = findViewById(R.id.attachments)
        progress = findViewById(R.id.progress)

        load()
    }

    override fun onDestroy() {
        super.onDestroy()
        main.removeCallbacksAndMessages(null)
        io.shutdownNow()
    }

    private fun ui(block: () -> Unit) {
        main.post { if (!isFinishing && !isDestroyed) block() }
    }

    override fun onCreateOptionsMenu(menu: Menu): Boolean {
        menuInflater.inflate(R.menu.menu_message, menu)
        return true
    }

    override fun onOptionsItemSelected(item: MenuItem): Boolean {
        return when (item.itemId) {
            R.id.action_delete -> {
                confirmDelete()
                true
            }
            android.R.id.home -> {
                finish()
                true
            }
            else -> super.onOptionsItemSelected(item)
        }
    }

    private fun load() {
        if (messageId.isBlank()) {
            finish()
            return
        }
        io.execute {
            try {
                val detail = withFreshToken(prefs) { token ->
                    val item = Api.message(token, messageId)
                    runCatching { Api.markSeen(token, messageId) }
                    item
                }
                ui { render(detail) }
            } catch (t: Throwable) {
                ui {
                    progress.visibility = View.GONE
                    snackbar(getString(R.string.error_generic))
                }
            }
        }
    }

    private fun render(detail: MailDetail) {
        progress.visibility = View.GONE
        subjectView.text = detail.subject.ifBlank { getString(R.string.no_body) }
        val sender = if (detail.senderName.isNotBlank()) {
            "${detail.senderName} <${detail.senderAddress}>"
        } else {
            detail.senderAddress
        }
        fromView.text = getString(R.string.from_format, sender)
        toView.text = getString(R.string.to_format, detail.to)
        dateView.text = formatFullDate(detail.createdAt)

        val body: CharSequence = when {
            detail.html.isNotBlank() -> Html.fromHtml(detail.html, Html.FROM_HTML_MODE_COMPACT)
            detail.text.isNotBlank() -> detail.text
            else -> getString(R.string.no_body)
        }
        bodyView.text = body
        bodyView.movementMethod = LinkMovementMethod.getInstance()
        setupQuickActions(detail)

        if (detail.attachments.isNotEmpty()) {
            attachmentsTitle.visibility = View.VISIBLE
            attachmentsTitle.text = resources.getQuantityString(
                R.plurals.attachment_count,
                detail.attachments.size,
                detail.attachments.size
            )
            attachmentsLayout.removeAllViews()
            detail.attachments.forEach { addAttachmentRow(it) }
        }
    }

    private fun setupQuickActions(detail: MailDetail) {
        val plain = if (detail.text.isNotBlank()) {
            detail.text
        } else {
            Html.fromHtml(detail.html, Html.FROM_HTML_MODE_COMPACT).toString()
        }
        codeToCopy = CODE_REGEX.find(plain)?.value.orEmpty()
        linkToOpen = LINK_REGEX.find(plain)?.value?.trimEnd('.', ',', ')', ']', '>', '"').orEmpty()
        copyCodeButton.visibility = if (codeToCopy.isEmpty()) View.GONE else View.VISIBLE
        openLinkButton.visibility = if (linkToOpen.isEmpty()) View.GONE else View.VISIBLE
        actions.visibility = if (codeToCopy.isEmpty() && linkToOpen.isEmpty()) View.GONE else View.VISIBLE
    }

    private fun copyCode() {
        if (codeToCopy.isEmpty()) return
        val clipboard = getSystemService(ClipboardManager::class.java)
        clipboard.setPrimaryClip(ClipData.newPlainText(getString(R.string.copy_code), codeToCopy))
        snackbar(getString(R.string.code_copied))
    }

    private fun openLink() {
        if (linkToOpen.isEmpty()) return
        try {
            startActivity(Intent(Intent.ACTION_VIEW, linkToOpen.toUri()))
        } catch (e: Exception) {
            snackbar(getString(R.string.open_failed))
        }
    }

    private fun addAttachmentRow(attachment: AttachmentInfo) {
        val row = layoutInflater.inflate(R.layout.item_attachment, attachmentsLayout, false)
        row.findViewById<TextView>(R.id.name).text = attachment.filename
        row.findViewById<TextView>(R.id.size).text = formatSize(attachment.size)
        row.findViewById<ImageButton>(R.id.download).setOnClickListener { download(attachment) }
        attachmentsLayout.addView(row)
    }

    private fun download(attachment: AttachmentInfo) {
        snackbar(getString(R.string.loading))
        io.execute {
            try {
                val directory = File(cacheDir, "attachments").apply { mkdirs() }
                pruneOldAttachments(directory)
                val file = File(directory, sanitizeFileName(attachment.filename))
                withFreshToken(prefs) { token -> Api.download(token, attachment.downloadUrl, file) }
                ui {
                    snackbar(getString(R.string.downloaded))
                    openFile(file)
                }
            } catch (e: ApiException) {
                val message = if (e.status == 413) R.string.error_too_large else R.string.error_generic
                ui { snackbar(getString(message)) }
            } catch (t: Throwable) {
                ui { snackbar(getString(R.string.error_generic)) }
            }
        }
    }

    /** Attachments are cached only so the file can be handed to another app; drop old ones. */
    private fun pruneOldAttachments(directory: File) {
        val cutoff = System.currentTimeMillis() - CACHE_MAX_AGE_MS
        directory.listFiles()?.forEach { if (it.lastModified() < cutoff) it.delete() }
    }

    private fun openFile(file: File) {
        val uri: Uri = FileProvider.getUriForFile(this, "${BuildConfig.APPLICATION_ID}.fileprovider", file)
        val mime = contentResolver.getType(uri) ?: guessMimeType(file.name)
        val viewIntent = Intent(Intent.ACTION_VIEW)
            .setDataAndType(uri, mime)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        try {
            startActivity(viewIntent)
        } catch (e: Exception) {
            val shareIntent = Intent(Intent.ACTION_SEND)
                .setType(mime)
                .putExtra(Intent.EXTRA_STREAM, uri)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            try {
                startActivity(Intent.createChooser(shareIntent, getString(R.string.download)))
            } catch (e2: Exception) {
                snackbar(getString(R.string.open_failed))
            }
        }
    }

    private fun guessMimeType(name: String): String {
        val extension = name.substringAfterLast('.', "").lowercase()
        return MimeTypeMap.getSingleton().getMimeTypeFromExtension(extension)
            ?: "application/octet-stream"
    }

    private fun confirmDelete() {
        AlertDialog.Builder(this)
            .setMessage(R.string.confirm_delete_message)
            .setNegativeButton(R.string.cancel, null)
            .setPositiveButton(R.string.delete) { _, _ -> deleteMessage() }
            .show()
    }

    private fun deleteMessage() {
        io.execute {
            try {
                withFreshToken(prefs) { token -> Api.deleteMessage(token, messageId) }
                ui {
                    snackbar(getString(R.string.message_deleted))
                    finish()
                }
            } catch (t: Throwable) {
                ui { snackbar(getString(R.string.error_generic)) }
            }
        }
    }

    private fun snackbar(message: String) {
        Snackbar.make(findViewById(android.R.id.content), message, Snackbar.LENGTH_SHORT).show()
    }

    companion object {
        const val EXTRA_ID = "extra_id"
        private const val CACHE_MAX_AGE_MS = 7L * 24 * 60 * 60 * 1000
        private val CODE_REGEX = Regex("""(?<!\d)\d{4,8}(?!\d)""")
        private val LINK_REGEX = Regex("""https?://[^\s<>"]+""")
    }
}
