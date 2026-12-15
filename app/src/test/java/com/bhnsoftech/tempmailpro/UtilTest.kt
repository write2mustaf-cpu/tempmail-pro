package com.bhnsoftech.tempmailpro

import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.File
import java.nio.file.Files
import java.util.Locale

class UtilTest {
    private lateinit var original: Locale

    @Before
    fun setUp() {
        original = Locale.getDefault()
        Locale.setDefault(Locale.US)
    }

    @After
    fun tearDown() {
        Locale.setDefault(original)
    }

    @Test
    fun `sanitized names always stay inside the download folder`() {
        val directory = Files.createTempDirectory("attachments").toFile()
        try {
            for (candidate in listOf("..", ".", "../", "..\\..\\etc\\passwd", "../../secret", "./../x", "", "   ")) {
                val file = File(directory, sanitizeFileName(candidate))
                assertEquals(
                    "candidate '$candidate' escaped to ${file.canonicalPath}",
                    directory.canonicalPath,
                    file.canonicalFile.parentFile.canonicalPath,
                )
                assertFalse(file.name.contains("/"))
                assertFalse(file.name.contains("\\"))
            }
        } finally {
            directory.deleteRecursively()
        }
    }

    @Test
    fun `path separators and reserved characters are flattened`() {
        assertEquals("a_b_c.txt", sanitizeFileName("a/b\\c.txt"))
        assertEquals("report_.pdf", sanitizeFileName("report?.pdf"))
        assertEquals("in_voice.pdf", sanitizeFileName("in\u0000voice.pdf"))
    }

    @Test
    fun `leading and trailing dots are stripped so files stay visible`() {
        assertEquals("hidden.txt", sanitizeFileName(".hidden.txt"))
        assertEquals("name", sanitizeFileName("name..."))
    }

    @Test
    fun `long names are shortened but keep their extension`() {
        val name = "x".repeat(200) + ".pdf"
        val result = sanitizeFileName(name)
        assertTrue("expected at most 80 chars, got ${result.length}", result.length <= 80)
        assertTrue(result.endsWith(".pdf"))
    }

    @Test
    fun `sizes are rendered with a sensible unit`() {
        assertEquals("512 B", formatSize(512))
        assertEquals("1 KB", formatSize(1024))
        assertEquals("2 KB", formatSize(2048))
        assertEquals("1.5 MB", formatSize((1.5 * 1024 * 1024).toLong()))
        assertFalse(formatSize(0).contains("MB"))
    }
}
