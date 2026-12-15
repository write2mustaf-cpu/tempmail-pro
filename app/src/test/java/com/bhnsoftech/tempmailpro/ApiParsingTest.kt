package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ApiParsingTest {
    // Captured from https://api.mail.tm/domains with Accept: application/json
    private val domainsArray =
        """
        [{"id":"6afb98c70be0e025f318c96f","domain":"euploading.com","isActive":true,"isPrivate":false,
          "createdAt":"2026-11-17T00:00:00+00:00","updatedAt":"2026-11-17T00:00:00+00:00"}]
        """.trimIndent()

    // Same resource with Accept: application/ld+json (Hydra collection)
    private val domainsHydra =
        """
        {"@context":"/contexts/Domain","@id":"/domains","@type":"hydra:Collection","hydra:totalItems":2,
         "hydra:member":[
           {"id":"1","domain":"euploading.com","isActive":true,"isPrivate":false},
           {"id":"2","domain":"private.test","isActive":true,"isPrivate":true},
           {"id":"3","domain":"offline.test","isActive":false,"isPrivate":false}]}
        """.trimIndent()

    private val messagesArray =
        """
        [{"id":"msg1","msgid":"m1","accountId":"acc","from":{"address":"news@example.com","name":"News"},
          "to":[{"address":"user@euploading.com","name":""}],"subject":"Welcome","intro":"Hello there",
          "seen":false,"isDeleted":false,"hasAttachments":true,"size":1024,
          "downloadUrl":"/messages/msg1/download","createdAt":"2026-12-12T10:00:00+00:00","updatedAt":"2026-12-12T10:00:00+00:00"},
         {"id":"msg2","msgid":"m2","accountId":"acc","from":{"address":"older@example.com","name":""},
          "to":[{"address":"user@euploading.com","name":""}],"subject":"Older","intro":"Older message",
          "seen":true,"isDeleted":false,"hasAttachments":false,"size":512,
          "downloadUrl":"/messages/msg2/download","createdAt":"2026-12-11T08:00:00+00:00","updatedAt":"2026-12-11T08:00:00+00:00"}]
        """.trimIndent()

    private val detailJson =
        """
        {"id":"msg1","msgid":"m1","accountId":"acc",
         "from":{"address":"news@example.com","name":"News"},
         "to":[{"address":"user@euploading.com","name":""}],
         "cc":[],"bcc":[],"subject":"Welcome","intro":"Hello there","seen":true,
         "html":["<p>Hello <b>world</b></p>","<p>Second block</p>"],
         "text":"Hello world","hasAttachments":true,
         "attachments":[{"id":"att1","filename":"invoice.pdf","contentType":"application/pdf",
                         "disposition":"attachment","transferEncoding":"base64","related":false,
                         "size":20480,"downloadUrl":"/messages/msg1/attachment/att1"}],
         "createdAt":"2026-12-12T10:00:00+00:00","updatedAt":"2026-12-12T10:05:00+00:00"}
        """.trimIndent()

    @Test
    fun parsesDomainsFromPlainArray() {
        assertEquals(listOf("euploading.com"), Api.parseDomains(domainsArray))
    }

    @Test
    fun parsesDomainsFromHydraCollectionAndSkipsUnusableOnes() {
        assertEquals(listOf("euploading.com"), Api.parseDomains(domainsHydra))
    }

    @Test
    fun parsesMessageSummariesAndSortsNewestFirst() {
        val result = Api.parseMessages(messagesArray)
        assertEquals(2, result.size)
        assertEquals("msg1", result[0].id)
        assertEquals("News", result[0].senderName)
        assertEquals("news@example.com", result[0].senderAddress)
        assertEquals("Welcome", result[0].subject)
        assertFalse(result[0].seen)
        assertTrue(result[0].hasAttachments)
        assertTrue(result[0].createdAt > result[1].createdAt)
    }

    @Test
    fun fallsBackToAddressWhenSenderNameMissing() {
        val result = Api.parseMessages(messagesArray)
        assertEquals("", result[1].senderName)
        assertEquals("older@example.com", result[1].senderAddress)
    }

    @Test
    fun parsesDetailWithHtmlBlocksAndAttachments() {
        val detail = Api.parseDetail(detailJson)
        assertEquals("Welcome", detail.subject)
        assertEquals("user@euploading.com", detail.to)
        assertEquals("<p>Hello <b>world</b></p>\n<p>Second block</p>", detail.html)
        assertEquals("Hello world", detail.text)
        assertEquals(1, detail.attachments.size)
        assertEquals("invoice.pdf", detail.attachments[0].filename)
        assertEquals(20480L, detail.attachments[0].size)
        assertEquals("/messages/msg1/attachment/att1", detail.attachments[0].downloadUrl)
    }

    @Test
    fun parsesIsoTimestamps() {
        assertEquals(1_765_756_800_000L, Api.parseTime("2025-12-15T00:00:00+00:00"))
        assertTrue(Api.parseTime("2026-12-12T10:00:00+00:00") > 0L)
        assertEquals(0L, Api.parseTime(""))
    }

    @Test
    fun formatsSizesAndSanitizesFileNames() {
        assertEquals("512 B", formatSize(512))
        assertEquals("1 KB", formatSize(1024))
        assertEquals("2.0 MB", formatSize(2L * 1024 * 1024))
        assertEquals("etc_passwd.txt", sanitizeFileName("etc/passwd.txt"))
        assertEquals("attachment", sanitizeFileName("   "))
    }
}
