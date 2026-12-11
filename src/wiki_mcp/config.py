"""Configuration from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _list(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


@dataclass(frozen=True)
class Config:
    wiki_url: str = "http://dokuwiki:80"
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
        return cls(
            wiki_url=e("WIKI_URL", d.wiki_url),
            public_url=e("PUBLIC_URL", d.public_url),
            issuer=e("ISSUER", d.issuer),
            resource=e("RESOURCE", d.resource),
            required_group=e("REQUIRED_GROUP", d.required_group),
            users_file=e("USERS_FILE", d.users_file),
            write_namespaces=_list(e("WRITE_NAMESPACES", ",".join(d.write_namespaces))),
            allowed_hosts=_list(e("ALLOWED_HOSTS", ",".join(d.allowed_hosts))),
        )
