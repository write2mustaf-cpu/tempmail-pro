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
        val corners = plate.getElementsByTagName("corners").item(0) as Element
        assertEquals("20dp", corners.getAttribute("android:radius"))
    }

    @Test
    fun nothingIsPinnedToAFixedHeightThatWouldClip() {
        // the rows grow with their content; the three actions share the tallest of them
        listOf("qrClose", "qrAddress", "qrActions").forEach { id ->
            assertEquals("$id must wrap its content", "wrap_content", byId(id).getAttribute("android:layout_height"))
        }
        listOf("qrCopy", "qrShare", "qrSave").forEach { id ->
            assertEquals("$id fills the row height", "match_parent", byId(id).getAttribute("android:layout_height"))
            assertEquals("$id shares the row evenly", "1", byId(id).getAttribute("android:layout_weight"))
            assertEquals("$id is a pill", "@style/Widget.TempMailPro.Button.Pill.Outlined", byId(id).getAttribute("style"))
            assertEquals("$id keeps a 14sp label", "14sp", byId(id).getAttribute("android:textSize"))
        }
    }

    @Test
    fun theColumnSitsOnAThemedCard() {
        assertEquals("com.google.android.material.card.MaterialCardView", layout.tagName)
        assertEquals("@style/Widget.TempMailPro.Card", layout.getAttribute("style"))

        val theme =
            parse(File(res, "values/themes.xml"))
                .getElementsByTagName("style")
                .let { nodes -> (0 until nodes.length).map { nodes.item(it) as Element } }
                .single { it.getAttribute("name") == "Theme.TempMailPro.Dialog" }
        val background =
            (0 until theme.getElementsByTagName("item").length)
                .map { theme.getElementsByTagName("item").item(it) as Element }
                .single { it.getAttribute("name") == "android:windowBackground" }
        assertEquals("@android:color/transparent", background.textContent)
        assertTrue(
            "the dialog must be shown with the transparent dialog theme",
            File("src/main/java/com/bhnsoftech/tempmailpro/QrDialog.kt")
                .readText()
                .contains("Dialog(activity, R.style.Theme_TempMailPro_Dialog)"),
        )
    }

    @Test
    fun theColumnIsScrollableAndEvenlySpaced() {
        assertEquals("com.google.android.material.card.MaterialCardView", layout.tagName)

        val scroll = layout.getElementsByTagName("androidx.core.widget.NestedScrollView").item(0) as Element
        assertEquals("match_parent", scroll.getAttribute("android:layout_width"))
        assertEquals("wrap_content", scroll.getAttribute("android:layout_height"))

        val column = layout.getElementsByTagName("LinearLayout").item(0) as Element
        assertEquals("vertical", column.getAttribute("android:orientation"))
        assertEquals("center_horizontal", column.getAttribute("android:gravity"))
        assertEquals("24dp", column.getAttribute("android:paddingTop"))
        assertEquals("24dp", column.getAttribute("android:paddingStart"))
        assertEquals("24dp", column.getAttribute("android:paddingEnd"))
        assertEquals("16dp", column.getAttribute("android:paddingBottom"))

        listOf("qrPlate", "qrAddress", "qrActions", "qrClose").forEach { id ->
            assertEquals("$id keeps the 16dp rhythm", "16dp", byId(id).getAttribute("android:layout_marginTop"))
        }
    }

    @Test
    fun theTitleAndCloseButtonLiveInsideTheColumn() {
        assertEquals("@string/qr_title", byId("qrTitle").getAttribute("android:text"))
        assertEquals("center", byId("qrTitle").getAttribute("android:gravity"))
        assertEquals("@string/close", byId("qrClose").getAttribute("android:text"))
        assertEquals("match_parent", byId("qrClose").getAttribute("android:layout_width"))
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
        assertEquals("center", byId("qrAddress").getAttribute("android:gravity"))
        assertEquals("2", byId("qrAddress").getAttribute("android:maxLines"))
        assertEquals("uniform", byId("qrAddress").getAttribute("app:autoSizeTextType"))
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
