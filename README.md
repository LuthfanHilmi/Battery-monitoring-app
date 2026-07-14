# Battery Monitor

Monitoring baterai HP via Android App (HTTP) + ADB (legacy) + Telegram Bot.

## Struktur

```
battery-monitor/
├── server/          # Backend Python (FastAPI + Telegram Bot + ADB)
├── android/         # Android App (Kotlin)
├── data/            # SQLite database (runtime, gitignored)
├── docker-compose.yml
└── README.md
```

## Quick Start

### 1. Backend

```bash
# Edit config
nano server/config.yaml       # isi token Telegram, API key, user ID, subnet

# Deploy
docker compose build
docker compose up -d
```

### 2. Android App

Buka `android/` di Android Studio, build APK, install ke HP.

Setting di app:
- **URL Server**: `http://<ip-server>:8000`
- **API Key**: sama dengan di `server/config.yaml`

### 3. Register ADB (opsional)

```bash
# Colok USB sekali, lalu:
adb tcpip 5555
adb connect <ip>:5555

# Di Telegram: /register <ip> <nama>
```

## Telegram Commands

| Command | Fungsi |
|---------|--------|
| `/status` | Battery semua device |
| `/status <nama>` | Device tertentu |
| `/history <nama>` | Summary 24 jam |
| `/devices` | List semua device |
| `/rename <lama> <baru>` | Ganti nama device |
| `/remove <nama>` | Hapus device |
