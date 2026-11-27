import os
import time
from dataclasses import dataclass
from datetime import UTC, datetime

import psutil


@dataclass(frozen=True)
class LocalMetricData:
    cpu_percent: float
    memory_total_bytes: int
    memory_used_bytes: int
    memory_percent: float
    disk_total_bytes: int
    disk_used_bytes: int
    disk_percent: float
    uptime_seconds: int | None
    collected_at: datetime


def collect_local_metrics() -> LocalMetricData:
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(os.getcwd())

    return LocalMetricData(
        cpu_percent=float(psutil.cpu_percent(interval=None)),
        memory_total_bytes=int(memory.total),
        memory_used_bytes=int(memory.used),
        memory_percent=float(memory.percent),
        disk_total_bytes=int(disk.total),
        disk_used_bytes=int(disk.used),
        disk_percent=float(disk.percent),
        uptime_seconds=max(0, int(time.time() - psutil.boot_time())),
        collected_at=datetime.now(UTC),
    )

