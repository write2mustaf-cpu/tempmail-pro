package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/** Locks the file-sharing contract: both attachment and QR files live under paths the provider exposes. */
class FileSharingContractTest {
    private val res = File("src/main/res")
    private val source = File("src/main/java/com/bhnsoftech/tempmailpro")

    private fun parse(file: File): Element =
        DocumentBuilderFactory
            .newInstance()
            .newDocumentBuilder()
            .parse(file)
            .documentElement

    private fun elements(
        root: Element,
        tag: String,
    ) = (0 until root.getElementsByTagName(tag).length).map { root.getElementsByTagName(tag).item(it) as Element }

    @Test
    fun theFileProviderIsDeclaredForTheAppAuthority() {
        val provider =
            elements(parse(File("src/main/AndroidManifest.xml")), "provider")
                .single { it.getAttribute("android:name") == "androidx.core.content.FileProvider" }

        assertEquals("\${applicationId}.fileprovider", provider.getAttribute("android:authorities"))
        assertEquals("false", provider.getAttribute("android:exported"))
        assertEquals("true", provider.getAttribute("android:grantUriPermissions"))
        assertEquals("@xml/file_paths", elements(provider, "meta-data").single().getAttribute("android:resource"))
    }

    @Test
    fun everySharedFileLivesUnderADeclaredCachePath() {
        val paths = elements(parse(File(res, "xml/file_paths.xml")), "cache-path")
        val declared = paths.associate { it.getAttribute("name") to it.getAttribute("path") }

        assertEquals("attachments/", declared["attachments"])
        assertEquals("qr/", declared["qr"])
        assertTrue(File(source, "MessageActivity.kt").readText().contains("File(cacheDir, \"attachments\")"))
        assertTrue(File(source, "QrDialog.kt").readText().contains("File(context.cacheDir, \"qr\")"))
    }
}
