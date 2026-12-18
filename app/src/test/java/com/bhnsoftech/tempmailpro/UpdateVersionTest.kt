package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class UpdateVersionTest {
    @Test
    fun aHigherPatchWins() {
        assertTrue(Version.isNewer("1.6.36", "1.6.35"))
        assertFalse(Version.isNewer("1.6.35", "1.6.35"))
        assertFalse(Version.isNewer("1.6.34", "1.6.35"))
    }

    @Test
    fun theLeadingVIsIgnored() {
        assertTrue(Version.isNewer("v1.7.0", "1.6.35"))
        assertTrue(Version.isNewer("V2.0.0", "v1.9.9"))
    }

    @Test
    fun minorAndMajorOutrankTheSegmentsToTheirRight() {
        assertTrue(Version.isNewer("1.7.0", "1.6.99"))
        assertTrue(Version.isNewer("2.0.0", "1.99.99"))
        assertFalse(Version.isNewer("1.6.35", "1.6.35.1"))
    }

    @Test
    fun missingSegmentsCountAsZero() {
        assertFalse(Version.isNewer("1.6", "1.6.0"))
        assertTrue(Version.isNewer("1.6.1", "1.6"))
    }

    @Test
    fun suffixesAfterADashOrAPlusAreNotPartOfTheNumber() {
        assertTrue(Version.isNewer("1.6.36-beta", "1.6.35"))
        assertFalse(Version.isNewer("1.6.35+2", "1.6.35"))
    }

    @Test
    fun nonsenseIsRefusedInsteadOfCrashing() {
        assertNull(Version.parts("latest"))
        assertNull(Version.parts("1.x.3"))
        assertNull(Version.parts(""))
        assertFalse("an unreadable candidate never looks newer", Version.isNewer("latest", "1.6.35"))
        assertFalse("nor does an unreadable installed version", Version.isNewer("1.7.0", "debug"))
    }

    @Test
    fun theStripOnlyTouchesThePrefix() {
        assertEquals("1.6.35", Version.strip("v1.6.35"))
        assertEquals("1.6.35", Version.strip(" 1.6.35 "))
    }
}
