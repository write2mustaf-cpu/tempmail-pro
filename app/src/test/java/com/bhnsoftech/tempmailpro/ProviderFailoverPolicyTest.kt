package com.bhnsoftech.tempmailpro

import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.IOException

class ProviderFailoverPolicyTest {
    private var previous = ConfigStore.current

    @Before
    fun setUp() {
        ConfigStore.current = AppConfig.default()
    }

    @After
    fun tearDown() {
        ConfigStore.current = previous
    }

    @Test
    fun networkFailuresMoveToTheNextProvider() {
        assertTrue(ProviderFailures.unavailable(IOException("offline")))
        assertTrue(ProviderFailures.unavailable(ApiException(0, "timeout")))
        assertTrue(ProviderFailures.unavailable(ApiException(404, "gone")))
        assertTrue(ProviderFailures.unavailable(ApiException(408, "timeout")))
        assertTrue(ProviderFailures.unavailable(ApiException(429, "slow")))
        assertTrue(ProviderFailures.unavailable(ApiException(500, "boom")))
        assertTrue(ProviderFailures.unavailable(UnexpectedResponseException("empty")))
    }

    @Test
    fun authAndValidationFailuresDoNotMoveTheUser() {
        assertFalse(ProviderFailures.unavailable(ApiException(401, "expired")))
        assertFalse(ProviderFailures.unavailable(ApiException(409, "taken")))
        assertFalse(ProviderFailures.unavailable(ApiException(422, "invalid")))
    }

    @Test
    fun theNextProviderFollowsTheConfiguredOrder() {
        assertEquals("guerrilla", ProviderFailures.targetAfter("platform", ApiException(503, "down"))?.id)
        assertEquals("mail.tm", ProviderFailures.targetAfter("guerrilla", IOException("offline"))?.id)
        assertNull(ProviderFailures.targetAfter("mail.tm", IOException("offline")))
        assertNull(ProviderFailures.targetAfter("platform", ApiException(401, "expired")))
    }

    @Test
    fun theFirstProviderOutageWalksTheWholeConfiguredChainExactlyOnce() {
        val tried = ArrayList<String>()
        var current = "platform"
        while (true) {
            tried.add(current)
            val next = ProviderFailures.targetAfter(current, ApiException(500, "down")) ?: break
            current = next.id
        }
        assertEquals(listOf("platform", "guerrilla", "mail.tm"), tried)
    }

    @Test
    fun aFailoverCarriesBothNamesTheAddressAndTheCause() {
        val cause = ApiException(503, "down")
        val error = ProviderFailoverException("platform", "Linshi", "guerrilla", "Guerrilla Mail", "a@b.c", cause)
        assertEquals("a@b.c", error.address)
        assertEquals("guerrilla", error.toId)
        assertTrue(error.message.orEmpty().contains("Guerrilla Mail"))
        assertEquals(cause, error.cause)
    }
}
