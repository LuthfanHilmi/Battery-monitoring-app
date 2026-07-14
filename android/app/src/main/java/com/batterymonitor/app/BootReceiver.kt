package com.batterymonitor.app

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import com.batterymonitor.app.data.Preferences

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == Intent.ACTION_BOOT_COMPLETED) {
            val prefs = Preferences(context)
            if (prefs.isConfigured) {
                val serviceIntent = Intent(context, BatteryService::class.java)
                context.startForegroundService(serviceIntent)
            }
        }
    }
}
