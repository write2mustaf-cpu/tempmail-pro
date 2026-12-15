package com.bhnsoftech.tempmailpro

import android.content.Context
import android.graphics.Typeface
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.ImageView
import android.widget.TextView
import androidx.recyclerview.widget.RecyclerView

class MessageAdapter(
    private val context: Context,
    private val onClick: (MailSummary) -> Unit,
) : RecyclerView.Adapter<MessageAdapter.Holder>() {
    private val items = ArrayList<MailSummary>()

    fun submit(list: List<MailSummary>) {
        val previous = items.size
        items.clear()
        items.addAll(list)
        if (previous > 0) notifyItemRangeRemoved(0, previous)
        if (items.isNotEmpty()) notifyItemRangeInserted(0, items.size)
    }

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

    override fun getItemCount(): Int = items.size

    inner class Holder(
        view: View,
    ) : RecyclerView.ViewHolder(view) {
        private val sender: TextView = view.findViewById(R.id.sender)
        private val subject: TextView = view.findViewById(R.id.subject)
        private val intro: TextView = view.findViewById(R.id.intro)
        private val time: TextView = view.findViewById(R.id.time)
        private val icon: ImageView = view.findViewById(R.id.icon)
        private val attachIcon: ImageView = view.findViewById(R.id.attachIcon)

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
            icon.alpha = if (item.seen) 0.45f else 1f
            itemView.setOnClickListener { onClick(item) }
        }
    }
}
