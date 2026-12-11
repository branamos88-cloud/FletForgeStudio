from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any

from core.security import SecurityValidationError, validate_outbound_url
from integrations.engine import build_async_client

REPO_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
HEADING_PATTERN = re.compile(r"^(#{1,4})\s+(.+?)\s*$")
LINK_BULLET_PATTERN = re.compile(
    r"^\s*[-*+]\s+\[([^\]]+)\]\((https?://[^)\s]+)\)(?:\s*[-–—:]\s*(.*))?$"
)
TOC_LINK_PATTERN = re.compile(r"^\[([^\]]+)\]\(#[^)]+\)$")

CACHE_TTL_SECONDS = 900.0
CACHE_MAX_ENTRIES = 32


@dataclass(frozen=True)
class AwesomeItem:
    section: str
    name: str
    url: str
    description: str


@dataclass
class AwesomeLoadResult:
    ok: bool
    repo: str
    items: list[AwesomeItem] = field(default_factory=list)
    from_cache: bool = False
    error: str = ""


_CACHE: dict[str, tuple[float, list[AwesomeItem]]] = {}


def clear_cache() -> None:
    _CACHE.clear()


def parse_awesome_markdown(markdown_text: str, max_items: int = 500) -> list[AwesomeItem]:
    """Extrahiert Link-Einträge samt Abschnittsüberschrift aus Awesome-Markdown."""
    items: list[AwesomeItem] = []
    current_section = "Allgemein"

    for raw_line in (markdown_text or "").splitlines():
        line = raw_line.rstrip()
        heading = HEADING_PATTERN.match(line)
        if heading:
            title = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", heading.group(2)).strip()
            title = re.sub(r"^[^\wÄÖÜäöü]+", "", title).strip()
            if title:
                current_section = title[:80]
            continue

        match = LINK_BULLET_PATTERN.match(line)
        if not match:
            continue
        name = match.group(1).strip()
        url = match.group(2).strip()
        description = (match.group(3) or "").strip()
        if not name or TOC_LINK_PATTERN.match(line.strip()):
            continue
        if "img.shields.io" in url or "badge" in url.lower():
            continue
        items.append(
            AwesomeItem(
                section=current_section,
                name=name[:120],
                url=url,
                description=description[:200],
            )
        )
        if len(items) >= max_items:
            break

    return items


def filter_items(items: list[AwesomeItem], query: str, limit: int = 50) -> list[AwesomeItem]:
    needle = (query or "").strip().lower()
    if not needle:
        return items[:limit]
    result: list[AwesomeItem] = []
    for item in items:
        haystack = f"{item.name} {item.description} {item.section}".lower()
        if needle in haystack:
            result.append(item)
            if len(result) >= limit:
                break
    return result


async def fetch_awesome_list(
    repo: str,
    force_refresh: bool = False,
    github_token: str | None = None,
    max_items: int = 500,
) -> AwesomeLoadResult:
    """Lädt das README einer Awesome-Liste über die offizielle GitHub-API."""
    cleaned = (repo or "").strip().strip("/")
    if not REPO_PATTERN.match(cleaned):
        return AwesomeLoadResult(
            ok=False,
            repo=cleaned,
            error="Ungültiges Repo-Format. Erwartet wird 'owner/repo'.",
        )

    now = time.monotonic()
    if not force_refresh:
        cached = _CACHE.get(cleaned)
        if cached and now - cached[0] < CACHE_TTL_SECONDS:
            return AwesomeLoadResult(ok=True, repo=cleaned, items=cached[1], from_cache=True)

    url = f"https://api.github.com/repos/{cleaned}/readme"
    try:
        safe_url = await validate_outbound_url(url)
    except SecurityValidationError as exc:
        return AwesomeLoadResult(ok=False, repo=cleaned, error=str(exc))

    headers: dict[str, Any] = {
        "Accept": "application/vnd.github.raw+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    try:
        async with build_async_client(15.0) as client:
            response = await client.get(safe_url, headers=headers)
    except Exception as exc:  # noqa: BLE001 - Netzwerkfehler jeder Art abfangen
        return AwesomeLoadResult(ok=False, repo=cleaned, error=f"Netzwerkfehler: {exc}")

    if response.status_code in (403, 429):
        retry_after = response.headers.get("retry-after", "")
        hint = f" (Retry-After: {retry_after}s)" if retry_after else ""
        return AwesomeLoadResult(
            ok=False,
            repo=cleaned,
            error=(
                f"GitHub-Rate-Limit erreicht (HTTP {response.status_code}){hint}. "
                "Optional GITHUB_TOKEN in .env setzen."
            ),
        )

    if response.status_code == 404:
        return AwesomeLoadResult(
            ok=False, repo=cleaned, error=f"Repository '{cleaned}' oder README nicht gefunden."
        )

    if response.status_code != 200:
        return AwesomeLoadResult(
            ok=False,
            repo=cleaned,
            error=f"README für '{cleaned}' konnte nicht geladen werden (HTTP {response.status_code}).",
        )

    parsed = parse_awesome_markdown(response.text, max_items=max_items)
    if len(_CACHE) >= CACHE_MAX_ENTRIES:
        _CACHE.pop(next(iter(_CACHE)))
    _CACHE[cleaned] = (now, parsed)
    return AwesomeLoadResult(ok=True, repo=cleaned, items=parsed, from_cache=False)
