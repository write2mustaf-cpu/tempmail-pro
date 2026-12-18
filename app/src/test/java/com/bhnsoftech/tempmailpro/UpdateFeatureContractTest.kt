package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** Guards the pieces the update flow is made of, so a refactor cannot quietly drop one. */
class UpdateFeatureContractTest {
    private fun src(path: String) = File(path).readText()

    @Test
    fun theManifestComesFromTheNewestRelease() {
        assertTrue(UpdateApi.MANIFEST_URL.endsWith("/releases/latest/download/version.json"))
    }

    @Test
    fun theDownloadVerifiesBothDigestAndSignature() {
        val downloader = src("src/main/java/com/bhnsoftech/tempmailpro/UpdateDownloader.kt")
        assertTrue(downloader.contains("MessageDigest.getInstance(\"SHA-256\")"))
        assertTrue(downloader.contains("getPackageArchiveInfo"))
        assertTrue(downloader.contains("signatureMatches"))
        assertTrue(downloader.contains("\"Range\""))
        assertTrue(downloader.contains("MAX_ATTEMPTS"))
    }

    @Test
    fun theInstallerUsesAFileProviderAndAsksForPermission() {
        val installer = src("src/main/java/com/bhnsoftech/tempmailpro/UpdateInstaller.kt")
        assertTrue(installer.contains("FileProvider.getUriForFile"))
        assertTrue(installer.contains("application/vnd.android.package-archive"))
        assertTrue(installer.contains("canRequestPackageInstalls"))
        assertTrue(installer.contains("ACTION_MANAGE_UNKNOWN_APP_SOURCES"))
        assertTrue(src("src/main/AndroidManifest.xml").contains("REQUEST_INSTALL_PACKAGES"))
    }

    @Test
    fun theCheckRunsOnOpenAndDailyInTheBackground() {
        val activity = src("src/main/java/com/bhnsoftech/tempmailpro/MainActivity.kt")
        assertTrue(activity.contains("UpdatePoll.sync(this)"))
        assertTrue(activity.contains("checkUpdatesOnOpen("))
        assertTrue(
            src(
                "src/main/java/com/bhnsoftech/tempmailpro/UpdatePoll.kt",
            ).contains("PeriodicWorkRequestBuilder<UpdateWorker>(1, TimeUnit.DAYS)"),
        )
        assertTrue(src("src/main/java/com/bhnsoftech/tempmailpro/UpdateWorker.kt").contains("UpdateNotifications.show"))
    }

    @Test
    fun aMandatoryReleaseCannotBeDismissed() {
        val dialog = src("src/main/java/com/bhnsoftech/tempmailpro/UpdateDialog.kt")
        assertTrue(dialog.contains("setCancelable(!mandatory)"))
    }

    @Test
    fun theSettingsShowVersionDateAndTheOfficialLinks() {
        val sheet = src("src/main/java/com/bhnsoftech/tempmailpro/UpdatesSheet.kt")
        assertTrue(sheet.contains("R.id.updatesInstalled"))
        assertTrue(sheet.contains("R.id.updatesLastCheck"))
        assertTrue("no button to press", !sheet.contains("R.id.updatesCheck"))
        assertTrue(sheet.contains("SupportLinksView.render"))
        assertTrue(src("src/main/java/com/bhnsoftech/tempmailpro/SupportLinksView.kt").contains("R.id.supportCopy"))
    }

    @Test
    fun theSupportRowsDrawVectorBadgesAndGroupHeaders() {
        val item = src("src/main/res/layout/item_support_link.xml")
        assertTrue(item.contains("@+id/supportBadge"))
        assertTrue("the badge is 40dp", item.contains("android:layout_width=\"40dp\""))
        assertTrue("the icon inside it is 20dp", item.contains("android:layout_width=\"20dp\""))
        assertTrue(item.contains("android:maxLines=\"1\""))
        val view = src("src/main/java/com/bhnsoftech/tempmailpro/SupportLinksView.kt")
        assertTrue(view.contains("R.id.supportBadge"))
        assertTrue(view.contains("toneBackground"))
        assertTrue(view.contains("entry.display"))
        assertTrue(src("src/main/res/layout/item_support_group.xml").contains("@+id/supportGroup"))
        assertTrue(src("src/main/java/com/bhnsoftech/tempmailpro/UpdatesSheet.kt").contains("grouped = true"))
    }

    @Test
    fun noSupportLabelStillCarriesAnEmoji() {
        val keys =
            listOf(
                "support_name_label",
                "support_email_label",
                "support_email2_label",
                "support_channel_label",
                "support_telegram_label",
                "support_group_label",
                "support_facebook_label",
                "support_sham_cash_label",
            )
        listOf("values", "values-ar", "values-ru").forEach { folder ->
            val text = src("src/main/res/$folder/strings.xml")
            keys.forEach { key ->
                val line = text.lines().first { it.contains("name=\"$key\"") }
                assertTrue("$folder/$key still carries an emoji: $line", line.none { it.code > 0x2000 })
            }
        }
    }

