import os
import time
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config

from app.db.session import database_is_ready


def wait_for_database(max_attempts: int = 30, delay_seconds: int = 2) -> None:
    for _ in range(max_attempts):
        if database_is_ready():
            return
        time.sleep(delay_seconds)

    raise RuntimeError("Database did not become ready in time.")


def run_migrations() -> None:
    alembic_config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(alembic_config, "head")


def main() -> None:
    wait_for_database()
    run_migrations()
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=int(os.getenv("API_PORT", "8000")),
    )


if __name__ == "__main__":
    main()

