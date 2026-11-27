import logging
import time
from collections.abc import Callable

from forgebox_agent.backup import LocalBackupExecutor
from forgebox_agent.client import ForgeBoxAgentClient
from forgebox_agent.config import AgentSettings
from forgebox_agent.health import (
    AgentHealthCheckRequest,
    DeploymentHealthCheckRequest,
    HealthSnapshot,
    HealthProbeRunner,
    LocalHealthProbeRunner,
)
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
        health_runner: HealthProbeRunner | None = None,
    ) -> None:
        self.settings = settings
        self.client = client
        self.system_info_getter = system_info_getter
        self.host_info_getter = host_info_getter
        self.metrics_getter = metrics_getter
        self.sleep_fn = sleep_fn
        self.monotonic_fn = monotonic_fn
        self.logger = logger
        self.started_monotonic = self.monotonic_fn()
        runtime_adapter = DockerComposeRuntimeAdapter(
            enabled=self.settings.forgebox_enable_docker_compose_runtime,
            runtime_dir=self.settings.forgebox_agent_runtime_dir,
        )
        self.job_runner = job_runner or AgentJobRunner(
            client=self.client,
            disk_path=self.settings.forgebox_agent_disk_path,
            metrics_getter=self.metrics_getter,
            runtime_adapter=runtime_adapter,
            deployment_backup_executor=LocalBackupExecutor(
                backup_root=self.settings.forgebox_backup_root,
                runtime_dir=self.settings.forgebox_agent_runtime_dir,
                compression=self.settings.forgebox_backup_compression,
            ),
            restore_executor=LocalRestoreExecutor(
                backup_root=self.settings.forgebox_backup_root,
                runtime_dir=self.settings.forgebox_agent_runtime_dir,
                runtime_adapter=runtime_adapter,
            ),
            logger=self.logger,
        )
        self.health_runner = health_runner or LocalHealthProbeRunner(runtime_adapter=runtime_adapter)
        self.schedule = AgentLoopSchedule(
            heartbeat_interval_seconds=self.settings.forgebox_heartbeat_interval_seconds,
            metrics_interval_seconds=self.settings.forgebox_metrics_interval_seconds,
            health_interval_seconds=self.settings.forgebox_health_interval_seconds,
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

    def collect_health_snapshots(self, identity: AgentIdentity) -> list[HealthSnapshot]:
        now = self.monotonic_fn()
        agent_snapshot = self.health_runner.collect_agent_health(
            AgentHealthCheckRequest(
                agent_id=identity.agent_id,
                agent_version=self.settings.forgebox_agent_version,
                uptime_seconds=max(0, int(now - self.started_monotonic)),
                heartbeat_age_seconds=(
                    max(0, int(now - self.schedule.heartbeat.last_run_at))
                    if self.schedule.heartbeat.last_run_at is not None
                    else None
                ),
            )
        )
        deployment_targets = self.client.list_deployment_health_targets(identity)
        snapshots = [agent_snapshot]
        for target in deployment_targets:
            snapshots.append(
                self.health_runner.check_deployment_health(
                    DeploymentHealthCheckRequest(
                        deployment_id=target.deployment_id,
                        deployment_name=target.deployment_name,
                        runtime_deployment_id=target.runtime_deployment_id,
                        template_id=target.template_id,
                        probe_definition=target.probe_definition,
                    )
                )
            )
        return snapshots

    def send_health_snapshots(self, identity: AgentIdentity) -> None:
        snapshots = self.collect_health_snapshots(identity)
        response = self.client.submit_health_snapshots(identity, snapshots)
        evaluation = response.get("evaluation") if isinstance(response, dict) else None
        total_results = evaluation.get("total_results") if isinstance(evaluation, dict) else "unknown"
        self.logger.info(
            "Health snapshots sent for agent %s (%s snapshots, evaluation_results=%s)",
            identity.agent_id,
            len(snapshots),
            total_results,
        )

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
                    self.logger.info("Health loop active.")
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

                if self.schedule.health.is_due(now):
                    try:
                        self.send_health_snapshots(identity)
                    except Exception as exc:
                        self.logger.warning("Health snapshot submission failed: %s", exc)
                    finally:
                        self.schedule.health.mark_ran(now)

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
