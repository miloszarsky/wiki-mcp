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


@respx.mock
async def test_error_with_http_400_raises_dokuwiki_error():
    # DokuWiki answers API errors (e.g. page does not exist) with HTTP 400 + JSON-RPC error body.
    respx.post(URL).mock(return_value=httpx.Response(400, json={"jsonrpc": "2.0", "id": 1, "error": {"code": 121, "message": "The requested page does not exist"}}))
    with pytest.raises(DokuWikiError) as e:
        await DokuWiki("http://wiki.test", "T").get_page_info("poznamky:x")
    assert e.value.code == 121


@respx.mock
async def test_http_error_without_jsonrpc_body_raises_http_error():
    respx.post(URL).mock(return_value=httpx.Response(502, text="Bad Gateway"))
    with pytest.raises(httpx.HTTPStatusError):
        await DokuWiki("http://wiki.test", "T").get_page("x")
