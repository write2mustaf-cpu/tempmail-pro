package com.bhnsoftech.tempmailpro

import android.content.Context
import android.content.res.ColorStateList
import android.view.LayoutInflater
import android.view.View
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import com.google.android.material.color.MaterialColors
import com.google.android.material.R as MaterialR

/**
 * Draws the official links as cards: a tinted icon badge, the label over the value, and a trailing copy button.
 * The whole card opens the link, the button copies it. Group headers are optional so the dialog can stay compact.
 */
internal object SupportLinksView {
    fun render(
        context: Context,
        container: LinearLayout,
        grouped: Boolean = false,
        onCopied: (SupportEntry) -> Unit = {},
    ) {
        container.removeAllViews()
        val sections =
            if (grouped) {
                SupportLinks.grouped()
            } else {
                listOf(SupportLinks.Section(SupportEntry.Group.CONTACT, SupportLinks.all()))
            }
        sections.forEach { section ->
            if (grouped) container.addView(groupHeader(context, container, section.group))
            section.rows.forEach { container.addView(row(context, container, it, onCopied)) }
        }
    }

    private fun groupHeader(
        context: Context,
        container: LinearLayout,
        group: SupportEntry.Group,
    ): TextView =
        (LayoutInflater.from(context).inflate(R.layout.item_support_group, container, false) as TextView)
            .also { it.setText(group.labelRes) }

    private fun row(
        context: Context,
        container: LinearLayout,
        entry: SupportEntry,
        onCopied: (SupportEntry) -> Unit,
    ): View {
        val row = LayoutInflater.from(context).inflate(R.layout.item_support_link, container, false)
        val badge = row.findViewById<View>(R.id.supportBadge)
        val icon = row.findViewById<ImageView>(R.id.supportIcon)
        val label = context.getString(entry.labelRes)
        icon.setImageResource(entry.iconRes)
        badge.backgroundTintList = ColorStateList.valueOf(MaterialColors.getColor(badge, toneBackground(entry.tone)))
        icon.imageTintList = ColorStateList.valueOf(MaterialColors.getColor(icon, toneForeground(entry.tone)))
        row.findViewById<TextView>(R.id.supportLabel).text = label
        row.findViewById<TextView>(R.id.supportValue).apply {
            text = entry.display
            // a payment code is useless half-shown, so it may take a second line; links never do
            if (entry.kind == SupportEntry.Kind.PAYMENT) maxLines = 2
        }

        val copy = row.findViewById<View>(R.id.supportCopy)
        val copyBadge = row.findViewById<View>(R.id.supportCopyBadge)
        copyBadge.backgroundTintList =
            ColorStateList.valueOf(MaterialColors.getColor(copyBadge, MaterialR.attr.colorSurfaceContainerLowest))
        copy.contentDescription = context.getString(R.string.copy_named, label)
        copy.setOnClickListener {
            SupportLinks.copy(context, entry)
            onCopied(entry)
        }
        row.setOnClickListener {
            val intent = SupportLinks.openIntent(entry)
            if (intent != null) {
                runCatching { context.startActivity(intent) }
            } else {
                copy.performClick()
            }
        }
        return row
    }

    private fun toneBackground(tone: SupportEntry.Tone): Int =
        when (tone) {
            SupportEntry.Tone.PRIMARY -> MaterialR.attr.colorPrimaryContainer
            SupportEntry.Tone.SECONDARY -> MaterialR.attr.colorSecondaryContainer
            SupportEntry.Tone.TERTIARY -> MaterialR.attr.colorTertiaryContainer
        }

    private fun toneForeground(tone: SupportEntry.Tone): Int =
        when (tone) {
            SupportEntry.Tone.PRIMARY -> MaterialR.attr.colorOnPrimaryContainer
            SupportEntry.Tone.SECONDARY -> MaterialR.attr.colorOnSecondaryContainer
            SupportEntry.Tone.TERTIARY -> MaterialR.attr.colorOnTertiaryContainer
        }
}
