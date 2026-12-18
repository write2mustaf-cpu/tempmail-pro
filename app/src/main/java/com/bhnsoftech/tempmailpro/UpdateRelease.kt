package com.bhnsoftech.tempmailpro

import org.json.JSONObject

/** One published release as GitHub describes it: the tag, what to call it, its notes, and where it lives. */
internal data class UpdateRelease(
    val version: String,
    val tag: String,
    val name: String,
    val notes: String,
    val pageUrl: String,
)

internal object ReleaseJson {
    private val TAG = Regex("^[vV]?\\d+(\\.\\d+){0,3}$")

    /**
     * A release the app is willing to announce. Drafts and pre-releases are skipped on purpose, and anything that
     * does not look like a version tag or an https page is rejected rather than guessed at.
     */
    fun parse(text: String): UpdateRelease? {
        val json = runCatching { JSONObject(text) }.getOrNull() ?: return null
        if (json.optBoolean("draft", false) || json.optBoolean("prerelease", false)) return null
        val tag = json.optString("tag_name").trim()
        if (!TAG.matches(tag)) return null
        val page = json.optString("html_url").trim().ifEmpty { "${UpdateApi.RELEASES_PAGE}/tag/$tag" }
        if (!page.startsWith("https://")) return null
        return UpdateRelease(
            version = Version.strip(tag),
            tag = tag,
            name = json.optString("name").trim().ifEmpty { tag },
            notes = ReleaseNotes.from(json.optString("body")),
            pageUrl = page,
        )
    }
}

/**
 * The release body is a whole page — download table, changelog, install steps — while the prompt has room for a
 * handful of lines. The changelog is the one section that is nothing but a bullet list, which is what this finds,
 * in any language. A body that is already a plain list comes through untouched.
 */
internal object ReleaseNotes {
    fun from(body: String): String {
        val sections = mutableListOf<MutableList<String>>()
        var current: MutableList<String>? = null
        body.lineSequence().forEach { raw ->
            val line = raw.trim()
            when {
                line.startsWith("#") -> current = mutableListOf<String>().also { sections += it }
                line.isEmpty() -> Unit
                else -> current?.add(line)
            }
        }
        val changelog =
            sections.firstOrNull { section ->
                section.isNotEmpty() && section.all { it.startsWith("- ") || it.startsWith("* ") }
            }
        if (changelog == null) {
            return body
                .lineSequence()
                .map { it.trim() }
                .filter { it.isNotEmpty() }
                .joinToString("\n")
        }
        return changelog.joinToString("\n") { "• " + it.drop(2).trim() }
    }
}

/** Numeric comparison of major.minor.patch, tolerant of a leading `v` and of any suffix after a dash or a plus. */
internal object Version {
    fun strip(tag: String): String = tag.trim().removePrefix("v").removePrefix("V")

    fun parts(raw: String): List<Int>? {
        val core = strip(raw).substringBefore('-').substringBefore('+').trim()
        if (core.isEmpty()) return null
        val segments = core.split('.')
        if (segments.size > 4) return null
        val numbers = segments.map { it.toIntOrNull() ?: return null }
        return numbers
    }

    fun isNewer(
        candidate: String,
        current: String,
    ): Boolean {
        val left = parts(candidate) ?: return false
        val right = parts(current) ?: return false
        val size = maxOf(left.size, right.size)
        for (i in 0 until size) {
            val a = left.getOrElse(i) { 0 }
            val b = right.getOrElse(i) { 0 }
            if (a != b) return a > b
        }
        return false
    }
}
