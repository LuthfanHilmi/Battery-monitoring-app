import logging
from datetime import datetime, timedelta

import aiosqlite
from telegram import Update
from telegram.ext import CommandHandler, MessageHandler, filters, ContextTypes

from .auth import check_auth

logger = logging.getLogger(__name__)


class Handlers:
    def __init__(self, storage, adb_manager, config):
        self.storage = storage
        self.adb = adb_manager
        self.config = config
        self.allowed_ids = set(config["telegram"]["allowed_user_ids"])

    def _auth(self, update):
        return check_auth(update, self.allowed_ids)

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self._auth(update):
            await update.message.reply_text("⛔ Unauthorized")
            return
        text = (
            "🔋 *Battery Monitor Bot*\n\n"
            "Commands:\n"
            "/status - Battery semua device\n"
            "/status <nama> - Device tertentu\n"
            "/history <nama> - Summary 24 jam\n"
            "/register <ip> <nama> - Daftarkan device ADB baru\n"
            "/devices - List semua device terdaftar\n"
            "/remove <nama> - Hapus device\n"
            "/rename <nama_lama> <nama_baru> - Ganti nama device\n"
        )
        await update.message.reply_text(text, parse_mode="Markdown")

    async def status(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self._auth(update):
            await update.message.reply_text("⛔ Unauthorized")
            return

        args = context.args
        now = datetime.utcnow()

        if args:
            name = " ".join(args)
            device = await self.storage.get_device_by_name(name)
            if not device:
                await update.message.reply_text(f"❌ Device '{name}' tidak ditemukan")
                return

            text = await self._get_device_status(device, now)
            await update.message.reply_text(text, parse_mode="Markdown")
        else:
            devices = await self.storage.get_latest_logs_for_all_devices()
            if not devices:
                await update.message.reply_text(
                    "📭 Belum ada device terdaftar.\n"
                    "Untuk ADB: /register <ip> <nama>\n"
                    "Untuk App: install Android app di HP"
                )
                return

            lines = ["🔋 *Battery Status*\n"]
            for d in devices:
                if d["device_type"] == "adb":
                    info = await self.adb.get_battery_info(
                        d["ip_address"], d["port"]
                    )
                    if info:
                        await self.storage.update_device_last_seen(d["id"], now.isoformat())
                        await self.storage.insert_battery_log(
                            d["id"], info["level"], info["temperature"], info["status"]
                        )
                        lines.append(self._format_status(d["name"], info))
                    else:
                        lines.append(f"📱 *{d['name']}*: ⚠️ Unreachable")
                else:
                    latest = await self._get_latest_app_log(d["id"])
                    if latest:
                        offline = now - timedelta(minutes=10) > datetime.fromisoformat(latest["recorded_at"])
                        icon = " 🔴" if offline else ""
                        lines.append(
                            f"📱 *{d['name']}*: {latest['level']}% ({latest['status']})  {latest['temperature']}°C{icon}"
                        )
                    else:
                        lines.append(f"📱 *{d['name']}*: ⏳ Menunggu data pertama...")

            await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

    async def _get_device_status(self, device, now):
        if device["device_type"] == "adb":
            info = await self.adb.get_battery_info(device["ip_address"], device["port"])
            if not info:
                return f"📱 *{device['name']}*\n⚠️ Device unreachable"
            await self.storage.update_device_last_seen(device["id"], now.isoformat())
            await self.storage.insert_battery_log(
                device["id"], info["level"], info["temperature"], info["status"]
            )
            return self._format_status(device["name"], info)
        else:
            latest = await self._get_latest_app_log(device["id"])
            if not latest:
                return f"📱 *{device['name']}*\n⏳ Belum ada data"
            offline = now - timedelta(minutes=10) > datetime.fromisoformat(latest["recorded_at"])
            status = f"📱 *{device['name']}*: {latest['level']}% ({latest['status']})  {latest['temperature']}°C"
            if offline:
                status += "\n⚠️ *Offline* (last seen >10 menit lalu)"
            return status

    async def _get_latest_app_log(self, device_pk):
        summary = await self.storage.get_history_summary(device_pk, hours=1)
        if not summary or summary["total_readings"] == 0:
            return None
        since = (datetime.utcnow() - timedelta(hours=1)).isoformat()
        async with aiosqlite.connect(self.storage.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT level, temperature, status, recorded_at FROM battery_logs WHERE device_id=? AND recorded_at>=? ORDER BY recorded_at DESC LIMIT 1",
                (device_pk, since),
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    def _format_status(self, name, info):
        level = info["level"]
        status = info["status"]
        temp = info["temperature"]

        if level <= 20:
            icon = "🪫"
        elif level <= 50:
            icon = "🔋"
        else:
            icon = "🔋"

        if status == "Charging":
            status_icon = "⚡"
        elif status == "Full":
            status_icon = "✅"
        elif status == "Discharging":
            status_icon = "📉"
        else:
            status_icon = "❓"

        temp_str = f"{temp}°C" if temp is not None else "N/A"
        return f"📱 *{name}*: {icon} {level}% ({status}) {status_icon}  {temp_str}"

    async def history(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self._auth(update):
            await update.message.reply_text("⛔ Unauthorized")
            return

        if not context.args:
            await update.message.reply_text("Gunakan: /history <nama>")
            return

        name = " ".join(context.args)
        device = await self.storage.get_device_by_name(name)
        if not device:
            await update.message.reply_text(f"❌ Device '{name}' tidak ditemukan")
            return

        summary = await self.storage.get_history_summary(device["id"], hours=24)
        if not summary or summary["total_readings"] == 0:
            await update.message.reply_text(
                f"📱 *{name}*\nBelum ada data historis", parse_mode="Markdown"
            )
            return

        text = (
            f"📊 *History {name} (24h)*\n\n"
            f"Jumlah data: {summary['total_readings']}x\n"
            f"Baterai: {summary['min_level']}% / {summary['avg_level']}% / {summary['max_level']}% (min / avg / max)\n"
            f"Suhu: {summary['min_temp']}°C / {summary['avg_temp']}°C / {summary['max_temp']}°C"
        )
        await update.message.reply_text(text, parse_mode="Markdown")

    async def register(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self._auth(update):
            await update.message.reply_text("⛔ Unauthorized")
            return

        args = context.args
        if len(args) < 1:
            await update.message.reply_text(
                "Gunakan: /register <ip> <nama>\n"
                "Contoh: /register 192.168.1.100 hp_kantor\n\n"
                "Nama opsional, akan digenerate otomatis jika tidak diberikan."
            )
            return

        ip = args[0]
        name = " ".join(args[1:]) if len(args) > 1 else None

        connected = await self.adb.connect(ip)
        if not connected:
            await update.message.reply_text(
                f"❌ Gagal connect ke {ip}:5555.\n"
                "Pastikan:\n"
                "1. USB debugging sudah diaktifkan via USB sekali\n"
                "2. `adb tcpip 5555` sudah dijalankan\n"
                "3. HP dalam jaringan yang sama"
            )
            return

        device_id = await self.adb.get_android_id(ip)
        if not device_id:
            await self.adb.disconnect(ip)
            await update.message.reply_text("❌ Gagal mendapatkan Android ID")
            return

        if not name:
            existing_count = len(await self.storage.get_all_devices())
            name = f"device-{existing_count + 1}"

        existing = await self.storage.get_device_by_name(name)
        if existing:
            await self.adb.disconnect(ip)
            await update.message.reply_text(f"❌ Nama '{name}' sudah terdaftar")
            return

        existing_dev = await self.storage.get_device_by_device_id(device_id)
        if existing_dev:
            old_name = existing_dev["name"]
            await self.storage.update_device_ip(device_id, ip)
            await update.message.reply_text(
                f"✅ IP *{old_name}* diperbarui ke {ip}", parse_mode="Markdown"
            )
            return

        await self.storage.add_device(device_id, name, ip)
        await update.message.reply_text(
            f"✅ *{name}* ({ip}) berhasil didaftarkan!\n"
            f"Device ID: `{device_id[:8]}...`",
            parse_mode="Markdown",
        )

    async def devices(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self._auth(update):
            await update.message.reply_text("⛔ Unauthorized")
            return

        devices = await self.storage.get_all_devices()
        if not devices:
            await update.message.reply_text("📭 Belum ada device terdaftar")
            return

        lines = ["📱 *Registered Devices*\n"]
        for d in devices:
            last_seen = d["last_seen"] or "Never"
            device_type = "📶 App" if d["device_type"] == "app" else "🔌 ADB"
            addr = d["ip_address"] or "-"
            lines.append(
                f"🟢 *{d['name']}* ({device_type})\n"
                f"   Addr: `{addr}` | Last seen: {last_seen[:19]}"
            )

        await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

    async def remove(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self._auth(update):
            await update.message.reply_text("⛔ Unauthorized")
            return

        if not context.args:
            await update.message.reply_text("Gunakan: /remove <nama>")
            return

        name = " ".join(context.args)
        device = await self.storage.get_device_by_name(name)
        if not device:
            await update.message.reply_text(f"❌ Device '{name}' tidak ditemukan")
            return

        if device["ip_address"]:
            await self.adb.disconnect(device["ip_address"], device["port"])
        await self.storage.remove_device_by_name(name)
        await update.message.reply_text(f"🗑️ *{name}* berhasil dihapus", parse_mode="Markdown")

    async def rename(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self._auth(update):
            await update.message.reply_text("⛔ Unauthorized")
            return

        args = context.args
        if len(args) < 2:
            await update.message.reply_text("Gunakan: /rename <nama_lama> <nama_baru>")
            return

        old_name = args[0]
        new_name = " ".join(args[1:])

        device = await self.storage.get_device_by_name(old_name)
        if not device:
            await update.message.reply_text(f"❌ Device '{old_name}' tidak ditemukan")
            return

        existing = await self.storage.get_device_by_name(new_name)
        if existing:
            await update.message.reply_text(f"❌ Nama '{new_name}' sudah terdaftar")
            return

        await self.storage.update_device_name(device["id"], new_name)
        await update.message.reply_text(
            f"✏️ *{old_name}* → *{new_name}*", parse_mode="Markdown"
        )

    async def unknown_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self._auth(update):
            return
        await update.message.reply_text(
            "❓ Command tidak dikenal. Ketik /start untuk bantuan."
        )

    def get_handlers(self):
        return [
            CommandHandler("start", self.start),
            CommandHandler("status", self.status),
            CommandHandler("history", self.history),
            CommandHandler("register", self.register),
            CommandHandler("devices", self.devices),
            CommandHandler("remove", self.remove),
            CommandHandler("rename", self.rename),
            MessageHandler(filters.COMMAND, self.unknown_command),
        ]
