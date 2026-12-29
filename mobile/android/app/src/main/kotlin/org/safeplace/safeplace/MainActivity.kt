package org.safeplace.safeplace

import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import android.content.Intent
import android.net.Uri
import android.provider.Settings

class MainActivity : FlutterActivity() {
    private var voice: VoiceBridge? = null
    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        if (voice?.permission(requestCode, grantResults) == true) return
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
    }
    override fun onPause() { voice?.background(); super.onPause() }
    override fun onDestroy() { voice?.close(); super.onDestroy() }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        voice = VoiceBridge(this, MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "safeplace/voice"))
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "safeplace/monitor")
            .setMethodCallHandler { call, result ->
                try {
                    when (call.method) {
                        "configure" -> {
                            val address = call.argument<String>("address") ?: ""
                            val uri = Uri.parse(address)
                            require(uri.scheme in listOf("http", "https") && !uri.host.isNullOrBlank() && uri.userInfo == null) { "Invalid laptop address" }
                            require(!(call.argument<String>("token").isNullOrBlank())) { "Pair with the laptop first" }
                            require(getSystemService(android.app.NotificationManager::class.java).areNotificationsEnabled()) { "Allow notifications in Android settings first" }
                            val prefs = getSharedPreferences(AlertMonitorService.PREFS, MODE_PRIVATE)
                            if (prefs.getString("address", "") != address || prefs.getString("token", "") != call.argument<String>("token")) {
                                val old = org.json.JSONObject(prefs.getString("alerts", "{}") ?: "{}")
                                val manager = getSystemService(android.app.NotificationManager::class.java)
                                for (key in old.keys()) manager.cancel(old.getJSONObject(key).getInt("id"))
                                prefs.edit().putLong("armed_at", System.currentTimeMillis() - 30_000).putString("alerts", "{}").apply()
                            }
                            prefs.edit().putString("address", address).putString("token", call.argument<String>("token"))
                                .putBoolean("sound", call.argument<Boolean>("sound") ?: true)
                                .putBoolean("vibrate", call.argument<Boolean>("vibrate") ?: true)
                                .putBoolean("enabled", true).apply()
                            startForegroundServiceCompat(Intent(this, AlertMonitorService::class.java))
                            result.success(true)
                        }
                        "stop" -> {
                            getSharedPreferences(AlertMonitorService.PREFS, MODE_PRIVATE).edit().putBoolean("enabled", false).apply()
                            stopService(Intent(this, AlertMonitorService::class.java)); result.success(true)
                        }
                        "status" -> {
                            val prefs = getSharedPreferences(AlertMonitorService.PREFS, MODE_PRIVATE)
                            result.success(mapOf("enabled" to prefs.getBoolean("enabled", false), "status" to prefs.getString("status", "Background monitoring is off")))
                        }
                        "battery" -> {
                            startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
                            result.success(true)
                        }
                        "settings" -> {
                            startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName")))
                            result.success(true)
                        }
                        "test" -> { AlertMonitorService.testNotification(this); result.success(true) }
                        else -> result.notImplemented()
                    }
                } catch (error: Exception) {
                    result.error("MONITOR", error.message ?: "Monitoring unavailable", null)
                }
            }
    }

    private fun startForegroundServiceCompat(intent: Intent) {
        if (android.os.Build.VERSION.SDK_INT >= 26) startForegroundService(intent) else startService(intent)
    }
}
