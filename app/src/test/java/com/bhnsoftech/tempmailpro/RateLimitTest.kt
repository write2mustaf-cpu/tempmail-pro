package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.IOException
import java.net.SocketTimeoutException

class RateLimitTest {
    @Test
    fun onlyTheTwoThrottlingAnswersCount() {
        assertTrue(RateLimit.isThrottled(ApiException(429, "slow down", 12)))
        assertTrue(RateLimit.isThrottled(ApiException(503, "overloaded")))
        assertFalse(RateLimit.isThrottled(ApiException(401, "gone")))
        assertFalse(RateLimit.isThrottled(ApiException(500, "boom")))
        assertFalse(RateLimit.isThrottled(IOException("offline")))
        assertFalse(RateLimit.isThrottled(SocketTimeoutException("slow")))
    }

    @Test
    fun theServerWaitIsHonoured() {
        assertEquals(12, RateLimit.seconds(ApiException(429, "slow down", 12)))
        assertEquals(12_000L, RateLimit.delayMillis(ApiException(429, "slow down", 12)))
    }

    @Test
    fun aMissingOrSillyWaitFallsBackToTheDefault() {
        assertEquals(RateLimit.DEFAULT_SECONDS, RateLimit.seconds(ApiException(429, "slow down")))
        assertEquals(5, RateLimit.seconds(ApiException(429, "slow down", 1)))
        assertEquals(900, RateLimit.seconds(ApiException(503, "overloaded", 86_400)))
    }

    @Test
    fun theHeaderIsParsedOnlyWhenItIsAUsefulNumber() {
        assertNull(Api.retryAfter(null))
        assertNull(Api.retryAfter(""))
        assertNull(Api.retryAfter("Wed, 21 Oct 2026 07:28:00 GMT"))
        assertNull(Api.retryAfter("0"))
        assertNull(Api.retryAfter("-4"))
        assertEquals(45, Api.retryAfter(" 45 "))
    }

    @Test
    fun aThrottledAnswerIsNotADeadAddress() {
        assertFalse(SessionRecovery.isDeadSession(ApiException(429, "slow down", 30)))
        assertFalse(SessionRecovery.isDeadSession(ApiException(503, "overloaded")))
    }
}
