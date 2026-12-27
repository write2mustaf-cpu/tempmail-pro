package com.bhnsoftech.tempmailpro

import java.net.HttpURLConnection
import java.net.URL

/**
 * The only network call the update check makes: GitHub's `releases/latest`. The owner and repository live in
 * BuildConfig, so a fork only edits build.gradle. ETag keeps the cost of a repeated check at one 304.
 */
internal object UpdateApi {
    private const val TIMEOUT_MS = 12_000
    private const val MAX_RELEASE_BYTES = 512 * 1024
    private const val MAX_REDIRECTS = 5

    val LATEST_RELEASE = "https://api.github.com/repos/${BuildConfig.UPDATE_OWNER}/${BuildConfig.UPDATE_REPO}/releases/latest"
    val RELEASES_PAGE = "https://github.com/${BuildConfig.UPDATE_OWNER}/${BuildConfig.UPDATE_REPO}/releases"

    /** A 304 carries no release but does carry the same ETag, so the caller keeps what it had. */
    data class Answer(
        val release: UpdateRelease?,
        val etag: String?,
    )

    fun latest(etag: String?): Answer {
        var target = LATEST_RELEASE
        var redirects = 0
        while (true) {
            val connection = open(target, etag)
            try {
                when (val status = connection.responseCode) {
                    304 -> return Answer(null, connection.getHeaderField("ETag") ?: etag)
                    in 300..399 -> {
                        val location = connection.getHeaderField("Location")
                        if (location.isNullOrBlank() || redirects >= MAX_REDIRECTS) {
                            throw ApiException(status, "release feed redirect")
                        }
                        redirects++
                        target = Api.resolveRedirect(target, location)
                    }
                    in 200..299 -> {
                        val text = BoundedStream.readUtf8(connection.inputStream, MAX_RELEASE_BYTES)
                        return Answer(ReleaseJson.parse(text), connection.getHeaderField("ETag"))
                    }
                    else -> throw ApiException(status, "release feed")
                }
            } finally {
                connection.disconnect()
            }
        }
    }

    private fun open(
        url: String,
        etag: String?,
    ): HttpURLConnection {
        if (!url.startsWith("https://")) throw ApiException(400, "insecure release feed")
        val connection = URL(url).openConnection() as HttpURLConnection
        connection.connectTimeout = TIMEOUT_MS
        connection.readTimeout = TIMEOUT_MS
        connection.instanceFollowRedirects = false
        connection.setRequestProperty("Accept", "application/vnd.github+json")
        connection.setRequestProperty("X-GitHub-Api-Version", "2022-11-28")
        connection.setRequestProperty("User-Agent", "TempMailPro/" + BuildConfig.VERSION_NAME + " (Android)")
        if (etag != null) connection.setRequestProperty("If-None-Match", etag)
        return connection
    }
}
