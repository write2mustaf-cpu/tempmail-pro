package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class UpdateGateTest {
    private val hour = 60L * 60L * 1000L
    private val now = 1_800_000_000_000L

    @Test
    fun theFirstCheckAlwaysRuns() {
        assertTrue(UpdateGate.due(lastCheckedAt = 0L, now = now))
    }

    @Test
    fun aSecondCheckWaitsSixHours() {
        assertFalse(UpdateGate.due(lastCheckedAt = now - hour, now = now))
        assertFalse(UpdateGate.due(lastCheckedAt = now - 6 * hour + 1000, now = now))
        assertTrue(UpdateGate.due(lastCheckedAt = now - 6 * hour, now = now))
        assertTrue(UpdateGate.due(lastCheckedAt = now - 9 * hour, now = now))
    }

    @Test
    fun laterHidesThatVersionForADay() {
        assertTrue(UpdateGate.snoozed("1.7.1", "1.7.1", now - hour, now))
        assertTrue(UpdateGate.snoozed("1.7.1", "1.7.1", now - 24 * hour + 1000, now))
        assertFalse(UpdateGate.snoozed("1.7.1", "1.7.1", now - 24 * hour, now))
    }

    @Test
    fun aNewerReleaseIgnoresThePostponedOne() {
        assertFalse(UpdateGate.snoozed("1.7.2", "1.7.1", now - hour, now))
    }

    @Test
    fun nothingPostponedMeansNothingHidden() {
        assertFalse(UpdateGate.snoozed("1.7.1", null, 0L, now))
    }
}
