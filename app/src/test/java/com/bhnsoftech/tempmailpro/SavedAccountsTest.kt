package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SavedAccountsTest {
    private fun account(
        address: String,
        unread: Int = 0,
        token: String = "t-$address",
        addedAt: Long = 1L,
    ) = SavedAccount(
        address = address,
        password = "p",
        accountId = "id-$address",
        token = token,
        domain = address.substringAfter('@'),
        unread = unread,
        addedAt = addedAt,
    )

    @Test
    fun jsonRoundTripKeepsEveryField() {
        val list = listOf(account("a@x.com", unread = 3), account("b@y.com", unread = 0, addedAt = 7L))
        assertEquals(list, SavedAccounts.parse(SavedAccounts.encode(list)))
    }

    @Test
    fun brokenJsonNeverThrows() {
        assertEquals(emptyList<SavedAccount>(), SavedAccounts.parse(null))
        assertEquals(emptyList<SavedAccount>(), SavedAccounts.parse(""))
        assertEquals(emptyList<SavedAccount>(), SavedAccounts.parse("{oops"))
        assertEquals(emptyList<SavedAccount>(), SavedAccounts.parse("""[{"password":"p"}]"""))
        assertEquals(1, SavedAccounts.parse("""[{"address":"a@x.com"},{"nope":1}]""").size)
    }

    @Test
    fun aNewAddressGoesToTheFront() {
        val list = SavedAccounts.upsert(emptyList(), account("a@x.com"))
        val grown = SavedAccounts.upsert(list, account("b@y.com"))
        assertEquals(listOf("b@y.com", "a@x.com"), grown.map { it.address })
    }

    @Test
    fun aKnownAddressKeepsItsPlaceAndGainsTheNewDetails() {
        val list = listOf(account("a@x.com", unread = 2), account("b@y.com"))
        val updated = SavedAccounts.upsert(list, account("a@x.com", unread = 2, token = "fresh"))
        assertEquals(listOf("a@x.com", "b@y.com"), updated.map { it.address })
        assertEquals("fresh", updated.first().token)
        assertEquals(2, updated.first().unread)
        assertEquals(1L, updated.first().addedAt)
    }

    @Test
    fun theListStopsAtTheCapAndDropsTheOldest() {
        var list = emptyList<SavedAccount>()
        (1..SavedAccounts.LIMIT + 2).forEach { list = SavedAccounts.upsert(list, account("a$it@x.com")) }
        assertEquals(SavedAccounts.LIMIT, list.size)
        assertEquals("a${SavedAccounts.LIMIT + 2}@x.com", list.first().address)
        assertFalse(list.any { it.address == "a1@x.com" })
    }

    @Test
    fun unreadAndTokenUpdatesTouchOneAddressOnly() {
        val list = listOf(account("a@x.com"), account("b@y.com"))
        assertEquals(listOf(4, 0), SavedAccounts.withUnread(list, "a@x.com", 4).map { it.unread })
        assertEquals("new", SavedAccounts.withToken(list, "b@y.com", "new")[1].token)
        assertEquals("t-a@x.com", SavedAccounts.withToken(list, "b@y.com", "new")[0].token)
    }

    @Test
    fun removeAndFindWorkByAddress() {
        val list = listOf(account("a@x.com"), account("b@y.com"))
        assertEquals(listOf("b@y.com"), SavedAccounts.remove(list, "a@x.com").map { it.address })
        assertEquals("b@y.com", SavedAccounts.find(list, "b@y.com")?.address)
        assertNull(SavedAccounts.find(list, "c@z.com"))
        assertNull(SavedAccounts.find(list, null))
    }

    @Test
    fun theAlertWatermarkIsStoredPerAddress() {
        val list = listOf(account("a@x.com"), account("b@y.com"))
        val marked = SavedAccounts.withNotifiedAt(list, "a@x.com", 42L)
        assertEquals(42L, marked.first().notifiedAt)
        assertEquals(0L, marked[1].notifiedAt)
        assertEquals(42L, SavedAccounts.parse(SavedAccounts.encode(marked)).first().notifiedAt)
    }

    @Test
    fun oldEntriesWithoutAWatermarkStillParse() {
        val parsed = SavedAccounts.parse("""[{"address":"a@x.com","password":"p","accountId":"i","token":"t","domain":"x.com"}]""")
        assertEquals(0L, parsed.single().notifiedAt)
    }

    @Test
    fun totalUnreadAddsEveryAddress() {
        assertEquals(5, SavedAccounts.totalUnread(listOf(account("a@x.com", 2), account("b@y.com", 3))))
        assertTrue(SavedAccounts.totalUnread(emptyList()) == 0)
    }
}
