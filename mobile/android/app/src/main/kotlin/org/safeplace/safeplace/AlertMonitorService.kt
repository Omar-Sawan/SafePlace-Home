package org.safeplace.safeplace

import android.app.*
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.media.AudioAttributes
import android.media.RingtoneManager
import android.net.Uri
import android.net.wifi.WifiManager
import android.os.*
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.time.Instant
import java.util.UUID
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/** User-started LAN monitor. It stays visible as a foreground service when Flutter sleeps.
 * Responses are recorded by the laptop only. Nothing calls emergency services.
 */
class AlertMonitorService : Service() {
    companion object {
        const val PREFS = "safeplace_monitor"
        private const val ONGOING = 7
        private const val TEST = 8
        private const val CHANNEL_STATUS = "safeplace_monitor_status"
        private const val CONFIRM = "safeplace.CONFIRM"
        private const val HELP = "safeplace.HELP"
        private const val STOP = "safeplace.STOP"

        private fun manager(context: Context) = context.getSystemService(NotificationManager::class.java)
        private fun channels(context: Context, sound: Boolean, vibrate: Boolean): String {
            val id = "safeplace_hazard_v2_${sound}_$vibrate"
            if (Build.VERSION.SDK_INT >= 26) {
                val nm = manager(context)
                nm.createNotificationChannel(NotificationChannel(CHANNEL_STATUS, "SafePlace background connection", NotificationManager.IMPORTANCE_LOW).apply {
                    setSound(null, null); enableVibration(false)
                })
                nm.createNotificationChannel(NotificationChannel(id, "SafePlace hazard alerts (sound=$sound, vibration=$vibrate)", NotificationManager.IMPORTANCE_HIGH).apply {
                    description = "New and missed gas, shaking and tilt alerts. Reminders every 60 seconds until confirmed."
                    lockscreenVisibility = Notification.VISIBILITY_PUBLIC
                    enableVibration(vibrate)
                    if (sound) setSound(RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION),
                        AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION_EVENT).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
                    else setSound(null, null)
                })
            }
            return id
        }
        private fun builder(context: Context, channel: String): Notification.Builder =
            if (Build.VERSION.SDK_INT >= 26) Notification.Builder(context, channel) else Notification.Builder(context)
        private fun openApp(context: Context) = PendingIntent.getActivity(context, 0,
            Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)

