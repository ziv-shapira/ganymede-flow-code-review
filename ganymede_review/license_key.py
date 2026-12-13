"""The licence key check. Licensed under the Elastic License 2.0: this is licence key functionality, which may
not be moved, changed, disabled or circumvented.

A key is `gmdr_<payload>.<signature>`: the payload is compact JSON, both parts base64url without padding, and the
signature is Ed25519 over the payload part's ASCII bytes. Keys are made by the licensor's private keygen; this
file holds only public keys, which cannot make keys.
"""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

ENV = "GANYMEDE_REVIEW_KEY"
PREFIX = "gmdr_"
BUY = "To get a key, see https://github.com/ziv-shapira/ganymede-flow (ganymede-review)."

# The public keys that may sign licence keys, by key id. Add the line `keygen.py new-signing-key` prints.
# Empty until the first signing key is made, so no key is accepted yet.
PUBLIC_KEYS: dict[str, str] = {"k1": "BQEmZ0AjTgXJ_FvH5Cxy-FkPx2fnu2BPems3QDjsV60"
}


class LicenseError(Exception):
    """The licence key is missing, malformed, not signed by the licensor, expired, or not for this repository."""


@dataclass(frozen=True)
class License:
    customer: str
    plan: str
    scope: tuple[str, ...]
    expires: int

    @property
    def expires_on(self) -> str:
        return time.strftime("%Y-%m-%d", time.gmtime(self.expires))


def _unb64(text: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", text):
        raise ValueError("not base64url")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def verify(key: str | None, *, repo: str | None, public_keys: dict[str, str] | None = None,
           now: float | None = None) -> License:
    """Check a licence key for the repository `repo` ("owner/name"), or raise LicenseError saying why not."""
    keys = PUBLIC_KEYS if public_keys is None else public_keys
    if not key or not key.strip():
        raise LicenseError(f"no licence key: set the {ENV} environment variable. {BUY}")
    key = key.strip()
    if not key.startswith(PREFIX) or key.count(".") != 1:
        raise LicenseError(f"{ENV} does not hold a ganymede-review key (it should start with {PREFIX}).")
    body, sig = key[len(PREFIX):].split(".")
    try:
        payload = json.loads(_unb64(body))
        signature = _unb64(sig)
    except ValueError:
        raise LicenseError(f"{ENV} holds a damaged key: copy it again, whole.") from None
    if not isinstance(payload, dict) or payload.get("v") != 1:
        raise LicenseError("this key is for a different version of ganymede-review: update it.")
    public = keys.get(str(payload.get("kid")))
    if public is None:
        raise LicenseError("this key was not signed by a key this version knows: update ganymede-review.")
    try:
        Ed25519PublicKey.from_public_bytes(_unb64(public)).verify(signature, body.encode("ascii"))
    except (InvalidSignature, ValueError):
        raise LicenseError("this key is not valid: it was not issued by the licensor, or it was changed.") from None

    lic = License(customer=str(payload.get("sub", "")), plan=str(payload.get("plan", "")),
                  scope=tuple(str(s).lower() for s in payload.get("scope", [])), expires=int(payload.get("exp", 0)))
    now = time.time() if now is None else now
    if now >= lic.expires:
        raise LicenseError(f"this key expired on {lic.expires_on}. {BUY}")
    if not repo:
        raise LicenseError("cannot tell which repository this is: run in a git repository with an `origin` "
                           "remote, or in GitHub Actions.")
    if not covers(lic.scope, repo):
        raise LicenseError(f"this key is for {', '.join(lic.scope)}, not {repo}.")
    return lic


def covers(scope: tuple[str, ...], repo: str) -> bool:
    repo = repo.lower()
    owner = repo.split("/")[0]
    return any(s == repo or s == f"{owner}/*" for s in scope)


def current_repo(root: Path) -> str | None:
    """owner/name of the repository being reviewed: GITHUB_REPOSITORY in GitHub Actions, else the `origin` remote."""
    if os.environ.get("GITHUB_REPOSITORY"):
        return os.environ["GITHUB_REPOSITORY"]
    try:
        url = subprocess.run(["git", "-C", str(root), "remote", "get-url", "origin"], capture_output=True,
                             text=True, encoding="utf-8", check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return repo_from_url(url)


def repo_from_url(url: str) -> str | None:
    m = re.search(r"[:/]([^/:]+)/([^/]+?)(?:\.git)?/?$", url.strip())
    return f"{m.group(1)}/{m.group(2)}" if m else None


def require(root: Path) -> License:
    """The licence for the repository at `root`, read from the environment only."""
    return verify(os.environ.get(ENV), repo=current_repo(root))
