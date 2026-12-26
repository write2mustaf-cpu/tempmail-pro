package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class RedirectTest {
    @Test
    fun `token is only reused for the api host`() {
        assertTrue(Api.sameHost("https://api.mail.tm/me", "https://api.mail.tm"))
        assertTrue(Api.sameHost("https://API.MAIL.TM/me", "https://api.mail.tm"))
        assertFalse(Api.sameHost("https://cdn.example.com/file", "https://api.mail.tm"))
        assertFalse(Api.sameHost("not a url", "https://api.mail.tm"))
    }

    @Test
    fun `token reuse requires the same https origin and port`() {
        assertTrue(Api.sameOrigin("https://api.mail.tm/me", "https://api.mail.tm"))
        assertFalse(Api.sameOrigin("https://api.mail.tm:8443/me", "https://api.mail.tm"))
        assertFalse(Api.sameOrigin("http://api.mail.tm/me", "https://api.mail.tm"))
        assertFalse(Api.sameOrigin("https://cdn.api.mail.tm/me", "https://api.mail.tm"))
    }

    @Test
    fun `absolute and relative redirects resolve to https urls`() {
        assertEquals(
            "https://cdn.example.com/attachments/1",
            Api.resolveRedirect("https://api.mail.tm/messages/1", "https://cdn.example.com/attachments/1"),
        )
        assertEquals(
            "https://cdn.example.com/attachments/1",
            Api.resolveRedirect("https://api.mail.tm/messages/1", "//cdn.example.com/attachments/1"),
        )
        assertEquals(
            "https://api.mail.tm/attachments/1",
            Api.resolveRedirect("https://api.mail.tm/messages/1", "/attachments/1"),
        )
        assertEquals(
            "https://api.mail.tm/messages/attachments/1",
            Api.resolveRedirect("https://api.mail.tm/messages/1", "attachments/1"),
        )
    }

    @Test
    fun `cleartext and non-http redirects are rejected`() {
        for (target in listOf("http://api.mail.tm/x", "file:///etc/passwd", "javascript:alert(1)")) {
            val failed =
                runCatching {
                    Api.resolveRedirect("https://api.mail.tm/messages/1", target)
                }.isFailure
            assertTrue("expected rejection for $target", failed)
        }
    }
}
