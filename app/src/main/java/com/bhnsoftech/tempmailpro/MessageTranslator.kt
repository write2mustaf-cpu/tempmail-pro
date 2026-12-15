package com.bhnsoftech.tempmailpro

import com.google.mlkit.common.model.DownloadConditions
import com.google.mlkit.nl.languageid.LanguageIdentification
import com.google.mlkit.nl.languageid.LanguageIdentifier
import com.google.mlkit.nl.translate.TranslateLanguage
import com.google.mlkit.nl.translate.Translation
import com.google.mlkit.nl.translate.Translator
import com.google.mlkit.nl.translate.TranslatorOptions

/** On-device translation: the model is downloaded once, then the same words translate offline. */
internal class MessageTranslator {
    private var translator: Translator? = null
    private var translatorKey: String? = null
    private var identifier: LanguageIdentifier? = null

    fun detect(
        text: String,
        onResult: (String) -> Unit,
        onError: (Exception) -> Unit,
    ) {
        val client = identifier ?: LanguageIdentification.getClient().also { identifier = it }
        client
            .identifyLanguage(text)
            .addOnSuccessListener(onResult)
            .addOnFailureListener(onError)
    }

    fun translate(
        text: String,
        source: String,
        target: String,
        onModelReady: () -> Unit,
        onResult: (String) -> Unit,
        onError: (Exception) -> Unit,
    ) {
        val from = TranslateLanguage.fromLanguageTag(source)
        val to = TranslateLanguage.fromLanguageTag(target)
        if (from == null || to == null) {
            onError(IllegalArgumentException("unsupported language pair $source -> $target"))
            return
        }
        if (from == to) {
            onResult(text)
            return
        }

        val client = clientFor(from, to)
        client
            .downloadModelIfNeeded(DownloadConditions.Builder().build())
            .addOnSuccessListener {
                onModelReady()
                client
                    .translate(text)
                    .addOnSuccessListener(onResult)
                    .addOnFailureListener(onError)
            }.addOnFailureListener(onError)
    }

    private fun clientFor(
        source: String,
        target: String,
    ): Translator {
        val key = "$source->$target"
        translator?.takeIf { translatorKey == key }?.let { return it }
        translator?.close()
        val created =
            Translation.getClient(
                TranslatorOptions
                    .Builder()
                    .setSourceLanguage(source)
                    .setTargetLanguage(target)
                    .build(),
            )
        translator = created
        translatorKey = key
        return created
    }

    fun close() {
        translator?.close()
        translator = null
        translatorKey = null
        identifier?.close()
        identifier = null
    }
}
