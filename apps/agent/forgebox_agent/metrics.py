import time
from datetime import UTC, datetime

import psutil
from pydantic import BaseModel


class MetricSnapshot(BaseModel):
    cpu_percent: float
    memory_total_bytes: int
    memory_used_bytes: int
    memory_percent: float
    disk_total_bytes: int
    disk_used_bytes: int
    disk_percent: float
    uptime_seconds: int | None = None
    collected_at: datetime


def _utc_now() -> datetime:
    return datetime.now(UTC)


def collect_metrics(disk_path: str) -> MetricSnapshot:
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(disk_path)

    return MetricSnapshot(
        cpu_percent=float(psutil.cpu_percent(interval=None)),
        memory_total_bytes=int(memory.total),
        memory_used_bytes=int(memory.used),
        memory_percent=float(memory.percent),
        disk_total_bytes=int(disk.total),
        disk_used_bytes=int(disk.used),
        disk_percent=float(disk.percent),
        uptime_seconds=max(0, int(time.time() - psutil.boot_time())),
        collected_at=_utc_now(),
    )
