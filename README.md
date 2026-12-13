# wiki-mcp

[MCP](https://modelcontextprotocol.io) server for [DokuWiki](https://www.dokuwiki.org) with
Keycloak (OIDC) single sign-on. Claude (claude.ai, desktop, mobile, Claude Code) signs in with the
user's Keycloak account; every read and write then runs as **that user's DokuWiki account**,
so page history shows the real author and DokuWiki ACLs apply.

```
Claude ──OAuth (code + PKCE)──> Keycloak
   └──Streamable HTTP /mcp──> wiki-mcp ──JSON-RPC (user's DokuWiki JWT)──> DokuWiki
```

## Tools

`search`, `list_pages`, `read_page`, `save_page` (with optimistic `base_rev` check),
`append_to_page`, `recent_changes`, `page_history`, `add_todo` (→ `poznamky:todo`),
`add_note` (→ `poznamky:<topic>`).

Writes are restricted to `WRITE_NAMESPACES`; empty texts (which would delete a page) and texts
that look like secrets are refused; edit summaries get an `[mcp]` prefix. No delete, no media.

## How auth works

* The server is an OAuth 2.0 resource server and publishes RFC 9728 metadata at
  `/.well-known/oauth-protected-resource/mcp` pointing to the Keycloak realm.
* Access tokens must be RS256, issued by `ISSUER`, contain `RESOURCE` in `aud`
  (Keycloak audience mapper) and the group `REQUIRED_GROUP` in `groups` (group mapper).
* The token's `email` (users) or `preferred_username` (service accounts) is looked up in
  `users.json`, which holds the DokuWiki user and its DokuWiki API token
  (`{"<email>": {"user": "<wiki user>", "token": "<jwt>"}}`). Create entries with
  [`deploy/provision-user.sh`](deploy/provision-user.sh); it also adds the user to DokuWiki's
  `remoteuser` setting. The file is re-read when it changes.

## Configuration (environment)

| Variable | Default |
|---|---|
| `PUBLIC_URL` | **required**, e.g. `https://wiki.example.com` |
| `ISSUER` | **required**, e.g. `https://sso.example.com/realms/example` |
| `RESOURCE` | `<PUBLIC_URL>/mcp` |
| `ALLOWED_HOSTS` | `<host of PUBLIC_URL>,wiki-mcp:8000,localhost:8000` |
| `WIKI_URL` | `http://dokuwiki:80` |
| `REQUIRED_GROUP` | `wiki-mcp` |
| `USERS_FILE` | `/run/secrets/users.json` |
| `WRITE_NAMESPACES` | `navody,projekty,poznamky` |

DokuWiki needs `$conf['remote'] = 1`. See [`deploy/compose.example.yml`](deploy/compose.example.yml).

## Connecting Claude

* **claude.ai / desktop:** Settings → Connectors → Add custom connector → URL
  `https://wiki.example.com/mcp`, Advanced: OAuth client ID/secret of the Keycloak client.
* **Claude Code:**
  `claude mcp add --transport http wiki https://wiki.example.com/mcp --client-id wiki-mcp --client-secret --callback-port 33418`

## Development

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[test]' && .venv/bin/pytest -q
```

CI builds every push without cache, blocks on fixable HIGH/CRITICAL Trivy findings, publishes
to GHCR on release and rescans weekly (automatic patch release when a rebuild fixes CVEs).
