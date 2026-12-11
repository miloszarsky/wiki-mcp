import json

import httpx
import pytest
import respx

from wiki_mcp.dokuwiki import DokuWiki, DokuWikiError

URL = "http://wiki.test/lib/exe/jsonrpc.php"


@respx.mock
async def test_call_sends_bearer_and_jsonrpc():
    route = respx.post(URL).mock(return_value=httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": "x"}))
    dw = DokuWiki("http://wiki.test", "TOK")
    assert await dw.call("core.getPage", page="a:b") == "x"
    req = route.calls.last.request
    assert req.headers["Authorization"] == "Bearer TOK"
    body = json.loads(req.content)
    assert body["method"] == "core.getPage"
    assert body["params"] == {"page": "a:b"}
    assert body["jsonrpc"] == "2.0"


@respx.mock
async def test_error_raises():
    respx.post(URL).mock(return_value=httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "error": {"code": 133, "message": "locked"}}))
    with pytest.raises(DokuWikiError) as e:
        await DokuWiki("http://wiki.test", "T").call("core.savePage", page="x", text="y")
    assert e.value.code == 133


@respx.mock
async def test_get_page_returns_text():
    route = respx.post(URL).mock(return_value=httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": "# A\n"}))
    assert await DokuWiki("http://wiki.test", "T").get_page("navody:a") == "# A\n"
    assert json.loads(route.calls.last.request.content)["params"] == {"page": "navody:a", "rev": 0}
