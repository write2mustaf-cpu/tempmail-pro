package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.IOException

class BoundedStreamTest {
    @Test
    fun readsASmallPayload() {
        val text = BoundedStream.readUtf8(ByteArrayInputStream("درهم".toByteArray()), 64)
        assertEquals("درهم", text)
    }

    @Test
    fun rejectsAnOversizedPayload() {
        val payload = ByteArray(129) { 'a'.code.toByte() }
        assertThrows(IOException::class.java) {
            BoundedStream.readUtf8(ByteArrayInputStream(payload), 128)
        }
    }
}
