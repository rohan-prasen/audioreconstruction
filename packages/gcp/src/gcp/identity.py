"""Resolve a Clerk account or a browser-issued guest credential."""

import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache

import jwt

from . import jobs


@dataclass(frozen=True)
class Owner:
    key: str
    max_files: int
    max_file_ms: int
    quota_ms: int


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def network_key(address):
    return hmac.digest(
        os.environ["GUEST_SIGNING_KEY"].encode(), address.encode(), "sha256"
    ).hex()


@lru_cache
def clerk_keys(issuer):
    return jwt.PyJWKClient(issuer + "/.well-known/jwks.json", timeout=5)


def issue_guest(client_ip):
    key = os.environ["GUEST_SIGNING_KEY"]
    jobs.atomic(jobs.rate_limit, "guests-" + digest(client_ip), 10, timedelta(hours=1))
    identity = secrets.token_urlsafe(32)
    signature = hmac.digest(key.encode(), identity.encode(), "sha256").hex()
    return f"guest.{identity}.{signature}"


def resolve(authorization):
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token or len(token) > 8192:
        raise jobs.JobError(401, "invalid_identity")
    if token.startswith("guest."):
        _, _, signed = token.partition(".")
        identity, _, signature = signed.partition(".")
        key = os.environ["GUEST_SIGNING_KEY"]
        expected = hmac.digest(key.encode(), identity.encode(), "sha256").hex()
        if (
            not identity
            or not signature.isascii()
            or not hmac.compare_digest(expected, signature)
        ):
            raise jobs.JobError(401, "invalid_identity")
        return Owner("guest-" + digest(identity), 5, 300_000, 600_000)

    issuer = os.environ["CLERK_ISSUER"].rstrip("/")
    origins = {origin.strip() for origin in os.environ["ALLOWED_ORIGINS"].split(",")}
    try:
        key = clerk_keys(issuer).get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            key.key,
            algorithms=["RS256"],
            issuer=issuer,
            options={
                "require": ["exp", "nbf", "iss", "sub", "sid", "azp"],
                "verify_aud": False,
            },
        )
    except jwt.PyJWKClientConnectionError as exc:
        raise jobs.JobError(503, "identity_unavailable") from exc
    except jwt.PyJWTError as exc:
        raise jobs.JobError(401, "invalid_identity") from exc
    if claims["azp"] not in origins or not claims["sub"] or not claims["sid"]:
        raise jobs.JobError(401, "invalid_identity")
    return Owner("clerk-" + digest(claims["sub"]), 7, 420_000, 6_000_000)
