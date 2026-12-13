import pytest

from wiki_mcp.config import Config


def test_from_env_requires_public_url_and_issuer(monkeypatch):
    for k in ("PUBLIC_URL", "ISSUER", "RESOURCE", "ALLOWED_HOSTS"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(ValueError, match="PUBLIC_URL"):
        Config.from_env()
    monkeypatch.setenv("PUBLIC_URL", "https://wiki.example.org")
    with pytest.raises(ValueError, match="ISSUER"):
        Config.from_env()


def test_from_env_derives_resource_and_allowed_hosts(monkeypatch):
    for k in ("RESOURCE", "ALLOWED_HOSTS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("PUBLIC_URL", "https://wiki.example.org/")
    monkeypatch.setenv("ISSUER", "https://sso.example.org/realms/demo")
    c = Config.from_env()
    assert c.public_url == "https://wiki.example.org"
    assert c.resource == "https://wiki.example.org/mcp"
    assert c.allowed_hosts == ["wiki.example.org", "wiki-mcp:8000", "localhost:8000"]


def test_from_env_explicit_values_win(monkeypatch):
    monkeypatch.setenv("PUBLIC_URL", "https://wiki.example.org")
    monkeypatch.setenv("ISSUER", "https://sso.example.org/realms/demo")
    monkeypatch.setenv("RESOURCE", "https://api.example.org/mcp")
    monkeypatch.setenv("ALLOWED_HOSTS", "a.example.org, b.example.org")
    c = Config.from_env()
    assert c.resource == "https://api.example.org/mcp"
    assert c.allowed_hosts == ["a.example.org", "b.example.org"]


def test_defaults_contain_no_real_deployment():
    c = Config()
    for v in (c.public_url, c.issuer, c.resource, *c.allowed_hosts):
        assert "example.com" in v or v.endswith(":8000")
