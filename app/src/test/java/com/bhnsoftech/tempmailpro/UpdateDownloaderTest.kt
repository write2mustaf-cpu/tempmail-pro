package com.bhnsoftech.tempmailpro

import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.BufferedInputStream
import java.io.File
import java.io.OutputStream
import java.net.ServerSocket
import java.net.Socket
import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicInteger
import kotlin.concurrent.thread

/**
 * Drives the real downloader against a socket-level server, so resume, a stale leftover and a corrupted payload
 * are exercised end to end instead of being assumed.
 */
class UpdateDownloaderTest {
    @get:Rule
    val folder = TemporaryFolder()

    private val payload = ByteArray(200_000) { (it % 251).toByte() }
    private val requests = AtomicInteger(0)
    private var body: ByteArray = payload
    private lateinit var server: ServerSocket
    private var port = 0

    @Before
    fun start() {
        server = ServerSocket(0)
        port = server.localPort
        thread(isDaemon = true) {
            while (!server.isClosed) {
                val socket = runCatching { server.accept() }.getOrNull() ?: return@thread
                runCatching { answer(socket) }
                runCatching { socket.close() }
            }
        }
    }

    @After
    fun stop() {
        runCatching { server.close() }
    }

    /** Answers like a release CDN: 206 for a valid offset, 416 past the end, 200 for a plain request. */
    private fun answer(socket: Socket) {
        val input = BufferedInputStream(socket.getInputStream())
        var from = 0L
        while (true) {
            val line = readLine(input) ?: return
            if (line.isEmpty()) break
            if (line.startsWith("Range:", ignoreCase = true)) {
                from = line.substringAfter("bytes=").substringBefore("-").toLongOrNull() ?: 0L
            }
        }
        requests.incrementAndGet()
        val output: OutputStream = socket.getOutputStream()
        val bytes = body
        if (from >= bytes.size) {
            output.write("HTTP/1.1 416 Range Not Satisfiable\r\nContent-Length: 0\r\n\r\n".toByteArray())
            output.flush()
            return
        }
        val slice = bytes.copyOfRange(from.toInt(), bytes.size)
        val status = if (from > 0) "206 Partial Content" else "200 OK"
        val head =
            buildString {
                append("HTTP/1.1 $status\r\n")
                append("Content-Length: ${slice.size}\r\n")
                if (from > 0) append("Content-Range: bytes $from-${bytes.size - 1}/${bytes.size}\r\n")
                append("Connection: close\r\n\r\n")
            }
        output.write(head.toByteArray())
        output.write(slice)
        output.flush()
    }

    private fun readLine(input: BufferedInputStream): String? {
        val line = StringBuilder()
        while (true) {
            val c = input.read()
            if (c < 0) return if (line.isEmpty()) null else line.toString()
            if (c == '\n'.code) return line.toString().trimEnd('\r')
            line.append(c.toChar())
        }
    }

    private fun info(bytes: ByteArray = payload) =
        UpdateInfo(
            versionCode = 37,
            versionName = "9.9.9",
            sizeBytes = bytes.size.toLong(),
            sha256 = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) },
            apkUrl = "http://127.0.0.1:$port/app.apk",
            mandatory = false,
            minSupportedVersionCode = 0,
            changelog = emptyList(),
            publishedAt = "",
        )

    private fun target(): File = File(folder.root, "TempMailPro-9.9.9.apk")

    private fun fetch(): UpdateDownloader.Outcome = UpdateDownloader.fetch(target(), info(), onProgress = {})

    @Test
    fun aFreshDownloadLandsAndVerifies() {
        val outcome = fetch()
        assertTrue("expected a verified file, got $outcome", outcome is UpdateDownloader.Outcome.Ready)
        assertEquals(payload.size.toLong(), target().length())
        assertTrue(UpdateDownloader.digestMatches(target(), info().sha256))
    }

    @Test
    fun aPartialFileIsResumedInsteadOfRestarted() {
        target().writeBytes(payload.copyOfRange(0, 80_000))

        val outcome = fetch()
        assertTrue("expected a verified file, got $outcome", outcome is UpdateDownloader.Outcome.Ready)
        assertTrue(UpdateDownloader.digestMatches(target(), info().sha256))
        assertEquals("one request, so the bytes already on disk were kept", 1, requests.get())
    }

    @Test
    fun aLeftoverLargerThanTheReleaseIsDroppedAndDownloadedAgain() {
        target().writeBytes(ByteArray(payload.size + 4096))

        val outcome = fetch()
        assertTrue(
            "a stale oversized leftover must not block the update, got $outcome",
            outcome is UpdateDownloader.Outcome.Ready,
        )
        assertTrue(UpdateDownloader.digestMatches(target(), info().sha256))
    }

    @Test
    fun wrongBytesOnTheServerAreNeverHandedToTheInstaller() {
        body = ByteArray(payload.size) { 7 }

        val outcome = fetch()
        assertTrue("a corrupted payload must fail, got $outcome", outcome is UpdateDownloader.Outcome.Failed)
        assertEquals(422, (outcome as UpdateDownloader.Outcome.Failed).error.let { (it as ApiException).status })
        assertFalse("the corrupt file must not be left behind", target().exists())
        assertEquals("every attempt re-downloaded from scratch", 3, requests.get())
    }
}
