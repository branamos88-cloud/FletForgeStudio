"""Gemeinsamer Startcode für Web/PWA, Desktop und Android.

Enthält *keine* Flet-spezifische Startlogik, damit der Einstiegspunkt
(``src/main.py``) frei wählbar bleibt und der Android-Build nicht an
``if __name__ == "__main__"`` scheitert.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from core.storage import ProjectStorage
from plugins.builtin_widgets import register_builtin_widgets
from plugins.catalog_widgets import register_catalog_widgets
from plugins.registry import PluginRegistry

APP_NAME = "FletForge Studio"
APP_VERSION = "0.3.0"


def project_root() -> Path:
    """Ermittelt das Projektverzeichnis (Elternordner von ``src``)."""
    return Path(__file__).resolve().parent.parent


def _pick_writable_dir(candidates: list[Path], fallback: Path) -> Path:
    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".write-test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return candidate
        except OSError:
            continue
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def data_dir() -> Path:
    """Schreibbarer Speicherort für Projekte (Android/iOS: App-Speicher)."""
    override = os.getenv("FLETFORGE_DATA_DIR", "").strip()
    candidates: list[Path] = []
    if override:
        candidates.append(Path(override).expanduser())
    storage_data = os.getenv("FLET_APP_STORAGE_DATA", "").strip()
    if storage_data:
        candidates.append(Path(storage_data) / "fletforge")
    candidates.append(project_root() / "data" / "projects")
    return _pick_writable_dir(candidates, Path.cwd() / "fletforge-data")


def export_dir() -> Path:
    """Schreibbarer Speicherort für exportierte Projekte."""
    override = os.getenv("FLETFORGE_EXPORT_DIR", "").strip()
    candidates: list[Path] = []
    if override:
        candidates.append(Path(override).expanduser())
    storage_data = os.getenv("FLET_APP_STORAGE_DATA", "").strip()
    if storage_data:
        candidates.append(Path(storage_data) / "fletforge" / "exports")
    candidates.append(project_root() / "exports")
    return _pick_writable_dir(candidates, Path.cwd() / "fletforge-exports")


def assets_dir() -> Path:
    return project_root() / "assets"


def custom_plugins_dir() -> Path:
    return project_root() / "plugins_custom"


def load_env() -> None:
    """Lädt die optionale .env-Datei (Secrets bleiben immer serverseitig)."""
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover
        return
    for candidate in (project_root() / ".env", Path.cwd() / ".env"):
        if candidate.exists():
            load_dotenv(candidate, override=False)
            return


def build_registry() -> tuple[PluginRegistry, list[str]]:
    registry = PluginRegistry()
    register_builtin_widgets(registry)
    register_catalog_widgets(registry)
    loaded = registry.load_external_plugins(custom_plugins_dir())
    return registry, loaded


def create_storage() -> ProjectStorage:
    return ProjectStorage(data_dir())


def environment_summary() -> dict[str, str]:
    return {
        "version": APP_VERSION,
        "python": sys.version.split()[0],
        "data_dir": str(data_dir()),
        "export_dir": str(export_dir()),
        "assets_dir": str(assets_dir()),
    }
