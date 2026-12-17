package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class UpdateNetworkTest {
    @Test
    fun wifiStartsTheTransferAtOnce() {
        assertTrue(UpdateNetwork.mayStartNow(mandatory = false, metered = false))
    }

    @Test
    fun aMeteredConnectionWaits() {
        assertFalse(UpdateNetwork.mayStartNow(mandatory = false, metered = true))
    }

    @Test
    fun aMandatoryReleaseDoesNotWait() {
        assertTrue(UpdateNetwork.mayStartNow(mandatory = true, metered = true))
    }
}
