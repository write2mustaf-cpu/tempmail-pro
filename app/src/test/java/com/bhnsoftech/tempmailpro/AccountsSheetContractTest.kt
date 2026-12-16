package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * Locks the address switcher: a sheet that lists the saved addresses with a check for the active one, an
 * unread badge and a forget button, plus the menu entry and the storage rules behind it.
 */
class AccountsSheetContractTest {
    private val res = File("src/main/res")
    private val source = File("src/main/java/com/bhnsoftech/tempmailpro")

    private fun document(path: String): Element =
        DocumentBuilderFactory
            .newInstance()
            .newDocumentBuilder()
            .parse(File(res, path))
            .documentElement

    private fun Element.elements(tag: String): List<Element> {
        val nodes = getElementsByTagName(tag)
        return (0 until nodes.length).map { nodes.item(it) as Element }
    }

    private fun Element.byId(id: String): Element =
        elements("*").firstOrNull { it.getAttribute("android:id") == "@+id/$id" }
            ?: throw AssertionError("view @id/$id not found")

    @Test
    fun sheetListsTheAddressesUnderATitleAndOffersANewOne() {
        val sheet = document("layout/sheet_accounts.xml")
        assertEquals("androidx.core.widget.NestedScrollView", sheet.tagName)
        val texts = sheet.elements("TextView")
        assertEquals("@string/your_addresses", texts[0].getAttribute("android:text"))
        assertEquals("?attr/textAppearanceTitleLarge", texts[0].getAttribute("android:textAppearance"))
        assertEquals("@string/addresses_hint", texts[1].getAttribute("android:text"))

        val list = sheet.byId("accounts")
        assertEquals("vertical", list.getAttribute("android:orientation"))

        val button = sheet.byId("newAddressButton")
        assertEquals("com.google.android.material.button.MaterialButton", button.tagName)
        assertEquals("@string/new_address", button.getAttribute("android:text"))
        assertEquals("match_parent", button.getAttribute("android:layout_width"))
    }

    @Test
    fun everyRowShowsTheActiveMarkTheAddressTheBadgeAndForget() {
        val row = document("layout/item_saved_account.xml")
        assertEquals("60dp", row.getAttribute("android:minHeight"))
        assertEquals("@drawable/bg_menu_item", row.getAttribute("android:background"))

        val check = row.byId("activeCheck")
        assertEquals("@dimen/menu_icon", check.getAttribute("android:layout_width"))
        assertEquals("@drawable/ic_check", check.getAttribute("android:src"))
        assertEquals("@string/active_address", check.getAttribute("android:contentDescription"))

        val address = row.byId("accountAddress")
        assertEquals("1", address.getAttribute("android:layout_weight"))
        assertEquals("1", address.getAttribute("android:maxLines"))
        assertEquals("middle", address.getAttribute("android:ellipsize"))
        assertEquals("?attr/textAppearanceBodyLarge", address.getAttribute("android:textAppearance"))

        val badge = row.byId("unreadBadge")
        assertEquals("gone", badge.getAttribute("android:visibility"))
        assertEquals("@drawable/bg_unread_badge", badge.getAttribute("android:background"))
        assertEquals("?attr/textAppearanceLabelMedium", badge.getAttribute("android:textAppearance"))

        val forget = row.byId("forgetAddress")
        assertEquals("@dimen/touch_target", forget.getAttribute("android:layout_width"))
        assertEquals("@string/forget_address", forget.getAttribute("android:contentDescription"))
    }

    @Test
    fun theBadgeUsesThePrimaryContainer() {
        val badge = document("drawable/bg_unread_badge.xml")
        assertEquals("rectangle", badge.getAttribute("android:shape"))
        val solid = badge.elements("solid").single()
        assertEquals("?attr/colorPrimaryContainer", solid.getAttribute("android:color"))
        assertEquals("999dp", badge.elements("corners").single().getAttribute("android:radius"))
    }

    @Test
    fun theMenuOpensTheSwitcherAndHandlesBothResults() {
        val main = File(source, "MainActivity.kt").readText()
        assertTrue(main.contains("R.id.action_switch_address"))
        assertTrue(main.contains("R.drawable.ic_menu_accounts"))
        assertTrue(main.contains("R.string.your_addresses"))
        assertTrue(main.contains("R.id.action_switch_address -> AccountsSheet.show(supportFragmentManager)"))
        assertTrue(main.contains("AccountsSheet.RESULT_SWITCHED -> onAccountSwitched()"))
        assertTrue(main.contains("AccountsSheet.RESULT_NEW -> confirmNewAddress()"))
        assertTrue("switching reloads the inbox", main.contains("private fun onAccountSwitched()"))
    }

    @Test
    fun theSheetSwitchesThroughPrefsAndOnlyForgetsLocally() {
        val sheet = File(source, "AccountsSheet.kt").readText()
        assertTrue(sheet.contains("prefs.saveAccount("))
        assertTrue(sheet.contains("prefs.accounts = accounts"))
        assertTrue(sheet.contains("SavedAccounts.remove(accounts, account.address)"))
        assertTrue("removing must not call the delete endpoint", !sheet.contains("Api.deleteAccount"))
        assertTrue("an unread count comes from the inbox", sheet.contains("Api.messages(token).count { !it.seen }"))
        assertTrue("an expired token is refreshed", sheet.contains("reLogin = { Api.login(account.address, account.password) }"))
    }

    @Test
    fun prefsRememberEverySavedAddressAndForgetTheDeletedOne() {
        val prefs = File(source, "Prefs.kt").readText()
        assertTrue(prefs.contains("SavedAccounts.upsert("))
        assertTrue(prefs.contains("fun forgetAccount(address: String)"))
        assertTrue("deleting the active account forgets it too", prefs.contains("if (address != null) forgetAccount(address)"))
        assertTrue("the list is stored encrypted", prefs.contains("get() = secret(KEY_ACCOUNTS)"))
    }
}
