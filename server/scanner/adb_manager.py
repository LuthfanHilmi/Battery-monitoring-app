import asyncio
import subprocess
import logging

logger = logging.getLogger(__name__)


class ADBManager:
    def __init__(self, config):
        self.default_port = config["adb"]["default_port"]
        self.connect_timeout = config["adb"]["connect_timeout"]

    async def _run_adb(self, *args):
        cmd = ["adb"] + list(args)
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)
            return stdout.decode().strip(), stderr.decode().strip()
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return "", "Timeout"

    async def connect(self, ip, port=None):
        port = port or self.default_port
        out, err = await self._run_adb("connect", f"{ip}:{port}")
        if err and "error" in err.lower():
            logger.warning(f"ADB connect error to {ip}:{port}: {err}")
            return False
        return "connected" in out.lower()

    async def disconnect(self, ip, port=None):
        port = port or self.default_port
        await self._run_adb("disconnect", f"{ip}:{port}")

    async def get_android_id(self, ip, port=None):
        port = port or self.default_port
        serial = f"{ip}:{port}"
        out, err = await self._run_adb("-s", serial, "shell", "settings", "get", "secure", "android_id")
        if err:
            return None
        return out.strip()

    async def get_battery_info(self, ip, port=None, auto_reconnect=True):
        port = port or self.default_port
        serial = f"{ip}:{port}"

        out, err = await self._run_adb("-s", serial, "shell", "dumpsys", "battery")

        is_offline = (
            "error" in err.lower()
            or "offline" in out.lower()
            or "not found" in err.lower()
            or "device 'null'" in err.lower()
        )

        if is_offline:
            if auto_reconnect:
                logger.info(f"Reconnecting to {serial}")
                await self.connect(ip, port)
                out, err = await self._run_adb("-s", serial, "shell", "dumpsys", "battery")
            else:
                return None

        if not out:
            return None

        level = None
        temperature = None
        status = None

        for line in out.split("\n"):
            line = line.strip()
            if line.startswith("level:"):
                try:
                    level = int(line.split()[1])
                except (IndexError, ValueError):
                    pass
            elif line.startswith("temperature:"):
                try:
                    temp_raw = int(line.split()[1])
                    temperature = temp_raw / 10.0
                except (IndexError, ValueError):
                    pass
            elif line.startswith("status:"):
                try:
                    status_code = int(line.split()[1])
                    status_map = {
                        1: "Unknown",
                        2: "Charging",
                        3: "Discharging",
                        4: "Not Charging",
                        5: "Full",
                    }
                    status = status_map.get(status_code, "Unknown")
                except (IndexError, ValueError):
                    pass

        if level is None:
            return None

        return {"level": level, "temperature": temperature, "status": status}
