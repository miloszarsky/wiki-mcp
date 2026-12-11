"""MCP server app: Streamable HTTP at /mcp, OAuth resource server backed by Keycloak."""

from __future__ import annotations

import logging
from collections.abc import Awaitable
from typing import Any, TypeVar

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import PlainTextResponse

from .auth import KeycloakVerifier, NotProvisioned, UserMap
from .config import Config
from .dokuwiki import DokuWikiError
from .guards import GuardError
from .tools import WikiTools

log = logging.getLogger("wiki_mcp")
T = TypeVar("T")

INSTRUCTIONS = """\
Osobní DokuWiki (wiki.example.com) s postupy a poznámkami. Pravidla:
- Struktura: navody:<technologie>:<tema> (obecné postupy), projekty:<projekt>:<tema> (specifické
  pro zákazníka), poznamky:todo (úkoly) a poznamky:<tema> (rozpracované věci; po dokončení přesunout
  do navody/projekty).
- Syntaxe Markdown (md+dw). První řádek stránky je nadpis '# Název', pak jednou větou k čemu,
  pak kroky s příkazy v blocích kódu.
- NIKDY neukládej hesla, tokeny ani klíče. Použij zástupné hodnoty <HESLO>, <TOKEN>, <…>.
- Před úpravou existující stránky ji přečti (read_page) a při ukládání pošli base_rev,
  ať nepřepíšeš cizí změnu. Raději doplň (append_to_page) než přepisuj.
- Krátké úkoly přidávej přes add_todo, průběžné poznámky k rozpracované věci přes add_note.
- Zapisovat lze jen do navody:, projekty:, poznamky:. Mazání není podporováno.
"""


async def user_errors(coro: Awaitable[T]) -> T:
    """Turn expected failures into ToolError so the client sees the reason."""
    try:
        return await coro
    except (GuardError, NotProvisioned, DokuWikiError, PermissionError) as e:
        raise ToolError(str(e)) from e


def build_app(cfg: Config):
    users = UserMap.load(cfg.users_file)
    tools = WikiTools(cfg, users)
    server = MCPServer(
        name="wiki-mcp",
        instructions=INSTRUCTIONS,
        token_verifier=KeycloakVerifier(cfg.issuer, cfg.resource, cfg.required_group),
        auth=AuthSettings(
            issuer_url=cfg.issuer,
            resource_server_url=cfg.resource,
            # Advertised as scopes_supported: without it Claude asks for every scope the realm
            # offers and Keycloak rejects the login. Both user and aiagent tokens carry these.
            required_scopes=["profile", "email"],
            validate_token_resource=False,  # KeycloakVerifier checks `aud` itself
        ),
    )

    def claims() -> dict[str, Any]:
        token = get_access_token()
        if token is None or not token.claims:
            raise PermissionError("not authenticated")
        return token.claims

    @server.tool()
    async def search(query: str, namespace: str | None = None) -> list[dict]:
        """Fulltextové hledání ve wiki. Volitelně omezit na sekci (např. 'navody:kubernetes')."""
        return await user_errors(tools.search(claims(), query, namespace))

    @server.tool()
    async def list_pages(namespace: str) -> list[dict]:
        """Seznam stránek v sekci (např. 'navody', 'projekty:acme', 'poznamky')."""
        return await user_errors(tools.list_pages(claims(), namespace))

    @server.tool()
    async def read_page(id: str, rev: int = 0) -> dict:
        """Obsah stránky (Markdown) a její aktuální revize (předej ji jako base_rev při ukládání)."""
        return await user_errors(tools.read_page(claims(), id, rev))

    @server.tool()
    async def save_page(id: str, text: str, summary: str, base_rev: int | None = None) -> dict:
        """Vytvoří nebo přepíše stránku. U existující stránky pošli base_rev z read_page."""
        return await user_errors(tools.save_page(claims(), id, text, summary, base_rev))

    @server.tool()
    async def append_to_page(id: str, text: str, summary: str) -> dict:
        """Připojí text na konec stránky (založí ji, pokud neexistuje)."""
        return await user_errors(tools.append_to_page(claims(), id, text, summary))

    @server.tool()
    async def recent_changes(since_days: int = 7) -> list[dict]:
        """Poslední změny ve wiki za zadaný počet dní."""
        return await user_errors(tools.recent_changes(claims(), since_days))

    @server.tool()
    async def page_history(id: str) -> list[dict]:
        """Historie revizí stránky."""
        return await user_errors(tools.page_history(claims(), id))

    @server.tool()
    async def add_todo(text: str, project: str | None = None) -> dict:
        """Přidá úkol do poznamky:todo (volitelně s odkazem na projekt)."""
        return await user_errors(tools.add_todo(claims(), text, project))

    @server.tool()
    async def add_note(topic: str, text: str) -> dict:
        """Přidá datovaný záznam na stránku poznamky:<topic> (založí ji, pokud neexistuje)."""
        return await user_errors(tools.add_note(claims(), topic, text))

    @server.custom_route("/healthz", methods=["GET"])
    async def healthz(_: Request) -> PlainTextResponse:
        return PlainTextResponse("ok")

    return server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=cfg.allowed_hosts,
            allowed_origins=[cfg.public_url, "https://claude.ai"],
        ),
    )
