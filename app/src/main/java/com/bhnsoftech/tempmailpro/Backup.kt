package com.bhnsoftech.tempmailpro

import org.json.JSONArray
import org.json.JSONObject
import java.security.SecureRandom
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.PBEKeySpec
import javax.crypto.spec.SecretKeySpec

/**
 * A backup is one JSON envelope around an AES-GCM blob keyed from a passphrase the user chooses, so the file
 * can leave the phone without handing over every address password in clear text. Tokens are never written:
 * they are short-lived and are fetched again after a restore.
 */
object Backup {
    const val VERSION = 1
    const val MIN_PASSPHRASE = 8
    const val MAX_FILE_BYTES = 2 * 1024 * 1024
    const val ITERATIONS = 210_000
    private const val MAX_ITERATIONS = 2_000_000
    private const val KEY_BITS = 256
    private const val GCM_TAG_BITS = 128
    private const val SALT_BYTES = 16
    private const val IV_BYTES = 12
    private const val APP = "tempmail-pro"

    data class Payload(
        val accounts: List<SavedAccount>,
        val settings: JSONObject,
        val exportedAt: Long,
    )

    fun payload(
        accounts: List<SavedAccount>,
        settings: JSONObject,
        exportedAt: Long,
    ): String {
        val list = JSONArray()
        accounts.forEach { account ->
            list.put(
                JSONObject()
                    .put("address", account.address)
                    .put("password", account.password)
                    .put("accountId", account.accountId)
                    .put("domain", account.domain),
            )
        }
        return JSONObject()
            .put("version", VERSION)
            .put("exportedAt", exportedAt)
            .put("accounts", list)
            .put("settings", settings)
            .toString()
    }

    fun parsePayload(text: String): Payload {
        val json = JSONObject(text)
        val list = json.optJSONArray("accounts") ?: JSONArray()
        val accounts =
            (0 until list.length()).map { index ->
                val entry = list.getJSONObject(index)
                SavedAccount(
                    address = entry.getString("address"),
                    password = entry.getString("password"),
                    accountId = entry.optString("accountId", ""),
                    token = "",
                    domain = entry.optString("domain", entry.getString("address").substringAfter('@', "")),
                    unread = 0,
                    addedAt = json.optLong("exportedAt", 0L) - index,
                )
            }
        return Payload(
            accounts = accounts,
            settings = json.optJSONObject("settings") ?: JSONObject(),
            exportedAt = json.optLong("exportedAt", 0L),
        )
    }

    fun seal(
        payload: String,
        passphrase: CharArray,
        random: SecureRandom = SecureRandom(),
        iterations: Int = ITERATIONS,
    ): String {
        val salt = ByteArray(SALT_BYTES).also { random.nextBytes(it) }
        val iv = ByteArray(IV_BYTES).also { random.nextBytes(it) }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key(passphrase, salt, iterations), GCMParameterSpec(GCM_TAG_BITS, iv))
        val sealed = cipher.doFinal(payload.toByteArray(Charsets.UTF_8))
        val encoder = Base64.getEncoder()
        return JSONObject()
            .put("app", APP)
            .put("version", VERSION)
            .put("iterations", iterations)
            .put("salt", encoder.encodeToString(salt))
            .put("iv", encoder.encodeToString(iv))
            .put("data", encoder.encodeToString(sealed))
            .toString()
    }

    fun open(
        file: String,
        passphrase: CharArray,
    ): Payload {
        val json = JSONObject(file)
        require(json.optString("app") == APP) { "not a backup" }
        val decoder = Base64.getDecoder()
        val salt = decoder.decode(json.getString("salt"))
        val iv = decoder.decode(json.getString("iv"))
        // The cost comes from the file, never from this build: raising the default has to stay compatible with
        // every backup already written, while a hostile file cannot demand unbounded PBKDF2 work.
        val iterations = json.optInt("iterations", ITERATIONS)
        require(salt.size in 8..64) { "bad salt" }
        require(iv.size == IV_BYTES) { "bad iv" }
        require(iterations in 1..MAX_ITERATIONS) { "bad cost" }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, key(passphrase, salt, iterations), GCMParameterSpec(GCM_TAG_BITS, iv))
        val plain = cipher.doFinal(decoder.decode(json.getString("data")))
        return parsePayload(String(plain, Charsets.UTF_8))
    }

    /** Existing addresses keep their token and unread count; a restored entry only refreshes the credentials. */
    fun mergeAccounts(
        existing: List<SavedAccount>,
        incoming: List<SavedAccount>,
    ): List<SavedAccount> {
        var merged = existing
        incoming.forEach { account ->
            val known = SavedAccounts.find(merged, account.address)
            merged =
                SavedAccounts.upsert(
                    merged,
                    account.copy(
                        token = known?.token.orEmpty(),
                        unread = known?.unread ?: 0,
                        addedAt = known?.addedAt ?: account.addedAt,
                        notifiedAt = known?.notifiedAt ?: 0L,
                    ),
                )
        }
        return merged
    }

    fun fileName(now: Long): String {
        val stamp = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).format(java.util.Date(now))
        return "tempmail-pro-$stamp.json"
    }

    private fun key(
        passphrase: CharArray,
        salt: ByteArray,
        iterations: Int,
    ): SecretKeySpec {
        val spec = PBEKeySpec(passphrase, salt, iterations, KEY_BITS)
        val bytes = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).encoded
        return SecretKeySpec(bytes, "AES")
    }
}
