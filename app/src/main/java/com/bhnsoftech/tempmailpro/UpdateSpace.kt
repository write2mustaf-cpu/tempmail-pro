package com.bhnsoftech.tempmailpro

import java.io.IOException

/**
 * The APK is 36 MB, so a nearly full device fails the write halfway with a bare IOException that reads as "something
 * went wrong". The size is known before the first byte arrives, so the answer can be "not enough space" instead.
 */
internal object UpdateSpace {
    const val INSUFFICIENT = 507

    /** Room left over for the cache entries the system writes while the file is being filled. */
    private const val HEADROOM = 2_000_000L

    fun enough(
        freeBytes: Long,
        sizeBytes: Long,
    ): Boolean = freeBytes - sizeBytes >= HEADROOM

    fun isOutOfSpace(error: Throwable): Boolean =
        generateSequence(error) { it.cause }.any { cause ->
            cause is IOException &&
                cause.message?.let { it.contains("ENOSPC") || it.contains("No space left", ignoreCase = true) } == true
        }
}
