package com.bhnsoftech.tempmailpro

import android.content.Context
import android.os.Handler
import android.os.Looper
import com.google.android.play.core.integrity.IntegrityManagerFactory
import com.google.android.play.core.integrity.IntegrityTokenRequest
import org.json.JSONObject
import kotlin.concurrent.thread

/**
 * Google Play Integrity is an additional server-side signal, not a replacement for
 * the local signature check. It stays dormant when no Cloud project is configured
 * (for example in a de-Googled install) so the app keeps working, and the server
 * treats an unavailable verdict as "unknown" rather than "trusted".
 */
internal object IntegrityClient {
    fun check(context: Context) {
        val project = BuildConfig.PLAY_INTEGRITY_CLOUD_PROJECT
        if (project <= 0L) {
            SecurityLog.record(context, "integrity_unconfigured", "low")
            return
        }
        val nonce = SecurityApi.nonce()
        if (nonce.isNullOrBlank()) {
            SecurityLog.record(context, "integrity_nonce_unavailable", "low")
            return
        }
        Handler(Looper.getMainLooper()).post {
            runCatching {
                val request =
                    IntegrityTokenRequest
                        .builder()
                        .setCloudProjectNumber(project)
                        .setNonce(nonce)
                        .build()
                IntegrityManagerFactory
                    .create(context)
                    .requestIntegrityToken(request)
                    .addOnSuccessListener { response -> verify(context, nonce, response.token()) }
                    .addOnFailureListener { error ->
                        SecurityLog.record(
                            context,
                            "integrity_request_failed",
                            "low",
                            JSONObject().put("error", error.javaClass.simpleName),
                        )
                        flushLater(context)
                    }
            }.onFailure { error ->
                SecurityLog.record(
                    context,
                    "integrity_unavailable",
                    "low",
                    JSONObject().put("error", error.javaClass.simpleName),
                )
                flushLater(context)
            }
        }
    }

    private fun verify(
        context: Context,
        nonce: String,
        token: String,
    ) {
        thread(name = "integrity-verify") {
            try {
                val verdict = SecurityApi.verifyIntegrity(nonce, token)
                if (verdict == null) {
                    SecurityLog.record(context, "integrity_verify_unreachable", "low")
                    return@thread
                }
                val trusted = verdict.optBoolean("trusted", false)
                SecurityLog.record(
                    context,
                    if (trusted) "integrity_ok" else "integrity_failed",
                    if (trusted) "info" else "medium",
                    JSONObject()
                        .put("app", verdict.optString("appRecognitionVerdict"))
                        .put("device", verdict.optString("deviceRecognitionVerdict"))
                        .put("configured", verdict.optBoolean("configured", false)),
                )
                SecurityGuard.flush(context)
            } catch (e: Exception) {
                // Integrity is advisory; a failed report must not take the process down.
            }
        }
    }

    private fun flushLater(context: Context) {
        thread(name = "integrity-flush") { runCatching { SecurityGuard.flush(context) } }
    }
}
