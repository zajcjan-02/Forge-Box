import shutil
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from forgebox_agent.config import AgentSettings
from forgebox_agent.identity import AgentIdentity, save_identity
from forgebox_agent.main import ForgeBoxAgentApp
from forgebox_agent.system_info import AgentSystemInfo


def _make_test_dir(name: str) -> Path:
    test_dir = Path.cwd() / ".test-artifacts" / f"{name}-{uuid4()}"
    test_dir.mkdir(parents=True, exist_ok=False)
    return test_dir


def _build_settings(test_dir: Path) -> AgentSettings:
    return AgentSettings(
        forgebox_api_url="http://api:8000",
        forgebox_join_token="fb_join_dev_stage2_change_me",
        forgebox_agent_name="simulated-agent",
        forgebox_agent_version="0.1.0",
        forgebox_heartbeat_interval_seconds=15,
        forgebox_agent_identity_path=test_dir / "identity.json",
    )


def test_missing_identity_triggers_registration_flow() -> None:
    class StubClient:
        def __init__(self) -> None:
            self.register_calls = 0

        def register(
            self,
            join_token: str,
            agent_name: str,
            agent_version: str,
            system_info: AgentSystemInfo,
        ) -> AgentIdentity:
            self.register_calls += 1
            assert join_token == "fb_join_dev_stage2_change_me"
            assert agent_name == "simulated-agent"
            assert agent_version == "0.1.0"
            assert system_info.hostname == "simulated-agent"
            return AgentIdentity(
                agent_id="11111111-1111-1111-1111-111111111111",
                node_id="22222222-2222-2222-2222-222222222222",
                agent_token="fb_agent_registered",
            )

    test_dir = _make_test_dir("missing-identity")
    client = StubClient()
    app = ForgeBoxAgentApp(
        settings=_build_settings(test_dir),
        client=client,
        system_info_getter=lambda agent_name: AgentSystemInfo(
            hostname=agent_name,
            os_name="Linux",
            os_version="6.x",
            architecture="x86_64",
        ),
    )

    try:
        identity = app.ensure_identity()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert client.register_calls == 1
    assert identity.agent_token == "fb_agent_registered"


def test_existing_identity_skips_registration_flow() -> None:
    test_dir = _make_test_dir("existing-identity")
    settings = _build_settings(test_dir)
    existing_identity = AgentIdentity(
        agent_id="11111111-1111-1111-1111-111111111111",
        node_id="22222222-2222-2222-2222-222222222222",
        agent_token="fb_agent_existing",
    )
    save_identity(settings.forgebox_agent_identity_path, existing_identity)

    class StubClient:
        def register(self, *args, **kwargs) -> AgentIdentity:
            raise AssertionError("register should not be called when identity exists")

    app = ForgeBoxAgentApp(settings=settings, client=StubClient())

    try:
        identity = app.ensure_identity()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert identity == existing_identity


def test_agent_retries_registration_failure_without_unhandled_crash() -> None:
    class RetryStop(Exception):
        pass

    class StubClient:
        def __init__(self) -> None:
            self.register_calls = 0

        def register(self, *args, **kwargs) -> AgentIdentity:
            self.register_calls += 1
            raise httpx.ConnectError("API unavailable")

    sleep_calls: list[int] = []

    def fake_sleep(seconds: int) -> None:
        sleep_calls.append(seconds)
        raise RetryStop()

    test_dir = _make_test_dir("retry-registration")
    app = ForgeBoxAgentApp(
        settings=_build_settings(test_dir),
        client=StubClient(),
        sleep_fn=fake_sleep,
    )

    try:
        with pytest.raises(RetryStop):
            app.run()
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert sleep_calls == [5]
