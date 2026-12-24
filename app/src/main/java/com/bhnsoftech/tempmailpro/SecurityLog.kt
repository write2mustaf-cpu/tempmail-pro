package com.bhnsoftech.tempmailpro

import android.content.Context
import androidx.core.content.edit
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

/**
 * Encrypted, bounded local security journal. It never stores addresses, tokens or
 * message bodies: only the signal names, a random install id and the app version.
 */
object SecurityLog {
    private const val PREFS = "tempmail_security"
    private const val KEY_EVENTS = "events_v1"
    private const val KEY_INSTALL = "install_id"
    private const val MAX_EVENTS = 40
    private const val DEDUPE_MS = 24L * 60L * 60L * 1000L

    fun record(
        context: Context,
        kind: String,
        severity: String,
        detail: JSONObject = JSONObject(),
    ) {
        val now = System.currentTimeMillis()
        val events = read(context)
        for (index in 0 until events.length()) {
            val event = events.optJSONObject(index) ?: continue
            if (event.optString("kind") == kind && now - event.optLong("at", 0L) < DEDUPE_MS) return
        }
        events.put(
            JSONObject()
                .put("kind", kind.take(48))
                .put("severity", severity.take(16))
                .put("at", now)
                .put("version", BuildConfig.VERSION_NAME)
                .put("installId", installId(context))
                .put("detail", detail),
        )
        while (events.length() > MAX_EVENTS) events.remove(0)
        val encrypted = Crypto.encrypt(events.toString()) ?: return
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        prefs.edit { putString(KEY_EVENTS, "v1:$encrypted") }
    }

    fun pending(context: Context): List<JSONObject> {
        val events = read(context)
        return (0 until events.length()).mapNotNull { events.optJSONObject(it) }
    }

    fun clear(context: Context) {
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        prefs.edit { remove(KEY_EVENTS) }
    }

    fun installId(context: Context): String {
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        prefs.getString(KEY_INSTALL, null)?.let { return it }
        val value = UUID.randomUUID().toString()
        prefs.edit().putString(KEY_INSTALL, value).apply()
        return value
    }

    private fun read(context: Context): JSONArray {
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val stored = prefs.getString(KEY_EVENTS, null) ?: return JSONArray()
        val raw = if (stored.startsWith("v1:")) stored.removePrefix("v1:") else stored
        val text = Crypto.decrypt(raw) ?: return JSONArray()
        return runCatching { JSONArray(text) }.getOrDefault(JSONArray())
    }
}
