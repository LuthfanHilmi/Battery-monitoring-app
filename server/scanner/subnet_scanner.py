import asyncio
import ipaddress
import logging

logger = logging.getLogger(__name__)


class SubnetScanner:
    def __init__(self, config, adb_manager, storage):
        self.subnet = config["adb"]["subnet"]
        self.port = config["adb"]["default_port"]
        self.connect_timeout = config["adb"]["connect_timeout"]
        self.adb = adb_manager
        self.storage = storage

    async def scan(self):
        logger.info(f"Scanning subnet {self.subnet} ...")
        network = ipaddress.ip_network(self.subnet, strict=False)
        sem = asyncio.Semaphore(50)

        async def check(ip):
            async with sem:
                return await self._check_host(str(ip))

        tasks = [check(ip) for ip in network.hosts()]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        found = []
        for r in results:
            if isinstance(r, tuple) and r[0] is not None:
                found.append(r)

        for device_id, ip in found:
            device = await self.storage.get_device_by_device_id(device_id)
            if device:
                if device["ip_address"] != ip:
                    old_ip = device["ip_address"]
                    await self.storage.update_device_ip(device_id, ip)
                    await self.adb.disconnect(old_ip)
                    logger.info(
                        f"IP updated for {device['name']}: {old_ip} -> {ip}"
                    )
            else:
                logger.info(
                    f"Unknown device at {ip} (android_id: {android_id[:8]}...)"
                )

        logger.info(f"Subnet scan done. Found {len(found)} ADB devices.")
        return found

    async def _check_host(self, ip):
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(ip, self.port), timeout=2
            )
            writer.close()
            await writer.wait_closed()

            connected = await self.adb.connect(ip, self.port)
            if connected:
                android_id = await self.adb.get_android_id(ip, self.port)
                if android_id:
                    return (android_id, ip)
        except (asyncio.TimeoutError, ConnectionRefusedError, OSError):
            pass
        except Exception as e:
            logger.debug(f"Error scanning {ip}: {e}")
        return (None, None)
