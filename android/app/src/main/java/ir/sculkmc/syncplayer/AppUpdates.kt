package ir.sculkmc.syncplayer

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.window.DialogProperties
import androidx.core.content.FileProvider
import androidx.core.content.pm.PackageInfoCompat
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

private const val manifest = "https://web.sync.sculkmc.ir/api/updates/v1"
private val versionPattern = Regex("(0|[1-9][0-9]{0,3})\\.(0|[1-9][0-9]{0,3})\\.(0|[1-9][0-9]{0,3})")
private val assetPattern = Regex("https://(?:web\\.sync\\.sculkmc\\.ir/downloads/|github\\.com/Its-NoobMiner/SyncPlayer/releases/download/[A-Za-z0-9._-]+/)SyncPlayer-[A-Za-z0-9._-]+\\.apk")
private val network = OkHttpClient.Builder().connectTimeout(8, TimeUnit.SECONDS)
    .readTimeout(15, TimeUnit.SECONDS).followRedirects(false).followSslRedirects(false).build()

private fun versionNumber(value: String): Long {
    require(versionPattern.matches(value))
    val (major, minor, patch) = value.split('.').map(String::toLong)
    return major * 100_000_000L + minor * 10_000L + patch
}

private data class AppUpdate(
    val version: String, val url: String, val sha256: String, val required: Boolean,
    val security: Boolean, val notesEn: String, val notesFa: String
)

private fun checkUpdate(): AppUpdate? {
    val current = versionNumber(BuildConfig.VERSION_NAME)
    network.newCall(Request.Builder().url(manifest).build()).execute().use { response ->
        check(response.isSuccessful)
        val source = response.body!!.source()
        check(!source.request(24_001))
        val data = JSONObject(source.readUtf8())
        check(data.getInt("schema") == 1)
        val update = data.getJSONObject("platforms").optJSONObject("android") ?: return null
        val version = update.getString("version")
        if (versionNumber(version) <= current) return null
        val minimum = update.getString("minimum")
        val asset = update.getJSONObject("assets").getJSONObject("apk")
        val url = asset.getString("url")
        val hash = asset.getString("sha256")
        check(assetPattern.matches(url) && Regex("[0-9a-f]{64}").matches(hash))
        return AppUpdate(version, url, hash, minimum.isNotEmpty() && current < versionNumber(minimum),
            update.getBoolean("security"), update.getString("notes_en"), update.getString("notes_fa"))
    }
}

private fun download(context: Context, update: AppUpdate): File {
    val directory = File(context.cacheDir, "updates").apply { mkdirs() }
    var url = update.url.toHttpUrl()
    repeat(4) {
        network.newCall(Request.Builder().url(url).build()).execute().use { response ->
            if (response.isRedirect) {
                val next = url.resolve(response.header("Location") ?: error("Missing redirect"))
                check(next != null && next.isHttps && next.port == 443 &&
                    next.host in setOf("release-assets.githubusercontent.com", "objects.githubusercontent.com"))
                url = next
                return@repeat
            }
            check(response.isSuccessful)
            val target = File(directory, update.url.substringAfterLast('/'))
            val partial = File.createTempFile("update-", ".part.apk", directory)
            try {
                val digest = MessageDigest.getInstance("SHA-256")
                var bytes = 0L
                response.body!!.byteStream().use { input ->
                    partial.outputStream().use { output ->
                        val buffer = ByteArray(64 * 1024)
                        while (true) {
                            val count = input.read(buffer)
                            if (count < 0) break
                            bytes += count
                            check(bytes <= 512 * 1024 * 1024)
                            output.write(buffer, 0, count)
                            digest.update(buffer, 0, count)
                        }
                    }
                }
                val hash = digest.digest().joinToString("") { "%02x".format(it) }
                check(bytes > 0 && hash == update.sha256)
                val packageInfo = context.packageManager.getPackageArchiveInfo(partial.path, 0)
                check(packageInfo != null && packageInfo.packageName == context.packageName &&
                    packageInfo.versionName == update.version &&
                    PackageInfoCompat.getLongVersionCode(packageInfo) > BuildConfig.VERSION_CODE)
                check(partial.renameTo(target))
                directory.listFiles()?.filter { it != target && it.name.endsWith(".apk") }?.forEach { it.delete() }
                return target
            } finally {
                partial.delete()
            }
        }
    }
    error("Too many redirects")
}

