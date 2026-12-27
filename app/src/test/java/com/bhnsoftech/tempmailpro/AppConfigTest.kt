package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class AppConfigTest {
    private val bundled: String by lazy { File("src/main/assets/config.json").readText() }
    private val repository: String by lazy { File("../config.json").readText() }

    @Test
    fun theBundledCopyIsTheRepositoryCopy() {
        assertEquals(File("../config.json").readText().trim(), File("src/main/assets/config.json").readText().trim())
        assertEquals(File("../platform/web/config.json").readText().trim(), File("../config.json").readText().trim())
    }

    @Test
    fun theProviderOrderPutsDirectProvidersBeforeThePlatform() {
        val config = AppConfig.parse(bundled)!!
        assertEquals(listOf("guerrilla", "mail.tm", "platform"), config.orderedProviders.map { it.id })
        assertTrue(config.orderedProviders.all { it.enabled })
        assertEquals("https://api.guerrillamail.com/ajax.php", config.orderedProviders[0].baseUrl)
        assertEquals("https://api.mail.tm", config.orderedProviders[1].baseUrl)
    }

    @Test
    fun theOfficialDocsAreTheVerifiedOnes() {
        val config = AppConfig.parse(bundled)!!
        assertEquals(
            "https://www.guerrillamail.com/GuerrillaMailAPI.html",
            config.orderedProviders.first { it.id == "guerrilla" }.docs,
        )
        assertEquals("https://docs.mail.tm/", config.orderedProviders.first { it.id == "mail.tm" }.docs)
    }

    @Test
    fun thereAreNoSecretsInTheConfig() {
        listOf("apiKey", "api_key", "token", "secret", "password", "Authorization").forEach { forbidden ->
            assertFalse("$forbidden leaked into config.json", bundled.contains(forbidden, ignoreCase = true))
        }
    }

    @Test
    fun plainHttpAndWrongBasesAreRejected() {
        val parsed =
            AppConfig.parse(
                """
                {
                  "apiBases": ["http://evil.example.com/api/v1/mail", "https://good.example.com/api/v1/mail"],
                  "providers": [
                    {"id":"guerrilla","kind":"guerrilla","baseUrl":"http://api.guerrillamail.com/ajax.php"}
                  ]
                }
                """.trimIndent(),
            )!!
        assertEquals(listOf("https://good.example.com/api/v1/mail"), parsed.apiBases)
        assertEquals("https://api.guerrillamail.com/ajax.php", parsed.providers.first { it.id == "guerrilla" }.baseUrl)
    }

    @Test
    fun aRemoteFileCanTuneButCannotRemoveABundledProvider() {
        val base = AppConfig.parse(bundled)!!
        val merged =
            AppConfig.parse(
                """{"providers":[{"id":"guerrilla","kind":"guerrilla","enabled":false,"baseUrl":"https://api.guerrillamail.com/ajax.php"}]}""",
                base,
            )!!
        assertTrue(merged.providers.any { it.id == "platform" })
        assertTrue(merged.providers.any { it.id == "mail.tm" })
        assertFalse(merged.providers.first { it.id == "guerrilla" }.enabled)
    }

    @Test
    fun aMalformedRemoteFileLeavesTheBundledConfigInForce() {
        val base = AppConfig.parse(bundled)!!
        assertEquals(null, AppConfig.parse("not json", base))
        val merged = AppConfig.parse("""{"apiBases":[]}""", base)!!
        assertEquals(base.apiBases, merged.apiBases)
        assertEquals(base.providers, merged.providers)
    }

    @Test
    fun theTimeoutAndRetryValuesAreBounded() {
        val parsed =
            AppConfig.parse(
                """
                {
                  "timeouts": {"connectMs": 1, "readMs": 999999, "configMs": 8000, "healthMs": 5000},
                  "retry": {"delaysMs": [100, 1000000, 5000], "maxRetryAfterMs": 999999},
                  "refresh": {"foregroundSeconds": 1, "backgroundMinutes": 1}
                }
                """.trimIndent(),
                AppConfig.parse(bundled)!!,
            )!!
        assertEquals(1_000, parsed.connectTimeoutMs)
        assertEquals(60_000, parsed.readTimeoutMs)
        assertEquals(listOf(100L, 5_000L), parsed.retryDelaysMs)
        assertEquals(120_000L, parsed.maxRetryAfterMs)
        assertEquals(10, parsed.foregroundSeconds)
        assertEquals(15L, parsed.backgroundMinutes)
    }

    @Test
    fun everyAddressTheUserEverHadSurvivesANewOne() {
        val accounts =
            (1..25).map {
                SavedAccount(
                    address = "u$it@example.com",
                    password = "p",
                    accountId = "id",
                    token = "t",
                    domain = "example.com",
                    unread = 0,
                    addedAt = it.toLong(),
                )
            }
        val saved = accounts.fold(emptyList<SavedAccount>()) { all, account -> SavedAccounts.upsert(all, account) }
        assertEquals(SavedAccounts.LIMIT, saved.size)
        assertTrue(SavedAccounts.find(saved, "u25@example.com") != null)
    }

    @Test
    fun switchingKeepsThePreviousAddressAndItsProvider() {
        val old =
            SavedAccount(
                address = "old@guerrillamail.com",
                password = "p",
                accountId = "old",
                token = "t",
                domain = "guerrillamail.com",
                unread = 3,
                addedAt = 1,
                provider = "guerrilla",
            )
        val new =
            SavedAccount(
                address = "new@tempm.email",
                password = "p2",
                accountId = "new",
                token = "t2",
                domain = "tempm.email",
                unread = 0,
                addedAt = 2,
                provider = "tempm.email",
            )
        val list = SavedAccounts.upsert(SavedAccounts.upsert(emptyList(), old), new)
        assertEquals(2, list.size)
        assertEquals("guerrilla", SavedAccounts.find(list, "old@guerrillamail.com")?.provider)
        assertEquals(3, SavedAccounts.find(list, "old@guerrillamail.com")?.unread)
    }

    @Test
    fun aProviderCanBeFoundByItsOwnDomain() {
        assertNotNull(AppConfig.parse(bundled)!!.providers.firstOrNull { "grr.la" in it.domains })
    }
}
