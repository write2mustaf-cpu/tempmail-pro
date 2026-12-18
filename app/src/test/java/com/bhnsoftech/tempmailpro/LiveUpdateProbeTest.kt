package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Test
import java.io.File
import java.net.URL
import java.security.MessageDigest

/**
 * Walks the published release through the code the app actually runs: the live manifest, the real CDN, a resumed
 * transfer. It needs the network, so it only runs when `TEMPTMAIL_LIVE=1` is set; CI stays offline.
 */
class LiveUpdateProbeTest {
    private val manifest = "https://github.com/write2mustaf-cpu/tempmail-pro/releases/latest/download/version.json"

    @Before
    fun onlyOnDemand() {
        assumeTrue("set TEMPTMAIL_LIVE=1 to probe the published release", System.getenv("TEMPTMAIL_LIVE") == "1")
    }

    private fun info() = UpdateJson.parse(URL(manifest).readText())!!

    @Test
    fun theShippedDownloaderFetchesThePublishedBuild() {
        val info = info()
        val target = File.createTempFile("probe", ".apk").apply { delete() }
        var seen = 0L
        val outcome = UpdateDownloader.fetch(target, info, { p -> seen = p.bytes })
        assertTrue("outcome=$outcome", outcome is UpdateDownloader.Outcome.Ready)
        assertEquals(info.sizeBytes, target.length())
        assertEquals(info.sha256.lowercase(), sha256(target))
        println("PROBE fresh ${info.versionName} code=${info.versionCode} bytes=${target.length()} progress=$seen")
    }

    @Test
    fun aHalfWrittenFileResumesAndStillVerifies() {
        val info = info()
        val full = File.createTempFile("probe-full", ".apk").apply { delete() }
        assertTrue("first", UpdateDownloader.fetch(full, info, {}) is UpdateDownloader.Outcome.Ready)
        val target = File.createTempFile("probe-half", ".apk")
        target.writeBytes(full.readBytes().copyOf(20_000_000))
        val outcome = UpdateDownloader.fetch(target, info, {})
        assertTrue("resume=$outcome", outcome is UpdateDownloader.Outcome.Ready)
        assertEquals(info.sha256.lowercase(), sha256(target))
        println("PROBE resume kept=20000000 final=${target.length()}")
    }

    private fun sha256(file: File): String =
        MessageDigest.getInstance("SHA-256").digest(file.readBytes()).joinToString("") { "%02x".format(it) }
}
