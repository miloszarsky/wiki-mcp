"""Checks applied before anything is written to the wiki."""

from __future__ import annotations

import re


class GuardError(Exception):
    pass


_SECRETS: list[tuple[str, re.Pattern[str]]] = [
    ("GitLab token", re.compile(r"glpat-[A-Za-z0-9_-]{20}")),
    ("AWS access key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("GitHub token", re.compile(r"gh[pousr]_[A-Za-z0-9]{36}")),
    ("Slack token", re.compile(r"xox[abpr]-[A-Za-z0-9-]+")),
    (
        "password or token value",
        re.compile(r"(?i)\b(password|passwd|heslo|secret|token)\s*[:=]\s*['\"]?(?![<$])[^\s'\"<]{8,}"),
    ),
]


def check_writable(page_id: str, namespaces: list[str]) -> str:
    """Normalise a page id and make sure it lies in a writable namespace."""
    pid = page_id.strip().lower().replace("/", ":").strip(":")
    parts = [p for p in pid.split(":") if p]
    if len(parts) < 2 or parts[0] not in namespaces:
        raise GuardError(
            f"Page '{page_id}' is not writable via MCP; allowed namespaces: {', '.join(namespaces)}"
        )
    return ":".join(parts)


def check_text(text: str) -> None:
    if not text or not text.strip():
        raise GuardError("Refusing empty text (DokuWiki would delete the page).")
    for kind, pattern in _SECRETS:
        if pattern.search(text):
            raise GuardError(
                f"Text looks like it contains a secret ({kind}). Replace it with a placeholder "
                "such as <HESLO> or <TOKEN>; secrets belong in the password manager."
            )


def summary(text: str) -> str:
    return ("[mcp] " + text.strip())[:255]
