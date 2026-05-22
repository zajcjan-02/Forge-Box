from pathlib import Path

from pydantic import BaseModel


class AgentIdentity(BaseModel):
    agent_id: str
    node_id: str
    agent_token: str


def load_identity(path: Path) -> AgentIdentity | None:
    if not path.exists():
        return None

    return AgentIdentity.model_validate_json(path.read_text(encoding="utf-8"))


def save_identity(path: Path, identity: AgentIdentity) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(identity.model_dump_json(indent=2), encoding="utf-8")
