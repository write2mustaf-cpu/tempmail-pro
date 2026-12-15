package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/** The QR dialog must stay scannable: black on white, high correction, small margin, cached bitmap. */
class QrDialogContractTest {
    private val res = File("src/main/res")
    private val layout: Element by lazy { parse(File(res, "layout/dialog_qr.xml")) }
    private val renderer: String by lazy {
        File("src/main/java/com/bhnsoftech/tempmailpro/QrCode.kt").readText()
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
    fun theSymbolSitsOnWhiteEvenInDarkMode() {
        val frame = byId("qrImage").parentNode as Element

        assertEquals("@drawable/bg_qr_frame", frame.getAttribute("android:background"))
        assertEquals("@dimen/qr_padding", frame.getAttribute("android:padding"))

        val plate = parse(File(res, "drawable/bg_qr_frame.xml"))
        val solid = plate.getElementsByTagName("solid").item(0) as Element
        assertEquals("the plate must stay white in dark mode", "@android:color/white", solid.getAttribute("android:color"))
    }

    @Test
    fun theDialogOffersCopyShareAndSave() {
        listOf("qrCopy", "qrShare", "qrSave").forEach { id ->
            assertEquals(
                "$id must use the pill style",
                "@style/Widget.TempMailPro.Button.Pill.Outlined",
                byId(id).getAttribute("style"),
            )
        }
        assertEquals("ltr", byId("qrAddress").getAttribute("android:textDirection"))
        assertEquals("com.bhnsoftech.tempmailpro.AutoFitTextView", byId("qrAddress").tagName)
    }

    @Test
    fun theCodeIsRenderedLocallyWithHighCorrection() {
        assertTrue(renderer.contains("QRCodeWriter"))
        assertTrue(renderer.contains("BarcodeFormat.QR_CODE"))
        assertTrue(renderer.contains("ErrorCorrectionLevel.H"))
        assertTrue(renderer.contains("EncodeHintType.MARGIN"))
        assertTrue(renderer.contains("Color.WHITE"))
        assertTrue(renderer.contains("Color.BLACK"))
    }

    @Test
    fun theBitmapIsCachedBetweenDraws() {
        assertTrue(renderer.contains("LruCache"))
        assertTrue(renderer.contains("fun cached("))
    }

    @Test
    fun zxingIsADeclaredDependency() {
        val gradle = File("build.gradle").readText()

        assertTrue(gradle.contains("com.google.zxing:core"))
    }
}