@Composable internal fun UpdateExperience(settings: Boolean, content: @Composable (@Composable () -> Unit) -> Unit) {
    val context = LocalContext.current
    val prefs = remember { context.getSharedPreferences("updates", Context.MODE_PRIVATE) }
    val scope = rememberCoroutineScope()
    var automatic by remember { mutableStateOf(prefs.getBoolean("automatic", true)) }
    var update by remember { mutableStateOf<AppUpdate?>(null) }
    var status by remember { mutableStateOf("") }
    var checking by remember { mutableStateOf(false) }
    var downloading by remember { mutableStateOf(false) }
    var packageFile by remember { mutableStateOf<File?>(null) }
    suspend fun check(manual: Boolean) {
        if (checking || update != null) return
        checking = true
        try {
            val result = withContext(Dispatchers.IO) { checkUpdate() }
            if (result != null && (manual || result.required ||
                    automatic && System.currentTimeMillis() >= prefs.getLong("snooze-" + result.version, 0L))) {
                status = ""
                packageFile = null
                update = result
            } else if (manual) {
                status = "updates_current_ok"
            }
        } catch (error: CancellationException) {
            throw error
        } catch (_: Exception) {
            if (manual) status = "updates_failed"
        } finally {
            checking = false
        }
    }
    LaunchedEffect(Unit) {
        if (!BuildConfig.DEBUG) check(false)
    }
    content {
        SettingsSection {
            Text(tr("updates_title"), style = MaterialTheme.typography.titleMedium)
            Text(tr("updates_current") + " " + BuildConfig.VERSION_NAME)
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(tr("updates_auto"), Modifier.weight(1f))
                Checkbox(automatic, onCheckedChange = {
                    automatic = it
                    prefs.edit().putBoolean("automatic", it).apply()
                })
            }
            TextButton(enabled = !checking, onClick = { scope.launch { check(true) } }) {
                Text(tr(if (checking) "updates_checking" else "updates_check"))
            }
            if (settings && update == null && status.isNotEmpty()) Text(tr(status))
        }
    }
    update?.let { release ->
        fun later() {
            if (release.required || downloading) return
            prefs.edit().putLong("snooze-" + release.version, System.currentTimeMillis() + 86400000L).apply()
            update = null
        }
        AlertDialog(
            onDismissRequest = ::later,
            properties = DialogProperties(!release.required && !downloading, !release.required && !downloading),
            title = { Text(tr(if (release.required) "updates_required" else if (release.security) "updates_security" else "updates_available") + " · " + release.version) },
            text = { Text(listOf((if (Strings.language == "fa") release.notesFa else release.notesEn).ifBlank { release.notesEn },
                status.takeIf(String::isNotEmpty)?.let(::tr) ?: "").filter(String::isNotBlank).joinToString("\n\n")) },
            confirmButton = {
                TextButton(enabled = !downloading, onClick = {
                    val file = packageFile
                    if (file != null) {
                        try {
                            if (!context.packageManager.canRequestPackageInstalls()) {
                                context.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + context.packageName)))
                            } else {
                                val uri = FileProvider.getUriForFile(context, context.packageName + ".updates", file)
                                context.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/vnd.android.package-archive")
                                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
                            }
                        } catch (_: Exception) {
                            status = "updates_failed"
                        }
                    } else {
                        downloading = true
                        status = "updates_downloading"
                        scope.launch {
                            try {
                                packageFile = withContext(Dispatchers.IO) { download(context, release) }
                                status = "updates_install_ready"
                            } catch (error: CancellationException) {
                                throw error
                            } catch (_: Exception) {
                                status = "updates_failed"
                            } finally {
                                downloading = false
                            }
                        }
                    }
                }) { Text(tr(if (packageFile != null) "updates_install" else "updates_download")) }
            },
            dismissButton = {
                TextButton(enabled = !downloading, onClick = {
                    if (release.required) (context as? android.app.Activity)?.finishAffinity() else later()
                }) { Text(tr(if (release.required) "updates_exit" else "updates_later")) }
            }
        )
    }
}
