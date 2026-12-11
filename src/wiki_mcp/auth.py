"""Keycloak access-token verification and identity → DokuWiki token mapping."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
from pathlib import Path
from typing import Any

import jwt
from mcp.server.auth.provider import AccessToken

log = logging.getLogger(__name__)


class KeycloakVerifier:
    """TokenVerifier for RS256 access tokens issued by a Keycloak realm."""

    def __init__(self, issuer: str, audience: str, required_group: str, jwks_client: Any = None):
        self.issuer = issuer.rstrip("/")
        self.audience = audience
        self.required_group = required_group.strip("/")
        self.jwks = jwks_client or jwt.PyJWKClient(
            f"{self.issuer}/protocol/openid-connect/certs", cache_keys=True, lifespan=3600
        )

    def _verify(self, token: str) -> AccessToken | None:
        try:
            key = self.jwks.get_signing_key_from_jwt(token).key
            claims = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except Exception as e:  # any failure means "not authenticated"
            log.info("token rejected: %s", e.__class__.__name__)
            return None
        groups = {str(g).strip("/") for g in claims.get("groups") or []}
        if self.required_group not in groups:
            log.warning("token for %s lacks group %s", claims.get("email") or claims.get("sub"), self.required_group)
            return None
        return AccessToken(
            token=token,
            client_id=str(claims.get("azp") or claims.get("client_id") or ""),
            scopes=str(claims.get("scope", "")).split(),
            expires_at=int(claims["exp"]),
            resource=self.audience,
            subject=str(claims["sub"]),
            claims=claims,
        )

    async def verify_token(self, token: str) -> AccessToken | None:
        # PyJWKClient does blocking HTTP on a cache miss.
        return await asyncio.to_thread(self._verify, token)


class NotProvisioned(Exception):
    def __init__(self, identity: str):
        super().__init__(
            f"Identity '{identity}' has no DokuWiki API token configured. "
            "Ask the wiki administrator to run provision-user."
        )
        self.identity = identity


class UserMap:
    """Maps a token identity (email or preferred_username) to (wiki user, DokuWiki JWT)."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._mtime = -1.0
        self._data: dict[str, dict[str, str]] = {}
        self._lock = threading.Lock()

    @classmethod
    def load(cls, path: str | Path) -> UserMap:
        m = cls(Path(path))
        m._reload()
        return m

    def _reload(self) -> None:
        with self._lock:
            mtime = os.stat(self.path).st_mtime
            if mtime != self._mtime:
                raw = json.loads(self.path.read_text())
                self._data = {k.lower(): v for k, v in raw.items()}
                self._mtime = mtime

    def lookup(self, claims: dict[str, Any]) -> tuple[str, str]:
        self._reload()
        for key in (claims.get("email"), claims.get("preferred_username")):
            if key and (entry := self._data.get(str(key).lower())):
                return entry["user"], entry["token"]
        raise NotProvisioned(str(claims.get("email") or claims.get("preferred_username") or claims.get("sub")))
