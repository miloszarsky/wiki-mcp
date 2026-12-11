"""Wiki operations exposed as MCP tools. Each call runs as the caller's DokuWiki user."""

from __future__ import annotations

import re
import time
import unicodedata
from collections.abc import Callable
from typing import Any

from .auth import UserMap
from .config import Config
from .dokuwiki import DokuWiki, DokuWikiError
from .guards import GuardError, check_text, check_writable, summary

TODO_PAGE = "poznamky:todo"


def slug(text: str) -> str:
    """Page-name part similar to DokuWiki cleanID (ASCII, lower case, underscores)."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9._-]+", "_", ascii_text.lower()).strip("_.-")
    if not s:
        raise GuardError(f"Cannot build a page name from '{text}'")
    return s


class WikiTools:
    def __init__(self, cfg: Config, users: UserMap, dw_factory: Callable[[str], Any] | None = None):
        self.cfg = cfg
        self.users = users
        self.dw_factory = dw_factory or (lambda token: DokuWiki(cfg.wiki_url, token))

    def _dw(self, claims: dict[str, Any]):
        _user, token = self.users.lookup(claims)
        return self.dw_factory(token)

    async def _revision(self, dw, page: str) -> int | None:
        try:
            return int((await dw.get_page_info(page)).get("revision") or 0)
        except DokuWikiError as e:
            if e.code == 121:  # page does not exist
                return None
            raise

    # --- read -------------------------------------------------------------

    async def search(self, claims, query: str, namespace: str | None = None) -> list[dict]:
        hits = await self._dw(claims).search(query)
        if namespace:
            prefix = namespace.strip(":").lower() + ":"
            hits = [h for h in hits if h.get("id", "").startswith(prefix)]
        return [
            {"id": h.get("id"), "title": h.get("title"), "snippet": h.get("snippet", "")}
            for h in hits[:20]
        ]

    async def list_pages(self, claims, namespace: str) -> list[dict]:
        pages = await self._dw(claims).list_pages(namespace.strip(":").lower(), 0)
        return [
            {"id": p.get("id"), "title": p.get("title"), "lastModified": p.get("revision")}
            for p in pages
        ]

    async def read_page(self, claims, id: str, rev: int = 0) -> dict:
        dw = self._dw(claims)
        page = id.strip().strip(":").lower()
        text = await dw.get_page(page, rev)
        current = await self._revision(dw, page)
        return {"id": page, "rev": rev or current or 0, "text": text}

    async def recent_changes(self, claims, since_days: int = 7) -> list[dict]:
        since = int(time.time()) - int(since_days) * 86400
        changes = await self._dw(claims).recent_changes(since)
        keys = ("id", "revision", "author", "summary", "type")
        return [{k: c.get(k) for k in keys} for c in changes]

    async def page_history(self, claims, id: str) -> list[dict]:
        hist = await self._dw(claims).page_history(id.strip().strip(":").lower())
        keys = ("revision", "author", "summary", "type", "sizechange")
        return [{k: h.get(k) for k in keys} for h in hist]

    # --- write ------------------------------------------------------------

    async def save_page(self, claims, id: str, text: str, summary_text: str, base_rev: int | None = None) -> dict:
        page = check_writable(id, self.cfg.write_namespaces)
        check_text(text)
        dw = self._dw(claims)
        if base_rev is not None:
            current = await self._revision(dw, page)
            if (current or 0) != int(base_rev):
                raise GuardError(
                    f"conflict: page {page} changed since rev {base_rev} (now {current}); read it again and merge."
                )
        await dw.save_page(page, text, summary(summary_text))
        return {"id": page, "rev": await self._revision(dw, page)}

    async def append_to_page(self, claims, id: str, text: str, summary_text: str) -> dict:
        page = check_writable(id, self.cfg.write_namespaces)
        check_text(text)
        dw = self._dw(claims)
        await dw.append_page(page, text if text.endswith("\n") else text + "\n", summary(summary_text))
        return {"id": page, "rev": await self._revision(dw, page)}

    async def add_todo(self, claims, text: str, project: str | None = None) -> dict:
        line = re.sub(r"</?todo\b[^>]*>", "", text.strip().replace("\n", " ")).strip()
        check_text(line)
        # DokuWiki todo plugin: a clickable checkbox; links are not rendered inside the tag.
        entry = f"- <todo start:{time.strftime('%Y-%m-%d')}>{line}</todo>"
        if project:
            entry += f" → [[projekty:{slug(project)}:start]]"
        entry += "\n"
        dw = self._dw(claims)
        if await self._revision(dw, TODO_PAGE) is None:
            entry = "# TODO\n\nRozpracované úkoly. Hotové stačí zaškrtnout.\n\n" + entry
        await dw.append_page(TODO_PAGE, entry, summary(f"todo: {line[:80]}"))
        return {"id": TODO_PAGE, "added": entry.strip().splitlines()[-1]}

    async def add_note(self, claims, topic: str, text: str) -> dict:
        page = check_writable(f"poznamky:{slug(topic)}", self.cfg.write_namespaces)
        check_text(text)
        entry = f"\n## {time.strftime('%Y-%m-%d %H:%M')}\n\n{text.strip()}\n"
        dw = self._dw(claims)
        if await self._revision(dw, page) is None:
            entry = f"# {topic.strip()}\n" + entry
        await dw.append_page(page, entry, summary(f"poznámka: {topic.strip()[:80]}"))
        return {"id": page, "rev": await self._revision(dw, page)}
