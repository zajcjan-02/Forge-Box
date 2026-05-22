import logging
import time
from collections.abc import Callable

from forgebox_agent.client import ForgeBoxAgentClient
from forgebox_agent.config import AgentSettings
from forgebox_agent.identity import AgentIdentity, load_identity, save_identity
from forgebox_agent.system_info import AgentSystemInfo, get_system_info

LOGGER = logging.getLogger("forgebox_agent")


class ForgeBoxAgentApp:
    def __init__(
        self,
        settings: AgentSettings,
        client: ForgeBoxAgentClient,
        system_info_getter: Callable[[str], AgentSystemInfo] = get_system_info,
        sleep_fn: Callable[[int], None] = time.sleep,
        logger: logging.Logger = LOGGER,
    ) -> None:
        self.settings = settings
        self.client = client
        self.system_info_getter = system_info_getter
        self.sleep_fn = sleep_fn
        self.logger = logger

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

    def run(self) -> None:
        identity: AgentIdentity | None = None

        while True:
            try:
                if identity is None:
                    identity = self.ensure_identity()

                heartbeat = self.client.heartbeat(identity, status="online")
                self.logger.info(
                    "Heartbeat sent for agent %s at %s",
                    identity.agent_id,
                    heartbeat.get("last_seen_at", "unknown"),
                )
                self.sleep_fn(self.settings.forgebox_heartbeat_interval_seconds)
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
