package com.batterymonitor.app

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import com.batterymonitor.app.data.ApiClient
import com.batterymonitor.app.data.Preferences
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

class BatteryService : Service() {

    private lateinit var prefs: Preferences
    private lateinit var apiClient: ApiClient
    private var scope: CoroutineScope? = null

    companion object {
        const val CHANNEL_ID = "battery_monitor_channel"
        const val NOTIFICATION_ID = 1001
        const val ACTION_STOP = "com.batterymonitor.app.STOP"

        fun isRunning(context: Context): Boolean {
            val manager = context.getSystemService(Context.ACTIVITY_SERVICE) as? android.app.ActivityManager
            return manager?.getRunningServices(Integer.MAX_VALUE)
                ?.any { it.service.className == BatteryService::class.java.name } == true
        }
    }

    override fun onCreate() {
        super.onCreate()
        prefs = Preferences(this)
        apiClient = ApiClient(prefs)
        createNotificationChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopSelf()
            return START_NOT_STICKY
        }

        try {
            val notification = createNotification("Memulai monitoring...")
            startForeground(NOTIFICATION_ID, notification)
        } catch (e: Exception) {
            stopSelf()
            return START_NOT_STICKY
        }

        scope = CoroutineScope(Dispatchers.Default + Job())

        scope?.launch {
            while (true) {
                sendReport()
                delay(prefs.intervalMinutes * 60 * 1000L)
            }
        }

        return START_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        scope?.cancel()
        scope = null
        super.onDestroy()
    }

    private suspend fun sendReport() {
        val batteryManager = getSystemService(BATTERY_SERVICE) as BatteryManager
        val level = batteryManager.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
        val temperature = getBatteryTemperature(batteryManager)
        val status = getBatteryStatus(batteryManager)

        val result = apiClient.sendBatteryReport(prefs.deviceId, level, temperature, status, prefs.deviceName)

        val notificationText = if (result.success) {
            "Terakhir: $level% | ${temperature ?: "?"}°C | $status"
        } else {
            "Gagal: ${result.error ?: "error"}"
        }

        val notification = createNotification(notificationText)
        val manager = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
        manager.notify(NOTIFICATION_ID, notification)
    }

    private fun getBatteryStatus(batteryManager: BatteryManager): String {
        val status = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            batteryManager.getIntProperty(BatteryManager.BATTERY_PROPERTY_STATUS)
        } else {
            @Suppress("DEPRECATION")
            val intent = registerReceiver(null, android.content.IntentFilter(Intent.ACTION_BATTERY_CHANGED))
            intent?.getIntExtra(BatteryManager.EXTRA_STATUS, -1) ?: -1
        }
        return when (status) {
            BatteryManager.BATTERY_STATUS_CHARGING -> "Charging"
            BatteryManager.BATTERY_STATUS_DISCHARGING -> "Discharging"
            BatteryManager.BATTERY_STATUS_FULL -> "Full"
            BatteryManager.BATTERY_STATUS_NOT_CHARGING -> "Not Charging"
            else -> "Unknown"
        }
    }

    private fun getBatteryTemperature(batteryManager: BatteryManager): Float? {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            val raw = batteryManager.getIntProperty(6) // BATTERY_PROPERTY_TEMPERATURE
            if (raw > 0) raw / 10f else null
        } else {
            @Suppress("DEPRECATION")
            val intent = registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
            val raw = intent?.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1) ?: -1
            if (raw > 0) raw / 10f else null
        }
    }

    private fun createNotificationChannel() {
        val channel = NotificationChannel(
            CHANNEL_ID,
            getString(R.string.channel_name),
            NotificationManager.IMPORTANCE_LOW,
        ).apply {
            description = getString(R.string.channel_desc)
        }
        val manager = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
        manager.createNotificationChannel(channel)
    }

    private fun createNotification(text: String): Notification {
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle(getString(R.string.service_running))
            .setContentText(text)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setOngoing(true)
            .setSilent(true)
            .build()
    }
}
