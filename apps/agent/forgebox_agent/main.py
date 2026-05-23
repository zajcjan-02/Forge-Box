import logging
import time
from collections.abc import Callable

from forgebox_agent.client import ForgeBoxAgentClient
from forgebox_agent.config import AgentSettings
from forgebox_agent.identity import AgentIdentity, load_identity, save_identity
from forgebox_agent.jobs import AgentJobRunner
from forgebox_agent.metrics import MetricSnapshot, collect_metrics
from forgebox_agent.system_info import AgentSystemInfo, get_system_info

LOGGER = logging.getLogger("forgebox_agent")


class ForgeBoxAgentApp:
    def __init__(
        self,
        settings: AgentSettings,
        client: ForgeBoxAgentClient,
        system_info_getter: Callable[[str], AgentSystemInfo] = get_system_info,
        metrics_getter: Callable[[str], MetricSnapshot] = collect_metrics,
        sleep_fn: Callable[[int | float], None] = time.sleep,
        monotonic_fn: Callable[[], float] = time.monotonic,
        logger: logging.Logger = LOGGER,
        job_runner: AgentJobRunner | None = None,
    ) -> None:
        self.settings = settings
        self.client = client
        self.system_info_getter = system_info_getter
        self.metrics_getter = metrics_getter
        self.sleep_fn = sleep_fn
        self.monotonic_fn = monotonic_fn
        self.logger = logger
        self.job_runner = job_runner or AgentJobRunner(
            client=self.client,
            disk_path=self.settings.forgebox_agent_disk_path,
            metrics_getter=self.metrics_getter,
            logger=self.logger,
        )

    def ensure_identity(self) -> AgentIdentity:
        identity = load_identity(self.settings.forgebox_agent_identity_path)
        if identity is not None:
            self.logger.info("Loaded existing agent identity %s", identity.agent_id)
            return identity

        system_info = self.system_info_getter(self.settings.forgebox_agent_name)
        identity = self.client.register(
            join_token=self.settings.forgebox_join_token,
            agent_name=self.settings.forgebox_agent_name,
            agent_version=self.settings.forgebox_agent_version,
            system_info=system_info,
        )
        save_identity(self.settings.forgebox_agent_identity_path, identity)
        self.logger.info("Registered new agent %s", identity.agent_id)
        return identity

    def send_heartbeat(self, identity: AgentIdentity) -> None:
        heartbeat = self.client.heartbeat(identity, status="online")
        self.logger.info(
            "Heartbeat sent for agent %s at %s",
            identity.agent_id,
            heartbeat.get("last_seen_at", "unknown"),
        )

    def send_metrics(self, identity: AgentIdentity) -> None:
        metrics = self.metrics_getter(self.settings.forgebox_agent_disk_path)
        response = self.client.submit_metrics(identity, metrics)
        self.logger.info(
            "Metrics sent for agent %s at %s",
            identity.agent_id,
            response.get("collected_at", metrics.collected_at.isoformat()),
        )

    def poll_for_job(self, identity: AgentIdentity) -> None:
        job = self.job_runner.poll_and_process(identity)
        if job is not None:
            self.logger.info("Processed job %s of type %s", job.id, job.type)

    def _seconds_until_next_run(self, last_run_at: float, interval_seconds: int) -> float:
        elapsed = self.monotonic_fn() - last_run_at
        return max(0.0, interval_seconds - elapsed)

    def run(self) -> None:
        identity: AgentIdentity | None = None
        last_heartbeat_at: float | None = None
        last_metrics_at: float | None = None
        last_job_poll_at: float | None = None

        while True:
            try:
                if identity is None:
                    identity = self.ensure_identity()

                now = self.monotonic_fn()
                if (
                    last_heartbeat_at is None
                    or now - last_heartbeat_at >= self.settings.forgebox_heartbeat_interval_seconds
                ):
                    self.send_heartbeat(identity)
                    last_heartbeat_at = now

                if (
                    last_metrics_at is None
                    or now - last_metrics_at >= self.settings.forgebox_metrics_interval_seconds
                ):
                    self.send_metrics(identity)
                    last_metrics_at = now

                if (
                    last_job_poll_at is None
                    or now - last_job_poll_at >= self.settings.forgebox_job_poll_interval_seconds
                ):
                    self.poll_for_job(identity)
                    last_job_poll_at = now

                heartbeat_sleep = self._seconds_until_next_run(
                    last_heartbeat_at,
                    self.settings.forgebox_heartbeat_interval_seconds,
                )
                metrics_sleep = self._seconds_until_next_run(
                    last_metrics_at,
                    self.settings.forgebox_metrics_interval_seconds,
                )
                job_sleep = self._seconds_until_next_run(
                    last_job_poll_at,
                    self.settings.forgebox_job_poll_interval_seconds,
                )
                self.sleep_fn(max(1.0, min(heartbeat_sleep, metrics_sleep, job_sleep)))
            except Exception as exc:
                self.logger.warning("Agent loop error: %s", exc)
                self.sleep_fn(5)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    settings = AgentSettings()
    client = ForgeBoxAgentClient(settings.forgebox_api_url)

    try:
        ForgeBoxAgentApp(settings=settings, client=client).run()
    finally:
        client.close()


if __name__ == "__main__":
    main()
