package com.viliana.weekglacier

import android.content.ClipData
import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageInfo
import android.content.pm.PackageManager
import android.content.pm.Signature
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodCall
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.security.MessageDigest
import java.util.zip.ZipFile

class MainActivity : FlutterActivity() {
    companion object {
        private const val defaultSkinId = "moonstone"
        private const val updatePackage = "com.viliana.weekglacier"
        private val skinAliasClasses = linkedMapOf(
            "moonstone" to "com.viliana.weekglacier.MainActivityMoonstone",
            "amethyst" to "com.viliana.weekglacier.MainActivityAmethyst",
            "rose_quartz" to "com.viliana.weekglacier.MainActivityRoseQuartz",
            "champagne" to "com.viliana.weekglacier.MainActivityChampagne",
            "glacier" to "com.viliana.weekglacier.MainActivityGlacier",
            "graphite" to "com.viliana.weekglacier.MainActivityGraphite",
        )

        internal fun isAliasEnabled(skinId: String, state: Int): Boolean =
            when (state) {
                PackageManager.COMPONENT_ENABLED_STATE_ENABLED -> true
                PackageManager.COMPONENT_ENABLED_STATE_DISABLED -> false
                PackageManager.COMPONENT_ENABLED_STATE_DEFAULT -> skinId == defaultSkinId
                else -> false
            }
    }

    private var updateUiResumed = false

    override fun onResume() {
        super.onResume()
        updateUiResumed = true
    }

    override fun onPause() {
        updateUiResumed = false
        super.onPause()
    }

    private fun canPresentUpdateUi(): Boolean =
        updateUiResumed && hasWindowFocus() && !isFinishing && !isDestroyed

