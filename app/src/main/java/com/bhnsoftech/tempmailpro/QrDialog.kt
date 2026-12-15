package com.bhnsoftech.tempmailpro

import android.app.Dialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Color
import android.media.MediaScannerConnection
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.view.LayoutInflater
import android.view.View
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.ProgressBar
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.content.res.AppCompatResources
import androidx.core.content.FileProvider
import androidx.core.graphics.drawable.DrawableCompat
import androidx.core.graphics.drawable.toDrawable
import androidx.core.view.updateLayoutParams
import com.google.android.material.button.MaterialButton
import com.google.android.material.snackbar.Snackbar
import java.io.File
import java.io.FileOutputStream
import java.util.concurrent.Executors
import kotlin.math.max
import kotlin.math.min

/** The address as a QR code, with copy, share and save actions. */
object QrDialog {
    private val io = Executors.newSingleThreadExecutor { runnable -> Thread(runnable, "qr-render") }

    private const val CONFIRM_MS = 2_000L
    private const val MAX_WIDTH_DP = 480
    private const val PLATE_DP = 240
    private const val MIN_PLATE_DP = 160
    private const val CHROME_DP = 252
    private const val COLUMN_PADDING_DP = 48
    private const val WIDE_BUTTON_DP = 96
    private const val ROW_GAP_DP = 8
    private const val STACKED_BUTTON_DP = 64
    private const val STACKED_TAG = "qr-stacked"

    fun show(
        activity: AppCompatActivity,
        address: String,
    ) {
        val view = LayoutInflater.from(activity).inflate(R.layout.dialog_qr, FrameLayout(activity), false)
        val image = view.findViewById<ImageView>(R.id.qrImage)
        val progress = view.findViewById<ProgressBar>(R.id.qrProgress)
        val plate = view.findViewById<View>(R.id.qrPlate)
        val copyButton = view.findViewById<MaterialButton>(R.id.qrCopy)
        val shareButton = view.findViewById<MaterialButton>(R.id.qrShare)
        val saveButton = view.findViewById<MaterialButton>(R.id.qrSave)
        view.findViewById<TextView>(R.id.qrAddress).text = address

        val metrics = activity.resources.displayMetrics
        val width = min((metrics.widthPixels * 0.92f).toInt(), dp(activity, MAX_WIDTH_DP))
        val maxHeight = (metrics.heightPixels * 0.9f).toInt()
        // In a short window the plate shrinks so the whole code stays visible instead of scrolling away.
        val byHeight = max(dp(activity, MIN_PLATE_DP), maxHeight - dp(activity, CHROME_DP))
        val plateSize = min(dp(activity, PLATE_DP), min(width - dp(activity, COLUMN_PADDING_DP), byHeight))
        plate.updateLayoutParams {
            this.width = plateSize
            this.height = plateSize
        }
        // Three equal buttons on a 320dp screen leave ~77dp each, too narrow for an icon beside the label.
        val buttonWidth = (width - dp(activity, COLUMN_PADDING_DP) - 2 * dp(activity, ROW_GAP_DP)) / 3
        val neededWidth = (dp(activity, WIDE_BUTTON_DP) * activity.resources.configuration.fontScale).toInt()
        val stacked = buttonWidth < neededWidth
        val buttons = listOf(copyButton to R.drawable.ic_copy, shareButton to R.drawable.ic_share, saveButton to R.drawable.ic_download)
        buttons.forEach { (button, icon) ->
            if (stacked) stackIcon(activity, button, icon) else button.iconGravity = MaterialButton.ICON_GRAVITY_TEXT_START
        }

        val dialog = Dialog(activity, R.style.Theme_TempMailPro_Dialog)
        dialog.setContentView(view)
        dialog.window?.setBackgroundDrawable(Color.TRANSPARENT.toDrawable())
        dialog.show()

        // Measure after the buttons settled, so a two-line label is part of the height the window gets.
        view.measure(
            View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY),
            View.MeasureSpec.makeMeasureSpec(maxHeight, View.MeasureSpec.AT_MOST),
        )
        dialog.window?.setLayout(width, min(view.measuredHeight, maxHeight))

