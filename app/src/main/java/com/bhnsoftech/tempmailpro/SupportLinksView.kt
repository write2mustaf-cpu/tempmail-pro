package com.bhnsoftech.tempmailpro

import android.content.Context
import android.view.LayoutInflater
import android.widget.LinearLayout
import android.widget.TextView
import com.google.android.material.button.MaterialButton

/** Draws the official links as cards: the whole card opens, the trailing button copies. */
internal object SupportLinksView {
    fun render(
        context: Context,
        container: LinearLayout,
        onCopied: (SupportEntry) -> Unit = {},
    ) {
        container.removeAllViews()
        SupportLinks.all().forEach { entry ->
            val row = LayoutInflater.from(context).inflate(R.layout.item_support_link, container, false)
            row.findViewById<TextView>(R.id.supportIcon).text = entry.icon
            row.findViewById<TextView>(R.id.supportLabel).setText(entry.labelRes)
            row.findViewById<TextView>(R.id.supportValue).text = entry.value
            val copy = row.findViewById<MaterialButton>(R.id.supportCopy)
            copy.setOnClickListener {
                SupportLinks.copy(context, entry)
                onCopied(entry)
            }
            val intent = SupportLinks.openIntent(entry)
            row.setOnClickListener {
                if (intent != null) {
                    runCatching { context.startActivity(intent) }
                } else {
                    copy.performClick()
                }
            }
            container.addView(row)
        }
    }
}
