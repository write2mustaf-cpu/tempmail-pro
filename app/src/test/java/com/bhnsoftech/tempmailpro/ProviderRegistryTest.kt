package com.bhnsoftech.tempmailpro

import com.bhnsoftech.tempmailpro.provider.ProviderHealth
import com.bhnsoftech.tempmailpro.provider.Providers
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class ProviderRegistryTest {
    private var previous: AppConfig = ConfigStore.current

    @Before
    fun setUp() {
        ConfigStore.current = AppConfig.default()
    }

    @After
    fun tearDown() {
        ConfigStore.current = previous
    }

    private fun account(
        address: String,
        provider: String = "",
        transport: String = "",
        token: String = "t",
    ) = SavedAccount(
        address = address,
        password = "p",
        accountId = "id",
        token = token,
        domain = address.substringAfter('@'),
        unread = 0,
        addedAt = 1L,
        provider = provider,
        transport = transport,
    )

    @Test
    fun everyDirectDomainRoutesToItsOwnTransport() {
        assertEquals("guerrilla", Providers.forDomain("grr.la")?.id)
        assertEquals("guerrilla", Providers.forDomain("GRR.LA")?.id)
        assertEquals("guerrilla", Providers.forDomain("sharklasers.com")?.id)
        assertEquals("platform", Providers.forDomain("tempm.email")?.id)
        assertEquals("platform", Providers.forDomain("unknown.example")?.id)
    }

    @Test
    fun aStoredTransportWinsOverTheDomain() {
        val bound = account("user@grr.la", transport = "platform", provider = "linshi")
        assertEquals("platform", Providers.of(bound).id)
        val direct = account("user@tempm.email", transport = "guerrilla")
        assertEquals("guerrilla", Providers.of(direct).id)
    }

    @Test
    fun legacyAccountsStayOnThePlatformProxy() {
        assertEquals("platform", Providers.of(account("user@rover.info", provider = "tempm.email")).id)
        assertEquals("platform", Providers.of(account("user@grr.la", token = "mp.guerrilla.eA")).id)
        assertEquals("platform", Providers.of(null).id)
    }

    @Test
    fun newAddressesUseTheConfiguredOrder() {
        assertEquals(listOf("guerrilla", "mail.tm", "platform"), Providers.selectable().map { it.id })
        assertTrue(Providers.selectable().all { it.displayName.isNotBlank() })
    }

    @Test
    fun aDisabledProviderIsNotOffered() {
        val config = AppConfig.default()
        ConfigStore.current =
            config.copy(providers = config.providers.map { if (it.id == "guerrilla") it.copy(enabled = false) else it })
        assertFalse(Providers.selectable().any { it.id == "guerrilla" })
        assertEquals("platform", Providers.nextAfter("mail.tm")?.id)
    }

    @Test
    fun labelsKeepTheServerProviderName() {
        assertEquals("Linshi", Providers.displayName("linshi"))
        assertEquals("Guerrilla Mail", Providers.displayName("guerrilla"))
        assertEquals("tempm.email", Providers.displayName("tempm.email"))
        assertEquals("TempMail Pro Platform", Providers.displayName(null))
    }

    @Test
    fun healthLabelsMatchTheThreeVisibleStates() {
        assertEquals(ProviderHealth.WORKING, ProviderHealth.from("healthy"))
        assertEquals(ProviderHealth.SLOW, ProviderHealth.from("slow"))
        assertEquals(ProviderHealth.SLOW, ProviderHealth.from("degraded"))
        assertEquals(ProviderHealth.DOWN, ProviderHealth.from("unhealthy"))
        assertEquals(ProviderHealth.DOWN, ProviderHealth.from("unavailable"))
        assertEquals(ProviderHealth.UNKNOWN, ProviderHealth.from(null))
    }

    @Test
    fun aMissingProviderFallsBackToThePlatform() {
        assertNull(Providers.byId("nope"))
        assertEquals("platform", Providers.of(account("a@b.c", transport = "nope")).id)
    }
}
