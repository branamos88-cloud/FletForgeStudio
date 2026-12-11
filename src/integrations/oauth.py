from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from flet.auth import OAuthProvider

try:  # Flet 1.x
    from flet.auth.providers import GitHubOAuthProvider
except ImportError:  # pragma: no cover - ältere Importpfade
    from flet.auth.providers.github_oauth_provider import (  # type: ignore
        GitHubOAuthProvider,
    )

DEFAULT_REDIRECT_URL = "http://127.0.0.1:8550/oauth_callback"


@dataclass
class OAuthStatus:
    github_configured: bool
    generic_configured: bool
    redirect_url: str

    @property
    def any_configured(self) -> bool:
        return self.github_configured or self.generic_configured


def _redirect_url() -> str:
    return os.getenv("OAUTH_REDIRECT_URL", DEFAULT_REDIRECT_URL).strip() or DEFAULT_REDIRECT_URL


def get_oauth_status() -> OAuthStatus:
    github_ok = bool(
        os.getenv("GITHUB_CLIENT_ID", "").strip()
        and os.getenv("GITHUB_CLIENT_SECRET", "").strip()
    )
    generic_ok = bool(
        os.getenv("GENERIC_OAUTH_CLIENT_ID", "").strip()
        and os.getenv("GENERIC_OAUTH_CLIENT_SECRET", "").strip()
        and os.getenv("GENERIC_OAUTH_AUTHORIZE_URL", "").strip()
        and os.getenv("GENERIC_OAUTH_TOKEN_URL", "").strip()
    )
    return OAuthStatus(
        github_configured=github_ok,
        generic_configured=generic_ok,
        redirect_url=_redirect_url(),
    )


def build_github_provider() -> GitHubOAuthProvider | None:
    client_id = os.getenv("GITHUB_CLIENT_ID", "").strip()
    client_secret = os.getenv("GITHUB_CLIENT_SECRET", "").strip()
    if not (client_id and client_secret):
        return None
    return GitHubOAuthProvider(
        client_id=client_id,
        client_secret=client_secret,
        redirect_url=_redirect_url(),
    )


def build_generic_oauth_provider() -> OAuthProvider | None:
    client_id = os.getenv("GENERIC_OAUTH_CLIENT_ID", "").strip()
    client_secret = os.getenv("GENERIC_OAUTH_CLIENT_SECRET", "").strip()
    authorize_url = os.getenv("GENERIC_OAUTH_AUTHORIZE_URL", "").strip()
    token_url = os.getenv("GENERIC_OAUTH_TOKEN_URL", "").strip()
    user_url = os.getenv("GENERIC_OAUTH_USER_URL", "").strip()
    scopes_raw = os.getenv("GENERIC_OAUTH_SCOPES", "openid profile email").strip()

    if not (client_id and client_secret and authorize_url and token_url):
        return None

    return OAuthProvider(
        client_id=client_id,
        client_secret=client_secret,
        authorization_endpoint=authorize_url,
        token_endpoint=token_url,
        redirect_url=_redirect_url(),
        user_endpoint=user_url or None,
        user_scopes=scopes_raw.split() if scopes_raw else [],
    )


def describe_auth(page: Any) -> str:
    """Formatiert eine kurze Statusmeldung aus ``page.auth``.

    ``page.auth`` liefert das ``Authorization``-Objekt der aktuellen Sitzung
    (oder ``None``).
    """
    auth = getattr(page, "auth", None)
    user = getattr(auth, "user", None)
    if isinstance(user, dict):
        label = (
            user.get("login")
            or user.get("preferred_username")
            or user.get("email")
            or user.get("name")
        )
        if label:
            return f"Angemeldet als {label}"
    if user:
        return "Angemeldet (OAuth2)"
    return "Nicht angemeldet"
