"""Einstiegspunkt von FletForge Studio.

Startvarianten
--------------
* Desktop/Android (Flet-App-Modus, kein Browser)::

      python src/main.py
      flet run src/main.py

* Web/PWA (FastAPI/Uvicorn, empfohlen für Drittanbieter-APIs & OAuth2)::

      flet run --web src/main.py --port 8550
      python src/main.py --web            # öffnet zusätzlich den Browser
      uvicorn src.main:asgi_app --host 0.0.0.0 --port 8550

Wichtig für Android: Beim APK-Build darf **kein** ``view=ft.AppView.WEB_BROWSER``
erzwungen werden – deshalb entscheidet ausschließlich ``main()`` und
``__main__`` startet ohne feste View.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import flet as ft  # noqa: E402

import bootstrap  # noqa: E402
from ui.studio_app import StudioApp  # noqa: E402

bootstrap.load_env()

REGISTRY, LOADED_PLUGINS = bootstrap.build_registry()
STORAGE = bootstrap.create_storage()
EXPORT_ROOT = bootstrap.export_dir()
ASSETS = bootstrap.assets_dir()


def main(page: ft.Page) -> None:
    """Wird von Flet pro Client/Sitzung aufgerufen."""
    app = StudioApp(
        page=page,
        storage=STORAGE,
        export_dir=EXPORT_ROOT,
        registry=REGISTRY,
        loaded_plugins=LOADED_PLUGINS,
    )
    app.mount()


# ASGI-App für Self-Hosting: uvicorn src.main:asgi_app --host 0.0.0.0 --port 8550
try:  # pragma: no cover - hängt von installiertem flet-web ab
    import flet.fastapi as flet_fastapi

    asgi_app = flet_fastapi.app(
        main,
        assets_dir=str(ASSETS),
        app_name="FletForge Studio",
        app_short_name="FletForge",
        app_description="Modulare Plattform für Flet-Apps, Dashboards und Widgets",
    )
except Exception:  # noqa: BLE001 - Web-Extras sind optional
    asgi_app = None  # type: ignore[assignment]


def _wants_web_browser(argv: list[str]) -> bool:
    return "--web" in argv or os.getenv("FLETFORGE_WEB_MODE", "").lower() in {
        "1",
        "true",
        "yes",
    }


def run() -> None:
    """Startet die App im passenden Modus (ohne Browser-Zwang)."""
    host = os.getenv("FLETFORGE_HOST", "0.0.0.0" if _wants_web_browser(sys.argv) else "127.0.0.1")
    port = int(os.getenv("FLETFORGE_PORT", "8550"))

    kwargs: dict[str, object] = {"assets_dir": str(ASSETS)}
    if _wants_web_browser(sys.argv):
        kwargs.update({"view": ft.AppView.WEB_BROWSER, "host": host, "port": port})
    ft.run(main, **kwargs)  # type: ignore[arg-type]


if __name__ == "__main__":
    run()
