import logging
from typing import Optional

from fastapi import FastAPI, HTTPException, Header

from pydantic import BaseModel

logger = logging.getLogger(__name__)

app = FastAPI(title="Battery Monitor API")


class BatteryReport(BaseModel):
    device_id: str
    level: int
    temperature: Optional[float] = None
    status: str = "Unknown"
    name: Optional[str] = None
    model: Optional[str] = None


@app.on_event("startup")
async def startup():
    pass


@app.post("/api/report")
async def report_battery(
    data: BatteryReport,
    authorization: str = Header(None),
):
    storage = app.state.storage
    api_key = app.state.api_key

    if api_key and (not authorization or authorization != f"Bearer {api_key}"):
        raise HTTPException(status_code=401, detail="Invalid API key")

    device = await storage.get_device_by_device_id(data.device_id)
    if not device:
        name = data.name or data.model or f"device-{data.device_id[:8]}"
        device = await storage.add_app_device(
            device_id=data.device_id,
            name=name,
            api_token=api_key,
        )
        logger.info(f"Auto-registered new device: {name} ({data.device_id[:8]}...)")
    else:
        if data.name and data.name != device["name"]:
            await storage.update_device_name(device["id"], data.name)

    await storage.update_device_last_seen(device["id"])
    await storage.insert_battery_log(
        device["id"], data.level, data.temperature, data.status
    )

    return {"status": "ok", "device_name": device["name"]}


@app.get("/api/health")
async def health():
    storage = getattr(app.state, "storage", None)
    db_ok = storage is not None
    return {"status": "ok", "database": db_ok}
