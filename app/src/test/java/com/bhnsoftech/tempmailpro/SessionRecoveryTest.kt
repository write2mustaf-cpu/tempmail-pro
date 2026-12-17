package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.IOException
import java.util.Random

class SessionRecoveryTest {
    @Test
    fun onlyAnUnauthorizedAnswerCountsAsADeadSession() {
        assertTrue(SessionRecovery.isDeadSession(ApiException(401, "This account no longer exists.")))
        assertFalse(SessionRecovery.isDeadSession(ApiException(500, "boom")))
        assertFalse(SessionRecovery.isDeadSession(ApiException(429, "slow down")))
        assertFalse(SessionRecovery.isDeadSession(IOException("offline")))
    }

    @Test
    fun theReplacementAvoidsTheDomainThatDied() {
        assertEquals("euploading.com", SessionRecovery.pickDomain(listOf("punkproof.com", "euploading.com"), "punkproof.com"))
        assertEquals("euploading.com", SessionRecovery.pickDomain(listOf("euploading.com"), "punkproof.com"))
    }

    @Test
    fun aSingleLiveDomainIsUsedEvenIfItIsTheOldOne() {
        assertEquals("punkproof.com", SessionRecovery.pickDomain(listOf("punkproof.com"), "punkproof.com"))
        assertNull(SessionRecovery.pickDomain(emptyList(), "punkproof.com"))
    }

    @Test
    fun theCandidateIsACompleteAddressOnALiveDomain() {
        assertEquals(
            "user123456@euploading.com",
            SessionRecovery.candidate(listOf("euploading.com"), "punkproof.com", "user123456"),
        )
        assertNull(SessionRecovery.candidate(emptyList(), null, "user123456"))
    }

    @Test
    fun onlyTheAddressOnScreenCountsAsActive() {
        val account = SavedAccount("a@b.c", "p", "1", "t", "b.c", 0, 1L)
        assertTrue(SessionRecovery.isActive("a@b.c", account))
        assertFalse(SessionRecovery.isActive("other@b.c", account))
        assertFalse(SessionRecovery.isActive(null, account))
    }

    @Test
    fun namesAreShortLowercaseAndUniquePerDraw() {
        val random = Random(7)
        val names = (1..20).map { SessionRecovery.randomName(random) }
        assertEquals(names.size, names.toSet().size)
        names.forEach { name ->
            assertTrue(name, name.startsWith("user"))
            assertEquals(name, 10, name.length)
            assertTrue(name, name.drop(4).all { it in "abcdefghijklmnopqrstuvwxyz0123456789" })
        }
    }

    @Test
    fun passwordsAreLongAndMixed() {
        val password = SessionRecovery.randomPassword(Random(3))
        assertEquals(14, password.length)
        assertTrue(password, password.any { it.isUpperCase() })
        assertTrue(password, password.any { it.isLowerCase() })
        assertTrue(password, password.any { it.isDigit() })
        assertTrue(password, password.none { it.isWhitespace() })
    }
}
