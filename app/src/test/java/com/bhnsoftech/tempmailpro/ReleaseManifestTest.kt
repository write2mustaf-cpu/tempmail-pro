package com.bhnsoftech.tempmailpro

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * `updates/<version>.json` feeds the release page. A missing or malformed file makes the page fall back to commit
 * subjects, so the published story and the shipped one start to differ.
 */
class ReleaseManifestTest {
    private val gradle = File("build.gradle").readText()
    private val versionCode =
        Regex("findProperty\\(\"appVersionCode\"\\)\\s*\\?:\\s*\"(\\d+)\"").find(gradle)!!.groupValues[1].toInt()
    private val versionName =
        Regex("findProperty\\(\"appVersionName\"\\)\\s*\\?:\\s*\"([^\"]+)\"").find(gradle)!!.groupValues[1]

    private fun manifest(): JSONObject {
        val file = File("../updates/$versionName.json")
        assertTrue("updates/$versionName.json must exist for the version in build.gradle", file.exists())
        return JSONObject(file.readText())
    }

    @Test
    fun theVersionHasAChangelogTheReleaseCanPublish() {
        val changelog = manifest().getJSONArray("changelog")
        assertTrue("the release notes need at least one line", changelog.length() > 0)
        assertTrue("make-version-json.sh keeps twelve lines and drops the rest silently", changelog.length() <= 12)
        lines(changelog).forEach { assertTrue("a changelog line is blank", it.isNotBlank()) }
    }

    @Test
    fun theChangelogIsInArabicLikeTheRestOfTheApp() {
        lines(manifest().getJSONArray("changelog")).forEach { line ->
            assertTrue("'$line' carries no Arabic, so it was not written for this app", line.any { it in '\u0600'..'\u06FF' })
        }
    }

    @Test
    fun aMinimumVersionIsNeverAheadOfThisBuild() {
        val minimum = manifest().optInt("minSupportedVersionCode", 0)
        assertTrue("a floor above the shipped code would lock every user out", minimum in 0..versionCode)
        assertTrue("mandatory must be a boolean the app can read", manifest().opt("mandatory") is Boolean)
    }

    private fun lines(changelog: JSONArray): List<String> = (0 until changelog.length()).map { changelog.getString(it) }
}
