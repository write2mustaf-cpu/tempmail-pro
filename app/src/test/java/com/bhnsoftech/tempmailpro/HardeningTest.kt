package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.io.IOException
import java.util.Random

/** Locks the security boundaries that are easy to lose in a later refactor. */
class HardeningTest {
    private val main = File("src/main/java/com/bhnsoftech/tempmailpro")

    @Test
    fun generatedPasswordsAlwaysCarryEveryRequiredClass() {
        repeat(200) { seed ->
            val password = SessionRecovery.randomPassword(Random(seed.toLong()))
            assertEquals(14, password.length)
            assertTrue(password, password.any { it.isUpperCase() })
            assertTrue(password, password.any { it.isLowerCase() })
            assertTrue(password, password.any { it.isDigit() })
            assertTrue(password, password.any { it in "!@#%" })
            assertTrue(password, password.none { it.isWhitespace() })
        }
    }

    @Test
    fun generatedCredentialsUseCryptographicRandomnessByDefault() {
        val source = File(main, "SessionRecovery.kt").readText()
        assertTrue(source.contains("SecureRandom"))
        assertTrue(source.contains("SecureRandom()"))
        assertTrue("java.util.Random must only be a test seam", source.contains("random: Random = secureRandom"))
    }

    @Test
    fun theSocketLayerRefusesCleartextBeforeOpeningAnything() {
        val error =
            runCatching {
                UrlConnectionTransport().execute(HttpRequest("GET", "http://example.com/config.json"))
            }.exceptionOrNull()
        assertTrue(error is IOException)
    }

    @Test
    fun everyDirectSocketPathKeepsHttpsAndRedirectsManual() {
        val transport = File(main, "HttpTransport.kt").readText()
        val update = File(main, "UpdateApi.kt").readText()
        val security = File(main, "SecurityApi.kt").readText()
        assertTrue(transport.contains("refusing a non-HTTPS request"))
        assertTrue(update.contains("instanceFollowRedirects = false"))
        assertTrue(update.contains("MAX_REDIRECTS"))
        assertTrue(update.contains("Api.resolveRedirect"))
        assertTrue(security.contains("insecure security endpoint"))
    }

    @Test
    fun providerUserAgentFollowsTheInstalledVersion() {
        val provider = File(main, "provider/ProviderHttp.kt").readText()
        assertTrue(provider.contains("BuildConfig.VERSION_NAME"))
        assertTrue(!provider.contains("TempMailPro/1.10"))
    }

    @Test
    fun backgroundRetriesUseExponentialBackoff() {
        val poll = File(main, "MailPoll.kt").readText()
        val widget = File(main, "WidgetSync.kt").readText()
        assertTrue(poll.contains("BackoffPolicy.EXPONENTIAL"))
        assertTrue(widget.contains("BackoffPolicy.EXPONENTIAL"))
    }

    @Test
    fun platformFallbackCoversEveryServerError() {
        val api = File(main, "Api.kt").readText()
        assertTrue(api.contains("error.status in 500..599 && switchToFallback()"))
    }
}
