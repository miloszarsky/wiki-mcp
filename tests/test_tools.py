import json
import time

import pytest
from starlette.testclient import TestClient

from wiki_mcp.auth import NotProvisioned, UserMap
from wiki_mcp.config import Config
from wiki_mcp.dokuwiki import DokuWikiError
from wiki_mcp.guards import GuardError
from wiki_mcp.tools import WikiTools

CLAIMS = {"email": "u@x.cz"}


class FakeWiki:
    """In-memory stand-in with the DokuWiki client's method names."""

    def __init__(self):
        self.pages = {"navody:a": ("# A\nalpha text\n", 100), "projekty:p:start": ("# P\n", 50)}
        self.saves = []
        self.token = None

    async def search(self, query):
        return [{"id": i, "title": t.splitlines()[0][2:], "snippet": "…", "revision": r}
                for i, (t, r) in self.pages.items() if query in t]

    async def list_pages(self, namespace, depth=0):
        return [{"id": i, "title": "", "revision": r} for i, (t, r) in self.pages.items() if i.startswith(namespace + ":")]

    async def get_page(self, page, rev=0):
        return self.pages.get(page, ("", 0))[0]

    async def get_page_info(self, page, rev=0):
        if page not in self.pages:
            raise DokuWikiError(121, "The requested page does not exist")
        return {"id": page, "revision": self.pages[page][1], "author": "x"}

    async def save_page(self, page, text, summary, isminor=False):
        self.saves.append((page, text, summary))
        self.pages[page] = (text, self.pages.get(page, ("", 0))[1] + 1)
        return True

    async def append_page(self, page, text, summary, isminor=False):
        old = self.pages.get(page, ("", 0))
        return await self.save_page(page, old[0] + text, summary)

    async def recent_changes(self, timestamp=0):
        return [{"id": "navody:a", "revision": 100, "author": "x", "summary": "s"}]

    async def page_history(self, page, first=0):
        return [{"id": page, "revision": 100, "author": "x", "summary": "s"}]


@pytest.fixture
def env(tmp_path):
    p = tmp_path / "users.json"
    p.write_text(json.dumps({"u@x.cz": {"user": "u", "token": "TOK"}}))
    wiki = FakeWiki()

    def factory(token):
        wiki.token = token
        return wiki

    return WikiTools(Config(users_file=str(p)), UserMap.load(p), factory), wiki


async def test_read_page(env):
    tools, wiki = env
    r = await tools.read_page(CLAIMS, "navody:a")
    assert r == {"id": "navody:a", "rev": 100, "text": "# A\nalpha text\n"}
    assert wiki.token == "TOK"


async def test_save_page_ok_prefixes_summary(env):
    tools, wiki = env
    r = await tools.save_page(CLAIMS, "navody:b", "# B\n", "new page")
    assert wiki.saves[-1] == ("navody:b", "# B\n", "[mcp] new page")
    assert r["id"] == "navody:b"


async def test_save_conflict(env):
    tools, wiki = env
    with pytest.raises(GuardError, match="conflict"):
        await tools.save_page(CLAIMS, "navody:a", "# A2\n", "edit", base_rev=99)
    assert wiki.saves == []
    await tools.save_page(CLAIMS, "navody:a", "# A2\n", "edit", base_rev=100)
    assert wiki.saves[-1][1] == "# A2\n"


async def test_save_denied_namespace(env):
    tools, wiki = env
    with pytest.raises(GuardError):
        await tools.save_page(CLAIMS, "start", "# X\n", "x")
    assert wiki.saves == []


async def test_save_secret_refused(env):
    tools, wiki = env
    with pytest.raises(GuardError, match="secret"):
        await tools.save_page(CLAIMS, "navody:c", "# C\npassword=Abcdefgh12345\n", "x")
    assert wiki.saves == []


async def test_add_todo_format(env):
    tools, wiki = env
    await tools.add_todo(CLAIMS, "dokoncit MCP", project="acme")
    page, text, summ = wiki.saves[-1]
    assert page == "poznamky:todo"
    day = time.strftime("%Y-%m-%d")
    # DokuWiki todo plugin: clickable checkbox; links are not rendered inside the tag
    assert text.endswith(f"- <todo start:{day}>dokoncit MCP</todo> → [[projekty:acme:start]]\n")
    assert summ.startswith("[mcp] ")


async def test_add_todo_creates_page_header(env):
    tools, wiki = env
    await tools.add_todo(CLAIMS, "x")
    assert wiki.pages["poznamky:todo"][0].startswith("# TODO\n")


async def test_add_note_creates_page(env):
    tools, wiki = env
    await tools.add_note(CLAIMS, "Wiki MCP", "prvni poznamka")
    text = wiki.pages["poznamky:wiki_mcp"][0]
    assert text.startswith("# Wiki MCP\n")
    assert "## " in text and "prvni poznamka" in text
    await tools.add_note(CLAIMS, "Wiki MCP", "druha")
    assert wiki.pages["poznamky:wiki_mcp"][0].count("# Wiki MCP") == 1


async def test_unprovisioned_identity(env):
    tools, _ = env
    with pytest.raises(NotProvisioned):
        await tools.read_page({"email": "nobody@x"}, "navody:a")


async def test_search_namespace_filter(env):
    tools, _ = env
    hits = await tools.search(CLAIMS, "#", namespace="projekty")
    assert [h["id"] for h in hits] == ["projekty:p:start"]


def test_app_healthz_and_401(tmp_path):
    from wiki_mcp.server import build_app

    p = tmp_path / "users.json"
    p.write_text("{}")
    app = build_app(Config(users_file=str(p), allowed_hosts=["testserver"]))
    with TestClient(app) as c:
        assert c.get("/healthz").text == "ok"
        r = c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        assert r.status_code == 401
        assert "resource_metadata" in r.headers["www-authenticate"]
        m = c.get("/.well-known/oauth-protected-resource/mcp")
        assert m.status_code == 200
        assert m.json()["authorization_servers"][0].rstrip("/") == "https://sso.example.com/realms/example"
        # Without scopes_supported Claude requests every scope Keycloak advertises and
        # Keycloak rejects the login ("Invalid scopes"); advertise only what the client has.
        assert sorted(m.json()["scopes_supported"]) == ["email", "profile"]


async def test_tool_errors_are_reported_with_reason():
    from mcp.server.mcpserver.exceptions import ToolError

    from wiki_mcp.server import user_errors

    async def guard():
        raise GuardError("Page 'start' is not writable via MCP")

    async def missing():
        raise NotProvisioned("x@y")

    async def dw():
        raise DokuWikiError(133, "The page is currently locked")

    for fn, needle in [(guard, "not writable"), (missing, "x@y"), (dw, "locked")]:
        with pytest.raises(ToolError, match=needle):
            await user_errors(fn())


async def test_add_todo_cannot_close_the_tag_early(env):
    tools, wiki = env
    await tools.add_todo(CLAIMS, "a </todo> b <todo #>c")
    line = wiki.saves[-1][1].strip().splitlines()[-1]
    assert line.count("<todo") == 1 and line.count("</todo>") == 1
    assert line.endswith("</todo>")
