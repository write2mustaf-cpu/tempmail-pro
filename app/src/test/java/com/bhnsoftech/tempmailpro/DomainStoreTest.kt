package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class DomainStoreTest {
    @Test
    fun retiredAndMalformedDomainsAreDropped() {
        assertNull(DomainStore.normalize("mail.tm"))
        assertNull(DomainStore.normalize("not a domain"))
        assertNull(DomainStore.normalize("*.example.com"))
        assertEquals("guerrillamail.com", DomainStore.normalize(" GuerrillaMail.COM. "))
    }

    @Test
    fun duplicatesAndEmptyValuesAreRemoved() {
        assertEquals(
            listOf("grr.la", "spam4.me"),
            DomainStore.normalizeAll(listOf("grr.la", "GRR.LA", "", "spam4.me", null)),
        )
    }

    @Test
    fun anExplicitPickComesBeforeTheRotatedDomains() {
        val candidates =
            DomainStore.candidates(
                listOf("guerrillamail.com", "grr.la", "spam4.me"),
                preferred = "spam4.me",
                current = "guerrillamail.com",
                forceNew = true,
            )
        assertEquals("spam4.me", candidates.first())
        assertEquals(2, candidates.distinct().size)
        assertTrue(candidates.none { it == "guerrillamail.com" })
    }

    @Test
    fun cleanDomainsComeBeforeBlocklistedFallbacks() {
        val candidates =
            DomainStore.candidates(
                listOf("guerrillamail.com", "linshi.xyz", "grr.la"),
                preferred = null,
                current = null,
                forceNew = true,
            )
        assertEquals("linshi.xyz", candidates.first())
    }

    @Test
    fun theCurrentDomainIsKeptWhenReplacingIsNotForced() {
        val candidates =
            DomainStore.candidates(
                listOf("guerrillamail.com", "grr.la"),
                preferred = null,
                current = "guerrillamail.com",
                forceNew = false,
            )
        assertEquals("guerrillamail.com", candidates.first())
    }
}