    @Test
    fun theSettingsCardShowsOneStatusPill() {
        assertTrue(src("src/main/res/layout/sheet_updates.xml").contains("@+id/updatesStatus"))
        assertTrue(src("src/main/java/com/bhnsoftech/tempmailpro/UpdatesSheet.kt").contains("UpdateStates.of"))
    }

    @Test
    fun theTitleAndHintAreTheRequestedWording() {
        val ar = src("src/main/res/values-ar/strings.xml")
        assertTrue(ar.contains("🚀 تحديث جديد متوفر، يرجى التحديث"))
        assertTrue(ar.contains("يمكنكم التثبيت عبر روابطنا التالية، أو دعمنا."))
        assertTrue(ar.contains("❤️ شكراً لدعمكم وثقتكم بنا. نسعد دائماً بتواصلكم ومساهماتكم."))
    }

    @Test
    fun aStaleUpdatePromptIsCleared() {
        val checker = src("src/main/java/com/bhnsoftech/tempmailpro/UpdateChecker.kt")
        assertTrue(checker.contains("if (!outcome.newer) UpdateNotifications.cancel(context)"))
        val dialog = src("src/main/java/com/bhnsoftech/tempmailpro/UpdateDialog.kt")
        assertTrue(dialog.contains("UpdateNotifications.cancel(context)"))
        assertTrue(dialog.contains("UpdateNotifications.clear(context)"))
    }

    @Test
    fun theDialogAsksUpdateOrLater() {
        val dialog = src("src/main/java/com/bhnsoftech/tempmailpro/UpdateDialog.kt")
        assertTrue("the dialog offers the update", dialog.contains("setPositiveButton(R.string.update_now, null)"))
        assertTrue("and a way to postpone it", dialog.contains("setNegativeButton(R.string.update_later, null)"))
        assertTrue("a forced release must not offer a way out", dialog.contains("if (!mandatory) builder.setNegativeButton"))
        assertTrue("the transfer runs inside the app", dialog.contains("UpdateDownloadService.start(context, info)"))
        assertTrue("the press must not dismiss the dialog", dialog.contains("DialogInterface.BUTTON_POSITIVE"))
        assertTrue("nothing starts before the press", !dialog.contains("startOnItsOwn"))
    }

    @Test
    fun theUpdateNeverLeavesForTheBrowser() {
        val dialog = src("src/main/java/com/bhnsoftech/tempmailpro/UpdateDialog.kt")
        assertTrue("mobile data is named, not silently spent", dialog.contains("R.string.update_metered_start"))
        val releasePage = dialog.indexOf("fun openReleasePage")
        val failureState = dialog.indexOf("is UpdateDownloads.State.Failed")
        assertTrue(
            "the browser is reachable only from the failure branch",
            releasePage > 0 && failureState > 0 && dialog.indexOf("manualButton?.visibility = View.VISIBLE") > failureState,
        )
    }

    @Test
    fun theDownloadOutlivesTheDialog() {
        val dialog = src("src/main/java/com/bhnsoftech/tempmailpro/UpdateDialog.kt")
        assertTrue("the dialog must not own the transfer", !dialog.contains("UpdateDownloader.download("))
        assertTrue("the dialog must not fetch either", !dialog.contains("UpdateDownloader.fetch("))
        assertTrue("its short-lived check executor is released on dismiss", dialog.contains("io.shutdownNow()"))
        assertTrue(dialog.contains("UpdateDownloads.observe"))
        val downloads = src("src/main/java/com/bhnsoftech/tempmailpro/UpdateDownloads.kt")
        val singleFlight = "if (state is State.Running && state.versionCode == info.versionCode) return"
        assertTrue("a second caller must join the running download", downloads.contains(singleFlight))
        assertTrue("a verified file must not be fetched again", downloads.contains("readyFile(app, info)"))
    }

    @Test
    fun anInterruptedDownloadResumesOnTheNextLaunch() {
        val main = src("src/main/java/com/bhnsoftech/tempmailpro/MainActivity.kt")
        assertTrue(main.contains("UpdateDownloads.resumeInterrupted(this)"))

        val downloads = src("src/main/java/com/bhnsoftech/tempmailpro/UpdateDownloads.kt")
        val marked = "Prefs(app).updatePending = PendingDownload(info.versionCode, info.versionName, info.sizeBytes)"
        assertTrue("the marker is written when a run starts", downloads.contains(marked))
        val readyBranch = downloads.substringAfter("is State.Ready -> {").substringBefore("is State.Failed")
        assertTrue(
            "the marker is dropped once the file is verified",
            readyBranch.contains("Prefs(context).updatePending = null"),
        )
    }

