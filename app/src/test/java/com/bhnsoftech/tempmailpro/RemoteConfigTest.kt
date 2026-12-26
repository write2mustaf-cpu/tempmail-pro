package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class RemoteConfigTest {
    @Test
    fun acceptsTheRepositoryConfig() {
        val config =
            RemoteConfig.parse(
                """
                {
                  "appApiBase": "https://mail.example.com/api/v1/mail/",
                  "fallbackAppApiBase": "https://backup.example.com/api/v1/mail",
                  "message": "صيانة قصيرة"
                }
                """.trimIndent(),
            )
        assertEquals("https://mail.example.com/api/v1/mail", config?.appApiBase)
        assertEquals("https://backup.example.com/api/v1/mail", config?.fallbackAppApiBase)
        assertEquals("صيانة قصيرة", config?.message)
    }

    @Test
    fun rejectsPlainHttpAndWrongPaths() {
        assertNull(RemoteConfig.parse("""{"appApiBase":"http://mail.example.com/api/v1/mail"}"""))
        assertNull(RemoteConfig.parse("""{"appApiBase":"https://mail.example.com/api/v1"}"""))
        assertNull(RemoteConfig.parse("""{"appApiBase":""}"""))
        val config =
            RemoteConfig.parse(
                """{"appApiBase":"https://mail.example.com/api/v1/mail","fallbackAppApiBase":"http://backup.example.com/api/v1/mail"}""",
            )
        assertEquals("https://mail.example.com/api/v1/mail", config?.appApiBase)
        assertNull(config?.fallbackAppApiBase)
    }

    @Test
    fun aLiveBuildHostIsNotRedirectedByTheConfigFeed() {
        assertFalse(RemoteConfig.shouldSwitch("https://old.example.com/api/v1/mail", "https://evil.example.com/api/v1/mail", true))
        assertTrue(RemoteConfig.shouldSwitch("https://old.example.com/api/v1/mail", "https://new.example.com/api/v1/mail", false))
        assertTrue(RemoteConfig.shouldSwitch("https://same.example.com/api/v1/mail", "https://same.example.com/api/v1/mail", true))
    }

    @Test
    fun blankMessagesAreDropped() {
        assertNull(RemoteConfig.parse("""{"appApiBase":"https://mail.example.com/api/v1/mail","message":"  "}""")?.message)
    }
}
