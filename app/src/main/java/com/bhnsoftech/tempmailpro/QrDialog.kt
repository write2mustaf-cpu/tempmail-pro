package com.bhnsoftech.tempmailpro

import android.content.ClipData
import android.content.ClipboardManager
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.media.MediaScannerConnection
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.view.LayoutInflater
import android.view.View
import android.widget.ImageView
import android.widget.ProgressBar
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.FileProvider
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.snackbar.Snackbar
import java.io.File
import java.io.FileOutputStream
import java.util.concurrent.Executors

/** The address as a QR code, with copy, share and save actions. */
object QrDialog {
    private val io = Executors.newSingleThreadExecutor { runnable -> Thread(runnable, "qr-render") }

    fun show(
        activity: AppCompatActivity,
        address: String,
    ) {
        val view = LayoutInflater.from(activity).inflate(R.layout.dialog_qr, null)
        val image = view.findViewById<ImageView>(R.id.qrImage)
        val progress = view.findViewById<ProgressBar>(R.id.qrProgress)
        view.findViewById<TextView>(R.id.qrAddress).text = address

        val dialog =
            MaterialAlertDialogBuilder(activity)
                .setTitle(R.string.qr_title)
                .setView(view)
                .setNegativeButton(R.string.cancel, null)
                .create()
        dialog.show()

        val sizePx = activity.resources.getDimensionPixelSize(R.dimen.qr_size)
        val target = sizePx - 2 * activity.resources.getDimensionPixelSize(R.dimen.qr_padding)
        val cached = QrCode.cached(address, target)
        if (cached != null) {
            showBitmap(image, progress, cached)
        } else {
            io.execute {
                val bitmap = QrCode.render(address, target)
                activity.runOnUiThread {
                    if (dialog.isShowing) {
                        if (bitmap == null) {
                            progress.visibility = View.GONE
                            Snackbar.make(view, activity.getString(R.string.qr_failed), Snackbar.LENGTH_SHORT).show()
                        } else {
                            showBitmap(image, progress, bitmap)
                        }
                    }
                }
            }
        }

        view.findViewById<View>(R.id.qrCopy).setOnClickListener {
            val clipboard = activity.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
            clipboard.setPrimaryClip(ClipData.newPlainText("email", address))
            Snackbar.make(view, activity.getString(R.string.copied), Snackbar.LENGTH_SHORT).show()
        }
        view.findViewById<View>(R.id.qrShare).setOnClickListener {
            val bitmap = QrCode.cached(address, target) ?: return@setOnClickListener
            share(activity, address, bitmap)
        }
        view.findViewById<View>(R.id.qrSave).setOnClickListener {
            val bitmap = QrCode.cached(address, target) ?: return@setOnClickListener
            io.execute {
                val result = save(activity, address, bitmap)
                activity.runOnUiThread {
                    if (dialog.isShowing) Snackbar.make(view, activity.getString(result), Snackbar.LENGTH_SHORT).show()
                }
            }
        }
    }

    private fun showBitmap(
        image: ImageView,
        progress: ProgressBar,
        bitmap: Bitmap,
    ) {
        image.setImageBitmap(bitmap)
        image.visibility = View.VISIBLE
        progress.visibility = View.GONE
    }

    private fun share(
        activity: Context,
        address: String,
        bitmap: Bitmap,
    ) {
        val file = writeCacheFile(activity, address, bitmap) ?: return
        val uri =
            FileProvider.getUriForFile(activity, activity.packageName + ".fileprovider", file)
        val intent =
            Intent(Intent.ACTION_SEND)
                .setType("image/png")
                .putExtra(Intent.EXTRA_STREAM, uri)
                .putExtra(Intent.EXTRA_TEXT, address)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        activity.startActivity(Intent.createChooser(intent, activity.getString(R.string.share)))
    }

    /** MediaStore keeps the gallery clean on Android 10+; older releases fall back to the app folder. */
    private fun save(
        context: Context,
        address: String,
        bitmap: Bitmap,
    ): Int {
        val name = "tempmail-" + address.substringBefore("@").ifBlank { "address" }
        return try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                val values =
                    ContentValues().apply {
                        put(MediaStore.Images.Media.DISPLAY_NAME, "$name.png")
                        put(MediaStore.Images.Media.MIME_TYPE, "image/png")
                        put(MediaStore.Images.Media.RELATIVE_PATH, Environment.DIRECTORY_PICTURES + "/TempMailPro")
                        put(MediaStore.Images.Media.IS_PENDING, 1)
                    }
                val resolver = context.contentResolver
                val uri = resolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values)
                if (uri == null) {
                    R.string.image_save_failed
                } else {
                    resolver.openOutputStream(uri)?.use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
                    values.clear()
                    values.put(MediaStore.Images.Media.IS_PENDING, 0)
                    resolver.update(uri, values, null, null)
                    R.string.image_saved
                }
            } else {
                val dir = File(context.getExternalFilesDir(Environment.DIRECTORY_PICTURES), "TempMailPro")
                dir.mkdirs()
                val file = File(dir, "$name.png")
                FileOutputStream(file).use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
                MediaScannerConnection.scanFile(context, arrayOf(file.absolutePath), arrayOf("image/png"), null)
                R.string.image_saved_app_folder
            }
        } catch (t: Throwable) {
            R.string.image_save_failed
        }
    }

    private fun writeCacheFile(
        context: Context,
        address: String,
        bitmap: Bitmap,
    ): File? =
        try {
            val dir = File(context.cacheDir, "qr").apply { mkdirs() }
            val file = File(dir, "qr-" + address.hashCode() + ".png")
            FileOutputStream(file).use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
            file
        } catch (t: Throwable) {
            null
        }
}
