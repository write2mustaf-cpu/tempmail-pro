package com.bhnsoftech.tempmailpro

import android.app.Application
import android.app.LocaleManager
import android.os.Build
import android.os.StrictMode
import com.google.android.material.color.DynamicColors

class App : Application() {
    override fun onCreate() {
        super.onCreate()
        if (BuildConfig.DEBUG) {
            StrictMode.setThreadPolicy(
                StrictMode.ThreadPolicy
                    .Builder()
                    .detectNetwork()
                    .detectDiskReads()
                    .detectDiskWrites()
                    .penaltyLog()
                    .build(),
            )
        }
        if (!SecurityGuard.enforce(this)) return
        DynamicColors.applyToActivitiesIfAvailable(this)

        val prefs = Prefs(this)
        val systemTag = systemLanguageTag()
        if (systemTag != null && systemTag in LocaleSettings.supported) {
            // A language picked in the system's per-app settings wins over our stored value.
            if (prefs.language != systemTag) prefs.language = systemTag
            LocaleSettings.apply(systemTag)
        } else {
            LocaleSettings.apply(prefs.language)
        }
        SecurityGuard.assessInBackground(this)
        // Bundled config is read without a network; the remote copy is refreshed on its own thread.
        RemoteConfig.ensure(this)
        RemoteConfig.refresh(this)
    }

    private fun systemLanguageTag(): String? {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return null
        val locales = getSystemService(LocaleManager::class.java)?.applicationLocales ?: return null
        if (locales.isEmpty) return null
        return locales[0]?.language
    }
}