    private fun setSkinIcon(skin: String?): Boolean {
        val targetClass = skin?.let { skinAliasClasses[it] } ?: return false
        val pm = applicationContext.packageManager
        val pkg = applicationContext.packageName
        val targetComponent = ComponentName(pkg, targetClass)
        val targetAlreadyEnabled = isAliasEnabled(skin, pm.getComponentEnabledSetting(targetComponent))
        val othersAlreadyDisabled = skinAliasClasses.all { (id, className) ->
            id == skin || !isAliasEnabled(id, pm.getComponentEnabledSetting(ComponentName(pkg, className)))
        }
        if (targetAlreadyEnabled && othersAlreadyDisabled) {
            return true
        }
        pm.setComponentEnabledSetting(
            targetComponent,
            PackageManager.COMPONENT_ENABLED_STATE_ENABLED,
            PackageManager.DONT_KILL_APP,
        )
        for ((id, className) in skinAliasClasses) {
            if (id != skin) {
                pm.setComponentEnabledSetting(
                    ComponentName(pkg, className),
                    PackageManager.COMPONENT_ENABLED_STATE_DISABLED,
                    PackageManager.DONT_KILL_APP,
                )
            }
        }
        return true
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        CourseAdapterBridge(applicationContext).register(flutterEngine.dartExecutor.binaryMessenger)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "weekglacier/app_icon")
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "setSkinIcon" -> {
                        val skin = if (call.arguments is Map<*, *>) {
                            call.argument<String>("skin")
                        } else {
                            call.arguments as? String
                        }
                        try {
                            result.success(setSkinIcon(skin))
                        } catch (_: Exception) {
                            result.success(false)
                        }
                    }
                    else -> result.notImplemented()
                }
            }
        if (packageName != updatePackage) return
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "com.viliana.weekglacier/updates")
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "deviceInfo" -> {
                        try {
                            val installed = packageManager.getPackageInfo(packageName, 0)
                            result.success(mapOf(
                                "sourceApk" to installed.applicationInfo?.sourceDir,
                                "arm64" to Build.SUPPORTED_ABIS.contains("arm64-v8a"),
                                "version" to installed.versionName,
                                "build" to installedBuild(installed),
                            ))
                        } catch (_: PackageManager.NameNotFoundException) {
                            result.error("device_info", "无法读取已安装版本", null)
                        }
                    }
                    "updateObject" -> ManagedUpdateDownloads.worker.execute {
                        try {
                            val state = ManagedUpdateDownloads(applicationContext).advance(call)
                            runOnUiThread { result.success(state) }
                        } catch (failure: ManagedDownloadFailure) {
                            runOnUiThread { result.error("managed_download", null, failure.reason) }
                        } catch (_: Exception) {
                            runOnUiThread { result.error("managed_download", null, "unavailable") }
                        }
                    }
                    "requestUpdateNotifications" -> {
                        if (canPresentUpdateUi()) UpdateNotifications.requestPermission(this)
                        result.success(null)
                    }
                    "discardUpdateDownload" -> ManagedUpdateDownloads.worker.execute {
                        try {
                            call.argument<String>("sha256")?.let {
                                ManagedUpdateDownloads(applicationContext).discard(it)
                            }
                            runOnUiThread { result.success(null) }
                        } catch (_: Exception) {
                            runOnUiThread { result.error("managed_download", null, "unavailable") }
                        } finally {
                            UpdateNotifications.dismiss(applicationContext)
                        }
                    }
                    "verifyApk", "installApk" -> Thread {
                        try {
                            val apk = verifiedApk(call)
                            runOnUiThread {
                                try {
                                    if (call.method == "verifyApk") {
                                        result.success(true)
                                    } else if (!canPresentUpdateUi()) {
                                        UpdateNotifications.ready(applicationContext)
                                        result.success("deferred")
                                    } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O &&
                                        call.argument<Boolean>("systemPermissionPrompt") != true &&
                                        !packageManager.canRequestPackageInstalls()) {
                                        result.success("permission_required")
                                    } else {
                                        val uri = FileProvider.getUriForFile(
                                            this, "$packageName.updates", apk,
                                        )
                                        val intent = Intent(Intent.ACTION_VIEW).apply {
                                            setDataAndType(uri, "application/vnd.android.package-archive")
                                            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                                            clipData = ClipData.newRawUri("WeekGlacier update", uri)
                                        }
                                        // The installer handles both its unknown-source consent
                                        // and confirmation of the actual update.
                                        startActivity(intent)
                                        UpdateNotifications.dismiss(applicationContext)
                                        result.success("opened")
                                    }
                                } catch (_: Exception) {
                                    result.error("installer_unavailable", "无法打开系统安装器", null)
                                }
                            }
                        } catch (failure: ApkVerificationFailure) {
                            runOnUiThread {
                                if (failure.reason == "already_installed") {
                                    result.error("already_installed", null, null)
                                } else {
                                    result.error("invalid_apk", "安装包校验未通过", failure.reason)
                                }
                            }
                        } catch (_: Exception) {
                            runOnUiThread {
                                result.error("invalid_apk", "安装包校验未通过", "package_access")
                            }
                        }
                    }.start()
                    "openInstallSettings" -> {
                        try {
                            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                                startActivity(Intent(
                                    Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                                    Uri.parse("package:$packageName"),
                                ))
                            }
                            result.success(null)
                        } catch (_: Exception) {
                            result.error("settings_unavailable", "无法打开安装授权设置", null)
                        }
                    }
                    else -> result.notImplemented()
                }
            }
    }

    private class ApkVerificationFailure(val reason: String) : Exception(reason)

    private fun requireApk(verified: Boolean, reason: String) {
        if (!verified) throw ApkVerificationFailure(reason)
    }

    @Suppress("DEPRECATION")
    private fun verifiedApk(call: MethodCall): File {
        check(Build.SUPPORTED_ABIS.contains("arm64-v8a"))
        val expectedHash = requireNotNull(call.argument<String>("sha256"))
        require(Regex("[a-f0-9]{64}").matches(expectedHash))
        val expectedSize = requireNotNull(call.argument<Number>("size")).toLong()
        val expectedBuild = requireNotNull(call.argument<Number>("build")).toLong()
        val expectedVersion = requireNotNull(call.argument<String>("version"))
        require(expectedSize in 1..(256L * 1024 * 1024))
        requireApk(
            expectedBuild > installedBuild(packageManager.getPackageInfo(packageName, 0)),
            "already_installed",
        )
        val apk = File(requireNotNull(call.argument<String>("path"))).canonicalFile
        val allowed = File(filesDir, "updates/android-arm64/apks").canonicalFile
        requireApk(apk.parentFile == allowed && apk.name == "$expectedHash.apk", "file_location")
        requireApk(apk.isFile && apk.length() == expectedSize, "file_content")
        val digest = MessageDigest.getInstance("SHA-256")
        apk.inputStream().use { input ->
            val buffer = ByteArray(65536)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                digest.update(buffer, 0, count)
            }
        }
        requireApk(hex(digest.digest()) == expectedHash, "file_content")
        val flags = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            // Some Android releases only verify an archive's certificates when the
            // legacy flag is set; the modern flag then exposes the verified lineage.
            PackageManager.GET_SIGNING_CERTIFICATES or PackageManager.GET_SIGNATURES
        } else {
            PackageManager.GET_SIGNATURES
        }
        val incoming = packageManager.getPackageArchiveInfo(apk.path, flags)
            ?: throw ApkVerificationFailure("archive_unreadable")
        val installed = packageManager.getPackageInfo(packageName, flags)
        requireApk(incoming.packageName == packageName && packageName == updatePackage, "package_name")
        requireApk(expectedBuild > installedBuild(installed), "already_installed")
        requireApk(
            installedBuild(incoming) == expectedBuild && incoming.versionName == expectedVersion,
            "package_version",
        )
        val installedSigners = currentSigningCertificates(installed)
        val incomingSigners = currentSigningCertificates(incoming)
        requireApk(installedSigners.isNotEmpty(), "installed_signer_unavailable")
        requireApk(incomingSigners.isNotEmpty(), "archive_signer_unavailable")
        // PackageManager has already verified the archive's signature, including its
        // proof of rotation. Only consult that history when the effective signer changes.
        val incomingHistory = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P &&
            installedSigners != incomingSigners) {
            incoming.signingInfo?.signingCertificateHistory?.map(::certificateSha256).orEmpty()
        } else emptyList()
        requireApk(
            ApkSignerPolicy.accepts(Build.VERSION.SDK_INT, installedSigners, incomingSigners, incomingHistory),
            "signer_mismatch",
        )
        ZipFile(apk).use { zip ->
            requireApk(
                zip.getEntry("lib/arm64-v8a/libapp.so") != null &&
                    zip.getEntry("lib/arm64-v8a/libflutter.so") != null,
                "archive_abi",
            )
        }
        return apk
    }

    @Suppress("DEPRECATION")
    private fun currentSigningCertificates(info: PackageInfo): Set<String> {
        val signatures = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            info.signingInfo?.apkContentsSigners
        } else {
            info.signatures
        }
        return signatures?.map(::certificateSha256)?.toSet().orEmpty()
    }

    private fun certificateSha256(signature: Signature): String =
        hex(MessageDigest.getInstance("SHA-256").digest(signature.toByteArray()))

    private fun hex(bytes: ByteArray): String =
        bytes.joinToString("") { "%02x".format(it.toInt() and 0xff) }
}

@Suppress("DEPRECATION")
internal fun installedBuild(info: PackageInfo): Long =
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) info.longVersionCode
    else info.versionCode.toLong()
