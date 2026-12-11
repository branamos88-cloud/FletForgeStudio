#!/usr/bin/env python3
"""Integritätsprüfung für FletForge Studio (läuft lokal und in der CI).

Prüft:
1. alle Pflichtdateien vorhanden,
2. Python-Syntax aller Quelldateien,
3. Manifest-/Icon-Gültigkeit,
4. installierte Laufzeitabhängigkeiten,
5. dass die UI Module in beiden Layouts rendert (headless, ohne Netzwerk).

Exit-Code 0 = alles in Ordnung, 1 = mindestens ein Befund.
"""

from __future__ import annotations

import json
import py_compile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

REQUIRED_FILES = [
    "pyproject.toml",
    "README.md",
    ".env.example",
    "assets/manifest.json",
    "assets/icon.png",
    "assets/icons/icon-192.png",
    "assets/icons/icon-512.png",
    "src/main.py",
    "src/bootstrap.py",
    "src/core/__init__.py",
    "src/core/models.py",
    "src/core/security.py",
    "src/core/storage.py",
    "src/core/codegen.py",
    "src/core/components.py",
    "src/core/snapshots.py",
    "src/core/workspace.py",
    "src/integrations/__init__.py",
    "src/integrations/engine.py",
    "src/integrations/oauth.py",
    "src/integrations/catalog.py",
    "src/integrations/awesome_loader.py",
    "src/plugins/__init__.py",
    "src/plugins/registry.py",
    "src/plugins/builtin_widgets.py",
    "src/plugins/catalog_widgets.py",
    "src/ui/__init__.py",
    "src/ui/studio_app.py",
    "tests/conftest.py",
    "tests/test_core.py",
    "tests/test_catalog.py",
    "tests/test_components.py",
    ".github/workflows/build-android-apk.yml",
]

REQUIRED_MODULES = ["flet", "httpx", "certifi", "dotenv"]


def check_files(errors: list[str]) -> None:
    for relative in REQUIRED_FILES:
        path = ROOT / relative
        if not path.exists():
            errors.append(f"Fehlende Datei: {relative}")
            continue
        if path.suffix == ".py":
            try:
                py_compile.compile(str(path), doraise=True)
            except py_compile.PyCompileError as exc:
                errors.append(f"Syntaxfehler in {relative}: {exc}")


def check_manifest(errors: list[str]) -> None:
    manifest_path = ROOT / "assets/manifest.json"
    if not manifest_path.exists():
        return
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"Ungültiges JSON in assets/manifest.json: {exc}")
        return
    for key in ("name", "short_name", "icons", "theme_color", "background_color"):
        if not manifest.get(key):
            errors.append(f"assets/manifest.json: Pflichtfeld '{key}' fehlt.")
    for icon in manifest.get("icons", []):
        source = manifest_path.parent / str(icon.get("src", ""))
        if not source.exists():
            errors.append(f"Icon aus Manifest nicht gefunden: {icon.get('src')}")


def check_modules(errors: list[str]) -> None:
    import importlib

    for module in REQUIRED_MODULES:
        try:
            importlib.import_module(module)
        except ImportError:
            errors.append(f"Python-Paket fehlt: {module} (pip install -e '.[dev]')")


def check_render(errors: list[str]) -> None:
    """Rendert beide Layouts headless – ohne Netzwerk, ohne echte Session."""
    try:
        import tempfile

        import flet as ft

        from core.storage import ProjectStorage
        from plugins.builtin_widgets import register_builtin_widgets
        from plugins.catalog_widgets import register_catalog_widgets
        from plugins.registry import PluginRegistry
        from ui.studio_app import StudioApp
    except Exception as exc:  # noqa: BLE001
        errors.append(f"Import der Anwendung fehlgeschlagen: {exc}")
        return

    class _FakeSession:
        def patch_control(self, _control: object) -> None:
            return None

    registry = PluginRegistry()
    register_builtin_widgets(registry)
    register_catalog_widgets(registry)

    tmp = Path(tempfile.mkdtemp(prefix="fletforge-check-"))
    session = _FakeSession()
    page = ft.Page(sess=session)  # type: ignore[arg-type]
    page.show_dialog = lambda _dialog: None  # type: ignore[method-assign]
    page.update = lambda *a, **k: None  # type: ignore[method-assign]

    try:
        app = StudioApp(page, ProjectStorage(tmp / "projects"), tmp / "exports", registry, [])
        app.mount()
        for width in (1400, 420):
            page.width = width
            for section in ("projekte", "builder", "apis", "export", "auth"):
                app.section = section
                app.render()
        app.preview_mode = True
        app.section = "builder"
        app.render()
        app._add_widget("kpi_card")
        app._add_widget("awesome_list_browser")
        from core.components import builtin_components

        for component in builtin_components():
            app._insert_component(component)
        app._open_component_picker()
        app._open_history_dialog()
        app.section = "export"
        app.render()
    except Exception as exc:  # noqa: BLE001
        errors.append(f"Headless-Rendering fehlgeschlagen: {type(exc).__name__}: {exc}")


