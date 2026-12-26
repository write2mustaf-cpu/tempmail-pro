package com.bhnsoftech.tempmailpro

import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream

/** Reads network and import payloads only up to a known size, so a bad response cannot exhaust the heap. */
internal object BoundedStream {
    fun readUtf8(
        input: InputStream,
        maxBytes: Int,
    ): String {
        require(maxBytes > 0) { "maxBytes" }
        val output = ByteArrayOutputStream()
        val buffer = ByteArray(8 * 1024)
        var total = 0
        while (true) {
            val count = input.read(buffer)
            if (count < 0) break
            total += count
            if (total > maxBytes) throw IOException("payload is too large")
            output.write(buffer, 0, count)
        }
        return output.toString(Charsets.UTF_8.name())
    }
}
