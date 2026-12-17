package com.bhnsoftech.tempmailpro

import java.net.HttpURLConnection
import java.net.URL

/** Reads the manifest attached to the newest GitHub release; the tag itself stays the single source of truth. */
internal object UpdateApi {
    const val MANIFEST_URL =
        "https://github.com/write2mustaf-cpu/tempmail-pro/releases/latest/download/version.json"

    /** Where a user goes when the in-app download cannot finish, so a failure never leaves them stuck. */
    const val RELEASE_PAGE_URL = "https://github.com/write2mustaf-cpu/tempmail-pro/releases/latest"

    fun manifest(url: String = MANIFEST_URL): UpdateInfo? {
        val connection = URL(url).openConnection() as HttpURLConnection
        connection.connectTimeout = 15_000
        connection.readTimeout = 20_000
        connection.instanceFollowRedirects = true
        connection.setRequestProperty("Accept", "application/json")
        connection.setRequestProperty("Cache-Control", "no-cache")
        connection.setRequestProperty("User-Agent", "TempMailPro/" + BuildConfig.VERSION_NAME + " (Android)")
        try {
            val status = connection.responseCode
            if (status !in 200..299) throw ApiException(status, "manifest")
            val text = connection.inputStream.bufferedReader().use { it.readText() }
            return UpdateJson.parse(text) ?: throw ApiException(422, "manifest rejected")
        } finally {
            connection.disconnect()
        }
    }
}
