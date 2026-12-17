package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.io.IOException
import java.net.SocketTimeoutException

/** Every download failure has to name its cause; "something went wrong" is not an answer. */
class UpdateFailuresTest {
    @Test
    fun aTruncatedDownloadAsksForARetry() {
        assertEquals(R.string.update_failed_incomplete, UpdateFailures.of(ApiException(416, "size")).res)
    }

    @Test
    fun aCorruptPayloadIsNamed() {
        assertEquals(R.string.update_failed_corrupt, UpdateFailures.of(ApiException(422, "digest")).res)
    }

    @Test
    fun aForeignSignaturePointsAtTheReleasePage() {
        assertEquals(R.string.update_failed_signature, UpdateFailures.of(ApiException(423, "signature")).res)
    }

    @Test
    fun aRefusedRequestShowsTheStatusCode() {
        val failure = UpdateFailures.of(ApiException(403, "apk"))
        assertEquals(R.string.update_failed_http, failure.res)
        assertEquals("403", failure.arg)
    }

    @Test
    fun throttlingKeepsTheWaitItWasGiven() {
        val failure = UpdateFailures.of(ApiException(429, "slow down", retryAfterSeconds = 42))
        assertEquals(R.string.error_rate_limited_seconds, failure.res)
        assertEquals("42", failure.arg)
    }

    @Test
    fun aMissingFileIsNotBlamedOnTheNetwork() {
        assertEquals(R.string.update_failed_missing, UpdateFailures.of(ApiException(404, "gone")).res)
    }

    @Test
    fun offlineStaysOffline() {
        assertEquals(R.string.error_network, UpdateFailures.of(SocketTimeoutException("timeout")).res)
        assertEquals(R.string.error_network, UpdateFailures.of(IOException("reset")).res)
    }

    @Test
    fun anUnknownCauseStillSaysWhatToDo() {
        val failure = UpdateFailures.of(IllegalStateException("boom"))
        assertEquals(R.string.update_failed_unknown, failure.res)
        assertNull(failure.arg)
    }

    @Test
    fun theDialogOffersTheReleasePageWhenTheDownloadCannotFinish() {
        val layout = java.io.File("src/main/res/layout/dialog_update.xml").readText()
        assertEquals(true, layout.contains("id=\"@+id/updateManual\""))
        assertEquals(true, layout.contains("android:visibility=\"gone\""))
        assertEquals(true, UpdateApi.RELEASE_PAGE_URL.endsWith("/releases/latest"))
    }
}
