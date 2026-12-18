package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class UpdateCheckGateTest {
    private val hour = 60L * 60L * 1000L

    @Test
    fun aFreshInstallChecksAtOnce() {
        val gate = UpdateCheckGate()
        assertTrue(gate.tryStart(lastCheckedAt = 0, now = 7 * hour))
    }

    @Test
    fun aSecondLaunchInsideSixHoursStaysQuiet() {
        val gate = UpdateCheckGate()
        assertFalse(gate.tryStart(lastCheckedAt = 10 * hour, now = 15 * hour))
    }

    @Test
    fun theWaitEndsWhenTheIntervalPasses() {
        val gate = UpdateCheckGate()
        assertTrue(gate.tryStart(lastCheckedAt = 10 * hour, now = 16 * hour + 1))
    }

    @Test
    fun returningToTheForegroundDoesNotStartATwin() {
        val gate = UpdateCheckGate()
        assertTrue(gate.tryStart(lastCheckedAt = 0, now = 7 * hour))
        assertFalse(
            "a resume right after launch must not run the same check twice",
            gate.tryStart(lastCheckedAt = 0, now = 7 * hour + 1),
        )
        gate.finish()
        assertFalse(
            "the interval still applies once it finished",
            gate.tryStart(lastCheckedAt = 7 * hour, now = 7 * hour + 2),
        )
    }

    @Test
    fun aNotificationTapIgnoresBothTheWaitAndTheRunningCheck() {
        val gate = UpdateCheckGate()
        assertTrue(gate.tryStart(lastCheckedAt = 0, now = 7 * hour))
        assertTrue(gate.tryStart(lastCheckedAt = 0, now = 7 * hour, force = true))
    }

    @Test
    fun aLongSessionChecksAgainAfterSixHours() {
        val gate = UpdateCheckGate()
        assertTrue(gate.tryStart(lastCheckedAt = 0, now = 7 * hour))
        gate.finish()
        assertTrue(gate.tryStart(lastCheckedAt = 7 * hour, now = 14 * hour))
    }
}