    @Test
    fun nothingAsksTheUserToStartAnUpdate() {
        val sheet = src("src/main/java/com/bhnsoftech/tempmailpro/UpdatesSheet.kt")
        assertTrue("the section never runs a check of its own", !sheet.contains("UpdateChecker.check"))
        assertTrue("and never opens the dialog itself", !sheet.contains("UpdateDialog("))

        val main = src("src/main/java/com/bhnsoftech/tempmailpro/MainActivity.kt")
        assertTrue("the app checks when it opens", main.contains("UpdateChecker.check(this, prefs)"))
        assertTrue("the dialog appears on its own", main.contains("UpdateDialog("))
        assertTrue("a half download resumes on launch", main.contains("UpdateDownloads.resumeInterrupted(this)"))
    }

    @Test
    fun theSheetReportsAHalfDownloadWithoutAskingAnything() {
        val sheet = src("src/main/java/com/bhnsoftech/tempmailpro/UpdatesSheet.kt")
        assertTrue(sheet.contains("R.id.updatesPendingBox"))
        assertTrue("it says the transfer finishes by itself", sheet.contains("R.string.updates_pending_auto"))
        assertTrue("and offers no action", !sheet.contains("setOnClickListener"))
    }

    @Test
    fun aFailedTransferLeavesAQuietWayBack() {
        val service = src("src/main/java/com/bhnsoftech/tempmailpro/UpdateDownloadService.kt")
        assertTrue("the failure is announced", service.contains("UpdateNotifications.stalled(this, pendingName)"))
        assertTrue("retry is its own entry point", service.contains("const val ACTION_RETRY"))
        assertTrue("a retry honours the foreground contract", service.contains("if (!retryPending(this)) stopEverything()"))

        val downloads = src("src/main/java/com/bhnsoftech/tempmailpro/UpdateDownloads.kt")
        val keepsPartial = "if (!isPartialDownload(file, info.sizeBytes)) runCatching { file.delete() }"
        assertTrue("a partial file is resumed", downloads.contains(keepsPartial))
    }

    @Test
    fun everyTransferNotificationSharesOneClear() {
        val notifications = src("src/main/java/com/bhnsoftech/tempmailpro/UpdateNotifications.kt")
        assertTrue(notifications.contains("const val STALLED_ID = 4204"))
        assertTrue("clearing drops all three", notifications.contains("manager.cancel(STALLED_ID)"))
    }

    @Test
    fun theCacheIsSweptOnLaunchAndOnAVersionChange() {
        val main = src("src/main/java/com/bhnsoftech/tempmailpro/MainActivity.kt")
        assertTrue("launch sweeps first", main.contains("UpdateDownloads.sweep(this)"))

        val downloads = src("src/main/java/com/bhnsoftech/tempmailpro/UpdateDownloads.kt")
        assertTrue("a running transfer is never swept", downloads.contains("if (current is State.Running) return"))
        val orphan = "UpdateDownloader.file(context, pending.versionName).delete()"
        assertTrue("the orphan of a replaced version is deleted", downloads.contains(orphan))
    }

    @Test
    fun theInstallerOnlySeesAFileThatJustPassedVerification() {
        val dialog = src("src/main/java/com/bhnsoftech/tempmailpro/UpdateDialog.kt")
        assertTrue("ready triggers a re-check", dialog.contains("verifyThenInstall(state.file)"))
        assertTrue("the digest is recomputed", dialog.contains("UpdateDownloader.digestMatches(file, info.sha256)"))
        assertTrue("the signer is recomputed", dialog.contains("UpdateDownloader.signatureMatches(context, file)"))
        assertTrue("a failed check blocks the installer", dialog.contains("if (!digest || !signature) {"))
        assertTrue("the result is shown", dialog.contains("R.id.updateChecks"))
    }

    @Test
    fun everyOutcomeOfATransferIsRemembered() {
        val downloads = src("src/main/java/com/bhnsoftech/tempmailpro/UpdateDownloads.kt")
        assertTrue(downloads.contains("UpdateAttempt.Result.STARTED"))
        assertTrue(downloads.contains("UpdateAttempt.Result.RESUMED"))
        assertTrue(downloads.contains("UpdateAttempt.Result.READY"))
        assertTrue(downloads.contains("UpdateAttempt.Result.CANCELLED"))
        assertTrue("failures keep their reason", downloads.contains("failure.reason.name"))

        val sheet = src("src/main/java/com/bhnsoftech/tempmailpro/UpdatesSheet.kt")
        assertTrue("the history is rendered", sheet.contains("R.id.updatesLog"))
        assertTrue("a stored reason is translated, not reflected", !sheet.contains("getIdentifier("))
    }
}
