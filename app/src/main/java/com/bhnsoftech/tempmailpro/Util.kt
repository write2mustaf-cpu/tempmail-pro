package com.bhnsoftech.tempmailpro

import android.app.Activity
import android.content.Context
import android.view.LayoutInflater
import android.widget.LinearLayout
import android.widget.TextView
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale

/** Numbered step rows: the badge carries the index, the text carries the step. */
fun fillNumberedSteps(
    activity: Activity,
    container: LinearLayout,
    steps: List<Int>,
) {
    val inflater = LayoutInflater.from(activity)
    steps.forEachIndexed { index, textRes ->
        val row = inflater.inflate(R.layout.item_about_step, container, false)
        row.findViewById<TextView>(R.id.number).text = activity.getString(R.string.step_number, index + 1)
        row.findViewById<TextView>(R.id.text).setText(textRes)
        container.addView(row)
    }
}

fun formatTime(
    context: Context,
    timestamp: Long,
): String {
    if (timestamp <= 0L) return ""
    val now = System.currentTimeMillis()
    val diff = now - timestamp
    if (diff in 0..60_000L) return context.getString(R.string.just_now)
    if (diff in 0..3_600_000L) return context.getString(R.string.minutes_ago, (diff / 60_000L).toInt())

    val date = Date(timestamp)
    val today = Calendar.getInstance()
    val then = Calendar.getInstance().apply { time = date }
    val sameDay =
        today.get(Calendar.YEAR) == then.get(Calendar.YEAR) &&
            today.get(Calendar.DAY_OF_YEAR) == then.get(Calendar.DAY_OF_YEAR)
    return when {
        sameDay -> SimpleDateFormat("HH:mm", Locale.getDefault()).format(date)
        today.get(Calendar.YEAR) == then.get(Calendar.YEAR) ->
            SimpleDateFormat("d MMM", Locale.getDefault()).format(date)
        else -> SimpleDateFormat("d MMM yyyy", Locale.getDefault()).format(date)
    }
}

fun formatFullDate(timestamp: Long): String {
    if (timestamp <= 0L) return ""
    return SimpleDateFormat("dd MMM yyyy, HH:mm", Locale.getDefault()).format(Date(timestamp))
}

fun formatSize(bytes: Long): String =
    when {
        bytes >= 1024L * 1024L -> "%.1f MB".format(Locale.getDefault(), bytes / 1024.0 / 1024.0)
        bytes >= 1024L -> "%.0f KB".format(Locale.getDefault(), bytes / 1024.0)
        else -> "$bytes B"
    }

fun sanitizeFileName(name: String): String {
    val cleaned =
        name
            .replace(Regex("[\\\\/:*?\"<>|\\p{Cntrl}]"), "_")
            .trim()
            .trim('.', ' ')
    if (cleaned.isBlank() || cleaned == "." || cleaned == "..") return "attachment"
    if (cleaned.length <= MAX_NAME_LENGTH) return cleaned

    val dot = cleaned.lastIndexOf('.')
    val extension = if (dot > 0 && cleaned.length - dot <= 10) cleaned.substring(dot) else ""
    return cleaned.take(MAX_NAME_LENGTH - extension.length) + extension
}

private const val MAX_NAME_LENGTH = 80
