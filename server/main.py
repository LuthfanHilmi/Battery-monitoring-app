import asyncio
import logging
import signal
from datetime import datetime
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
import uvicorn

from config import load_config
from db.storage import Storage
from scanner.adb_manager import ADBManager
from scanner.subnet_scanner import SubnetScanner
from telegram_bot.bot import setup_bot
from api_server import app as fastapi_app

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def poll_devices(storage: Storage, adb: ADBManager):
    devices = await storage.get_all_devices()
    now = datetime.utcnow().isoformat()
    for d in devices:
        if d["device_type"] != "adb":
            continue
        try:
            info = await adb.get_battery_info(d["ip_address"], d["port"])
            if info:
                await storage.update_device_last_seen(d["id"], now)
                await storage.insert_battery_log(
                    d["id"], info["level"], info["temperature"], info["status"]
                )
        except Exception as e:
            logger.warning(
                f"Polling failed for {d['name']} ({d['ip_address']}): {e}"
            )


async def cleanup_task(storage: Storage, config: dict):
    db_cfg = config["database"]
    deleted_logs = await storage.cleanup_old_logs(db_cfg["cleanup_days"])
    deleted_devices = await storage.cleanup_offline_devices(
        db_cfg.get("device_offline_days", 7)
    )
    if deleted_logs or deleted_devices:
        logger.info(
            f"Cleanup: removed {deleted_logs} old logs, {deleted_devices} offline devices"
        )


class NoSignalServer(uvicorn.Server):
    def install_signal_handlers(self):
        pass


async def main():
    config = load_config()

    db_path = Path(config["database"]["path"])
    db_path.parent.mkdir(parents=True, exist_ok=True)

    storage = Storage(str(db_path))
    await storage.init_db()

    fastapi_app.state.storage = storage
    fastapi_app.state.api_key = config["api"]["api_key"]

    adb = ADBManager(config)
    subnet_scanner = SubnetScanner(config, adb, storage)

    scheduler = AsyncIOScheduler()

    scheduler.add_job(
        poll_devices,
        "interval",
        minutes=config["adb"]["polling_interval_minutes"],
        args=[storage, adb],
        id="poll_devices",
    )

    scheduler.add_job(
        subnet_scanner.scan,
        "interval",
        minutes=config["adb"]["subnet_scan_interval_minutes"],
        id="scan_subnet",
    )

    scheduler.add_job(
        cleanup_task,
        "cron",
        hour=3,
        minute=0,
        args=[storage, config],
        id="cleanup",
    )

    scheduler.start()

    devices = await storage.get_all_devices()
    for d in devices:
        if d["device_type"] == "adb" and d["ip_address"]:
            try:
                await adb.connect(d["ip_address"], d["port"])
                logger.info(f"Connected to {d['name']} ({d['ip_address']})")
            except Exception as e:
                logger.warning(f"Failed to connect to {d['name']}: {e}")

    app = setup_bot(config, storage, adb)

    api_config = uvicorn.Config(
        fastapi_app,
        host=config["api"]["host"],
        port=config["api"]["port"],
        log_level="info",
    )
    api_server = NoSignalServer(api_config)
    api_task = asyncio.create_task(api_server.serve())

    stop_event = asyncio.Event()

    def shutdown(sig):
        logger.info(f"Received signal {sig.name}, shutting down...")
        stop_event.set()
        api_server.should_exit = True

    loop = asyncio.get_event_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, lambda s=sig: shutdown(s))

    await app.initialize()
    await app.updater.start_polling(allowed_updates=["message"])
    await app.start()

    logger.info("Battery Monitor started")

    try:
        await stop_event.wait()
    finally:
        scheduler.shutdown(wait=False)
        api_task.cancel()
        try:
            await api_task
        except asyncio.CancelledError:
            pass
        await app.updater.stop()
        await app.stop()
        await app.shutdown()
        logger.info("Battery Monitor stopped")


if __name__ == "__main__":
    asyncio.run(main())
