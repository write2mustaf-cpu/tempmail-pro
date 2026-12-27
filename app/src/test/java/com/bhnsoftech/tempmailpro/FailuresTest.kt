package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.IOException
import java.net.SocketTimeoutException
import java.net.UnknownHostException

class FailuresTest {
    @Test
    fun aDeletedAddressIsItsOwnKind() {
        assertEquals(FailureKind.DEAD, Failures.kind(ApiException(401, "no longer exists")))
    }

    @Test
    fun aPurgedMessageIsNotAGenericError() {
        assertEquals(FailureKind.GONE, Failures.kind(ApiException(404, """{"detail":"not found"}""")))
        assertEquals(R.string.back, Failures.actionRes(FailureKind.GONE))
    }

    @Test
    fun aPlainText404IsTheServerNotAMissingMessage() {
        assertEquals(FailureKind.SERVER, Failures.kind(ApiException(404, "404 page not found")))
    }

    @Test
    fun throttlingIsRecognisedBeforeTheGenericBucket() {
        assertEquals(FailureKind.THROTTLED, Failures.kind(ApiException(429, "slow down", 20)))
        assertEquals(FailureKind.THROTTLED, Failures.kind(ApiException(503, "overloaded")))
    }

    @Test
    fun aGatewayFailureIsNamedAsAServerProblem() {
        assertEquals(FailureKind.SERVER, Failures.kind(ApiException(502, "bad gateway")))
        assertEquals(FailureKind.SERVER, Failures.kind(ApiException(504, "gateway timeout")))
        assertEquals(R.string.retry, Failures.actionRes(FailureKind.SERVER))
    }

    @Test
    fun aProviderGatewayFailureStillNamesTheProvider() {
        assertEquals(FailureKind.GENERIC, Failures.kind(ApiException(502, "{\"provider\":\"linshi\",\"detail\":\"bad gateway\"}")))
    }

    @Test
    fun everyNetworkShapeCountsAsOffline() {
        listOf(IOException("offline"), UnknownHostException("api.mail.tm"), SocketTimeoutException("slow"))
            .forEach { assertEquals(it.toString(), FailureKind.OFFLINE, Failures.kind(it)) }
    }

    @Test
    fun anythingElseStaysGenericAndIsWorthRetrying() {
        assertEquals(FailureKind.GENERIC, Failures.kind(ApiException(500, "boom")))
        assertEquals(FailureKind.GENERIC, Failures.kind(IllegalStateException("weird")))
        assertEquals(R.string.retry, Failures.actionRes(FailureKind.GENERIC))
        assertEquals(R.string.retry, Failures.actionRes(FailureKind.OFFLINE))
        assertEquals(R.string.retry, Failures.actionRes(FailureKind.THROTTLED))
    }
}
