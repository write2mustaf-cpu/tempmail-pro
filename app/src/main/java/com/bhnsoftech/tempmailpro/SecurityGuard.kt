package com.bhnsoftech.tempmailpro

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Debug
import android.provider.Settings
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.concurrent.thread

/**
 * Runs the local part of the defence in depth: signature pin, debugger, root, hook
 * and installer checks. A bad signature (or an attached debugger) is fatal; the
 * weaker environment signals are reported to the platform and never remove features.
 */
object SecurityGuard {
    private const val SUSPICIOUS_MARKERS = "frida|xposed|substrate|lsposed|libhook|gum-js-loop|magisk"

    @Volatile
    private var blocked = false
    private val assessing = AtomicBoolean(false)

    fun enforce(context: Context): Boolean {
        if (blocked) return false
        val signals = fastSignals(context)
        val reason = signals.blockReason(BuildConfig.SECURITY_ENFORCE_SIGNATURE)
        if (reason != null) {
            blocked = true
            runCatching {
                SecurityLog.record(
                    context,
                    if (reason == "signature") "signature_mismatch" else "debugger_attached",
                    "critical",
                    JSONObject().put("reason", reason),
                )
            }
            val intent =
                Intent(context, SecurityBlockActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK)
                    .putExtra(SecurityBlockActivity.EXTRA_REASON, reason)
            runCatching { context.startActivity(intent) }
            return false
        }
        return true
    }

    /** Called once per process from [App]; all slow probes and any network work stay off the UI thread. */
    fun assessInBackground(context: Context) {
        if (!assessing.compareAndSet(false, true)) return
        thread(name = "security-probe") {
            try {
                val signals = deepSignals(context)
                signals.signals().forEach { kind ->
                    SecurityLog.record(
                        context,
                        kind,
                        signals.severity(),
                        JSONObject().put("installer", signals.installer ?: "unknown"),
                    )
                }
                flush(context)
                IntegrityClient.check(context)
            } catch (e: Exception) {
                // A security report must never be the reason the inbox process dies.
            } finally {
                assessing.set(false)
            }
        }
    }

    private fun fastSignals(context: Context): SecuritySignals =
        SecuritySignals(
            signatureMismatch = signatureMismatch(context),
            debuggerAttached = !BuildConfig.DEBUG && (Debug.isDebuggerConnected() || Debug.waitingForDebugger()),
            installer = installer(context),
        )

    private fun deepSignals(context: Context): SecuritySignals =
        fastSignals(context).copy(
            rooted = hasRootArtifacts(),
            hooked = hasHookArtifacts(),
            emulator = looksLikeEmulator(),
            testKeys = Build.TAGS?.contains("test-keys") == true,
            adbEnabled = adbEnabled(context),
        )

    private fun signatureMismatch(context: Context): Boolean {
        val expected = BuildConfig.SECURITY_CERT_SHA256
        if (expected.isBlank()) return false
        val fingerprints = signingFingerprints(context)
        return fingerprints.isEmpty() || !SecuritySignals.fingerprintMatches(expected, fingerprints)
    }

    @Suppress("DEPRECATION")
    private fun signingFingerprints(context: Context): List<String> =
        runCatching {
            val manager = context.packageManager
            val signatures =
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                    manager
                        .getPackageInfo(context.packageName, PackageManager.GET_SIGNING_CERTIFICATES)
                        .signingInfo
                        ?.apkContentsSigners
                        .orEmpty()
                } else {
                    manager
                        .getPackageInfo(context.packageName, PackageManager.GET_SIGNATURES)
                        .signatures
                        .orEmpty()
                }
            signatures.map { signature ->
                MessageDigest
                    .getInstance("SHA-256")
                    .digest(signature.toByteArray())
                    .joinToString("") { "%02x".format(it) }
            }
        }.getOrDefault(emptyList())

    @Suppress("DEPRECATION")
    private fun installer(context: Context): String? =
        runCatching {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                context.packageManager.getInstallSourceInfo(context.packageName).installingPackageName
            } else {
                context.packageManager.getInstallerPackageName(context.packageName)
            }
        }.getOrNull()

    private fun hasRootArtifacts(): Boolean {
        if (Build.TAGS?.contains("test-keys") == true) return true
        val paths =
            listOf(
                "/system/app/Superuser.apk",
                "/system/bin/su",
                "/system/xbin/su",
                "/system/sd/xbin/su",
                "/system/bin/failsafe/su",
                "/sbin/su",
                "/su/bin/su",
                "/data/local/su",
                "/data/local/bin/su",
                "/data/local/xbin/su",
                "/system/app/Magisk.apk",
                "/data/adb/magisk",
            )
        return paths.any { File(it).exists() } || runCatching { File("/proc/self/root/sbin/su").exists() }.getOrDefault(false)
    }

    private fun hasHookArtifacts(): Boolean {
        if (runCatching { File("/data/local/tmp/frida-server").exists() }.getOrDefault(false)) return true
        val maps =
            runCatching {
                File("/proc/self/maps").bufferedReader().use { reader ->
                    generateSequence { reader.readLine() }.take(4_000).joinToString("\n")
                }
            }.getOrNull() ?: return false
        return Regex(SUSPICIOUS_MARKERS, RegexOption.IGNORE_CASE).containsMatchIn(maps)
    }

    private fun looksLikeEmulator(): Boolean {
        val fingerprint = Build.FINGERPRINT.lowercase()
        val model = Build.MODEL.lowercase()
        val product = Build.PRODUCT.lowercase()
        val hardware = Build.HARDWARE.lowercase()
        return fingerprint.startsWith("generic") ||
            fingerprint.contains("emulator") ||
            model.contains("sdk_gphone") ||
            model.contains("emulator") ||
            product.contains("sdk") ||
            hardware.contains("goldfish") ||
            hardware.contains("ranchu")
    }

    private fun adbEnabled(context: Context): Boolean =
        runCatching {
            Settings.Global.getInt(context.contentResolver, Settings.Global.ADB_ENABLED, 0) == 1
        }.getOrDefault(false)

    internal fun flush(context: Context) {
        val pending = SecurityLog.pending(context)
        if (pending.isEmpty()) return
        val status = SecurityApi.sendEvents(pending) ?: return
        if (status in 200..299 || status == 400 || status == 422) SecurityLog.clear(context)
    }
}
