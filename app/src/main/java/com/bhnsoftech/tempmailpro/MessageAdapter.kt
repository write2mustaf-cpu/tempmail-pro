package com.bhnsoftech.tempmailpro

import android.content.ClipData
import android.content.ClipDescription
import android.content.ClipboardManager
import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Typeface
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.PersistableBundle
import android.view.HapticFeedbackConstants
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.ImageView
import android.widget.TextView
import androidx.core.content.ContextCompat
import androidx.core.graphics.ColorUtils
import androidx.recyclerview.widget.DiffUtil
import androidx.recyclerview.widget.RecyclerView
import com.google.android.material.button.MaterialButton
import com.google.android.material.color.MaterialColors
import java.util.Locale
import kotlin.math.abs

class MessageAdapter(
    private val context: Context,
    private val onClick: (MailSummary) -> Unit,
) : RecyclerView.Adapter<MessageAdapter.Holder>() {
    private val items = ArrayList<MailSummary>()

    /** Rows are redrawn by the next [submit], which is how the caller applies a change. */
    var showCategories: Boolean = true

    init {
        setHasStableIds(true)
    }

    fun submit(list: List<MailSummary>) {
        if (items == list) return
        val previous = ArrayList(items)
        val next = ArrayList(list)
        val diff =
            DiffUtil.calculateDiff(
                object : DiffUtil.Callback() {
                    override fun getOldListSize(): Int = previous.size

                    override fun getNewListSize(): Int = next.size

                    override fun areItemsTheSame(
                        oldPosition: Int,
                        newPosition: Int,
                    ): Boolean = previous[oldPosition].id == next[newPosition].id

                    override fun areContentsTheSame(
                        oldPosition: Int,
                        newPosition: Int,
                    ): Boolean = previous[oldPosition] == next[newPosition]
                },
            )
        items.clear()
        items.addAll(next)
        diff.dispatchUpdatesTo(this)
    }

    override fun getItemId(position: Int): Long = items[position].id.hashCode().toLong()

    override fun onCreateViewHolder(
        parent: ViewGroup,
        viewType: Int,
    ): Holder {
        val view = LayoutInflater.from(parent.context).inflate(R.layout.item_message, parent, false)
        return Holder(view)
    }

    override fun onBindViewHolder(
        holder: Holder,
        position: Int,
    ) {
        holder.bind(items[position])
    }

    override fun onViewRecycled(holder: Holder) {
        holder.resetFeedback()
        super.onViewRecycled(holder)
    }

    override fun getItemCount(): Int = items.size

    inner class Holder(
        private val view: View,
    ) : RecyclerView.ViewHolder(view) {
        private val avatar: TextView = view.findViewById(R.id.avatar)
        private val unreadDot: View = view.findViewById(R.id.unreadDot)
        private val sender: TextView = view.findViewById(R.id.sender)
        private val subject: TextView = view.findViewById(R.id.subject)
        private val intro: TextView = view.findViewById(R.id.intro)
        private val time: TextView = view.findViewById(R.id.time)
        private val categoryChip: TextView = view.findViewById(R.id.categoryChip)
        private val attachIcon: ImageView = view.findViewById(R.id.attachIcon)
        private val chip: View = view.findViewById(R.id.codeChip)
        private val codeValue: TextView = view.findViewById(R.id.codeValue)
        private val copiedLabel: TextView = view.findViewById(R.id.codeCopied)
        private val copyCode: MaterialButton = view.findViewById(R.id.copyCode)

        private val handler = Handler(Looper.getMainLooper())
        private val resetFeedback =
            Runnable {
                copyCode.setIconResource(R.drawable.ic_copy)
                copiedLabel.visibility = View.GONE
            }

        fun bind(item: MailSummary) {
            val name = item.senderName.ifBlank { item.senderAddress.substringBefore("@") }
            sender.text = name.ifBlank { "?" }
            subject.text = item.subject.ifBlank { context.getString(R.string.no_body) }
            intro.text = item.intro
            time.text = formatTime(context, item.createdAt)
            attachIcon.visibility = if (item.hasAttachments) View.VISIBLE else View.GONE
            val style = if (item.seen) Typeface.NORMAL else Typeface.BOLD
            sender.setTypeface(null, style)
            subject.setTypeface(null, style)
            unreadDot.visibility = if (item.seen) View.GONE else View.VISIBLE
            bindCategory(item)

            bindAvatar(item, name)

            resetFeedback()
            handler.removeCallbacks(resetFeedback)
            val code = CodeExtractor.extractCode(item.subject, item.intro)
            if (code == null) {
                chip.visibility = View.GONE
            } else {
                chip.visibility = View.VISIBLE
                codeValue.text = code
                copyCode.setOnClickListener { copy(code) }
            }
            view.setOnClickListener { onClick(item) }
        }

        private fun bindCategory(item: MailSummary) {
            if (!showCategories) {
                categoryChip.visibility = View.GONE
                return
            }
            val category = Categories.of(item)
            val tint = ContextCompat.getColor(context, category.colorRes)
            categoryChip.text = context.getString(category.labelRes)
            categoryChip.setTextColor(tint)
            categoryChip.backgroundTintList =
                ColorStateList.valueOf(ColorUtils.setAlphaComponent(tint, CATEGORY_CHIP_ALPHA))
            categoryChip.visibility = View.VISIBLE
        }

        private fun bindAvatar(
            item: MailSummary,
            name: String,
        ) {
            val key = item.senderAddress.ifBlank { name }
            val slot = abs(key.lowercase(Locale.ROOT).hashCode()) % AVATAR_COLORS.size
            val (background, foreground) = AVATAR_COLORS[slot]
            avatar.text = initialOf(name)
            avatar.backgroundTintList = ColorStateList.valueOf(MaterialColors.getColor(view, background))
            avatar.setTextColor(MaterialColors.getColor(view, foreground))
        }

        private fun copy(code: String) {
            val clip = ClipData.newPlainText("code", code)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) markSensitive(clip)
            (context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager)?.setPrimaryClip(clip)
            val feedback =
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                    HapticFeedbackConstants.CONFIRM
                } else {
                    HapticFeedbackConstants.LONG_PRESS
                }
            view.performHapticFeedback(feedback)
            copyCode.setIconResource(R.drawable.ic_check)
            copiedLabel.visibility = View.VISIBLE
            handler.removeCallbacks(resetFeedback)
            handler.postDelayed(resetFeedback, FEEDBACK_MS)
        }

        fun resetFeedback() {
            handler.removeCallbacks(resetFeedback)
            resetFeedback.run()
        }
    }

    /** Keeps a one-time code out of the clipboard preview on Android 13 and later. */
    @androidx.annotation.RequiresApi(Build.VERSION_CODES.TIRAMISU)
    private fun markSensitive(clip: ClipData) {
        clip.description.extras = PersistableBundle().apply { putBoolean(ClipDescription.EXTRA_IS_SENSITIVE, true) }
    }

    private companion object {
        const val FEEDBACK_MS = 2_000L
        private const val CATEGORY_CHIP_ALPHA = 0x1F

        val AVATAR_COLORS =
            listOf(
                intArrayOf(
                    com.google.android.material.R.attr.colorPrimaryContainer,
                    com.google.android.material.R.attr.colorOnPrimaryContainer,
                ),
                intArrayOf(
                    com.google.android.material.R.attr.colorSecondaryContainer,
                    com.google.android.material.R.attr.colorOnSecondaryContainer,
                ),
                intArrayOf(
                    com.google.android.material.R.attr.colorTertiaryContainer,
                    com.google.android.material.R.attr.colorOnTertiaryContainer,
                ),
                intArrayOf(
                    com.google.android.material.R.attr.colorSurfaceContainerHighest,
                    com.google.android.material.R.attr.colorOnSurfaceVariant,
                ),
            )
    }
}

/** First letter of the sender, so the inbox shows a face instead of a generic envelope. */
internal fun initialOf(name: String): String {
    val trimmed = name.trim()
    val char = trimmed.firstOrNull { it.isLetterOrDigit() } ?: return "?"
    return char.uppercase(Locale.getDefault())
}
