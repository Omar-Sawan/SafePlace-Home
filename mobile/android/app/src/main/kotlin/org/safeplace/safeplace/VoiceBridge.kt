package org.safeplace.safeplace

import android.Manifest
import android.app.Activity
import android.content.pm.PackageManager
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.util.Base64
import io.flutter.plugin.common.MethodChannel
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.Locale

/** Foreground push-to-talk only. PCM and WAV stay in memory; no recordings on disk. */
class VoiceBridge(private val activity: Activity, channel: MethodChannel) {
    private val handler = Handler(Looper.getMainLooper())
    private val audioManager = activity.getSystemService(AudioManager::class.java)
    private val preferences = activity.getSharedPreferences("safeplace_voice", Activity.MODE_PRIVATE)
    private var selectedInput = preferences.getString("input", "default") ?: "default"
    private var requestedInput: AudioDeviceInfo? = null
    @Volatile private var inputLevel = 0.0
    private var activeInput = "Not recording"
    private var routingChecks = 0
    private val routeCheck = object : Runnable {
        override fun run() {
            if (!recording) return
            val actual = recorder?.routedDevice
            if (actual != null) {
                activeInput = inputLabel(actual)
                if (requestedInput != null && actual.id != requestedInput?.id) {
                    failCapture("Android switched away from the selected microphone. Choose System default or another input and record again.")
                    return
                }
            } else if (requestedInput != null && ++routingChecks >= 10) {
                failCapture("Android could not verify the selected microphone. Choose System default or another input.")
                return
            }
            handler.postDelayed(this, 200)
        }
    }
    private var pending: MethodChannel.Result? = null
    private var recorder: AudioRecord? = null
    private var worker: Thread? = null
    @Volatile private var recording = false
    @Volatile private var captureError: String? = null
    private var pcm: ByteArray? = null
    private var ttsReady = false
    private val tts = TextToSpeech(activity) { code -> ttsReady = code == TextToSpeech.SUCCESS }
    private val timeout = Runnable { failCapture("20-second limit reached. Record a shorter request.") }
    init {
        channel.setMethodCallHandler { call, result ->
            try {
                when(call.method) {
                    "inputs" -> result.success(mapOf("selectedId" to selectedInput, "devices" to inputs().map {
                        mapOf("id" to it.id.toString(), "label" to inputLabel(it))
                    }))
                    "selectInput" -> {
                        require(!recording && pending == null) { "Stop recording before changing microphone" }
                        val id = call.argument<String>("id") ?: "default"
                        require(id == "default" || inputs().any { it.id.toString() == id }) { "Microphone disconnected. Refresh the inputs and choose an available device." }
                        selectedInput = id; preferences.edit().putString("input", id).apply()
                        result.success(true)
                    }
                    "inputStatus" -> result.success(mapOf("recording" to recording, "activeInput" to activeInput,
                        "level" to inputLevel, "error" to captureError))
                    "start" -> {
                        require(pending == null && recorder == null) { "A recording is already active" }
                        val input = call.argument<String>("inputId") ?: selectedInput
                        require(input == "default" || inputs().any { it.id.toString() == input }) { "Selected microphone is unavailable. Refresh inputs or choose System default." }
                        selectedInput = input
                        tts.stop(); pcm = null
                        if(activity.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                            pending = result
                            activity.requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), 7319)
                        } else { startCapture(); result.success(true) }
                    }
                    "stop" -> {
                        finishCapture()
                        val data = pcm ?: throw IllegalStateException("No recording. Tap Record again.")
                        pcm = null
                        require(data.size >= 8000) { "Recording too short. Speak for at least a second." }
                        result.success(Base64.encodeToString(wav(data), Base64.NO_WRAP))
                    }
                    "cancel" -> { cancel(); result.success(true) }
                    "speak" -> {
                        require(ttsReady) { "Offline voice is not ready" }
                        require(!recording) { "Stop recording before reading a reply" }
                        val text = call.argument<String>("text") ?: ""
                        require(text.length <= 4000) { "Reply too long to read aloud" }
                        val language = if(Regex("[\\u0600-\\u06ff]").containsMatchIn(text)) "ar" else "en"
                        val voice = tts.voices?.firstOrNull { !it.isNetworkConnectionRequired && it.locale.language == language }
                            ?: throw IllegalStateException("No installed offline voice for this language. Read the text instead.")
                        tts.voice = voice
                        require(tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "safeplace-reply") == TextToSpeech.SUCCESS) { "Offline speech unavailable" }
                        result.success(true)
                    }
                    "stopSpeech" -> { tts.stop(); result.success(true) }
                    else -> result.notImplemented()
                }
            } catch(e: Exception) { result.error("VOICE", e.message ?: "Microphone unavailable", null) }
        }
    }
    fun permission(code: Int, grants: IntArray): Boolean {
        if(code != 7319) return false
        val result = pending; pending = null
        if(result != null) {
            try {
                require(grants.isNotEmpty() && grants[0] == PackageManager.PERMISSION_GRANTED) { "Microphone permission denied. Allow it in Android app settings to use voice." }
                startCapture(); result.success(true)
            } catch(e: Exception) { result.error("VOICE", e.message, null) }
        }
        return true
    }
    private fun inputs(): List<AudioDeviceInfo> = audioManager.getDevices(AudioManager.GET_DEVICES_INPUTS).filter {
        it.isSource && it.type in listOf(AudioDeviceInfo.TYPE_BUILTIN_MIC, AudioDeviceInfo.TYPE_WIRED_HEADSET,
            AudioDeviceInfo.TYPE_USB_DEVICE, AudioDeviceInfo.TYPE_USB_HEADSET, AudioDeviceInfo.TYPE_USB_ACCESSORY,
            AudioDeviceInfo.TYPE_BLUETOOTH_SCO, AudioDeviceInfo.TYPE_BLE_HEADSET)
    }.toList()
    private fun inputLabel(device: AudioDeviceInfo): String {
        val kind = when(device.type) {
            AudioDeviceInfo.TYPE_BUILTIN_MIC -> "Phone microphone"
            AudioDeviceInfo.TYPE_WIRED_HEADSET -> "Wired headset"
            AudioDeviceInfo.TYPE_USB_DEVICE, AudioDeviceInfo.TYPE_USB_HEADSET, AudioDeviceInfo.TYPE_USB_ACCESSORY -> "USB microphone"
            AudioDeviceInfo.TYPE_BLUETOOTH_SCO, AudioDeviceInfo.TYPE_BLE_HEADSET -> "Bluetooth headset"
            else -> "Microphone"
        }
        return "$kind · ${device.productName} (#${device.id})"
    }
    private fun failCapture(message: String) {
        captureError = message
        try { finishCapture() } catch (_: Exception) { }
        pcm = null
    }
    private fun startCapture() {
        captureError = null; inputLevel = 0.0; activeInput = "Waiting for Android input route"; routingChecks = 0
        requestedInput = if(selectedInput == "default") null else {
            inputs().firstOrNull { it.id.toString() == selectedInput }
                ?: throw IllegalStateException("Selected microphone is unavailable. Refresh inputs or choose System default.")
        }
        val minimum = AudioRecord.getMinBufferSize(16000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        require(minimum > 0) { "16 kHz microphone capture is unavailable" }
        val audio = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION,16000,AudioFormat.CHANNEL_IN_MONO,AudioFormat.ENCODING_PCM_16BIT,maxOf(minimum,4096))
        if(audio.state != AudioRecord.STATE_INITIALIZED) { audio.release(); error("Microphone initialization failed") }
        try {
            require(audio.setPreferredDevice(requestedInput)) { "Android rejected this microphone. Choose another input." }
            audio.startRecording()
            require(audio.recordingState == AudioRecord.RECORDSTATE_RECORDING) { "Microphone did not start" }
        } catch(e: Exception) { audio.release(); throw e }
        recorder = audio; recording = true
        worker = Thread {
            val output = ByteArrayOutputStream(); val buffer = ByteArray(4096)
            try {
                while(recording && output.size() < 640000) {
                    val n = audio.read(buffer,0,minOf(buffer.size,640000-output.size()))
                    if(n > 0) {
                        output.write(buffer,0,n)
                        var energy = 0.0
                        for(i in 0 until n - 1 step 2) {
                            val sample = (((buffer[i + 1].toInt() shl 8) or (buffer[i].toInt() and 255)).toShort()).toDouble() / 32768.0
                            energy += sample * sample
                        }
                        inputLevel = kotlin.math.sqrt(energy / maxOf(1, n / 2))
                    } else if(recording) { captureError = "Microphone stopped unexpectedly"; break }
                }
            } catch(e: Exception) { if(recording) captureError = "Microphone capture failed" }
            finally { pcm = output.toByteArray() }
        }.also { it.name = "SafePlaceVoice"; it.start() }
        handler.post(routeCheck)
        handler.postDelayed(timeout,20000)
    }
    private fun finishCapture() {
        handler.removeCallbacks(timeout); handler.removeCallbacks(routeCheck)
        if(recording && requestedInput != null && recorder?.routedDevice?.id != requestedInput?.id) {
            captureError = captureError ?: "Selected microphone route was not verified. No audio was submitted."
        }
        recording = false; inputLevel = 0.0
        val audio = recorder; recorder = null
        if(audio != null) {
            try { audio.stop() } catch(_: Exception) {}
            worker?.join(1500); worker = null; audio.release()
        }
        if(captureError != null) { pcm = null; error(captureError!!) }
    }
    fun cancel() {
        pending?.error("VOICE", "Recording cancelled", null); pending = null
        try { finishCapture() } catch(_: Exception) {}; pcm = null
    }
    fun background() { cancel(); tts.stop() }
    fun close() { background(); pending?.error("VOICE","Recording cancelled",null); pending = null; tts.shutdown() }
    private fun wav(data: ByteArray): ByteArray {
        val header = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN)
        header.put("RIFF".toByteArray()); header.putInt(36+data.size); header.put("WAVEfmt ".toByteArray())
        header.putInt(16); header.putShort(1); header.putShort(1); header.putInt(16000); header.putInt(32000)
        header.putShort(2); header.putShort(16); header.put("data".toByteArray()); header.putInt(data.size)
        return header.array()+data
    }
}
