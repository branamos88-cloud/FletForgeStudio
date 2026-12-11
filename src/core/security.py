from __future__ import annotations

import asyncio
import ipaddress
import os
import re
import socket
from collections.abc import Iterable
from urllib.parse import urlparse

ENV_PATTERN = re.compile(r"\{\{ENV:([A-Z0-9_]+)\}\}")
SAFE_SLUG_PATTERN = re.compile(r"[^a-z0-9_-]+")

MAX_TITLE_LENGTH = 120
MAX_URL_LENGTH = 2000


class SecurityValidationError(ValueError):
    """Wird ausgelöst, wenn URLs, Pfade oder Eingaben Sicherheitsregeln verletzen."""


def allow_private_networks() -> bool:
    """Liest das Opt-in für lokale/private Netzwerke (z. B. Home Assistant)."""
    return os.getenv("FLETFORGE_ALLOW_PRIVATE_NET", "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def sanitize_slug(value: str, fallback: str = "project") -> str:
    """Erzeugt einen sicheren Dateinamen-Bestandteil (a-z, 0-9, -, _)."""
    cleaned = SAFE_SLUG_PATTERN.sub("-", value.strip().lower()).strip("-_")
    cleaned = re.sub(r"-{2,}", "-", cleaned)
    return cleaned[:48] or fallback


def sanitize_text(value: str, fallback: str = "", max_length: int = MAX_TITLE_LENGTH) -> str:
    """Entfernt Steuerzeichen und begrenzt die Länge einer Texteingabe."""
    cleaned = "".join(ch for ch in value if ch == "\n" or ch == "\t" or ch.isprintable())
    cleaned = cleaned.strip()
    return (cleaned or fallback)[:max_length]


def resolve_env_placeholders(raw: str) -> str:
    """Ersetzt ``{{ENV:VAR_NAME}}`` ausschließlich serverseitig aus ``os.environ``."""

    def _replace(match: re.Match[str]) -> str:
        return os.getenv(match.group(1), "")

    return ENV_PATTERN.sub(_replace, raw)


def env_placeholder_names(raw: str) -> list[str]:
    """Listet alle in einem Text referenzierten Umgebungsvariablen auf."""
    return sorted({m.group(1) for m in ENV_PATTERN.finditer(raw)})


def _check_ip_safety(ip_str: str, allow_private: bool) -> None:
    ip = ipaddress.ip_address(ip_str)
    if allow_private:
        return
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        raise SecurityValidationError(
            f"Ziel-IP '{ip_str}' liegt in einem privaten/lokalen Bereich. "
            "Setze FLETFORGE_ALLOW_PRIVATE_NET=true in .env, falls lokale Dienste "
            "wie Home Assistant oder ein lokales n8n erlaubt sein sollen."
        )


def _blocked_hostnames() -> set[str]:
    return {
        "localhost",
        "localhost.localdomain",
        "metadata",
        "metadata.google.internal",
        "instance-data",
        "kubernetes.default",
    }


def validate_outbound_url_sync(url: str, allow_private: bool | None = None) -> str:
    """Validiert Schema, Host und aufgelöste IP-Adressen gegen SSRF."""
    candidate = (url or "").strip()
    if not candidate:
        raise SecurityValidationError("URL darf nicht leer sein.")
    if len(candidate) > MAX_URL_LENGTH:
        raise SecurityValidationError("URL ist zu lang.")

    parsed = urlparse(candidate)
    if parsed.scheme not in ("http", "https"):
        raise SecurityValidationError("Nur http:// und https:// URLs sind erlaubt.")
    if not parsed.hostname:
        raise SecurityValidationError("URL enthält keinen gültigen Hostnamen.")
    if parsed.username or parsed.password:
        raise SecurityValidationError(
            "Zugangsdaten dürfen nicht in der URL stehen – nutze Header mit {{ENV:NAME}}."
        )

    private_ok = allow_private_networks() if allow_private is None else allow_private
    host = parsed.hostname

    # Direkte IP-Angabe prüfen
    try:
        _check_ip_safety(host.strip("[]"), private_ok)
        return candidate
    except ValueError:
        pass

    if not private_ok and host.lower().rstrip(".") in _blocked_hostnames():
        raise SecurityValidationError(
            f"Zugriff auf '{host}' ist standardmäßig gesperrt "
            "(FLETFORGE_ALLOW_PRIVATE_NET=false)."
        )

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise SecurityValidationError(
            f"Host '{host}' konnte nicht aufgelöst werden: {exc}"
        ) from exc

    resolved: set[str] = set()
    for info in infos:
        sockaddr = info[4]
        if sockaddr:
            resolved.add(sockaddr[0])
    if not resolved:
        raise SecurityValidationError(f"Host '{host}' lieferte keine IP-Adresse.")
    for ip_str in sorted(resolved):
        try:
            _check_ip_safety(ip_str, private_ok)
        except ValueError as exc:  # ipaddress-Fehler
            raise SecurityValidationError(f"Ungültige IP-Adresse '{ip_str}'.") from exc

    return candidate


async def validate_outbound_url(url: str, allow_private: bool | None = None) -> str:
    """Async-Wrapper für die DNS-Auflösung (blockiert den Flet-Event-Loop nicht)."""
    return await asyncio.to_thread(validate_outbound_url_sync, url, allow_private)


def collect_urls(project_dict: dict) -> Iterable[str]:
    """Sammelt alle URLs eines Blueprints (für Sicherheits- und Exportprüfungen)."""
    for integration in project_dict.get("integrations") or []:
        if isinstance(integration, dict) and integration.get("url"):
            yield str(integration["url"])
