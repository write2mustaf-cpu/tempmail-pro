package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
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

/**
 * The published body is a page, not a changelog: the app has to find the bullet list inside it, or the prompt shows
 * a markdown table to the user.
 */
class ReleaseNotesTest {
    private val page =
        """
        ## التنزيل

        | | |
        | :--- | :--- |
        | **الملف** | [`TempMailPro-1.7.1.apk`](https://example.com/apk) |
        | **الحجم** | 36,511,954 بايت |

        ## ما الجديد في 1.7.1

        - ملاحظات الإصدار تُقرأ كنقاط لا كجدول
        - النافذة تعرض خمسة أسطر قابلة للتمرير

        ## التثبيت

        1. نزّل الملف.
        2. افتحه وثبّته.
        """.trimIndent()

    @Test
    fun theChangelogIsFoundInsideThePage() {
        assertEquals(
            "• ملاحظات الإصدار تُقرأ كنقاط لا كجدول\n• النافذة تعرض خمسة أسطر قابلة للتمرير",
            ReleaseNotes.from(page),
        )
    }

    @Test
    fun aBodyThatIsAlreadyAListComesThroughWhole() {
        assertEquals("• واحد\n• اثنان", ReleaseNotes.from("• واحد\n• اثنان"))
        assertEquals("- واحد\n- اثنان", ReleaseNotes.from("- واحد\n- اثنان"))
    }

    @Test
    fun aPageWithoutABulletSectionFallsBackToItsText() {
        assertEquals("مرحبا\nثم", ReleaseNotes.from("مرحبا\n\nثم"))
    }

    @Test
    fun theParsedReleaseCarriesTheChangelogNotThePage() {
        val json =
            """
            {
              "tag_name": "v1.7.1",
              "name": "1.7.1",
              "body": ${org.json.JSONObject.quote(page)},
              "html_url": "https://github.com/write2mustaf-cpu/tempmail-pro/releases/tag/v1.7.1",
              "draft": false,
              "prerelease": false
            }
            """.trimIndent()
        val notes = ReleaseJson.parse(json)!!.notes
        assertTrue(notes.startsWith("• ملاحظات الإصدار"))
        assertFalse(notes.contains("|"))
        assertFalse(notes.contains("##"))
    }
}