def boot_exported_app(main_py: Path) -> None:
    """Führt eine exportierte App wirklich aus (Flet-Session mit Trockenkanal).

    ``compile()`` findet nur Syntaxfehler. Erst der echte Start deckt auf, ob
    alle Module gebaut werden – also ob der Export brauchbar ist.
    """
    import importlib.util

    import flet as ft
    from flet.messaging.connection import Connection
    from flet.messaging.session import Session

    class _DryConnection(Connection):
        async def send_message_async(self, _message: object) -> bool:
            return True

        def send_message(self, _message: object) -> bool:
            return True

        def set_loop(self, _loop: object) -> None:
            return None

        @property
        def pubsubhub(self) -> object:
            class _Hub:
                async def subscribe(self, *_a: object, **_k: object) -> None:
                    return None

                async def unsubscribe(self, *_a: object, **_k: object) -> None:
                    return None

                async def publish(self, *_a: object, **_k: object) -> None:
                    return None

            return _Hub()

    spec = importlib.util.spec_from_file_location(f"exported_{main_py.stem}_{id(main_py)}", main_py)
    if not spec or not spec.loader:
        raise RuntimeError("Export nicht importierbar")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    session: Session = Session(_DryConnection())  # Referenz halten: sonst GC
    page: ft.Page = session.page
    module.main(page)
    assert page.title, "Export setzt keinen Fenstertitel"


def check_workspace(errors: list[str]) -> None:
    """Prüft das vollständige Projektarchiv inklusive Start der App."""
    try:
        import tempfile

        from core.models import TEMPLATE_KEYS, build_template_project
        from core.workspace import export_workspace, inspect_workspace, workspace_files
    except Exception as exc:  # noqa: BLE001
        errors.append(f"Workspace-Export nicht importierbar: {exc}")
        return

    tmp = Path(tempfile.mkdtemp(prefix="fletforge-workspace-"))
    for key in TEMPLATE_KEYS:
        project = build_template_project(key)
        try:
            files = workspace_files(project)
            for required in ("main.py", "pyproject.toml", "blueprint.json", "README.md"):
                if required not in files or not files[required].strip():
                    raise AssertionError(f"Datei '{required}' fehlt oder ist leer")
            result = export_workspace(project, tmp, overwrite=True)
            info = inspect_workspace(result.path)
            if not info["complete"]:
                raise AssertionError(f"Archiv unvollständig: {info['missing']}")
            boot_exported_app(result.path / "main.py")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Projektarchiv für Vorlage '{key}': {type(exc).__name__}: {exc}")


def check_codegen(errors: list[str]) -> None:
    try:
        import tempfile

        from core.codegen import export_project_bundle, generate_flet_app_code
        from core.models import TEMPLATE_KEYS, build_template_project
    except Exception as exc:  # noqa: BLE001
        errors.append(f"Code-Generator nicht importierbar: {exc}")
        return

    tmp = Path(tempfile.mkdtemp(prefix="fletforge-codegen-"))
    for key in TEMPLATE_KEYS:
        project = build_template_project(key)
        try:
            compile(generate_flet_app_code(project), f"{key}.py", "exec")
            bundle = export_project_bundle(project, tmp)
            assert (bundle / "main.py").exists()
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Code-Export für Vorlage '{key}' fehlgeschlagen: {exc}")
            continue
        try:
            boot_exported_app(bundle / "main.py")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Exportierte App '{key}' startet nicht: {type(exc).__name__}: {exc}")


def main() -> int:
    errors: list[str] = []
    print(f"Prüfe Projekt: {ROOT}")
    check_files(errors)
    check_manifest(errors)
    check_modules(errors)
    check_render(errors)
    check_codegen(errors)
    check_workspace(errors)

    if errors:
        print(f"\n{len(errors)} Befund(e):")
        for error in errors:
            print(f"  [FEHLER] {error}")
        return 1

    print("\nOK: Pflichtdateien, Syntax, Manifest, Icons, Rendering,")
    print("    Code-Export (5 Vorlagen starten headless), Projektarchiv (6 Dateien).")
    print("Nächste Schritte:  pytest -q   |   flet run --web src/main.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
