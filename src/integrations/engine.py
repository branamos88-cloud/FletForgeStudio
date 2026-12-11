from __future__ import annotations

import ssl
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import httpx

from core.models import IntegrationConfig
from core.security import (
    SecurityValidationError,
    resolve_env_placeholders,
    validate_outbound_url,
)

DEFAULT_USER_AGENT = "FletForgeStudio/0.3 (+https://github.com/flet-dev/flet)"
ALLOWED_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE"})


@dataclass
class IntegrationResult:
    ok: bool
    status_code: int | None
    extracted_value: str
    raw_preview: str
    error: str = ""
    duration_ms: int = 0

    def summary(self, response_path: str = "") -> str:
        if not self.ok:
            missing = f" HTTP-Status: {self.status_code}" if self.status_code else ""
            return f"Fehler: {self.error}{missing}"
        label = response_path or "Rohdaten"
        return f"HTTP {self.status_code} • {label} = {self.extracted_value}"


def extract_json_path(data: Any, path: str) -> Any:
    """Extrahiert verschachtelte Felder über Punkt-Notation.

    Beispiele: ``current.temperature_2m``, ``items.0.name``, ``package.downloads.total``.
    """
    cleaned = (path or "").strip()
    if not cleaned:
        return data

    current = data
    for segment in cleaned.split("."):
        if isinstance(current, dict) and segment in current:
            current = current[segment]
        elif isinstance(current, list) and segment.lstrip("-").isdigit():
            idx = int(segment)
            if -len(current) <= idx < len(current):
                current = current[idx]
            else:
                return None
        else:
            return None
    return current


def _merge_headers(config_headers: dict[str, str], override: dict[str, str] | None) -> dict[str, str]:
    headers = {k: resolve_env_placeholders(v) for k, v in config_headers.items() if k.strip()}
    if not any(k.lower() == "user-agent" for k in headers):
        headers["User-Agent"] = DEFAULT_USER_AGENT
    if override:
        headers.update({str(k): str(v) for k, v in override.items()})
    return headers


def build_ssl_context() -> ssl.SSLContext:
    """SSL-Kontext aus System-CAs **und** certifi-Bundle.

    Android bringt oft keinen vollständigen Zertifikatsspeicher für Python mit,
    deshalb wird certifi zusätzlich geladen – umgekehrt bleiben so Firmen-/
    System-Proxys (eigene Root-CAs) weiterhin gültig.
    """
    context = ssl.create_default_context()
    try:
        import certifi

        context.load_verify_locations(cafile=certifi.where())
    except Exception:  # pragma: no cover - certifi ist Pflichtabhängigkeit
        pass
    return context


def build_async_client(timeout_seconds: float) -> httpx.AsyncClient:
    """Erzeugt einen HTTP-Client mit CA-Bundle inkl. certifi (wichtig auf Android)."""
    return httpx.AsyncClient(
        timeout=timeout_seconds,
        follow_redirects=False,
        verify=build_ssl_context(),
    )


async def execute_integration(
    config: IntegrationConfig,
    override_payload: str | None = None,
    timeout_seconds: float = 12.0,
    extra_headers: dict[str, str] | None = None,
) -> IntegrationResult:
    """Führt REST-Abfragen/Webhooks asynchron, SSRF-geschützt und Rate-Limit-bewusst aus."""
    resolved_url = resolve_env_placeholders(config.url)
    try:
        safe_url = await validate_outbound_url(resolved_url)
    except SecurityValidationError as exc:
        return IntegrationResult(False, None, "", "", error=str(exc))

    method = (config.method or "GET").upper()
    if method not in ALLOWED_METHODS:
        return IntegrationResult(
            False, None, "", "", error=f"Nicht unterstützte HTTP-Methode: {method}"
        )

    headers = _merge_headers(config.headers, extra_headers)
    body_text = (
        override_payload
        if override_payload is not None
        else resolve_env_placeholders(config.body_template)
    )

    try:
        async with build_async_client(timeout_seconds) as client:
            if method == "GET":
                response = await client.get(safe_url, headers=headers)
            elif body_text:
                response = await client.request(
                    method, safe_url, headers=headers, content=body_text.encode("utf-8")
                )
            else:
                response = await client.request(method, safe_url, headers=headers)
    except httpx.TimeoutException:
        return IntegrationResult(
            False, None, "", "", error=f"Zeitüberschreitung nach {timeout_seconds:.0f}s."
        )
    except httpx.HTTPError as exc:
        return IntegrationResult(False, None, "", "", error=f"HTTP-Fehler: {exc}")

    raw_text = response.text[:2000]
    status = response.status_code

    if 300 <= status < 400:
        location = response.headers.get("location", "")
        return IntegrationResult(
            False,
            status,
            "",
            raw_text,
            error=(
                f"Weiterleitung (HTTP {status}) nach '{location}' wurde aus "
                "Sicherheitsgründen nicht automatisch verfolgt."
            ),
        )

    if status == 429:
        retry_after = response.headers.get("retry-after", "")
        hint = f" Bitte mindestens {retry_after}s warten." if retry_after else ""
        return IntegrationResult(
            False,
            status,
            "",
            raw_text,
            error=f"Rate-Limit der Ziel-API erreicht (HTTP 429).{hint}",
        )

    if status >= 400:
        return IntegrationResult(
            False, status, "", raw_text, error=f"Server antwortete mit HTTP {status}."
        )

    extracted_str = raw_text[:300]
    try:
        parsed_json = response.json()
    except ValueError:
        pass
    else:
        extracted = extract_json_path(parsed_json, config.response_path)
        extracted_str = _stringify(extracted)

    return IntegrationResult(True, status, extracted_str, raw_text)


def _stringify(value: Any) -> str:
    if value is None:
        return "Pfad nicht gefunden"
    if isinstance(value, (dict, list)):
        import json

        return json.dumps(value, ensure_ascii=False)[:300]
    return str(value)


def missing_env_vars(config: IntegrationConfig) -> list[str]:
    """Listet referenzierte, aber nicht gesetzte Umgebungsvariablen eines Konnektors."""
    import os

    from core.security import env_placeholder_names

    texts: Iterable[str] = [config.url, config.body_template, *config.headers.values()]
    names: set[str] = set()
    for text in texts:
        names.update(env_placeholder_names(text or ""))
    return sorted(n for n in names if not os.getenv(n))
