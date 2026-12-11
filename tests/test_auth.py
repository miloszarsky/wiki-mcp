import json
import os
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from wiki_mcp.auth import KeycloakVerifier, NotProvisioned, UserMap

ISS = "https://sso.test/realms/r"
AUD = "https://wiki.test/mcp"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeJWKS:
    def get_signing_key_from_jwt(self, token):
        class K:
            key = KEY.public_key()
        return K()


def make(**over):
    now = int(time.time())
    claims = {"iss": ISS, "aud": [AUD, "account"], "exp": now + 300, "iat": now, "sub": "s1",
              "azp": "wiki-mcp", "scope": "openid email", "email": "u@x.cz", "groups": ["wiki-mcp"]}
    claims.update(over)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, KEY, algorithm="RS256", headers={"kid": "k1"})


def verifier():
    return KeycloakVerifier(ISS, AUD, "wiki-mcp", jwks_client=FakeJWKS())


async def test_valid_token_ok():
    at = await verifier().verify_token(make())
    assert at is not None
    assert at.client_id == "wiki-mcp"
    assert at.subject == "s1"
    assert at.claims["email"] == "u@x.cz"
    assert at.resource == AUD
    assert "openid" in at.scopes


async def test_expired_rejected():
    assert await verifier().verify_token(make(exp=int(time.time()) - 10)) is None


async def test_wrong_audience_rejected():
    assert await verifier().verify_token(make(aud="other")) is None


async def test_wrong_issuer_rejected():
    assert await verifier().verify_token(make(iss="https://evil/realms/r")) is None


async def test_missing_group_rejected():
    assert await verifier().verify_token(make(groups=["other"])) is None
    assert await verifier().verify_token(make(groups=None)) is None


async def test_group_with_slash_ok():
    assert await verifier().verify_token(make(groups=["/wiki-mcp"])) is not None


async def test_garbage_rejected():
    assert await verifier().verify_token("not-a-jwt") is None


def write(tmp_path, data):
    p = tmp_path / "users.json"
    p.write_text(json.dumps(data))
    return p


def test_usermap_email_match(tmp_path):
    m = UserMap.load(write(tmp_path, {"u@x.cz": {"user": "u_x.cz", "token": "T1"}}))
    assert m.lookup({"email": "U@X.cz", "preferred_username": "u"}) == ("u_x.cz", "T1")


def test_usermap_username_match(tmp_path):
    m = UserMap.load(write(tmp_path, {"service-account-aiagent": {"user": "aiagent", "token": "T2"}}))
    assert m.lookup({"preferred_username": "service-account-aiagent"}) == ("aiagent", "T2")


def test_usermap_unknown_raises(tmp_path):
    m = UserMap.load(write(tmp_path, {"a@b": {"user": "a", "token": "T"}}))
    with pytest.raises(NotProvisioned):
        m.lookup({"email": "c@d", "preferred_username": "c"})


def test_usermap_reload_on_change(tmp_path):
    p = write(tmp_path, {"a@b": {"user": "a", "token": "T"}})
    m = UserMap.load(p)
    p.write_text(json.dumps({"a@b": {"user": "a", "token": "NEW"}}))
    st = os.stat(p)
    os.utime(p, (st.st_atime, st.st_mtime + 5))
    assert m.lookup({"email": "a@b"}) == ("a", "NEW")
