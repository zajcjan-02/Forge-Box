from __future__ import annotations

import re
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[3]
COMPOSE_PATH = ROOT_DIR / "docker-compose.yml"
GATEWAY_CADDYFILE_PATH = ROOT_DIR / "gateway" / "Caddyfile"
SERVICE_HEADER_PATTERN = re.compile(r"^  [A-Za-z0-9_-]+:\s*$")


def _extract_service_block(compose_text: str, service_name: str) -> str:
    lines = compose_text.splitlines()
    header = f"  {service_name}:"
    start_index = next(index for index, line in enumerate(lines) if line == header)
    block_lines = [header]

    for line in lines[start_index + 1 :]:
        if SERVICE_HEADER_PATTERN.match(line):
            break
        block_lines.append(line)

    return "\n".join(block_lines)


def test_gateway_service_is_loopback_only_and_admin_is_not_host_published() -> None:
    compose_text = COMPOSE_PATH.read_text(encoding="utf-8")
    gateway_block = _extract_service_block(compose_text, "gateway")

    assert '"127.0.0.1:8080:8080"' in gateway_block
    assert '"8080:8080"' not in gateway_block
    assert "2019:2019" not in gateway_block
    assert "/var/run/docker.sock" not in gateway_block
    assert "host.docker.internal:host-gateway" in gateway_block


def test_api_and_gateway_services_do_not_mount_the_docker_socket() -> None:
    compose_text = COMPOSE_PATH.read_text(encoding="utf-8")
    api_block = _extract_service_block(compose_text, "api")
    gateway_block = _extract_service_block(compose_text, "gateway")

    assert "/var/run/docker.sock" not in api_block
    assert "/var/run/docker.sock" not in gateway_block


def test_gateway_bootstrap_caddyfile_keeps_internal_admin_and_health_route() -> None:
    caddyfile_text = GATEWAY_CADDYFILE_PATH.read_text(encoding="utf-8")

    assert "admin 0.0.0.0:2019" in caddyfile_text
    assert ":8080 {" in caddyfile_text
    assert 'respond /health "ok" 200' in caddyfile_text
    assert "reverse_proxy" not in caddyfile_text