        val target = plateSize - 2 * activity.resources.getDimensionPixelSize(R.dimen.qr_padding)
        val cached = QrCode.cached(address, target)
        if (cached != null) {
            showBitmap(image, progress, cached)
        } else {
            io.execute {
                val bitmap = QrCode.render(address, target)
                activity.runOnUiThread {
                    if (!dialog.isShowing) return@runOnUiThread
                    if (bitmap == null) {
                        progress.visibility = View.GONE
                        snack(view, activity.getString(R.string.qr_failed))
                    } else {
                        showBitmap(image, progress, bitmap)
                    }
                }
            }
        }

        copyButton.setOnClickListener {
            val copied =
                runCatching {
                    val clipboard = activity.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                    clipboard.setPrimaryClip(ClipData.newPlainText("email", address))
                }.isSuccess
            snack(view, activity.getString(if (copied) R.string.copied else R.string.qr_copy_failed))
            if (copied) confirmCopy(copyButton)
        }
        shareButton.setOnClickListener {
            val bitmap = QrCode.cached(address, target)
            if (bitmap == null) {
                snack(view, activity.getString(R.string.qr_failed))
            } else if (!share(activity, address, bitmap)) {
                snack(view, activity.getString(R.string.qr_share_failed))
            }
        }
        saveButton.setOnClickListener {
            val bitmap = QrCode.cached(address, target)
            if (bitmap == null) {
                snack(view, activity.getString(R.string.qr_failed))
                return@setOnClickListener
            }
            io.execute {
                val message = save(activity, address, bitmap)
                activity.runOnUiThread {
                    if (dialog.isShowing) snack(view, activity.getString(message))
                }
            }
        }
        view.findViewById<View>(R.id.qrClose).setOnClickListener { dialog.dismiss() }
    }

    /**
     * A label that needs two lines makes [MaterialButton] drop its icon back beside the text, so narrow
     * dialogs put the icon in a top compound drawable instead: it stays above the label at any length.
     */
    private fun stackIcon(
        activity: AppCompatActivity,
        button: MaterialButton,
        iconRes: Int,
    ) {
        button.icon = null
        button.tag = STACKED_TAG
        button.setCompoundDrawablePadding(dp(activity, 2))
        applyIcon(button, iconRes)
        // A stadium clips a stacked label at its narrow bottom edge, so these buttons get 16dp corners.
        button.minHeight = dp(activity, STACKED_BUTTON_DP)
        button.cornerRadius = dp(activity, 16)
    }

    /** Sets the icon through whichever mechanism the button uses: MaterialButton icon or top drawable. */
    private fun applyIcon(
        button: MaterialButton,
        iconRes: Int,
    ) {
        val drawable = AppCompatResources.getDrawable(button.context, iconRes)?.mutate() ?: return
        if (button.tag == STACKED_TAG) {
            val size = dp(button.context, 20)
            DrawableCompat.setTintList(drawable, button.iconTint)
            drawable.setBounds(0, 0, size, size)
            button.setCompoundDrawablesRelative(null, drawable, null, null)
        } else {
            button.icon = drawable
        }
    }

    /** The copy button wears a check mark for two seconds, then goes back to its copy icon. */
    private fun confirmCopy(button: MaterialButton) {
        val restore = Runnable { applyIcon(button, R.drawable.ic_copy) }
        button.removeCallbacks(restore)
        applyIcon(button, R.drawable.ic_check)
        button.postDelayed(restore, CONFIRM_MS)
    }

    private fun snack(
        view: View,
        message: String,
    ) {
        Snackbar.make(view, message, Snackbar.LENGTH_SHORT).show()
    }

    private fun dp(
        context: Context,
        value: Int,
    ): Int = (value * context.resources.displayMetrics.density).toInt()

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
    ): Boolean {
        val file = writeCacheFile(activity, address, bitmap) ?: return false
        return runCatching {
            val uri =
                FileProvider.getUriForFile(activity, activity.packageName + ".fileprovider", file)
            val intent =
                Intent(Intent.ACTION_SEND)
                    .setType("image/png")
                    .putExtra(Intent.EXTRA_STREAM, uri)
                    .putExtra(Intent.EXTRA_TEXT, address)
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            activity.startActivity(Intent.createChooser(intent, activity.getString(R.string.share)))
        }.isSuccess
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
