package com.bhnsoftech.tempmailpro

import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

/**
 * Downloads the release APK into the cache, resuming whatever an earlier attempt left behind, and refuses to hand
 * it to the installer unless the digest and the signing certificate both match what the app already trusts.
 */
internal object UpdateDownloader {
    private const val MAX_ATTEMPTS = 3
    private const val RANGE_NOT_SATISFIABLE = 416
    private const val BUFFER = 64 * 1024

    class Progress(
        val bytes: Long,
        val total: Long,
    ) {
        val fraction: Float get() = if (total <= 0) 0f else (bytes.toFloat() / total).coerceIn(0f, 1f)
    }

    sealed interface Outcome {
        data class Ready(
            val file: File,
        ) : Outcome

        data class Failed(
            val error: Throwable,
        ) : Outcome
    }

    private fun noSpace(info: UpdateInfo) = ApiException(UpdateSpace.INSUFFICIENT, ByteSize.format(info.sizeBytes))

    fun file(
        context: Context,
        info: UpdateInfo,
    ): File = file(context, info.versionName)

    fun file(
        context: Context,
        versionName: String,
    ): File = File(File(context.cacheDir, "update").apply { mkdirs() }, "TempMailPro-$versionName.apk")

    /** Transport only: download, resume, and verify the digest. The signature gate lives in [download]. */
    fun fetch(
        context: Context,
        info: UpdateInfo,
        onProgress: (Progress) -> Unit,
        isCancelled: () -> Boolean = { false },
    ): Outcome = fetch(file(context, info), info, onProgress, isCancelled)

    /** The same transfer into an explicit destination, so it can be exercised without a device cache. */
    fun fetch(
        target: File,
        info: UpdateInfo,
        onProgress: (Progress) -> Unit,
        isCancelled: () -> Boolean = { false },
    ): Outcome {
        var last: Throwable? = null
        repeat(MAX_ATTEMPTS) { attempt ->
            try {
                if (target.length() != info.sizeBytes) transfer(info, target, onProgress, isCancelled)
                if (isCancelled()) return Outcome.Failed(InterruptedException("cancelled"))
                if (target.length() != info.sizeBytes) throw ApiException(RANGE_NOT_SATISFIABLE, "size mismatch")
                if (!digestMatches(target, info.sha256)) {
                    // a partial write or a replaced asset is only cured by starting over, so the retry is clean
                    target.delete()
                    throw ApiException(422, "digest mismatch")
                }
                return Outcome.Ready(target)
            } catch (t: Throwable) {
                last = t
                if (isCancelled()) return Outcome.Failed(t)
                // retrying cannot free a disk, so this one is reported instead of repeated three times
                if (UpdateSpace.isOutOfSpace(t)) return Outcome.Failed(noSpace(info))
                Thread.sleep(600L * (attempt + 1))
            }
        }
        return Outcome.Failed(last ?: IllegalStateException("download failed"))
    }

    /** What the dialog calls: a verified file that Android will also accept as an update of this package. */
    // getAllocatableBytes counts cache the system may evict, our own download included, so it can promise room the
    // write will not actually get; the conservative number is the one that prevents a half-written file.
    @Suppress("UsableSpace")
    fun download(
        context: Context,
        info: UpdateInfo,
        onProgress: (Progress) -> Unit,
        isCancelled: () -> Boolean = { false },
    ): Outcome {
        val free = file(context, info).parentFile?.usableSpace ?: Long.MAX_VALUE
        if (!UpdateSpace.enough(free, info.sizeBytes)) return Outcome.Failed(noSpace(info))
        val fetched = fetch(context, info, onProgress, isCancelled)
        if (fetched !is Outcome.Ready) return fetched
        if (signatureMatches(context, fetched.file)) return fetched
        fetched.file.delete()
        return Outcome.Failed(ApiException(423, "signature mismatch"))
    }

    private fun transfer(
        info: UpdateInfo,
        target: File,
        onProgress: (Progress) -> Unit,
        isCancelled: () -> Boolean,
        restart: Boolean = false,
    ) {
        val left = if (!restart && target.exists()) target.length() else 0L
        // an offset at or past the expected size makes the server answer 416 and would block every retry
        val existing = if (left >= info.sizeBytes) 0L else left
        if (existing == 0L && target.exists()) target.delete()
        val connection = URL(info.apkUrl).openConnection() as HttpURLConnection
        connection.connectTimeout = 15_000
        connection.readTimeout = 30_000
        connection.instanceFollowRedirects = true
        connection.setRequestProperty("User-Agent", "TempMailPro/" + BuildConfig.VERSION_NAME + " (Android)")
        if (existing > 0) connection.setRequestProperty("Range", "bytes=$existing-")
        try {
            val status = connection.responseCode
            if (status == RANGE_NOT_SATISFIABLE && !restart) {
                target.delete()
                return transfer(info, target, onProgress, isCancelled, restart = true)
            }
            val resuming = status == HttpURLConnection.HTTP_PARTIAL
            if (status != HttpURLConnection.HTTP_OK && !resuming) throw ApiException(status, "apk")
            val total = if (resuming) existing + connection.contentLengthLong else info.sizeBytes
            var written = if (resuming) existing else 0L
            onProgress(Progress(written, total))
            connection.inputStream.use { input ->
                java.io.FileOutputStream(target, resuming).use { output ->
                    val buffer = ByteArray(BUFFER)
                    while (true) {
                        if (isCancelled()) throw InterruptedException("cancelled")
                        val read = input.read(buffer)
                        if (read <= 0) break
                        output.write(buffer, 0, read)
                        written += read
                        onProgress(Progress(written, total))
                    }
                    output.flush()
                }
            }
        } finally {
            connection.disconnect()
        }
    }

    fun digestMatches(
        file: File,
        expected: String,
    ): Boolean {
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { stream ->
            val buffer = ByteArray(BUFFER)
            while (true) {
                val read = stream.read(buffer)
                if (read <= 0) break
                digest.update(buffer, 0, read)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) } == expected.lowercase()
    }

    /** Android only installs an APK signed by the same key as the installed app; verify that before offering it. */
    fun signatureMatches(
        context: Context,
        apk: File,
    ): Boolean {
        val candidate = firstSignature(context, apk.absolutePath) ?: return false
        val installed = firstSignature(context, context.packageName) ?: return false
        return MessageDigest.isEqual(candidate, installed)
    }

    /** The signer's certificate, short enough to compare by eye with the release notes. */
    fun certificateFingerprint(
        context: Context,
        path: String,
    ): String? {
        val certificate = firstSignature(context, path) ?: return null
        return MessageDigest
            .getInstance("SHA-256")
            .digest(certificate)
            .joinToString("") { "%02x".format(it) }
            .take(16)
    }

    private fun firstSignature(
        context: Context,
        path: String,
    ): ByteArray? {
        val modern = Build.VERSION.SDK_INT >= Build.VERSION_CODES.P
        val flags =
            if (modern) PackageManager.GET_SIGNING_CERTIFICATES else PackageManager.GET_SIGNATURES
        val info =
            if (path == context.packageName) {
                runCatching { context.packageManager.getPackageInfo(path, flags) }.getOrNull()
            } else {
                context.packageManager.getPackageArchiveInfo(path, flags)
            } ?: return null
        return if (modern) {
            info.signingInfo
                ?.apkContentsSigners
                ?.firstOrNull()
                ?.toByteArray()
        } else {
            @Suppress("DEPRECATION")
            info.signatures?.firstOrNull()?.toByteArray()
        }
    }
}
