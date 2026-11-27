import hashlib
import hmac
import secrets

JOIN_TOKEN_PREFIX = "fb_join_"
AGENT_TOKEN_PREFIX = "fb_agent_"


def generate_token(prefix: str) -> str:
    return f"{prefix}{secrets.token_urlsafe(24)}"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_token(raw_token: str, token_hash: str) -> bool:
    candidate_hash = hash_token(raw_token)
    return hmac.compare_digest(candidate_hash, token_hash)
