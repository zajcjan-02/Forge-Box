import logging
import time
from collections.abc import Callable

from forgebox_agent.backup import LocalBackupExecutor
from forgebox_agent.client import ForgeBoxAgentClient
from forgebox_agent.config import AgentSettings
from forgebox_agent.host_info import AgentHostInfo, collect_host_info
from forgebox_agent.identity import AgentIdentity, load_identity, save_identity
from forgebox_agent.jobs import AgentJobRunner
from forgebox_agent.metrics import MetricSnapshot, collect_metrics
from forgebox_agent.restore import LocalRestoreExecutor
from forgebox_agent.runtime import AgentLoopSchedule, DockerComposeRuntimeAdapter, RuntimeCapabilities
from forgebox_agent.system_info import AgentSystemInfo, get_system_info

LOGGER = logging.getLogger("forgebox_agent")


class ForgeBoxAgentApp:
    def __init__(
        self,
        settings: AgentSettings,
        client: ForgeBoxAgentClient,
        system_info_getter: Callable[[str], AgentSystemInfo] = get_system_info,
        host_info_getter: Callable[[AgentSettings, RuntimeCapabilities | None], AgentHostInfo] = collect_host_info,
        metrics_getter: Callable[[str], MetricSnapshot] = collect_metrics,
        sleep_fn: Callable[[int | float], None] = time.sleep,
        monotonic_fn: Callable[[], float] = time.monotonic,
        logger: logging.Logger = LOGGER,
        job_runner: AgentJobRunner | None = None,
    ) -> None:
        self.settings = settings
        self.client = client
        self.system_info_getter = system_info_getter
        self.host_info_getter = host_info_getter
        self.metrics_getter = metrics_getter
        self.sleep_fn = sleep_fn
        self.monotonic_fn = monotonic_fn
        self.logger = logger
        self.job_runner = job_runner or AgentJobRunner(
            client=self.client,
            disk_path=self.settings.forgebox_agent_disk_path,
            metrics_getter=self.metrics_getter,
            runtime_adapter=DockerComposeRuntimeAdapter(
                enabled=self.settings.forgebox_enable_docker_compose_runtime,
                runtime_dir=self.settings.forgebox_agent_runtime_dir,
            ),
            deployment_backup_executor=LocalBackupExecutor(
                backup_root=self.settings.forgebox_backup_root,
                runtime_dir=self.settings.forgebox_agent_runtime_dir,
                compression=self.settings.forgebox_backup_compression,
            ),
            restore_executor=LocalRestoreExecutor(
                backup_root=self.settings.forgebox_backup_root,
                runtime_dir=self.settings.forgebox_agent_runtime_dir,
                runtime_adapter=DockerComposeRuntimeAdapter(
                    enabled=self.settings.forgebox_enable_docker_compose_runtime,
                    runtime_dir=self.settings.forgebox_agent_runtime_dir,
                ),
            ),
            logger=self.logger,
        )
        self.schedule = AgentLoopSchedule(
            heartbeat_interval_seconds=self.settings.forgebox_heartbeat_interval_seconds,
            metrics_interval_seconds=self.settings.forgebox_metrics_interval_seconds,
            job_poll_interval_seconds=self.settings.forgebox_job_poll_interval_seconds,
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

    def submit_host_info(self, identity: AgentIdentity) -> None:
        runtime_capabilities = None
        try:
            runtime_capabilities = self.job_runner.runtime_adapter.inspect_capabilities()
        except Exception as exc:
            self.logger.warning("Runtime capability inspection failed during host info collection: %s", exc)

        host_info = self.host_info_getter(self.settings, runtime_capabilities)
        self.logger.info(
            "Host info collected for agent %s (%s, environment_type=%s)",
            identity.agent_id,
            host_info.environment_hostname or "unknown",
            host_info.environment_type or "unknown",
        )
        response = self.client.submit_host_info(identity, host_info)
        self.logger.info(
            "Host info submitted for agent %s at %s",
            identity.agent_id,
            response.get("collected_at", host_info.collected_at.isoformat()),
        )

    def poll_for_job(self, identity: AgentIdentity) -> None:
        job = self.job_runner.poll_and_process(identity)
        if job is not None:
            self.logger.info("Processed job %s of type %s", job.id, job.type)

    def run(self) -> None:
        identity: AgentIdentity | None = None
        host_info_attempted = False
        loop_activity_logged = False

        while True:
            try:
                if identity is None:
                    identity = self.ensure_identity()
                    host_info_attempted = False
                    loop_activity_logged = False

                if not loop_activity_logged:
                    self.logger.info("Heartbeat loop active.")
                    self.logger.info("Metrics loop active.")
                    self.logger.info("Job polling active.")
                    loop_activity_logged = True

                if self.settings.forgebox_host_info_refresh_on_startup and not host_info_attempted:
                    host_info_attempted = True
                    try:
                        self.submit_host_info(identity)
                    except Exception as exc:
                        self.logger.warning("Host info submission failed: %s", exc)

                now = self.monotonic_fn()
                if self.schedule.heartbeat.is_due(now):
                    self.send_heartbeat(identity)
                    self.schedule.heartbeat.mark_ran(now)

                if self.schedule.metrics.is_due(now):
                    self.send_metrics(identity)
                    self.schedule.metrics.mark_ran(now)

                if self.schedule.job_poll.is_due(now):
                    self.poll_for_job(identity)
                    self.schedule.job_poll.mark_ran(now)

                self.sleep_fn(self.schedule.next_sleep_seconds(self.monotonic_fn()))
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
