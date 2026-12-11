"""Minimal async client for the DokuWiki JSON-RPC API (lib/exe/jsonrpc.php)."""

from __future__ import annotations

from typing import Any

import httpx


class DokuWikiError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(f"DokuWiki error {code}: {message}")
        self.code = code
        self.message = message


class DokuWiki:
    def __init__(self, base_url: str, token: str, client: httpx.AsyncClient | None = None):
        self.url = base_url.rstrip("/") + "/lib/exe/jsonrpc.php"
        self.token = token
        self.client = client

    async def call(self, method: str, **params: Any) -> Any:
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        headers = {"Authorization": f"Bearer {self.token}"}
        if self.client is not None:
            resp = await self.client.post(self.url, json=payload, headers=headers)
        else:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(self.url, json=payload, headers=headers)
        try:
            data = resp.json()
        except ValueError:
            data = None
        # DokuWiki answers API errors with HTTP 4xx and a JSON-RPC error body.
        err = data.get("error") if isinstance(data, dict) else None
        if err:
            raise DokuWikiError(int(err.get("code", 0)), str(err.get("message", "")))
        resp.raise_for_status()
        if not isinstance(data, dict):
            raise DokuWikiError(0, "unexpected non-JSON response from DokuWiki")
        return data.get("result")

    async def search(self, query: str) -> list[dict]:
        return await self.call("core.searchPages", query=query)

    async def list_pages(self, namespace: str, depth: int = 0) -> list[dict]:
        return await self.call("core.listPages", namespace=namespace, depth=depth)

    async def get_page(self, page: str, rev: int = 0) -> str:
        return await self.call("core.getPage", page=page, rev=rev)

    async def get_page_info(self, page: str, rev: int = 0) -> dict:
        return await self.call("core.getPageInfo", page=page, rev=rev, author=True)

    async def save_page(self, page: str, text: str, summary: str, isminor: bool = False) -> bool:
        return await self.call("core.savePage", page=page, text=text, summary=summary, isminor=isminor)

    async def append_page(self, page: str, text: str, summary: str, isminor: bool = False) -> bool:
        return await self.call("core.appendPage", page=page, text=text, summary=summary, isminor=isminor)

    async def recent_changes(self, timestamp: int = 0) -> list[dict]:
        return await self.call("core.getRecentPageChanges", timestamp=timestamp)

    async def page_history(self, page: str, first: int = 0) -> list[dict]:
        return await self.call("core.getPageHistory", page=page, first=first)

    async def who_am_i(self) -> dict:
        return await self.call("core.whoAmI")
