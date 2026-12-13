import base64
import json
import time

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


class Signer:
    """A throwaway signing key made for each test run. No real or stored test key exists."""

    def __init__(self, kid="ktest"):
        self.kid = kid
        self.private = Ed25519PrivateKey.generate()
        raw = self.private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.public_keys = {kid: _b64(raw)}

    def key(self, *, scope=("owner/repo",), days=35, plan="team", **overrides):
        now = int(time.time())
        payload = {"v": 1, "kid": self.kid, "sub": "cus_test", "plan": plan, "scope": list(scope),
                   "iat": now, "exp": now + days * 86400} | overrides
        body = _b64(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        return f"gmdr_{body}.{_b64(self.private.sign(body.encode('ascii')))}"


@pytest.fixture
def signer():
    return Signer()
