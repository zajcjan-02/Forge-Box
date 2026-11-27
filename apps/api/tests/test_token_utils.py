import hmac

import pytest

from app.services.token_utils import (
    AGENT_TOKEN_PREFIX,
    JOIN_TOKEN_PREFIX,
    generate_token,
    hash_token,
    verify_token,
)


def test_generate_join_token_uses_expected_prefix() -> None:
    token = generate_token(JOIN_TOKEN_PREFIX)

    assert token.startswith(JOIN_TOKEN_PREFIX)
    assert len(token) > len(JOIN_TOKEN_PREFIX)


def test_generate_agent_token_uses_expected_prefix() -> None:
    token = generate_token(AGENT_TOKEN_PREFIX)

    assert token.startswith(AGENT_TOKEN_PREFIX)
    assert len(token) > len(AGENT_TOKEN_PREFIX)


def test_hash_and_verify_token_round_trip() -> None:
    token = generate_token(JOIN_TOKEN_PREFIX)
    token_hash = hash_token(token)

    assert token_hash != token
    assert verify_token(token, token_hash) is True


def test_verify_token_rejects_wrong_token() -> None:
    correct_hash = hash_token("fb_join_expected")

    assert verify_token("fb_join_wrong", correct_hash) is False


def test_verify_token_uses_constant_time_comparison(monkeypatch: pytest.MonkeyPatch) -> None:
    observed: list[tuple[str, str]] = []
    original_compare_digest = hmac.compare_digest

    def fake_compare_digest(left: str, right: str) -> bool:
        observed.append((left, right))
        return original_compare_digest(left, right)

    monkeypatch.setattr("app.services.token_utils.hmac.compare_digest", fake_compare_digest)

    token = generate_token(AGENT_TOKEN_PREFIX)
    token_hash = hash_token(token)

    assert verify_token(token, token_hash) is True
    assert observed == [(hash_token(token), token_hash)]
