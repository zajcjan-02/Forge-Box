import shutil
from pathlib import Path
from uuid import uuid4

from forgebox_agent.identity import AgentIdentity, load_identity, save_identity


def _make_test_dir(name: str) -> Path:
    test_dir = Path.cwd() / ".test-artifacts" / f"{name}-{uuid4()}"
    test_dir.mkdir(parents=True, exist_ok=False)
    return test_dir


def test_identity_file_can_be_saved_and_loaded() -> None:
    test_dir = _make_test_dir("identity")
    identity_path = test_dir / "identity.json"
    expected = AgentIdentity(
        agent_id="11111111-1111-1111-1111-111111111111",
        node_id="22222222-2222-2222-2222-222222222222",
        agent_token="fb_agent_example",
    )

    try:
        save_identity(identity_path, expected)
        actual = load_identity(identity_path)
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)

    assert actual == expected
