package com.bhnsoftech.tempmailpro

import android.app.KeyguardManager
import android.content.Context
import android.os.Build
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity

/**
 * A screen-lock gate in front of the inbox. Unlocking is remembered for a minute so hopping to another app
 * and back does not ask twice, but a fresh process always starts locked.
 */
object AppLock {
    const val GRACE_MS = 60_000L

    @Volatile
    private var unlockedAt = 0L

    fun shouldLock(
        enabled: Boolean,
        lastUnlockAt: Long,
        now: Long,
    ): Boolean = enabled && (lastUnlockAt <= 0L || now - lastUnlockAt > GRACE_MS)

    fun isLocked(context: Context): Boolean = shouldLock(Prefs(context).appLock, unlockedAt, System.currentTimeMillis())

    fun markUnlocked(at: Long = System.currentTimeMillis()) {
        unlockedAt = at
    }

    /** True when the device can actually gate the app: a screen lock exists and biometrics (if any) work. */
    fun available(context: Context): Boolean {
        val keyguard = context.getSystemService(KeyguardManager::class.java) ?: return false
        if (!keyguard.isDeviceSecure) return false
        val allowed =
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                BiometricManager.Authenticators.BIOMETRIC_WEAK or BiometricManager.Authenticators.DEVICE_CREDENTIAL
            } else {
                BiometricManager.Authenticators.BIOMETRIC_WEAK
            }
        val status = BiometricManager.from(context).canAuthenticate(allowed)
        return status == BiometricManager.BIOMETRIC_SUCCESS || Build.VERSION.SDK_INT < Build.VERSION_CODES.R
    }

    @Suppress("DEPRECATION")
    fun prompt(
        activity: FragmentActivity,
        onUnlocked: () -> Unit,
    ) {
        val info =
            BiometricPrompt.PromptInfo
                .Builder()
                .setTitle(activity.getString(R.string.lock_title))
                .setSubtitle(activity.getString(R.string.lock_prompt_subtitle))
                .setNegativeButtonText(activity.getString(R.string.cancel))
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            info.setAllowedAuthenticators(
                BiometricManager.Authenticators.BIOMETRIC_WEAK or BiometricManager.Authenticators.DEVICE_CREDENTIAL,
            )
        } else {
            info.setDeviceCredentialAllowed(true)
        }
        val prompt =
            BiometricPrompt(
                activity,
                ContextCompat.getMainExecutor(activity),
                object : BiometricPrompt.AuthenticationCallback() {
                    override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                        markUnlocked()
                        onUnlocked()
                    }
                },
            )
        prompt.authenticate(info.build())
    }
}
