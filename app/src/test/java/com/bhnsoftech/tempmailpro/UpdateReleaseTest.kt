package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class UpdateReleaseTest {
    private fun payload(
        tag: String = "v1.7.1",
        draft: Boolean = false,
        prerelease: Boolean = false,
        url: String = "https://github.com/write2mustaf-cpu/tempmail-pro/releases/tag/v1.7.1",
    ) = """
        {
          "tag_name": "$tag",
          "name": "1.7.1 — two buttons less",
          "body": "• النافذة تسأل: تحديث الآن أو لاحقًا\n• بلا متصفح في منتصف الطريق",
          "html_url": "$url",
          "draft": $draft,
          "prerelease": $prerelease
        }
        """.trimIndent()

    @Test
    fun aRealReleaseKeepsItsTagNotesAndPage() {
        val release = ReleaseJson.parse(payload())!!
        assertEquals("1.7.1", release.version)
        assertEquals("v1.7.1", release.tag)
        assertEquals("1.7.1 — two buttons less", release.name)
        assertEquals("https://github.com/write2mustaf-cpu/tempmail-pro/releases/tag/v1.7.1", release.pageUrl)
        assertEquals(true, release.notes.contains("تحديث الآن"))
    }

    @Test
    fun draftsAndPrereleasesAreNotAnnounced() {
        assertNull(ReleaseJson.parse(payload(draft = true)))
        assertNull(ReleaseJson.parse(payload(prerelease = true)))
    }

    @Test
    fun aTagThatIsNotAVersionIsRejected() {
        assertNull(ReleaseJson.parse(payload(tag = "latest")))
        assertNull(ReleaseJson.parse(payload(tag = "nightly-2026")))
        assertNull(ReleaseJson.parse(payload(tag = "")))
    }

    @Test
    fun aPageThatIsNotHttpsIsRejected() {
        assertNull(ReleaseJson.parse(payload(url = "http://example.com/apk")))
    }

    @Test
    fun aMissingPageFallsBackToTheReleasesList() {
        val release = ReleaseJson.parse(payload(url = ""))!!
        assertEquals("https://github.com/write2mustaf-cpu/tempmail-pro/releases/tag/v1.7.1", release.pageUrl)
    }

    @Test
    fun brokenJsonIsNullRatherThanAnException() {
        assertNull(ReleaseJson.parse("{"))
        assertNull(ReleaseJson.parse(""))
        assertNull(ReleaseJson.parse("[]"))
    }

    @Test
    fun anEmptyNameFallsBackToTheTag() {
        val release = ReleaseJson.parse("""{"tag_name":"v2.0.0","name":"","html_url":"https://github.com/x/y/releases/tag/v2.0.0"}""")!!
        assertEquals("v2.0.0", release.name)
        assertEquals("", release.notes)
    }
}
