package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.IOException
import java.net.UnknownHostException

/**
 * The background sweep used to treat every failure as death, so one offline run marked every saved address
 * "expired". Only a 401 may change the stored state now.
 */
class InboxOutcomeTest {
    private fun outcome(
        t: Throwable,
        active: Boolean = false,
    ) = InboxFetch.outcome(t, active)

    @Test
    fun aDeadSessionOnTheVisibleAddressIsReplaced() {
        assertEquals(InboxFetch.Outcome.REPLACE, outcome(ApiException(401, "no longer exists"), active = true))
    }

    @Test
    fun aDeadSessionOnAnotherAddressIsOnlyMarked() {
        assertEquals(InboxFetch.Outcome.MARK_DEAD, outcome(ApiException(401, "no longer exists"), active = false))
    }

    @Test
    fun transientFailuresLeaveEveryAddressUntouched() {
        listOf(
            IOException("offline"),
            UnknownHostException("api.mail.tm"),
            ApiException(429, "slow down", 30),
            ApiException(503, "overloaded"),
            ApiException(500, "boom"),
            ApiException(504, "gateway timeout"),
        ).forEach { failure ->
            assertEquals(failure.toString(), InboxFetch.Outcome.SKIP, outcome(failure, active = true))
            assertEquals(failure.toString(), InboxFetch.Outcome.SKIP, outcome(failure, active = false))
        }
    }
}
