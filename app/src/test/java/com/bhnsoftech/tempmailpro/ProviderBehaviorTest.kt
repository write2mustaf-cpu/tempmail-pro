package com.bhnsoftech.tempmailpro

import com.bhnsoftech.tempmailpro.provider.GuerrillaMailProvider
import com.bhnsoftech.tempmailpro.provider.MailTmProvider
import com.bhnsoftech.tempmailpro.provider.ProviderHttp
import com.bhnsoftech.tempmailpro.provider.ProviderSession
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.IOException

class ProviderBehaviorTest {
    private val calls = ArrayList<HttpRequest>()
    private val responses = ArrayList<HttpResponse>()
    private val pauses = ArrayList<Long>()
    private var originalPause: (Long) -> Unit = RetryPolicy.pause

    private class FakeTransport(
        private val calls: MutableList<HttpRequest>,
        private val responses: MutableList<HttpResponse>,
    ) : HttpTransport {
        override fun execute(request: HttpRequest): HttpResponse {
            calls.add(request)
            if (responses.isEmpty()) throw IOException("no fake response")
            return responses.removeAt(0)
        }
    }

    private val config =
        ProviderConfig(
            id = "guerrilla",
            kind = "guerrilla",
            name = "Guerrilla Mail",
            enabled = true,
            priority = 20,
            baseUrl = "https://api.guerrillamail.com/ajax.php",
            docs = "https://www.guerrillamail.com/GuerrillaMailAPI.html",
            domains = listOf("guerrillamail.com", "grr.la"),
        )

    private fun http(provider: String) =
        ProviderHttp(
            providerId = provider,
            transport = FakeTransport(calls, responses),
            delaysMs = listOf(10L, 20L),
            maxRetryAfterMs = 30_000L,
        )

    private fun respond(
        status: Int,
        body: String,
        headers: Map<String, String> = emptyMap(),
    ) {
        responses.add(HttpResponse(status, body, headers))
    }

    @Before
    fun setUp() {
        RetryPolicy.pause = { pauses.add(it) }
        calls.clear()
        responses.clear()
    }

    @After
    fun tearDown() {
        RetryPolicy.pause = originalPause
    }

    @Test
    fun guerrillaCreatesTheDocumentedSessionAndHonoursTheRequestedLocalPart() {
        respond(200, """{"email_addr":"old@guerrillamail.com","sid_token":"sid-1"}""")
        respond(200, """{"email_addr":"probe@grr.la","sid_token":"sid-1"}""")
        val provider = GuerrillaMailProvider(config, http("guerrilla"))
        val account = provider.create("probe@grr.la", "unused")
        assertEquals("probe@grr.la", account.address)
        assertEquals("sid-1", account.token)
        assertEquals("grr.la", account.domain)
        assertTrue(calls[0].url.startsWith("https://api.guerrillamail.com/ajax.php?f=get_email_address"))
        assertTrue(calls[1].url.contains("f=set_email_user"))
    }

    @Test
    fun guerrillaFallsBackToTheAllocatedAddressWhenRenameFails() {
        respond(200, """{"email_addr":"abc@guerrillamailblock.com","sid_token":"sid-1"}""")
        respond(500, "rename failed")
        respond(500, "rename failed")
        respond(500, "rename failed")
        val account = GuerrillaMailProvider(config, http("guerrilla")).create("probe@grr.la", "unused")
        assertEquals("abc@guerrillamailblock.com", account.address)
        assertEquals(4, calls.size)
    }

    @Test
    fun guerrillaParsesTheMessageListAndSendsTheSession() {
        respond(
            200,
            """
            {"list":[
              {"mail_id":"1","mail_from":"Sender <s@example.com>","mail_subject":"Hi",
               "mail_excerpt":"hello","mail_timestamp":1700000000,"mail_read":"0","att":1}
            ]}
            """.trimIndent(),
        )
        val provider = GuerrillaMailProvider(config, http("guerrilla"))
        val message =
            provider
                .messages(ProviderSession("a@grr.la", "", "sid-1", "a@grr.la", "guerrilla", "grr.la"))
                .single()
        assertEquals("1", message.id)
        assertEquals("Sender", message.senderName)
        assertEquals("s@example.com", message.senderAddress)
        assertEquals(1_700_000_000_000L, message.createdAt)
        assertEquals(false, message.seen)
        assertTrue(calls.single().url.contains("sid_token=sid-1"))
    }

    @Test
    fun guerrillaRejectsAnEmptyOrMalformedList() {
        listOf("", "{}", "<html></html>").forEach { body ->
            responses.clear()
            repeat(3) { respond(200, body) }
            val error =
                runCatching {
                    GuerrillaMailProvider(config, http("guerrilla"))
                        .messages(ProviderSession("a@grr.la", "", "sid-1", "a@grr.la", "guerrilla", "grr.la"))
                }.exceptionOrNull()
            assertTrue("$body -> $error", error is UnexpectedResponseException)
        }
    }

    @Test
    fun guerrillaMarksAMissingMessageAsGoneNotAsAnEmptyMessage() {
        respond(404, "not found")
        val error =
            runCatching {
                GuerrillaMailProvider(config, http("guerrilla"))
                    .message(ProviderSession("a@grr.la", "", "sid-1", "a@grr.la", "guerrilla", "grr.la"), "9")
            }.exceptionOrNull()
        assertEquals(FailureKind.GONE, Failures.kind(error!!))
    }

