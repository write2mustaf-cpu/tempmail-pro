package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/** The sheet has to keep its shape: debounced validation, a domain picker, a preview and a pill CTA. */
class CustomAddressSheetContractTest {
    private val res = File("src/main/res")
    private val layout: Element by lazy { parse(File(res, "layout/sheet_custom_address.xml")) }
    private val source: String by lazy {
        File("src/main/java/com/bhnsoftech/tempmailpro/CustomAddressSheet.kt").readText()
    }

    private fun parse(file: File): Element =
        DocumentBuilderFactory
            .newInstance()
            .newDocumentBuilder()
            .parse(file)
            .documentElement

    private fun byId(id: String): Element {
        val nodes = layout.getElementsByTagName("*")
        val found =
            (0 until nodes.length)
                .map { nodes.item(it) as Element }
                .firstOrNull { it.getAttribute("android:id") == "@+id/$id" }
        assertNotNull("view @+id/$id not found", found)
        return found!!
    }

    @Test
    fun theSheetHasEveryPieceOfTheFlow() {
        assertEquals("@style/Widget.TempMailPro.TextField", byId("usernameLayout").getAttribute("style"))
        assertEquals("@style/Widget.TempMailPro.TextField.Dropdown", byId("domainLayout").getAttribute("style"))
        assertEquals("dropdown_menu", byId("domainLayout").getAttribute("app:endIconMode"))
        assertEquals("ltr", byId("preview").getAttribute("android:textDirection"))
        assertEquals("@style/Widget.TempMailPro.Button.Pill.Filled", byId("createButton").getAttribute("style"))
        assertEquals("@style/Widget.TempMailPro.Button.Pill.Outlined", byId("randomButton").getAttribute("style"))
    }

    @Test
    fun theSheetIsRoundedAndScrolls() {
        assertEquals("androidx.core.widget.NestedScrollView", layout.tagName)
        assertTrue(source.contains("R.style.ThemeOverlay_TempMailPro_BottomSheet"))
    }

    @Test
    fun validationWaitsForTheUserToStopTyping() {
        val debounce =
            Regex("DEBOUNCE_MS = (\\d+)L")
                .find(source)
                ?.groupValues
                ?.get(1)
                ?.toLong()

        assertNotNull("debounce constant missing", debounce)
        assertTrue("debounce must be at least 600 ms", debounce!! >= 600)
    }

    @Test
    fun creationHandlesTheTakenNameAndTheRateLimit() {
        assertTrue(source.contains("422"))
        assertTrue(source.contains("429"))
        assertTrue(source.contains("MailService.createCustomAddress(prefs, address, randomPassword())"))
        val service = File("src/main/java/com/bhnsoftech/tempmailpro/MailService.kt").readText()
        assertTrue("the service owns the rate gate", service.contains("RateGate.acquire()"))
        assertTrue("suggestions must be offered", source.contains("alternatives("))
    }

    @Test
    fun domainsComeFromTheCacheWithAFallback() {
        val domains = File("src/main/java/com/bhnsoftech/tempmailpro/DomainStore.kt").readText()

        assertTrue(domains.contains("fallback"))
        assertTrue(domains.contains("TTL_MS"))
        assertTrue("domains must be cached", domains.contains("domainCacheJson"))
    }
}
