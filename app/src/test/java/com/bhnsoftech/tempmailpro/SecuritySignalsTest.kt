package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SecuritySignalsTest {
    @Test
    fun signaturePinIgnoresCaseAndSeparators() {
        val expected = "9e:ef:79:03:82:f9:61:26"
        assertTrue(SecuritySignals.fingerprintMatches(expected, listOf("9EEF790382F96126")))
    }

    @Test
    fun signaturePinRejectsADifferentCertificate() {
        assertFalse(SecuritySignals.fingerprintMatches("9eef", listOf("deadbeef")))
    }

    @Test
    fun emptyPinIsOnlyForDebugBuilds() {
        assertTrue(SecuritySignals.fingerprintMatches("", listOf("anything")))
    }

    @Test
    fun signatureMismatchBlocksOnlyWhenEnforced() {
        val signals = SecuritySignals(signatureMismatch = true)
        assertEquals("signature", signals.blockReason(enforceSignature = true))
        assertNull(signals.blockReason(enforceSignature = false))
    }

    @Test
    fun debuggerAlwaysBlocks() {
        val signals = SecuritySignals(debuggerAttached = true)
        assertEquals("debugger", signals.blockReason(enforceSignature = false))
    }

    @Test
    fun playStoreAndApptekaAreOfficialInstallers() {
        assertTrue(SecuritySignals(installer = "com.android.vending").officialInstaller)
        assertTrue(SecuritySignals(installer = "com.appteka.store").officialInstaller)
        assertFalse(SecuritySignals(installer = "com.example.clone").officialInstaller)
        assertFalse(SecuritySignals(installer = null).officialInstaller)
    }

    @Test
    fun signalsAndSeverityReflectTheThreatModel() {
        val signals =
            SecuritySignals(
                rooted = true,
                hooked = false,
                emulator = true,
                adbEnabled = true,
                installer = "com.example.clone",
            )
        assertEquals("high", signals.severity())
        assertTrue(signals.signals().contains("rooted_device"))
        assertTrue(signals.signals().contains("emulator"))
        assertTrue(signals.signals().contains("unofficial_installer"))
    }

    @Test
    fun hookFrameworkIsCritical() {
        assertEquals("critical", SecuritySignals(hooked = true).severity())
    }
}
