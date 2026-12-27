package com.bhnsoftech.tempmailpro

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class BackupTest {
    private val now = 1_700_000_000_000L

    private fun account(
        address: String,
        password: String = "pw-$address",
        token: String = "tok-$address",
    ) = SavedAccount(address, password, "id-$address", token, address.substringAfter('@'), 2, 5L, 7L)

    private fun payload(accounts: List<SavedAccount>) =
        Backup.payload(
            accounts,
            JSONObject().put("language", "ar").put("nightMode", 2).put("autoDeleteHours", 24),
            now,
        )

    @Test
    fun aBackupRoundTripsThroughItsPassphrase() {
        val accounts = listOf(account("a@x.com"), account("b@y.com", "سر"))
        val sealed = Backup.seal(payload(accounts), "correct horse".toCharArray())
        val opened = Backup.open(sealed, "correct horse".toCharArray())
        assertEquals(listOf("a@x.com", "b@y.com"), opened.accounts.map { it.address })
        assertEquals("سر", opened.accounts[1].password)
        assertEquals("ar", opened.settings.getString("language"))
        assertEquals(24, opened.settings.getInt("autoDeleteHours"))
        assertEquals(now, opened.exportedAt)
    }

    @Test
    fun tokensNeverLeaveTheDevice() {
        val sealed = Backup.seal(payload(listOf(account("a@x.com"))), "passphrase".toCharArray())
        assertFalse(sealed.contains("tok-a@x.com"))
        val opened = Backup.open(sealed, "passphrase".toCharArray())
        assertEquals("", opened.accounts.single().token)
    }

    @Test
    fun aBackupWrittenWithAnOlderCostStillOpens() {
        val sealed =
            Backup.seal(payload(listOf(account("a@x.com"))), "passphrase".toCharArray(), iterations = 1_000)
        val opened = Backup.open(sealed, "passphrase".toCharArray())
        assertEquals(listOf("a@x.com"), opened.accounts.map { it.address })
    }

    @Test
    fun theCostIsRecordedInTheFile() {
        val sealed = Backup.seal(payload(listOf(account("a@x.com"))), "passphrase".toCharArray())
        assertEquals(Backup.ITERATIONS, JSONObject(sealed).getInt("iterations"))
    }

    @Test(expected = Exception::class)
    fun aWrongPassphraseCannotOpenTheFile() {
        val sealed = Backup.seal(payload(listOf(account("a@x.com"))), "passphrase".toCharArray())
        Backup.open(sealed, "wrong one".toCharArray())
    }

    @Test(expected = Exception::class)
    fun aTamperedFileIsRejected() {
        val sealed = Backup.seal(payload(listOf(account("a@x.com"))), "passphrase".toCharArray())
        val json = JSONObject(sealed)
        val data = json.getString("data").toCharArray()
        data[0] = if (data[0] == 'A') 'B' else 'A'
        json.put("data", String(data))
        Backup.open(json.toString(), "passphrase".toCharArray())
    }

    @Test(expected = Exception::class)
    fun anotherAppsFileIsRejected() {
        Backup.open("""{"app":"something-else","salt":"AA==","iv":"AA==","data":"AA=="}""", "passphrase".toCharArray())
    }

    @Test
    fun aRestoreKeepsTheTokenAndCountOfAKnownAddress() {
        val existing = listOf(account("a@x.com", token = "live-token"))
        val incoming = listOf(account("a@x.com", password = "new-pw"))
        val merged = Backup.mergeAccounts(existing, incoming).single()
        assertEquals("live-token", merged.token)
        assertEquals("new-pw", merged.password)
        assertEquals(2, merged.unread)
        assertEquals(5L, merged.addedAt)
    }

    @Test
    fun aRestoreAddsUnknownAddressesWithoutAToken() {
        val merged = Backup.mergeAccounts(listOf(account("a@x.com")), listOf(account("b@y.com")))
        assertEquals(listOf("b@y.com", "a@x.com"), merged.map { it.address })
        assertEquals("", SavedAccounts.find(merged, "b@y.com")?.token)
    }

    @Test
    fun aRestoreStillRespectsTheAddressCap() {
        val existing = (1..SavedAccounts.LIMIT).map { account("old$it@x.com") }
        val merged = Backup.mergeAccounts(existing, (1..3).map { account("new$it@x.com") })
        assertEquals(SavedAccounts.LIMIT, merged.size)
        assertTrue(merged.any { it.address == "new1@x.com" })
        assertFalse(merged.any { it.address == "old${SavedAccounts.LIMIT}@x.com" })
    }

    @Test
    fun theFileNameIsDatedAndJson() {
        assertEquals("tempmail-pro-2023-11-14.json", Backup.fileName(now))
    }

    @Test
    fun thePassphraseFloorIsEightCharacters() {
        assertEquals(8, Backup.MIN_PASSPHRASE)
        assertTrue(Backup.ITERATIONS >= 200_000)
    }

    @Test
    fun aHostileCostIsRejectedBeforeRunningTheKdf() {
        val sealed = Backup.seal(payload(listOf(account("a@x.com"))), "passphrase".toCharArray())
        val hostile = JSONObject(sealed).put("iterations", 50_000_000)
        assertThrows(IllegalArgumentException::class.java) {
            Backup.open(hostile.toString(), "passphrase".toCharArray())
        }
    }
}
