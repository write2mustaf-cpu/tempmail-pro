package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class AppLockTest {
    @Test
    fun aDisabledLockNeverAsks() {
        assertFalse(AppLock.shouldLock(enabled = false, lastUnlockAt = 0L, now = 10_000_000L))
    }

    @Test
    fun aFreshProcessStartsLocked() {
        assertTrue(AppLock.shouldLock(enabled = true, lastUnlockAt = 0L, now = 1L))
        assertTrue(AppLock.shouldLock(enabled = true, lastUnlockAt = 0L, now = 10_000_000L))
    }

    @Test
    fun theGraceWindowKeepsTheAppOpen() {
        val unlocked = 1_000_000L
        assertFalse(AppLock.shouldLock(enabled = true, lastUnlockAt = unlocked, now = unlocked + 1_000L))
        assertFalse(AppLock.shouldLock(enabled = true, lastUnlockAt = unlocked, now = unlocked + AppLock.GRACE_MS))
        assertTrue(AppLock.shouldLock(enabled = true, lastUnlockAt = unlocked, now = unlocked + AppLock.GRACE_MS + 1))
    }

    @Test
    fun anExpiredUnlockIsLockedAgain() {
        val unlocked = 5_000_000L
        assertTrue(
            "the inbox asks again when it comes back late",
            AppLock.shouldLock(enabled = true, lastUnlockAt = unlocked, now = unlocked + AppLock.GRACE_MS + 1),
        )
        assertFalse(
            "a quick hop out and back does not",
            AppLock.shouldLock(enabled = true, lastUnlockAt = unlocked, now = unlocked + AppLock.GRACE_MS / 2),
        )
    }

    @Test
    fun theGraceIsAMinute() {
        assertTrue(AppLock.GRACE_MS == 60_000L)
    }
}
