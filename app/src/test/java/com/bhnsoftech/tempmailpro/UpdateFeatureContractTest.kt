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
    fun theDialogKeepsItsButtonOutsideTheScroll() {
        val layout = src("src/main/res/layout/dialog_update.xml")
        val scroll = layout.indexOf("id=\"@+id/updateScroll\"")
        val button = layout.indexOf("id=\"@+id/updateNow\"")
        assertTrue("scroll must exist", scroll > 0)
        assertTrue("the update button must sit after the scroll view", button > scroll)
        assertTrue(layout.contains("android:layout_weight=\"1\""))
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
    fun aMandatoryReleaseHidesLater() {
        val dialog = src("src/main/java/com/bhnsoftech/tempmailpro/UpdateDialog.kt")
        assertTrue(dialog.contains("if (mandatory) laterButton.visibility = View.GONE"))
        assertTrue(dialog.contains("setCancelable(!mandatory)"))
    }

    @Test
    fun theSettingsShowVersionDateAndTheOfficialLinks() {
        val sheet = src("src/main/java/com/bhnsoftech/tempmailpro/UpdatesSheet.kt")
        assertTrue(sheet.contains("R.id.updatesInstalled"))
        assertTrue(sheet.contains("R.id.updatesLastCheck"))
        assertTrue(sheet.contains("R.id.updatesCheck"))
        assertTrue(sheet.contains("SupportLinksView.render"))
        assertTrue(src("src/main/java/com/bhnsoftech/tempmailpro/SupportLinksView.kt").contains("R.id.supportCopy"))
    }

    @Test
    fun theTitleAndHintAreTheRequestedWording() {
        val ar = src("src/main/res/values-ar/strings.xml")
        assertTrue(ar.contains("🚀 تحديث جديد متوفر، يرجى التحديث"))
        assertTrue(ar.contains("يمكنكم التثبيت عبر روابطنا التالية، أو دعمنا."))
        assertTrue(ar.contains("❤️ شكراً لدعمكم وثقتكم بنا. نسعد دائماً بتواصلكم ومساهماتكم."))
    }
}
