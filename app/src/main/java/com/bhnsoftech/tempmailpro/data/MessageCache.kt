package com.bhnsoftech.tempmailpro.data

import android.content.Context
import com.bhnsoftech.tempmailpro.AttachmentInfo
import com.bhnsoftech.tempmailpro.MailDetail
import com.bhnsoftech.tempmailpro.MailSummary
import kotlinx.coroutines.runBlocking
import org.json.JSONArray
import org.json.JSONObject

/**
 * The local mirror of every inbox. Callers run on a background thread; the blocking bridge keeps the
 * call sites simple and never touches the UI thread.
 */
object MessageCache {
    private const val RETENTION_MS = 7L * 24 * 60 * 60 * 1000

    fun save(
        context: Context,
        account: String,
        messages: List<MailSummary>,
    ) {
        if (account.isBlank()) return
        val dao = runCatching { MailDatabase.get(context).messages() }.getOrNull() ?: return
        val now = System.currentTimeMillis()
        val rows =
            messages.map {
                CachedMessage(
                    account = account,
                    id = it.id,
                    senderName = it.senderName,
                    senderAddress = it.senderAddress,
                    subject = it.subject,
                    intro = it.intro,
                    seen = it.seen,
                    hasAttachments = it.hasAttachments,
                    createdAt = it.createdAt,
                    cachedAt = now,
                )
            }
        runCatching {
            runBlocking {
                if (rows.isNotEmpty()) dao.upsertAll(rows)
                dao.pruneOlderThan(now - RETENTION_MS)
            }
        }
    }

    fun saveDetail(
        context: Context,
        account: String,
        detail: MailDetail,
    ) {
        if (account.isBlank()) return
        val dao = runCatching { MailDatabase.get(context).messages() }.getOrNull() ?: return
        val row =
            CachedMessage(
                account = account,
                id = detail.id,
                senderName = detail.senderName,
                senderAddress = detail.senderAddress,
                subject = detail.subject,
                intro = detail.text.take(200),
                seen = true,
                hasAttachments = detail.attachments.isNotEmpty(),
                createdAt = detail.createdAt,
                cachedAt = System.currentTimeMillis(),
                text = detail.text,
                html = detail.html,
                attachmentsJson = attachmentsToJson(detail.attachments),
            )
        runCatching { runBlocking { dao.upsertAll(listOf(row)) } }
    }

    fun loadDetail(
        context: Context,
        account: String,
        id: String,
    ): MailDetail? {
        if (account.isBlank() || id.isBlank()) return null
        val dao = runCatching { MailDatabase.get(context).messages() }.getOrNull() ?: return null
        return runCatching { runBlocking { dao.find(account, id) } }.getOrNull()?.toDetail()
    }

    fun load(
        context: Context,
        account: String,
    ): List<MailSummary> {
        if (account.isBlank()) return emptyList()
        val dao = runCatching { MailDatabase.get(context).messages() }.getOrNull() ?: return emptyList()
        return runCatching { runBlocking { dao.forAccount(account) } }.getOrDefault(emptyList()).map { it.toSummary() }
    }

    private fun CachedMessage.toDetail() =
        MailDetail(
            id = id,
            senderName = senderName,
            senderAddress = senderAddress,
            to = "",
            subject = subject,
            createdAt = createdAt,
            html = html,
            text = text,
            attachments = attachmentsFromJson(attachmentsJson),
        )

    private fun attachmentsToJson(attachments: List<AttachmentInfo>): String {
        if (attachments.isEmpty()) return ""
        val array = JSONArray()
        attachments.forEach {
            array.put(
                JSONObject()
                    .put("id", it.id)
                    .put("filename", it.filename)
                    .put("size", it.size)
                    .put("downloadUrl", it.downloadUrl),
            )
        }
        return array.toString()
    }

    private fun attachmentsFromJson(text: String): List<AttachmentInfo> {
        if (text.isBlank()) return emptyList()
        return runCatching {
            val array = JSONArray(text)
            (0 until array.length()).mapNotNull { index ->
                val item = array.optJSONObject(index) ?: return@mapNotNull null
                AttachmentInfo(
                    id = item.optString("id"),
                    filename = item.optString("filename"),
                    size = item.optLong("size"),
                    downloadUrl = item.optString("downloadUrl"),
                )
            }
        }.getOrDefault(emptyList())
    }

    private fun CachedMessage.toSummary() =
        MailSummary(
            id = id,
            senderName = senderName,
            senderAddress = senderAddress,
            subject = subject,
            intro = intro,
            seen = seen,
            hasAttachments = hasAttachments,
            createdAt = createdAt,
        )
}
