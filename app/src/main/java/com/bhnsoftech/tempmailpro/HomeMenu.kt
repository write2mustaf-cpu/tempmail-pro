package com.bhnsoftech.tempmailpro

import android.content.Context
import android.content.res.ColorStateList
import android.util.TypedValue
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.view.accessibility.AccessibilityNodeInfo
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.PopupWindow
import android.widget.TextView
import androidx.appcompat.content.res.AppCompatResources
import androidx.core.content.ContextCompat
import com.google.android.material.card.MaterialCardView
import com.google.android.material.materialswitch.MaterialSwitch
import kotlin.math.min

/**
 * The toolbar overflow menu drawn as one card, so rows can carry icons, switches and group dividers.
 * Behaviour stays the toolbar menu's: rows keep their ids and order, a tap dismisses and reports the id.
 */
object HomeMenu {
    private const val ANIMATION_MS = 150L
    private const val ENTER_SCALE = 0.9f
    private const val DIVIDER_ALPHA = 0.4f

    /** Rows sharing a [group] stay together; a hairline separates the groups. */
    data class Row(
        val id: Int,
        val icon: Int,
        val label: Int,
        val group: Int,
        val toggle: Boolean = false,
        val checked: Boolean = false,
        val error: Boolean = false,
        /** A short value shown before the switch, e.g. the chosen interval of a setting. */
        val detail: String? = null,
    )

    fun build(
        context: Context,
        rows: List<Row>,
        onSelect: (Int) -> Unit,
    ): MaterialCardView {
        val card = LayoutInflater.from(context).inflate(R.layout.popup_home_menu, FrameLayout(context), false) as MaterialCardView
        card.clipToOutline = true
        val column = card.findViewById<LinearLayout>(R.id.menuColumn)
        rows.forEachIndexed { index, row ->
            if (index > 0 && row.group != rows[index - 1].group) column.addView(divider(context))
            column.addView(rowView(context, row, onSelect))
        }
        return card
    }

    fun show(
        context: Context,
        anchor: View,
        rows: List<Row>,
        onAction: (Int) -> Unit,
    ) {
        var popup: PopupWindow? = null
        val card =
            build(context, rows) { id ->
                popup?.dismiss()
                onAction(id)
            }

        val metrics = context.resources.displayMetrics
        val inset = dp(context, R.dimen.menu_screen_inset)
        val width = min(dp(context, R.dimen.menu_width), metrics.widthPixels - 2 * inset)
        val maxHeight = metrics.heightPixels - 2 * inset
        card.measure(
            View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY),
            View.MeasureSpec.makeMeasureSpec(maxHeight, View.MeasureSpec.AT_MOST),
        )

        popup =
            PopupWindow(card, width, min(card.measuredHeight, maxHeight), true).apply {
                elevation = dp(context, R.dimen.menu_elevation).toFloat()
                setBackgroundDrawable(AppCompatResources.getDrawable(context, R.drawable.bg_menu_popup))
                isOutsideTouchable = true
                animationStyle = 0
                showAsDropDown(anchor, 0, dp(context, R.dimen.menu_drop), Gravity.END)
            }
        animateIn(card, context)
    }

    // AccessibilityNodeInfo.setChecked is deprecated on API 34, but it is still the state TalkBack reads.
    @Suppress("DEPRECATION")
    private fun rowView(
        context: Context,
        row: Row,
        onSelect: (Int) -> Unit,
    ): View {
        val view = LayoutInflater.from(context).inflate(R.layout.item_home_menu, FrameLayout(context), false)
        view.id = row.id
        val errorColor = color(context, androidx.appcompat.R.attr.colorError)
        val icon = view.findViewById<ImageView>(R.id.menuIcon)
        icon.setImageResource(row.icon)
        icon.imageTintList =
            ColorStateList.valueOf(
                if (row.error) errorColor else color(context, com.google.android.material.R.attr.colorOnSurfaceVariant),
            )
        val label = view.findViewById<TextView>(R.id.menuLabel)
        label.setText(row.label)
        if (row.error) label.setTextColor(errorColor)
        if (row.detail != null) {
            view.findViewById<TextView>(R.id.menuDetail).apply {
                visibility = View.VISIBLE
                text = row.detail
            }
        }
        if (row.toggle) {
            view.findViewById<MaterialSwitch>(R.id.menuSwitch).apply {
                visibility = View.VISIBLE
                isChecked = row.checked
            }
            // The switch is decoration; the row itself carries the checked state for TalkBack.
            view.accessibilityDelegate =
                object : View.AccessibilityDelegate() {
                    override fun onInitializeAccessibilityNodeInfo(
                        host: View,
                        info: AccessibilityNodeInfo,
                    ) {
                        super.onInitializeAccessibilityNodeInfo(host, info)
                        info.isCheckable = true
                        info.isChecked = row.checked
                    }
                }
        }
        view.setOnClickListener { onSelect(row.id) }
        return view
    }

    private fun divider(context: Context): View =
        View(context).apply {
            layoutParams =
                LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(context, R.dimen.menu_hairline)).apply {
                    marginStart = dp(context, R.dimen.menu_divider_inset)
                    marginEnd = dp(context, R.dimen.menu_divider_inset)
                }
            setBackgroundResource(R.drawable.bg_menu_divider)
            alpha = DIVIDER_ALPHA
        }

    private fun animateIn(
        card: View,
        context: Context,
    ) {
        card.alpha = 0f
        card.scaleX = ENTER_SCALE
        card.scaleY = ENTER_SCALE
        card.pivotX = if (context.resources.configuration.layoutDirection == View.LAYOUT_DIRECTION_RTL) 0f else card.width.toFloat()
        card.pivotY = 0f
        card
            .animate()
            .alpha(1f)
            .scaleX(1f)
            .scaleY(1f)
            .setDuration(ANIMATION_MS)
            .start()
    }

    private fun color(
        context: Context,
        attr: Int,
    ): Int {
        val value = TypedValue()
        context.theme.resolveAttribute(attr, value, true)
        return ContextCompat.getColor(context, value.resourceId)
    }

    private fun dp(
        context: Context,
        dimen: Int,
    ): Int = context.resources.getDimensionPixelSize(dimen)
}
