package com.bhnsoftech.tempmailpro

import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

/** Every failure the old client turned into a crash, an empty inbox or a raw HTTP code. */
class ApiTransportTest {
    private val calls = ArrayList<HttpRequest>()
    private var responses: MutableList<HttpResponse> = ArrayList()
    private var originalTransport: HttpTransport = Api.transport
    private var originalPause: (Long) -> Unit = RetryPolicy.pause
    private val pauses = ArrayList<Long>()

    private class FakeTransport(
        private val calls: MutableList<HttpRequest>,
        private val responses: MutableList<HttpResponse>,
    ) : HttpTransport {
        override fun execute(request: HttpRequest): HttpResponse {
            calls.add(request)
            if (responses.isEmpty()) throw java.io.IOException("no fake response")
            return responses.removeAt(0)
        }
    }

    @Before
    fun setUp() {
        Api.setBase("https://mail.example.com/api/v1/mail")
        Api.setFallback(null)
        Api.transport = FakeTransport(calls, responses)
        RetryPolicy.pause = { pauses.add(it) }
    }

    @After
    fun tearDown() {
        Api.transport = originalTransport
        RetryPolicy.pause = originalPause
        Api.setFallback(null)
    }

    private fun respond(
        status: Int,
        body: String,
        headers: Map<String, String> = emptyMap(),
    ) {
        responses.add(HttpResponse(status, body, headers))
    }

    @Test
    fun anEmptyTwoHundredIsAnErrorNotAnEmptyInbox() {
        repeat(RetryPolicy.DELAYS_MS.size + 1) { respond(200, "") }
        val error = runCatching { Api.messages("t") }.exceptionOrNull()
        assertTrue(error is UnexpectedResponseException)
    }

    @Test
    fun anEmptyJsonObjectIsAnErrorNotAnEmptyInbox() {
        repeat(RetryPolicy.DELAYS_MS.size + 1) { respond(200, "{}") }
        val error = runCatching { Api.messages("t") }.exceptionOrNull()
        assertTrue(error is UnexpectedResponseException)
    }

    @Test
    fun anHtmlBodyIsAnError() {
        repeat(RetryPolicy.DELAYS_MS.size + 1) { respond(200, "<html><body>maintenance</body></html>") }
        val error = runCatching { Api.messages("t") }.exceptionOrNull()
        assertTrue(error is UnexpectedResponseException)
    }

    @Test
    fun aRealEmptyInboxIsStillAccepted() {
        respond(200, "[]")
        assertEquals(emptyList<MailSummary>(), Api.messages("t"))
        respond(200, """{"hydra:member":[]}""")
        assertEquals(emptyList<MailSummary>(), Api.messages("t"))
    }

    @Test
    fun anHtml404IsTheServerNotAMissingMessage() {
        respond(404, "404 page not found")
        val error = runCatching { Api.message("t", "1") }.exceptionOrNull()
        assertTrue(error is ApiException)
        assertEquals(FailureKind.SERVER, Failures.kind(error!!))
    }

    @Test
    fun aJson404StillMeansTheMessageIsGone() {
        respond(404, """{"detail":"message not found"}""")
        val error = runCatching { Api.message("t", "1") }.exceptionOrNull()
        assertEquals(FailureKind.GONE, Failures.kind(error!!))
    }

    @Test
    fun aFiveHundredIsRetriedWithIncreasingDelays() {
        respond(500, "boom")
        respond(503, "overloaded")
        respond(200, "[]")
        assertEquals(emptyList<MailSummary>(), Api.messages("t"))
        assertEquals(3, calls.size)
        assertEquals(listOf(2_000L, 5_000L), pauses)
    }

    @Test
    fun a429HonoursRetryAfter() {
        respond(429, "slow down", mapOf("retry-after" to "7"))
        respond(200, "[]")
        assertEquals(emptyList<MailSummary>(), Api.messages("t"))
        assertEquals(listOf(7_000L), pauses)
    }

    @Test
    fun aFourZeroOneIsFinalAndNeverRetried() {
        respond(401, """{"detail":"expired"}""")
        val error = runCatching { Api.messages("t") }.exceptionOrNull()
        assertTrue(error is ApiException)
        assertEquals(401, (error as ApiException).status)
        assertEquals(1, calls.size)
        assertTrue(pauses.isEmpty())
    }

    @Test
    fun aDroppedConnectionIsRetried() {
        // No response queued makes the fake throw, like a socket that never opened.
        respond(200, "[]")
        Api.transport =
            object : HttpTransport {
                var first = true

                override fun execute(request: HttpRequest): HttpResponse {
                    calls.add(request)
                    if (first) {
                        first = false
                        throw java.net.SocketTimeoutException("timeout")
                    }
                    return HttpResponse(200, "[]")
                }
            }
        assertEquals(emptyList<MailSummary>(), Api.messages("t"))
        assertEquals(2, calls.size)
        assertEquals(listOf(2_000L), pauses)
    }

    @Test
    fun anAccountWithoutAnAddressIsAnError() {
        repeat(RetryPolicy.DELAYS_MS.size + 1) { respond(201, """{"provider":"linshi"}""") }
        val error = runCatching { Api.createAccountInfo("a@b.com", "x") }.exceptionOrNull()
        assertTrue(error is UnexpectedResponseException)
    }

    @Test
    fun anEmptyTokenIsAnError() {
        repeat(RetryPolicy.DELAYS_MS.size + 1) { respond(200, """{"token":""}""") }
        val error = runCatching { Api.login("a@b.com", "x") }.exceptionOrNull()
        assertTrue(error is UnexpectedResponseException)
    }

    @Test
    fun aDetailWithoutAnIdIsAnError() {
        repeat(RetryPolicy.DELAYS_MS.size + 1) { respond(200, "{}") }
        val error = runCatching { Api.message("t", "1") }.exceptionOrNull()
        assertTrue(error is UnexpectedResponseException)
    }
}
