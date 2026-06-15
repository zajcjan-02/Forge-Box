from dataclasses import dataclass


@dataclass
class LoopInterval:
    interval_seconds: int
    last_run_at: float | None = None

    def is_due(self, now: float) -> bool:
        return self.last_run_at is None or now - self.last_run_at >= self.interval_seconds

    def mark_ran(self, now: float) -> None:
        self.last_run_at = now

    def seconds_until_due(self, now: float) -> float:
        if self.last_run_at is None:
            return 0.0

        elapsed = now - self.last_run_at
        return max(0.0, self.interval_seconds - elapsed)


class AgentLoopSchedule:
    def __init__(
        self,
        *,
        heartbeat_interval_seconds: int,
        metrics_interval_seconds: int,
        health_interval_seconds: int,
        job_poll_interval_seconds: int,
    ) -> None:
        self.heartbeat = LoopInterval(interval_seconds=heartbeat_interval_seconds)
        self.metrics = LoopInterval(interval_seconds=metrics_interval_seconds)
        self.health = LoopInterval(interval_seconds=health_interval_seconds)
        self.job_poll = LoopInterval(interval_seconds=job_poll_interval_seconds)

    def next_sleep_seconds(self, now: float) -> float:
        return max(
            1.0,
            min(
                self.heartbeat.seconds_until_due(now),
                self.metrics.seconds_until_due(now),
                self.health.seconds_until_due(now),
                self.job_poll.seconds_until_due(now),
            ),
        )
