package com.bhnsoftech.tempmailpro

import androidx.appcompat.app.AppCompatDelegate
import androidx.core.os.LocaleListCompat

object LocaleSettings {
    val supported = listOf("", "ar", "en", "ru", "tr", "de", "zh", "ja", "hi")

    fun currentTag(): String = AppCompatDelegate.getApplicationLocales().toLanguageTags()

    fun apply(tag: String) {
        val wanted = if (tag in supported) tag else ""
        if (currentTag() == wanted) return
        val locales =
            if (wanted.isEmpty()) {
                LocaleListCompat.getEmptyLocaleList()
            } else {
                LocaleListCompat.forLanguageTags(wanted)
            }
        AppCompatDelegate.setApplicationLocales(locales)
    }
}