        fun testNotification(context: Context) {
            val channel = channels(context, true, true)
            val notification = builder(context, channel).setSmallIcon(R.drawable.notification_icon)
                .setContentTitle("SafePlace TEST notification")
                .setContentText("Sound/lock-screen test only. No real hazard or help request.")
                .setStyle(Notification.BigTextStyle().bigText("Sound/lock-screen test only. No real hazard or help request. Your phone's volume, Do Not Disturb and channel settings control audibility."))
                .setContentIntent(openApp(context)).setAutoCancel(true).setVisibility(Notification.VISIBILITY_PUBLIC)
                .setCategory(Notification.CATEGORY_ALARM).setPriority(Notification.PRIORITY_HIGH)
            if (Build.VERSION.SDK_INT < 26) notification.setDefaults(Notification.DEFAULT_SOUND or Notification.DEFAULT_VIBRATE)
            manager(context).notify(TEST, notification.build())
        }
    }

    private val worker = Executors.newSingleThreadScheduledExecutor()
    private val prefs by lazy { getSharedPreferences(PREFS, MODE_PRIVATE) }
    private var wake: PowerManager.WakeLock? = null
    private var wifi: WifiManager.WifiLock? = null
    @Volatile private var running = true
    private var noticeStatus = ""

    override fun onCreate() {
        super.onCreate()
        channels(this, prefs.getBoolean("sound", true), prefs.getBoolean("vibrate", true))
        val notification = statusNotification("Connecting to your local SafePlace server")
        if (Build.VERSION.SDK_INT >= 29) startForeground(ONGOING, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE)
        else startForeground(ONGOING, notification)
        wake = (getSystemService(POWER_SERVICE) as PowerManager).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "SafePlace:LanMonitor").apply { setReferenceCounted(false) }
        @Suppress("DEPRECATION")
        wifi = (applicationContext.getSystemService(WIFI_SERVICE) as? WifiManager)?.createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "SafePlace:LanWifi")?.apply { setReferenceCounted(false); acquire() }
        worker.scheduleWithFixedDelay({ tick() }, 0, 3, TimeUnit.SECONDS)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == STOP) {
            prefs.edit().putBoolean("enabled", false).apply(); stopSelf(); return START_NOT_STICKY
        }
        if (intent?.action == CONFIRM || intent?.action == HELP) {
            val kind = intent.action!!
            val event = intent.getStringExtra("event")
            val address = intent.getStringExtra("address")
            val token = intent.getStringExtra("token")
            if (event != null && address != null && token != null) worker.execute { queue(kind, JSONObject(event), address, token); tick() }
        }
        return START_STICKY
    }

    private fun statusNotification(message: String): Notification {
        val stop = PendingIntent.getService(this, 1, Intent(this, AlertMonitorService::class.java).setAction(STOP), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        return builder(this, CHANNEL_STATUS).setSmallIcon(R.drawable.notification_icon)
            .setContentTitle("SafePlace background monitoring").setContentText(message)
            .setStyle(Notification.BigTextStyle().bigText(message)).setOngoing(true).setOnlyAlertOnce(true)
            .setContentIntent(openApp(this)).addAction(Notification.Action.Builder(null, "Stop monitoring", stop).build()).build()
    }

    private fun status(message: String) {
        if (!running) return
        prefs.edit().putString("status", message).apply()
        if (message != noticeStatus) { manager(this).notify(ONGOING, statusNotification(message)); noticeStatus = message }
    }

    private fun key(event: JSONObject) = listOf(event.optString("source"), event.optString("device_id"), event.optString("event_id")).joinToString(":")
    private fun actionId(kind: String, event: JSONObject, address: String = prefs.getString("address", "") ?: "") = address + ":" + kind + ":" + key(event)
    private fun readQueue() = JSONObject(prefs.getString("outbox", "{}") ?: "{}")

    private fun queue(kind: String, event: JSONObject, address: String, token: String) {
        // Stable ID across retries prevents duplicate server help requests after a lost response.
        val outbox = readQueue(); val id = actionId(kind, event, address)
        if (!outbox.has(id)) outbox.put(id, JSONObject().put("kind", kind).put("event", event)
            .put("request_id", UUID.randomUUID().toString()).put("address", address)
            .put("token", token))
        prefs.edit().putString("outbox", outbox.toString()).apply()
        status(if (kind == HELP) "Help request queued; awaiting laptop receipt" else "Confirmation queued; awaiting laptop receipt")
    }

    private fun http(path: String, body: JSONObject? = null, address: String = prefs.getString("address", "") ?: "", token: String = prefs.getString("token", "") ?: ""): String {
        val connection = URL(address.trimEnd('/') + "/api/" + path).openConnection() as HttpURLConnection
        connection.connectTimeout = 4000; connection.readTimeout = 4000
        connection.instanceFollowRedirects = false
        connection.setRequestProperty("Authorization", "Bearer $token")
        try {
            if (body != null) {
                connection.requestMethod = "POST"; connection.doOutput = true
                connection.setRequestProperty("Content-Type", "application/json")
                connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            }
            if (connection.responseCode !in 200..299) throw java.io.IOException("Server ${connection.responseCode}")
            // A bounded body prevents an unexpected endpoint from exhausting phone memory.
            val bytes = connection.inputStream.use { input ->
                val output = java.io.ByteArrayOutputStream()
                val buffer = ByteArray(8192)
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    require(output.size() + count <= 1024 * 1024) { "Server response is too large" }
                    output.write(buffer, 0, count)
                }
                output.toByteArray()
            }
            require(bytes.size <= 1024 * 1024) { "Server response is too large" }
            return bytes.toString(Charsets.UTF_8)
        } finally { connection.disconnect() }
    }

    private fun flushQueue(): Int {
        val outbox = readQueue()
        for (id in outbox.keys().asSequence().toList()) {
            val item = outbox.getJSONObject(id); val event = item.getJSONObject("event")
            try {
                val address = item.getString("address"); val token = item.getString("token")
                if (item.getString("kind") == CONFIRM) {
                    http("events/${encode(event.getString("event_id"))}/acknowledge?source=${encode(event.getString("source"))}&device_id=${encode(event.getString("device_id"))}", JSONObject(), address, token)
                } else {
                    http("help-requests", JSONObject().put("request_id", item.getString("request_id"))
                        .put("source", event.getString("source")).put("device_id", event.getString("device_id"))
                        .put("event_id", event.getString("event_id"))
                        .put("message", "Help requested from the Android alert notification. Please check this incident."), address, token)
                }
                outbox.remove(id)
                prefs.edit().putString("last_response", if (item.getString("kind") == HELP) "Help request logged by laptop; no emergency service contacted" else "Alert confirmation recorded by laptop").apply()
            } catch (_: Exception) { /* Keep the queued request; never claim it was delivered. */ }
        }
        prefs.edit().putString("outbox", outbox.toString()).apply()
        return outbox.length()
    }

    private fun tick() {
        if (!running || !prefs.getBoolean("enabled", false)) return
        try {
            if (wake?.isHeld != true) wake?.acquire(10 * 60 * 1000L)
            val pending = flushQueue()
            // Bind this poll and its actions to one paired laptop, even if settings change in flight.
            val address = prefs.getString("address", "") ?: ""
            val token = prefs.getString("token", "") ?: ""
            val now = System.currentTimeMillis()
            val since = maxOf(prefs.getLong("armed_at", now - 30_000), now - AlertPolicy.MAX_AGE_MS)
            val rows = JSONArray(http("mobile/alerts?since=" + encode(Instant.ofEpochMilli(since).toString()) + "&limit=500", address = address, token = token))
            if (!running || address != prefs.getString("address", "") || token != prefs.getString("token", "")) return
            val previous = JSONObject(prefs.getString("alerts", "{}") ?: "{}")
            val next = JSONObject(); val outbox = readQueue()
            for (i in 0 until rows.length()) {
                val event = rows.getJSONObject(i)
                if (!AlertPolicy.isHazard(event.optString("type"), event.optString("state"))) continue
                val key = key(event)
                val old = previous.optJSONObject(key) ?: JSONObject().put("id", allocateId()).put("last", 0L).put("count", 0)
                val pendingConfirm = outbox.has(actionId(CONFIRM, event))
                if (AlertPolicy.shouldNotify(now, old.optLong("last"), pendingConfirm)) {
                    postHazard(event, old.getInt("id"), old.optInt("count") > 0)
                    old.put("last", now).put("count", old.optInt("count") + 1)
                }
                next.put(key, old)
            }
            for (key in previous.keys()) if (!next.has(key)) manager(this).cancel(previous.getJSONObject(key).getInt("id"))
            prefs.edit().putString("alerts", next.toString()).apply()
            pollHomeUpdates(since)
            status(if (pending > 0) "$pending response(s) queued; waiting for laptop" else
                "Connected. ${rows.length()} unconfirmed alert(s). " + prefs.getString("last_response", "Lock-screen monitoring is on."))
        } catch (_: Exception) {
            status("Laptop unreachable or monitoring API unavailable. Reconnecting; responses stay queued. Check Wi-Fi and update the laptop server.")
        }
    }

    private fun pollHomeUpdates(since: Long) {
        try {
            val notes = JSONArray(http("home/notifications?since=" + encode(Instant.ofEpochMilli(since).toString())))
            val seen = JSONArray(prefs.getString("home_seen", "[]") ?: "[]")
            val known = (0 until seen.length()).map { seen.getString(it) }.toMutableSet()
            val channel = channels(this, prefs.getBoolean("sound", true), prefs.getBoolean("vibrate", true))
            for (i in 0 until notes.length()) {
                val note = notes.getJSONObject(i)
                val key = (prefs.getString("address", "") ?: "") + ":" + note.getString("id")
                if (!known.add(key) || !running) continue
                val notice = builder(this, channel).setSmallIcon(R.drawable.notification_icon)
                    .setContentTitle(note.getString("title")).setContentText(note.getString("message"))
                    .setStyle(Notification.BigTextStyle().bigText(note.getString("message")))
                    .setContentIntent(openApp(this)).setAutoCancel(true).setVisibility(Notification.VISIBILITY_PUBLIC)
                    .setPriority(Notification.PRIORITY_HIGH).setCategory(Notification.CATEGORY_STATUS)
                if (Build.VERSION.SDK_INT < 26) notice.setDefaults((if (prefs.getBoolean("sound", true)) Notification.DEFAULT_SOUND else 0) or (if (prefs.getBoolean("vibrate", true)) Notification.DEFAULT_VIBRATE else 0))
                manager(this).notify(allocateId(), notice.build())
            }
            prefs.edit().putString("home_seen", JSONArray(known.toList().takeLast(500)).toString()).apply()
        } catch (_: Exception) { /* Existing hazard monitoring also works with older servers. */ }
    }

    private fun encode(value: String) = URLEncoder.encode(value, "UTF-8").replace("+", "%20")
    private fun allocateId(): Int {
        val id = prefs.getInt("next_id", 100) + 1
        prefs.edit().putInt("next_id", id).apply(); return id
    }

    private fun action(kind: String, title: String, event: JSONObject): Notification.Action {
        val intent = Intent(this, AlertMonitorService::class.java).setAction(kind)
            .setData(Uri.parse("safeplace://response/" + encode((prefs.getString("address", "") ?: "") + ":" + kind + ":" + key(event))))
            .putExtra("event", event.toString())
            .putExtra("address", prefs.getString("address", ""))
            .putExtra("token", prefs.getString("token", ""))
        val pending = PendingIntent.getService(this, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val builder = Notification.Action.Builder(null, title, pending)
        // Help/confirmation remain explicit user actions when the phone is locked.
        if (Build.VERSION.SDK_INT >= 31) builder.setAuthenticationRequired(true)
        return builder.build()
    }

    private fun postHazard(event: JSONObject, id: Int, reminder: Boolean) {
        if (!running) return
        val sound = prefs.getBoolean("sound", true); val vibrate = prefs.getBoolean("vibrate", true)
        val channel = channels(this, sound, vibrate)
        val prefix = if (event.optString("source") == "simulation") "SIMULATION - " else ""
        val type = if (event.optString("type") == "suspected_earthquake") "Strong shaking (origin unconfirmed)" else event.optString("type").replace('_', ' ')
        val text = "$type. ${if (reminder) "Missed/unconfirmed alert reminder." else "New alert."} Confirm review or request help from the laptop operator."
        val notification = builder(this, channel).setSmallIcon(R.drawable.notification_icon)
            .setContentTitle(prefix + if (reminder) "SafePlace missed alert" else "SafePlace hazard alert")
            .setContentText(text).setStyle(Notification.BigTextStyle().bigText(text))
            .setVisibility(Notification.VISIBILITY_PUBLIC).setCategory(Notification.CATEGORY_ALARM)
            .setPriority(Notification.PRIORITY_HIGH).setContentIntent(openApp(this))
            .setAutoCancel(false).setOnlyAlertOnce(false)
            .addAction(action(CONFIRM, "Confirm alert", event)).addAction(action(HELP, "Request help", event))
        if (Build.VERSION.SDK_INT < 26) notification.setDefaults((if (sound) Notification.DEFAULT_SOUND else 0) or (if (vibrate) Notification.DEFAULT_VIBRATE else 0))
        manager(this).notify(id, notification.build())
    }

    override fun onBind(intent: Intent?) = null
    override fun onDestroy() {
        running = false; worker.shutdownNow()
        wake?.let { if (it.isHeld) it.release() }; wifi?.let { if (it.isHeld) it.release() }
        val alerts = JSONObject(prefs.getString("alerts", "{}") ?: "{}")
        for (key in alerts.keys()) manager(this).cancel(alerts.getJSONObject(key).getInt("id"))
        stopForeground(STOP_FOREGROUND_REMOVE)
        super.onDestroy()
    }
}
