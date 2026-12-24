package com.bhnsoftech.tempmailpro

/**
 * Pure threat model shared by the runtime probe and JVM tests. Keeping the decision
 * here means a signature mismatch or an attached debugger cannot be "fixed" by a UI
 * branch without a test noticing.
 */
data class SecuritySignals(
    val signatureMismatch: Boolean = false,
    val debuggerAttached: Boolean = false,
    val rooted: Boolean = false,
    val hooked: Boolean = false,
    val emulator: Boolean = false,
    val testKeys: Boolean = false,
    val adbEnabled: Boolean = false,
    val installer: String? = null,
) {
    val officialInstaller: Boolean
        get() = installer != null && installer.lowercase() in OFFICIAL_INSTALLERS

    /** Signature failure and an attached debugger are the two conditions we refuse to run through. */
    fun blockReason(enforceSignature: Boolean): String? =
        when {
            enforceSignature && signatureMismatch -> "signature"
            debuggerAttached -> "debugger"
            else -> null
        }

    fun signals(): List<String> =
        buildList {
            if (signatureMismatch) add("signature_mismatch")
            if (debuggerAttached) add("debugger_attached")
            if (rooted) add("rooted_device")
            if (hooked) add("hook_framework")
            if (emulator) add("emulator")
            if (testKeys) add("test_keys")
            if (adbEnabled) add("adb_enabled")
            if (!officialInstaller) add("unofficial_installer")
        }

    fun severity(): String =
        when {
            signatureMismatch || debuggerAttached || hooked -> "critical"
            rooted || testKeys -> "high"
            emulator || !officialInstaller -> "medium"
            adbEnabled -> "low"
            else -> "info"
        }

    companion object {
        /** Stores that publish this app. A sideload through a file manager is reported, not treated as malware. */
        val OFFICIAL_INSTALLERS =
            setOf(
                "com.android.vending",
                "com.appteka.store",
                "store.appteka",
                "com.google.android.feedback",
            )

        /** Package installers that mean a normal APK download rather than a store clone. */
        val SIDELOAD_INSTALLERS =
            setOf(
                "com.android.packageinstaller",
                "com.google.android.packageinstaller",
                "com.miui.packageinstaller",
                "com.samsung.android.packageinstaller",
                "org.fdroid.fdroid",
            )

        fun fingerprintMatches(
            expected: String,
            actual: Iterable<String>,
        ): Boolean {
            val wanted = normalize(expected)
            if (wanted.isEmpty()) return true
            return actual.any { normalize(it) == wanted }
        }

        fun normalize(value: String): String = value.replace(":", "").trim().lowercase()
    }
}
