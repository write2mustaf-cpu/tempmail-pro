package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Every screen and worker that reads mail goes through the same recovery, so a deleted address cannot leave the
 * app, the notifications or the widget silently dead.
 */
class DeadAddressSweepContractTest {
    private fun src(name: String) = File("src/main/java/com/bhnsoftech/tempmailpro/$name").readText()

    @Test
    fun theInboxAndTheMessageScreenShareOneRecovery() {
        listOf("MainActivity.kt", "MessageActivity.kt").forEach { file ->
            assertTrue("$file must recover", src(file).contains("SessionRecovery.recover(prefs)"))
        }
    }

    @Test
    fun theMessageScreenLeavesADeadAddressInsteadOfShowingAnEmptyError() {
        val message = src("MessageActivity.kt")
        assertTrue(message.contains("Failures.kind(t)"))
        assertTrue(message.contains("FailureKind.DEAD"))
        assertTrue(message.contains("leaveDeadAddress()"))
        assertTrue(message.contains("finish()"))
    }

    @Test
    fun bothWorkersReadThroughTheSharedFetch() {
        listOf("MailPollWorker.kt", "WidgetSyncWorker.kt").forEach { file ->
            val text = src(file)
            assertTrue("$file must use InboxFetch", text.contains("InboxFetch.fetch(prefs, accounts, account)"))
            assertTrue("$file must skip unreadable accounts", text.contains("val messages = fetched.messages"))
            assertTrue("$file must skip unreadable accounts", text.contains("return@forEach"))
        }
    }

    @Test
    fun onlyTheActiveAddressIsEverReplaced() {
        val fetch = src("InboxFetch.kt")
        assertTrue(fetch.contains("SessionRecovery.isActive(prefs.address, account)"))
        assertTrue("a dead saved address is marked, not replaced", fetch.contains("withDead(current, account.address, true)"))
    }

    @Test
    fun aSavedDeadAddressIsMarkedInTheList() {
        val sheet = src("AccountsSheet.kt")
        assertTrue(sheet.contains("SavedAccounts.withDead(current, account.address, dead)"))
        assertTrue(sheet.contains("R.string.address_expired_badge"))
        assertTrue(sheet.contains("R.string.address_expired_hint"))
        assertTrue("switching to a dead address is blocked", sheet.contains("account.dead ->"))
    }

    @Test
    fun theDeadFlagSurvivesTheRoundTrip() {
        val account =
            SavedAccount(
                address = "a@b.c",
                password = "p",
                accountId = "1",
                token = "t",
                domain = "b.c",
                unread = 0,
                addedAt = 1L,
                dead = true,
            )
        val parsed = SavedAccounts.parse(SavedAccounts.encode(listOf(account))).single()
        assertTrue(parsed.dead)
        assertTrue(!SavedAccounts.withDead(listOf(account), "a@b.c", false).single().dead)
    }

    @Test
    fun theBadgeIsTranslatedEverywhere() {
        listOf("values", "values-ar", "values-ru").forEach { locale ->
            val text = File("src/main/res/$locale/strings.xml").readText()
            listOf("address_expired_badge", "address_expired_hint").forEach { key ->
                assertTrue("$locale missing $key", text.contains("name=\"$key\""))
            }
        }
    }
}
