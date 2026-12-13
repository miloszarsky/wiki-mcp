"""Configuration from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit


def _list(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


@dataclass(frozen=True)
class Config:
    wiki_url: str = "http://dokuwiki:80"
    # Placeholders only; from_env() requires PUBLIC_URL and ISSUER so a deployment never runs on them.
    public_url: str = "https://wiki.example.com"
    issuer: str = "https://sso.example.com/realms/example"
    resource: str = "https://wiki.example.com/mcp"
    required_group: str = "wiki-mcp"
    users_file: str = "/run/secrets/users.json"
    write_namespaces: list[str] = field(default_factory=lambda: ["navody", "projekty", "poznamky"])
    allowed_hosts: list[str] = field(default_factory=lambda: ["wiki.example.com", "wiki-mcp:8000", "localhost:8000"])

    @classmethod
    def from_env(cls) -> Config:
        d = cls()
        e = os.environ.get
        public_url = (e("PUBLIC_URL") or "").rstrip("/")
        issuer = e("ISSUER") or ""
        if not public_url:
            raise ValueError("PUBLIC_URL is required (e.g. https://wiki.example.com)")
        if not issuer:
            raise ValueError("ISSUER is required (e.g. https://sso.example.com/realms/example)")
        host = urlsplit(public_url).netloc
        return cls(
            wiki_url=e("WIKI_URL", d.wiki_url),
            public_url=public_url,
            issuer=issuer,
            resource=e("RESOURCE") or f"{public_url}/mcp",
            required_group=e("REQUIRED_GROUP", d.required_group),
            users_file=e("USERS_FILE", d.users_file),
            write_namespaces=_list(e("WRITE_NAMESPACES", ",".join(d.write_namespaces))),
            allowed_hosts=_list(e("ALLOWED_HOSTS") or f"{host},wiki-mcp:8000,localhost:8000"),
        )
