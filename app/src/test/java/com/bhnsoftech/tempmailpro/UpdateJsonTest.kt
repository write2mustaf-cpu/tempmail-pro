package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class UpdateJsonTest {
    private val digest = "a".repeat(64)

    private fun manifest(
        versionCode: Int = 35,
        versionName: String = "1.6.18",
        size: Long = 36_000_000,
        sha: String = digest,
        url: String = "https://github.com/write2mustaf-cpu/tempmail-pro/releases/download/v1.6.18/x.apk",
        mandatory: Boolean = false,
        floor: Int = 0,
        changelog: String = """["one","two"]""",
    ) = """
        {
          "versionCode": $versionCode,
          "versionName": "$versionName",
          "sizeBytes": $size,
          "sha256": "$sha",
          "apkUrl": "$url",
          "mandatory": $mandatory,
          "minSupportedVersionCode": $floor,
          "changelog": $changelog,
          "publishedAt": "2026-12-17T00:00:00Z"
        }
        """.trimIndent()

    @Test
    fun aCompleteManifestIsRead() {
        val info = UpdateJson.parse(manifest())!!
        assertEquals(35, info.versionCode)
        assertEquals("1.6.18", info.versionName)
        assertEquals(36_000_000L, info.sizeBytes)
        assertEquals(listOf("one", "two"), info.changelog)
    }

    @Test
    fun aManifestWithoutAProperDigestIsRejected() {
        assertNull(UpdateJson.parse(manifest(sha = "abc")))
        assertNull(UpdateJson.parse(manifest(sha = "g".repeat(64))))
    }

    @Test
    fun aManifestWithoutHttpsOrSizeIsRejected() {
        assertNull(UpdateJson.parse(manifest(url = "http://example.com/x.apk")))
        assertNull(UpdateJson.parse(manifest(url = "/relative/x.apk")))
        assertNull(UpdateJson.parse(manifest(size = 0)))
        assertNull(UpdateJson.parse("not json at all"))
        assertNull(UpdateJson.parse("{}"))
    }

    @Test
    fun newerMeansAHigherVersionCodeOnly() {
        val info = UpdateJson.parse(manifest(versionCode = 35))!!
        assertTrue(UpdateJson.isNewer(info, 34))
        assertFalse(UpdateJson.isNewer(info, 35))
        assertFalse(UpdateJson.isNewer(info, 36))
    }

    @Test
    fun mandatoryComesFromTheFlagOrFromTheSupportedFloor() {
        val plain = UpdateJson.parse(manifest())!!
        assertFalse(UpdateJson.isMandatory(plain, 34))

        val flagged = UpdateJson.parse(manifest(mandatory = true))!!
        assertTrue(UpdateJson.isMandatory(flagged, 34))

        val floored = UpdateJson.parse(manifest(floor = 35))!!
        assertTrue(UpdateJson.isMandatory(floored, 34))
        assertFalse(UpdateJson.isMandatory(floored, 35))
    }

    @Test
    fun theSizeIsShownInFriendlyUnits() {
        assertEquals("34.3 MB", UpdateJson.sizeLabel(36_000_000))
        assertEquals("512 KB", UpdateJson.sizeLabel(524_288))
        assertEquals("900 B", UpdateJson.sizeLabel(900))
    }
}
