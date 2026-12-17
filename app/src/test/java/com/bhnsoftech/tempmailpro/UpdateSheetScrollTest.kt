package com.bhnsoftech.tempmailpro

import android.content.Context
import android.view.ContextThemeWrapper
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.widget.NestedScrollView
import androidx.test.core.app.ApplicationProvider
import com.google.android.material.bottomsheet.BottomSheetBehavior
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/**
 * A small screen and a long list are where the old layout broke: the content could be pushed down but never brought
 * back, and the button sat at the end of the content. This measures, lays out and scrolls for real.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], qualifiers = "ar-rSA-w320dp-h480dp-xxhdpi")
class UpdateSheetScrollTest {
    private val context: Context get() = ApplicationProvider.getApplicationContext()

    private fun inflate(
        layout: Int,
        width: Int = 320,
        height: Int = 480,
    ): View {
        val themed = ContextThemeWrapper(context, R.style.Theme_TempMailPro)
        val view = LayoutInflater.from(themed).inflate(layout, null)
        val density = themed.resources.displayMetrics.density
        view.measure(
            View.MeasureSpec.makeMeasureSpec((width * density).toInt(), View.MeasureSpec.EXACTLY),
            View.MeasureSpec.makeMeasureSpec((height * density).toInt(), View.MeasureSpec.EXACTLY),
        )
        view.layout(0, 0, view.measuredWidth, view.measuredHeight)
        return view
    }

    private fun fillLog(
        view: View,
        lines: Int,
    ) {
        val log = view.findViewById<TextView>(R.id.updatesLog)
        log.visibility = View.VISIBLE
        log.text = (1..lines).joinToString("\n") { "1.6.29 · 12/12 23:0$it · اكتمل وتحقّق" }
        view.findViewById<View>(R.id.updatesLogTitle).visibility = View.VISIBLE
    }

    @Test
    fun aLongHistoryScrollsToTheEndAndBackOnASmallScreen() {
        val sheet = inflate(R.layout.sheet_updates)
        fillLog(sheet, 40)
        sheet.measure(
            View.MeasureSpec.makeMeasureSpec(sheet.measuredWidth, View.MeasureSpec.EXACTLY),
            View.MeasureSpec.makeMeasureSpec(sheet.measuredHeight, View.MeasureSpec.EXACTLY),
        )
        sheet.layout(0, 0, sheet.measuredWidth, sheet.measuredHeight)

        val scroll = sheet.findViewById<NestedScrollView>(R.id.updatesScroll)
        val content = scroll.getChildAt(0)

        assertTrue("the content must be taller than the small screen", content.height > scroll.height)
        assertTrue("so it can be scrolled down", scroll.canScrollVertically(1))
        assertTrue("starting at the top", !scroll.canScrollVertically(-1))

        scroll.scrollTo(0, content.height)
        assertTrue("the end is reachable", scroll.scrollY > 0)
        assertTrue("and from there the way up exists", scroll.canScrollVertically(-1))

        scroll.scrollTo(0, 0)
        assertEquals("back at the top", 0, scroll.scrollY)
        assertTrue("with nothing left above", !scroll.canScrollVertically(-1))
    }

    @Test
    fun theCheckButtonStaysOnScreenWhileTheContentMoves() {
        val sheet = inflate(R.layout.sheet_updates)
        fillLog(sheet, 40)
        sheet.measure(
            View.MeasureSpec.makeMeasureSpec(sheet.measuredWidth, View.MeasureSpec.EXACTLY),
            View.MeasureSpec.makeMeasureSpec(sheet.measuredHeight, View.MeasureSpec.EXACTLY),
        )
        sheet.layout(0, 0, sheet.measuredWidth, sheet.measuredHeight)

        val scroll = sheet.findViewById<NestedScrollView>(R.id.updatesScroll)
        val footer = sheet.findViewById<View>(R.id.updatesFooter)
        val button = sheet.findViewById<View>(R.id.updatesCheck)

        scroll.scrollTo(0, scroll.getChildAt(0).height)

        assertEquals("the footer never moves", sheet.height, footer.bottom)
        assertTrue("the scroll area ends above the footer", scroll.bottom <= footer.top)
        assertTrue("the button sits inside the footer, below its top padding", button.top >= footer.paddingTop)
        assertTrue("and the footer keeps it on screen", footer.top + button.bottom <= sheet.height)
    }

    @Test
    fun aLongChangelogIsOneScrollableColumn() {
        val dialog = inflate(R.layout.dialog_update)
        val changelog = dialog.findViewById<LinearLayout>(R.id.updateChangelog)
        repeat(30) { index ->
            val row = TextView(dialog.context)
            row.text = "• سطر رقم $index من قائمة التغييرات الطويلة"
            changelog.addView(row)
        }
        dialog.measure(
            View.MeasureSpec.makeMeasureSpec(dialog.measuredWidth, View.MeasureSpec.EXACTLY),
            View.MeasureSpec.makeMeasureSpec(dialog.measuredHeight, View.MeasureSpec.EXACTLY),
        )
        dialog.layout(0, 0, dialog.measuredWidth, dialog.measuredHeight)

        val scroll = dialog as NestedScrollView
        val column = scroll.getChildAt(0) as ViewGroup
        val last = column.getChildAt(column.childCount - 1)

        assertTrue("the changelog outgrows the dialog", column.height > scroll.height)
        scroll.scrollTo(0, column.height)
        val lastBottom = last.top + last.height - scroll.scrollY
        assertTrue("the last line is reachable", lastBottom <= scroll.height)

        scroll.scrollTo(0, 0)
        assertEquals("and the top is still reachable", 0, scroll.scrollY)
    }

    @Test
    fun theSheetDragsOnlyWhileTheContentIsAtTheTop() {
        val sheet = inflate(R.layout.sheet_updates)
        fillLog(sheet, 40)
        sheet.measure(
            View.MeasureSpec.makeMeasureSpec(sheet.measuredWidth, View.MeasureSpec.EXACTLY),
            View.MeasureSpec.makeMeasureSpec(sheet.measuredHeight, View.MeasureSpec.EXACTLY),
        )
        sheet.layout(0, 0, sheet.measuredWidth, sheet.measuredHeight)

        val scroll = sheet.findViewById<NestedScrollView>(R.id.updatesScroll)
        val behavior = BottomSheetBehavior<View>()
        UpdateSheetScroll.bind(behavior, scroll)

        assertTrue("at the top the sheet can be dragged away", behavior.isDraggable)

        scroll.scrollTo(0, scroll.getChildAt(0).height)
        assertTrue("scrolled down, the drag belongs to the content", !behavior.isDraggable)

        scroll.scrollTo(0, 0)
        assertTrue("back at the top, the sheet can be dragged again", behavior.isDraggable)
    }
}
