package com.batterymonitor.app

import android.os.Bundle
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import com.batterymonitor.app.data.Preferences

class SettingsActivity : AppCompatActivity() {

    private lateinit var prefs: Preferences
    private lateinit var serverUrlInput: EditText
    private lateinit var apiKeyInput: EditText
    private lateinit var deviceNameInput: EditText
    private lateinit var intervalInput: EditText
    private lateinit var deviceIdText: TextView
    private lateinit var btnSave: Button

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_settings)

        prefs = Preferences(this)

        serverUrlInput = findViewById(R.id.serverUrlInput)
        apiKeyInput = findViewById(R.id.apiKeyInput)
        deviceNameInput = findViewById(R.id.deviceNameInput)
        intervalInput = findViewById(R.id.intervalInput)
        deviceIdText = findViewById(R.id.deviceIdText)
        btnSave = findViewById(R.id.btnSave)

        loadSettings()

        btnSave.setOnClickListener {
            saveSettings()
            finish()
        }
    }

    private fun loadSettings() {
        serverUrlInput.setText(prefs.serverUrl)
        apiKeyInput.setText(prefs.apiKey)
        deviceNameInput.setText(prefs.deviceName)
        intervalInput.setText(prefs.intervalMinutes.toString())
        deviceIdText.text = "Device ID: ${prefs.deviceId.take(8)}..."
    }

    private fun saveSettings() {
        prefs.serverUrl = serverUrlInput.text.toString().trim()
        prefs.apiKey = apiKeyInput.text.toString().trim()
        prefs.deviceName = deviceNameInput.text.toString().trim().ifBlank { android.os.Build.MODEL }
        val interval = intervalInput.text.toString().toIntOrNull() ?: 5
        prefs.intervalMinutes = interval
    }
}