    @Test
    fun guerrillaRetriesA500ThenSucceeds() {
        respond(500, "boom")
        respond(200, """{"list":[]}""")
        val messages =
            GuerrillaMailProvider(config, http("guerrilla"))
                .messages(ProviderSession("a@grr.la", "", "sid-1", "a@grr.la", "guerrilla", "grr.la"))
        assertEquals(emptyList<MailSummary>(), messages)
        assertEquals(listOf(10L), pauses)
    }

    @Test
    fun mailTmWithNoActiveDomainFailsBeforeCreatingAnything() {
        respond(200, """{"hydra:member":[]}""")
        val error =
            runCatching {
                MailTmProvider(config.copy(id = "mail.tm", kind = "mailtm", baseUrl = "https://api.mail.tm"), http("mail.tm"))
                    .create("x@mail.tm", "p")
            }.exceptionOrNull()
        assertTrue(error is ApiException)
        assertEquals(503, (error as ApiException).status)
        assertEquals(1, calls.size)
    }

    @Test
    fun mailTmCreatesAnAccountAndKeepsThePasswordForRelogin() {
        respond(200, """{"hydra:member":[{"domain":"mail.tm","isActive":true}]}""")
        respond(201, """{"id":"acc-1","address":"probe@mail.tm"}""")
        respond(200, """{"token":"jwt-1"}""")
        val provider = MailTmProvider(config.copy(id = "mail.tm", kind = "mailtm", baseUrl = "https://api.mail.tm"), http("mail.tm"))
        val account = provider.create("probe@mail.tm", "secret")
        assertEquals("probe@mail.tm", account.address)
        assertEquals("jwt-1", account.token)
        assertEquals("acc-1", account.accountId)
        assertEquals("secret", account.password)
        assertTrue(calls[2].body!!.contains("\"password\":\"secret\""))
    }

    @Test
    fun mailTmMessagesUseBearerAndTheHydraMemberShape() {
        respond(
            200,
            """{"hydra:member":[{"id":"m1","from":{"name":"A","address":"a@x.com"},"subject":"S","intro":"I","seen":true,"hasAttachments":false,"createdAt":"2023-11-14T22:13:20+00:00"}]}""",
        )
        val provider = MailTmProvider(config.copy(id = "mail.tm", kind = "mailtm", baseUrl = "https://api.mail.tm"), http("mail.tm"))
        val message =
            provider
                .messages(ProviderSession("probe@mail.tm", "p", "jwt-1", "acc-1", "mail.tm", "mail.tm"))
                .single()
        assertEquals("m1", message.id)
        assertEquals("Bearer jwt-1", calls.single().headers["Authorization"])
        assertEquals(1_700_000_000_000L, message.createdAt)
    }

    @Test
    fun mailTmHonoursRetryAfterOn429() {
        respond(429, "slow", mapOf("retry-after" to "3"))
        respond(200, """{"hydra:member":[]}""")
        val provider = MailTmProvider(config.copy(id = "mail.tm", kind = "mailtm", baseUrl = "https://api.mail.tm"), http("mail.tm"))
        assertEquals(
            emptyList<MailSummary>(),
            provider.messages(ProviderSession("probe@mail.tm", "p", "jwt-1", "acc-1", "mail.tm", "mail.tm")),
        )
        assertEquals(listOf(3_000L), pauses)
    }

    @Test
    fun aNetworkBreakRetriesWithTheConfiguredBackoffThenFails() {
        val error =
            runCatching {
                GuerrillaMailProvider(config, http("guerrilla"))
                    .messages(ProviderSession("a@grr.la", "", "sid-1", "a@grr.la", "guerrilla", "grr.la"))
            }.exceptionOrNull()
        assertTrue(error is IOException)
        assertEquals(3, calls.size)
        assertEquals(listOf(10L, 20L), pauses)
    }

    @Test
    fun aServerErrorAfterEveryRetryIsReportedNotSwallowed() {
        repeat(3) { respond(503, "down") }
        val error =
            runCatching {
                GuerrillaMailProvider(config, http("guerrilla"))
                    .messages(ProviderSession("a@grr.la", "", "sid-1", "a@grr.la", "guerrilla", "grr.la"))
            }.exceptionOrNull()
        assertEquals(503, (error as ApiException).status)
        assertEquals(3, calls.size)
    }

    @Test
    fun mailTmA401IsFinal() {
        respond(401, """{"detail":"expired"}""")
        val error =
            runCatching {
                MailTmProvider(config.copy(id = "mail.tm", kind = "mailtm", baseUrl = "https://api.mail.tm"), http("mail.tm"))
                    .messages(ProviderSession("probe@mail.tm", "p", "bad", "acc-1", "mail.tm", "mail.tm"))
            }.exceptionOrNull()
        assertEquals(401, (error as ApiException).status)
        assertEquals(1, calls.size)
    }

    @Test
    fun mailTmADetailWithoutAnIdIsGone() {
        respond(200, """{"subject":"no id"}""")
        val error =
            runCatching {
                MailTmProvider(config.copy(id = "mail.tm", kind = "mailtm", baseUrl = "https://api.mail.tm"), http("mail.tm"))
                    .message(ProviderSession("probe@mail.tm", "p", "jwt-1", "acc-1", "mail.tm", "mail.tm"), "m1")
            }.exceptionOrNull()
        assertEquals(FailureKind.GONE, Failures.kind(error!!))
    }
}
