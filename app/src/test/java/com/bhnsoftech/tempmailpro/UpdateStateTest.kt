package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Test

/** The settings card reads one pill out of the stored result, so the mapping is pinned here. */
class UpdateStateTest {
    @Test
    fun aFreshInstallHasNoResultYet() {
        assertEquals(UpdateState.UNKNOWN, UpdateStates.of(null))
    }

    @Test
    fun aSuccessfulCheckWithNothingNewIsCurrent() {
        assertEquals(UpdateState.CURRENT, UpdateStates.of(UpdateChecker.RESULT_CURRENT))
    }

    @Test
    fun aFailedCheckIsReportedAsFailed() {
        assertEquals(UpdateState.FAILED, UpdateStates.of(UpdateChecker.RESULT_FAILED))
    }

    @Test
    fun anyOtherStoredValueIsTheVersionWaitingToBeInstalled() {
        assertEquals(UpdateState.AVAILABLE, UpdateStates.of("1.6.19"))
        assertEquals(UpdateState.AVAILABLE, UpdateStates.of(""))
    }

    @Test
    fun theFourStatesAreDistinct() {
        assertEquals(4, UpdateState.entries.size)
    }
}
