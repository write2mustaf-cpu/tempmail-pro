package com.bhnsoftech.tempmailpro

import java.security.SecureRandom
import java.util.Random

/**
 * mail.tm deletes accounts that go unused and retires domains, so a stored token can become permanently
 * invalid: re-login fails and every request answers 401. Rather than leaving the user on a dead address, the
 * app registers a replacement on a domain that is still live.
 */
internal object SessionRecovery {
    private val NAME_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789"
    private val UPPER_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    private val LOWER_CHARS = "abcdefghijkmnopqrstuvwxyz"
    private val DIGIT_CHARS = "23456789"
    private val SYMBOL_CHARS = "!@#%"
    private val PASSWORD_CHARS = UPPER_CHARS + LOWER_CHARS + DIGIT_CHARS + SYMBOL_CHARS
    private val secureRandom = SecureRandom()

    fun isDeadSession(t: Throwable): Boolean = t is ApiException && t.status == 401

    /** Only the address the app is showing can be replaced without surprising the user. */
    fun isActive(
        address: String?,
        account: SavedAccount,
    ): Boolean = address != null && address == account.address

    /** The dead address lived on a domain the server may have retired, so prefer any other live domain. */
    fun pickDomain(
        domains: List<String>,
        deadDomain: String?,
    ): String? = domains.firstOrNull { it != deadDomain } ?: domains.firstOrNull()

    fun candidate(
        domains: List<String>,
        deadDomain: String?,
        name: String,
    ): String? = pickDomain(domains, deadDomain)?.let { "$name@$it" }

    /**
     * Registers a replacement for the dead address and stores it. Blocking: call it off the main thread.
     * The domain list is refreshed first, because the dead address usually died with its domain.
     */
    fun recover(prefs: Prefs): String = MailService.recover(prefs)

    fun randomName(random: Random = secureRandom): String =
        buildString {
            append("user")
            repeat(6) { append(NAME_CHARS[random.nextInt(NAME_CHARS.length)]) }
        }

    /** Always includes every class some providers require, then pads and shuffles with the same RNG. */
    fun randomPassword(random: Random = secureRandom): String {
        val chars =
            mutableListOf(
                UPPER_CHARS[random.nextInt(UPPER_CHARS.length)],
                LOWER_CHARS[random.nextInt(LOWER_CHARS.length)],
                DIGIT_CHARS[random.nextInt(DIGIT_CHARS.length)],
                SYMBOL_CHARS[random.nextInt(SYMBOL_CHARS.length)],
            )
        repeat(10) { chars.add(PASSWORD_CHARS[random.nextInt(PASSWORD_CHARS.length)]) }
        for (i in chars.lastIndex downTo 1) {
            val j = random.nextInt(i + 1)
            val value = chars[i]
            chars[i] = chars[j]
            chars[j] = value
        }
        return chars.joinToString("")
    }
}
