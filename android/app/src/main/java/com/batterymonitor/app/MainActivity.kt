package com.batterymonitor.app

import android.content.Intent
import android.os.BatteryManager
import android.os.Bundle
import android.widget.Button
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import com.batterymonitor.app.data.Preferences

class MainActivity : AppCompatActivity() {

    private lateinit var prefs: Preferences
    private lateinit var statusText: TextView
    private lateinit var batteryText: TextView
    private lateinit var lastSentText: TextView
    private lateinit var btnStart: Button
    private lateinit var btnSettings: Button

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        prefs = Preferences(this)

        statusText = findViewById(R.id.statusText)
        batteryText = findViewById(R.id.batteryText)
        lastSentText = findViewById(R.id.lastSentText)
        btnStart = findViewById(R.id.btnStart)
        btnSettings = findViewById(R.id.btnSettings)

        btnStart.setOnClickListener {
            if (BatteryService.isRunning(this)) {
                stopService(Intent(this, BatteryService::class.java))
            } else {
                if (!prefs.isConfigured) {
                    startActivity(Intent(this, SettingsActivity::class.java))
                    return@setOnClickListener
                }
                startForegroundService(Intent(this, BatteryService::class.java))
            }
            updateUi()
        }

        btnSettings.setOnClickListener {
            startActivity(Intent(this, SettingsActivity::class.java))
        }
    }

    override fun onResume() {
        super.onResume()
        updateUi()
        updateBattery()
    }

    private fun updateUi() {
        val running = BatteryService.isRunning(this)
        statusText.text = if (running) "Status: 🟢 Aktif" else "Status: 🔴 Tidak Aktif"
        btnStart.text = if (running) "Hentikan Monitoring" else "Mulai Monitoring"
        btnStart.isEnabled = !running || prefs.isConfigured
    }

    private fun updateBattery() {
        val manager = getSystemService(BATTERY_SERVICE) as BatteryManager
        val level = manager.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
        batteryText.text = "Baterai: $level%"
    }
}
