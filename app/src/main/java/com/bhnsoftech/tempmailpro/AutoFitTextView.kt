package com.bhnsoftech.tempmailpro

import android.content.Context
import android.text.StaticLayout
import android.util.AttributeSet
import android.util.TypedValue
import androidx.appcompat.widget.AppCompatTextView
import androidx.core.content.withStyledAttributes

/**
 * Keeps the text on one line by shrinking it: the size declared in XML is the maximum, the
 * [R.styleable.AutoFitTextView_autoFitMinTextSize] value is the floor. The first pass estimates the size
 * with a [StaticLayout]; [onLayout] then corrects by one step per pass while the text is still ellipsized,
 * so the result never depends on how a given platform measures fonts.
 */
class AutoFitTextView
    @JvmOverloads
    constructor(
        context: Context,
        attrs: AttributeSet? = null,
        defStyleAttr: Int = android.R.attr.textViewStyle,
    ) : AppCompatTextView(context, attrs, defStyleAttr) {
        private val maxTextSize = textSize
        private val minTextSize: Float
        private val step = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, 1f, resources.displayMetrics)
        private var fitting = false

        init {
            var floor = maxTextSize
            context.withStyledAttributes(attrs, R.styleable.AutoFitTextView) {
                floor = getDimension(R.styleable.AutoFitTextView_autoFitMinTextSize, maxTextSize)
            }
            minTextSize = floor
        }

        override fun onSizeChanged(
            w: Int,
            h: Int,
            oldw: Int,
            oldh: Int,
        ) {
            super.onSizeChanged(w, h, oldw, oldh)
            estimateSize()
        }

        override fun onTextChanged(
            text: CharSequence?,
            start: Int,
            lengthBefore: Int,
            lengthAfter: Int,
        ) {
            super.onTextChanged(text, start, lengthBefore, lengthAfter)
            estimateSize()
        }

        override fun onLayout(
            changed: Boolean,
            left: Int,
            top: Int,
            right: Int,
            bottom: Int,
        ) {
            super.onLayout(changed, left, top, right, bottom)
            shrinkIfTruncated()
        }

        private fun estimateSize() {
            val value = text ?: return
            val available = width - compoundPaddingStart - compoundPaddingEnd
            if (fitting || available <= 0 || value.isEmpty() || textSize <= minTextSize) return
            fitting = true
            try {
                var size = maxTextSize
                while (size > minTextSize && !fits(value, size, available)) size -= step
                applySize(size)
            } finally {
                fitting = false
            }
        }

        private fun shrinkIfTruncated() {
            val value = text ?: return
            val current = layout ?: return
            if (fitting || value.isEmpty() || textSize <= minTextSize) return
            val lastLine = current.lineCount - 1
            if (lastLine < 0) return
            val truncated = current.lineCount > maxLines || current.getEllipsisCount(lastLine) > 0
            if (!truncated) return
            fitting = true
            try {
                applySize(textSize - step)
            } finally {
                fitting = false
            }
        }

        private fun fits(
            value: CharSequence,
            size: Float,
            available: Int,
        ): Boolean {
            paint.textSize = size
            val layout =
                StaticLayout.Builder
                    .obtain(value, 0, value.length, paint, available)
                    .setMaxLines(1)
                    .build()
            return layout.lineCount == 1 && layout.getLineWidth(0) <= available
        }

        private fun applySize(size: Float) {
            val target = size.coerceAtLeast(minTextSize)
            if (target != textSize) setTextSize(TypedValue.COMPLEX_UNIT_PX, target) else paint.textSize = target
        }
    }
