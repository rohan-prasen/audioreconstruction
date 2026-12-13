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

GUEST_NETWORK_QUOTA_MS = 1_800_000
DEFAULT_ACCOUNT_NETWORK_QUOTA_MS = 18_000_000
_PLUS_ALIAS_DOMAINS = frozenset(
    {
        "gmail.com",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "icloud.com",
        "me.com",
        "proton.me",
        "protonmail.com",
        "fastmail.com",
    }
)


@dataclass(frozen=True)
class Owner:
    key: str
    quota_key: str
    max_files: int
    max_file_ms: int
    quota_ms: int
    network_scope: str
    network_quota_ms: int


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _hash_secret():
    return (os.getenv("IDENTITY_HASH_KEY") or os.environ["GUEST_SIGNING_KEY"]).encode()


def account_network_quota_ms():
    raw = os.getenv("ACCOUNT_NETWORK_QUOTA_MS")
    if not raw:
        return DEFAULT_ACCOUNT_NETWORK_QUOTA_MS
    value = int(raw)
    if value <= 0:
        raise ValueError("ACCOUNT_NETWORK_QUOTA_MS must be positive")
    return value


def canonical_email(raw):
    if not isinstance(raw, str):
        raise TypeError("Expected email string")
    normalized = raw.strip().lower()
    if not normalized or normalized.count("@") != 1:
        raise ValueError("Invalid email address")
    local, domain = normalized.split("@", 1)
    if not local or not domain or "." not in domain:
        raise ValueError("Invalid email address")
    if domain == "googlemail.com":
        domain = "gmail.com"
    if domain in _PLUS_ALIAS_DOMAINS:
        local = local.split("+", 1)[0]
    if domain == "gmail.com":
        local = local.replace(".", "")
    if not local:
        raise ValueError("Invalid email address")
    return f"{local}@{domain}"


def email_quota_key(raw):
    return (
        "email-"
        + hmac.digest(_hash_secret(), canonical_email(raw).encode(), "sha256").hex()
    )


def network_key(address, scope="guest"):
    return f"{scope}-" + hmac.digest(_hash_secret(), address.encode(), "sha256").hex()


def network_bucket(owner, address):
    return network_key(address, owner.network_scope), owner.network_quota_ms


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
        owner_key = "guest-" + digest(identity)
        return Owner(
            key=owner_key,
            quota_key=owner_key,
            max_files=5,
            max_file_ms=300_000,
            quota_ms=600_000,
            network_scope="guest",
            network_quota_ms=GUEST_NETWORK_QUOTA_MS,
        )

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
    if claims.get("email_verified") is not True:
        raise jobs.JobError(
            403, "email_unverified", message="A verified email address is required."
        )
    try:
        quota_key = email_quota_key(claims.get("email"))
    except (TypeError, ValueError) as exc:
        raise jobs.JobError(
            403, "email_unverified", message="A verified email address is required."
        ) from exc
    return Owner(
        key="clerk-" + digest(claims["sub"]),
        quota_key=quota_key,
        max_files=7,
        max_file_ms=420_000,
        quota_ms=6_000_000,
        network_scope="clerk",
        network_quota_ms=account_network_quota_ms(),
    )
