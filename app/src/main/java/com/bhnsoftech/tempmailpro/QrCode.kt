package com.bhnsoftech.tempmailpro

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.util.LruCache
import androidx.core.graphics.createBitmap
import com.google.zxing.BarcodeFormat
import com.google.zxing.EncodeHintType
import com.google.zxing.qrcode.QRCodeWriter
import com.google.zxing.qrcode.decoder.ErrorCorrectionLevel

/**
 * Renders the address as a QR code locally. High error correction plus a one-module quiet zone keeps
 * the symbol readable on a phone screen; the white frame around it comes from the dialog layout, not
 * from a bigger ZXing margin, and the result is cached so re-opening the dialog is instant.
 */
internal object QrCode {
    private val cache = LruCache<String, Bitmap>(4)

    fun cached(
        text: String,
        sizePx: Int,
    ): Bitmap? = cache.get("$text@$sizePx")

    fun render(
        text: String,
        sizePx: Int,
    ): Bitmap? {
        cached(text, sizePx)?.let { return it }
        val bitmap = runCatching { draw(text, sizePx) }.getOrNull() ?: return null
        cache.put("$text@$sizePx", bitmap)
        return bitmap
    }

    private fun draw(
        text: String,
        sizePx: Int,
    ): Bitmap {
        val hints =
            mapOf(
                EncodeHintType.ERROR_CORRECTION to ErrorCorrectionLevel.H,
                EncodeHintType.MARGIN to 1,
                EncodeHintType.CHARACTER_SET to "UTF-8",
            )
        val matrix =
            QRCodeWriter().encode(text, BarcodeFormat.QR_CODE, sizePx, sizePx, hints)
        val bitmap = createBitmap(sizePx, sizePx)
        val canvas = Canvas(bitmap)
        canvas.drawColor(Color.WHITE)
        val paint =
            Paint(Paint.ANTI_ALIAS_FLAG).apply {
                color = Color.BLACK
                style = Paint.Style.FILL
            }
        // Module-by-module rectangles stay crisp; a scaled bitmap would blur the edges.
        val module = sizePx.toFloat() / matrix.width
        for (y in 0 until matrix.height) {
            for (x in 0 until matrix.width) {
                if (!matrix.get(x, y)) continue
                canvas.drawRect(x * module, y * module, (x + 1) * module, (y + 1) * module, paint)
            }
        }
        return bitmap
    }
}
