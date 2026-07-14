import aiosqlite
from datetime import datetime, timedelta


class Storage:
    def __init__(self, db_path):
        self.db_path = db_path

    async def init_db(self):
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            await db.execute("PRAGMA journal_mode=WAL")

            # Create fresh if first run
            await db.execute("""
                CREATE TABLE IF NOT EXISTS devices (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id   TEXT UNIQUE NOT NULL,
                    name        TEXT UNIQUE NOT NULL,
                    device_type TEXT DEFAULT 'adb',
                    api_token   TEXT,
                    ip_address  TEXT,
                    port        INTEGER DEFAULT 5555,
                    last_seen   TIMESTAMP,
                    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS battery_logs (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id   INTEGER REFERENCES devices(id),
                    level       INTEGER,
                    temperature REAL,
                    status      TEXT,
                    recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_battery_logs_device_time
                ON battery_logs(device_id, recorded_at)
            """)
            await db.commit()

    async def add_device(self, device_id, name, ip, port=5555):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT OR REPLACE INTO devices (device_id, name, device_type, ip_address, port, last_seen) VALUES (?, ?, 'adb', ?, ?, ?)",
                (device_id, name, ip, port, datetime.utcnow().isoformat()),
            )
            await db.commit()

    async def add_app_device(self, device_id, name, api_token=None):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT OR REPLACE INTO devices (device_id, name, device_type, api_token, ip_address, last_seen) VALUES (?, ?, 'app', ?, NULL, ?)",
                (device_id, name, api_token, datetime.utcnow().isoformat()),
            )
            await db.commit()

    async def update_device_ip(self, device_id, new_ip, port=5555):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE devices SET ip_address=?, port=?, last_seen=? WHERE device_id=?",
                (new_ip, port, datetime.utcnow().isoformat(), device_id),
            )
            await db.commit()

    async def update_device_last_seen(self, device_pk, timestamp=None):
        ts = timestamp or datetime.utcnow().isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE devices SET last_seen=? WHERE id=?", (ts, device_pk)
            )
            await db.commit()

    async def update_device_name(self, device_pk, name):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE devices SET name=? WHERE id=?", (name, device_pk)
            )
            await db.commit()

    async def get_all_devices(self):
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM devices")
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_device_by_name(self, name):
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM devices WHERE name=?", (name,))
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_device_by_device_id(self, device_id):
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM devices WHERE device_id=?", (device_id,)
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def insert_battery_log(self, device_pk, level, temperature, status):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT INTO battery_logs (device_id, level, temperature, status) VALUES (?, ?, ?, ?)",
                (device_pk, level, temperature, status),
            )
            await db.commit()

    async def get_history_summary(self, device_pk, hours=24):
        since = (datetime.utcnow() - timedelta(hours=hours)).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT
                    COUNT(*) as total_readings,
                    MIN(level) as min_level,
                    MAX(level) as max_level,
                    ROUND(AVG(level), 1) as avg_level,
                    MIN(temperature) as min_temp,
                    MAX(temperature) as max_temp,
                    ROUND(AVG(temperature), 1) as avg_temp
                FROM battery_logs
                WHERE device_id=? AND recorded_at>=?
                """,
                (device_pk, since),
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_latest_logs_for_all_devices(self):
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT d.id, d.name, d.device_type, d.ip_address, d.device_id, d.last_seen,
                       bl.level, bl.temperature, bl.status, bl.recorded_at
                FROM devices d
                LEFT JOIN battery_logs bl ON bl.id = (
                    SELECT id FROM battery_logs
                    WHERE device_id = d.id
                    ORDER BY recorded_at DESC LIMIT 1
                )
            """)
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def cleanup_old_logs(self, days=30):
        since = (datetime.utcnow() - timedelta(days=days)).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM battery_logs WHERE recorded_at<?", (since,)
            )
            await db.commit()
            return cursor.rowcount

    async def cleanup_offline_devices(self, days=7):
        since = (datetime.utcnow() - timedelta(days=days)).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM devices WHERE last_seen<?", (since,)
            )
            await db.commit()
            deleted = cursor.rowcount
            if deleted:
                await db.execute("""
                    DELETE FROM battery_logs WHERE device_id NOT IN (
                        SELECT id FROM devices
                    )
                """)
                await db.commit()
            return deleted

    async def remove_device_by_name(self, name):
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT id FROM devices WHERE name=?", (name,))
            row = await cursor.fetchone()
            if row:
                device_pk = row[0]
                await db.execute(
                    "DELETE FROM battery_logs WHERE device_id=?", (device_pk,)
                )
                await db.execute("DELETE FROM devices WHERE id=?", (device_pk,))
                await db.commit()
                return True
            return False
