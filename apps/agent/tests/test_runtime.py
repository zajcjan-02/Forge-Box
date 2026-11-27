import inspect
import subprocess

import forgebox_agent.runtime.base as runtime_base
import forgebox_agent.runtime.fake as runtime_fake
import forgebox_agent.runtime.types as runtime_types
from forgebox_agent.runtime import FakeRuntimeAdapter


def test_fake_runtime_adapter_returns_the_stage5a_capability_contract() -> None:
    capabilities = FakeRuntimeAdapter().inspect_capabilities()

    assert capabilities.model_dump(mode="json") == {
        "docker_available": False,
        "docker_version": None,
        "compose_available": False,
        "compose_version": None,
        "runtime": "docker_compose",
        "can_manage_forgebox_deployments": False,
    }


def test_fake_runtime_adapter_methods_do_not_call_subprocess(monkeypatch) -> None:
    def _raise_if_called(*args, **kwargs):
        raise AssertionError("subprocess should not be called in the Stage 5A fake runtime adapter")

    monkeypatch.setattr(subprocess, "run", _raise_if_called)
    monkeypatch.setattr(subprocess, "Popen", _raise_if_called)
    monkeypatch.setattr(subprocess, "check_call", _raise_if_called)
    monkeypatch.setattr(subprocess, "check_output", _raise_if_called)

    adapter = FakeRuntimeAdapter()
    assert adapter.inspect_capabilities().docker_available is False
    assert adapter.inspect_capabilities().compose_available is False

    for result in (
        adapter.deploy_smoke_app(),
        adapter.list_deployments(),
        adapter.refresh_deployment("whoami-demo"),
        adapter.start_deployment("whoami-demo"),
        adapter.stop_deployment("whoami-demo"),
        adapter.restart_deployment("whoami-demo"),
        adapter.remove_deployment("whoami-demo"),
        adapter.stop_smoke_app(),
        adapter.remove_smoke_app(),
    ):
        assert result.success is False
        assert result.message == "not implemented in Stage 5A"


def test_runtime_skeleton_source_contains_no_shell_execution_primitives() -> None:
    source = "\n".join(
        [
            inspect.getsource(runtime_base),
            inspect.getsource(runtime_fake),
            inspect.getsource(runtime_types),
        ]
    )

    assert "subprocess." not in source
    assert "os.system(" not in source
    assert "shell=True" not in source
