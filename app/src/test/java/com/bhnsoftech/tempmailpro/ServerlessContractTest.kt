package com.bhnsoftech.tempmailpro

import com.bhnsoftech.tempmailpro.provider.Providers
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** Direct providers must be enough for the inbox when our platform is unreachable. */
class ServerlessContractTest {
    private val service = File("src/main/java/com/bhnsoftech/tempmailpro/MailService.kt").readText()
    private val main = File("src/main/java/com/bhnsoftech/tempmailpro/MainActivity.kt").readText()
    private val domains = File("src/main/java/com/bhnsoftech/tempmailpro/DomainStore.kt").readText()

    @Test
    fun thePlatformCanNeverBeSortedAheadOfADirectProvider() {
        val config =
            AppConfig.default().copy(
                providers =
                    AppConfig.default().providers.map {
                        if (it.id == "platform") it.copy(priority = 0) else it
                    },
            )
        assertEquals("guerrilla", config.orderedProviders.first().id)
        assertEquals("platform", config.orderedProviders.last().id)
        assertTrue(Providers.selectable().none { it.id == "platform" && Providers.selectable().indexOf(it) == 0 })
    }

    @Test
    fun accountCreationStartsWithTheDirectProvider() {
        assertTrue(service.contains("val providers =\n            if (onlyProviderId == null) {\n                Providers.selectable()"))
        assertTrue(service.contains("if (next != null) throw failoverFor"))
    }

    @Test
    fun aDirectAccountDoesNotWaitForThePlatformDomainEndpoint() {
        val direct = main.indexOf("if (savedAccount != null && Providers.of(savedAccount).id != \"platform\")")
        val platformCall = main.indexOf("val domains = MailService.domains(prefs)", direct)
        assertTrue("direct branch must exist", direct >= 0)
        assertTrue("direct branch must come before the platform domain call", platformCall > direct)
        assertTrue(domains.contains("if (Providers.byId(\"platform\") == null) return live(prefs)"))
    }

    @Test
    fun customAddressesAreRoutedToTheProviderThatOwnsTheDomain() {
        assertTrue(service.contains("val provider = Providers.forDomain(domain)"))
        assertTrue(!service.contains("val provider = Providers.byId(\"platform\") ?: throw"))
    }

    @Test
    fun theDomainPickerPutsDirectDomainsFirst() {
        val direct = service.indexOf("val direct =")
        val platform = service.indexOf("val platform =", direct)
        assertTrue(direct >= 0 && platform > direct)
    }

    @Test
    fun cachedMailIsShownBeforeTheNetworkAnswers() {
        val cache = main.indexOf("val cachedAtStart")
        val network = main.indexOf("val list = fetchMessages()", cache)
        assertTrue(cache >= 0)
        assertTrue(network > cache)
    }

    @Test
    fun providerStatusDoesNotCallThePlatformEndpoint() {
        val status = main.substring(main.indexOf("private fun showProviderStatus"), main.indexOf("private fun providerRow"))
        assertTrue(!status.contains("Api.providers()"))
        assertTrue(status.contains("Providers.selectable()"))
    }
}
