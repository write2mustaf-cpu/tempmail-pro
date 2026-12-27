package com.bhnsoftech.tempmailpro

import com.bhnsoftech.tempmailpro.data.CachedAccount
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class OfflineCacheContractTest {
    private val source = "src/main/java/com/bhnsoftech/tempmailpro"

    @Test
    fun theAccountMirrorKeepsNoSecret() {
        val cached =
            CachedAccount(
                address = "user@grr.la",
                domain = "grr.la",
                provider = "guerrilla",
                transport = "guerrilla",
                unread = 2,
                addedAt = 5L,
                cachedAt = 9L,
            )
        val restored = cached.toSavedAccount()
        assertEquals("user@grr.la", restored.address)
        assertEquals("guerrilla", restored.transport)
        assertEquals("", restored.password)
        assertEquals("", restored.token)
        assertTrue("a mirror without a token cannot be used online", restored.dead)
    }

    @Test
    fun addressesAreWrittenToRoomFromTheAccountList() {
        val prefs = File(source, "Prefs.kt").readText()
        assertTrue(prefs.contains("AddressCache.save(app, value)"))
        val database = File(source, "data/MailDatabase.kt").readText()
        assertTrue(database.contains("CachedAccount::class"))
        assertTrue(database.contains("abstract fun accounts(): AccountDao"))
    }

    @Test
    fun messagesAndDetailsAreReadBackWithoutTheNetwork() {
        val activity = File(source, "MainActivity.kt").readText()
        assertTrue("the inbox falls back to Room", activity.contains("MessageCache.load(this, prefs.address.orEmpty())"))
        val message = File(source, "MessageActivity.kt").readText()
        assertTrue(message.contains("MessageCache.saveDetail(this, account.address, detail)"))
        assertTrue(message.contains("MessageCache.loadDetail(this, prefs.address.orEmpty(), messageId)"))
    }

    @Test
    fun theServiceRefusesToRunOnTheMainThread() {
        val service = File(source, "MailService.kt").readText()
        assertTrue(service.contains("Looper.myLooper() != Looper.getMainLooper()"))
        assertTrue("every public read checks the thread", service.split("requireBackground()").size > 10)
        val app = File(source, "App.kt").readText()
        assertTrue("debug builds log a main-thread network call", app.contains(".detectNetwork()"))
    }

    @Test
    fun aProviderFailureOffersTheNextOneInsteadOfDeletingPages() {
        val activity = File(source, "MainActivity.kt").readText()
        assertTrue(activity.contains("t is ProviderFailoverException"))
        assertTrue(activity.contains("MailService.switchTo(prefs, failure.toId)"))
        assertTrue(activity.contains("R.string.failover_switch"))
        val service = File(source, "MailService.kt").readText()
        assertTrue("creating an address offers the next provider", service.contains("if (next != null) throw failoverFor"))
        assertTrue("recovery may move on but keeps the dead address", service.contains("autoFailover = true"))
        assertTrue("the old address is not removed", !service.contains("prefs.forgetAccount") || service.contains("fun deleteAccount"))
    }
}
