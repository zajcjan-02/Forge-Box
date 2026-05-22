from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from forgebox_agent.metrics import MetricSnapshot, collect_metrics


def test_collect_metrics_returns_required_fields_with_numeric_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected_collected_at = datetime(2026, 5, 22, 20, 0, tzinfo=UTC)
    monkeypatch.setattr("forgebox_agent.metrics._utc_now", lambda: expected_collected_at)
    monkeypatch.setattr("forgebox_agent.metrics.psutil.cpu_percent", lambda interval=None: 12.5)
    monkeypatch.setattr(
        "forgebox_agent.metrics.psutil.virtual_memory",
        lambda: SimpleNamespace(total=16_000, used=8_000, percent=50.0),
    )
    monkeypatch.setattr(
        "forgebox_agent.metrics.psutil.disk_usage",
        lambda path: SimpleNamespace(total=100_000, used=40_000, percent=40.0),
    )
    monkeypatch.setattr("forgebox_agent.metrics.psutil.boot_time", lambda: 900.0)
    monkeypatch.setattr("forgebox_agent.metrics.time.time", lambda: 1_000.0)

    metrics = collect_metrics("/observed-disk")

    assert metrics == MetricSnapshot(
        cpu_percent=12.5,
        memory_total_bytes=16_000,
        memory_used_bytes=8_000,
        memory_percent=50.0,
        disk_total_bytes=100_000,
        disk_used_bytes=40_000,
        disk_percent=40.0,
        uptime_seconds=100,
        collected_at=expected_collected_at,
    )
    assert metrics.cpu_percent >= 0
    assert metrics.memory_total_bytes >= 0
    assert metrics.memory_used_bytes >= 0
    assert metrics.disk_total_bytes >= 0
    assert metrics.disk_used_bytes >= 0
    assert metrics.uptime_seconds is not None
    assert metrics.uptime_seconds >= 0


def test_collect_metrics_uses_the_configured_disk_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed: dict[str, str] = {}
    expected_disk = SimpleNamespace(total=100_000, used=40_000, percent=40.0)

    def record_disk_path(path: str) -> SimpleNamespace:
        observed["path"] = path
        return expected_disk

    monkeypatch.setattr("forgebox_agent.metrics._utc_now", lambda: datetime(2026, 5, 22, 20, 0, tzinfo=UTC))
    monkeypatch.setattr("forgebox_agent.metrics.psutil.cpu_percent", lambda interval=None: 12.5)
    monkeypatch.setattr(
        "forgebox_agent.metrics.psutil.virtual_memory",
        lambda: SimpleNamespace(total=16_000, used=8_000, percent=50.0),
    )
    monkeypatch.setattr("forgebox_agent.metrics.psutil.disk_usage", record_disk_path)
    monkeypatch.setattr("forgebox_agent.metrics.psutil.boot_time", lambda: 900.0)
    monkeypatch.setattr("forgebox_agent.metrics.time.time", lambda: 1_000.0)

    collect_metrics("/var/lib/forgebox")

    assert observed["path"] == "/var/lib/forgebox"
