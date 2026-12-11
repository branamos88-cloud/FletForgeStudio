from __future__ import annotations

import json
from pathlib import Path

from core.models import Project
from core.security import sanitize_slug

GENERATOR_VERSION = "fletforge-codegen/0.3"


def _toml_string(value: str) -> str:
    """Sicheres TOML-String-Literal (JSON-Strings sind gültige TOML-Basic-Strings)."""
    return json.dumps(value, ensure_ascii=False)


def generate_pyproject_toml(project: Project) -> str:
    slug = sanitize_slug(project.name, fallback="flet_app")
    dependencies = ['"flet>=1.1.4,<2.0.0"']
    if project.integrations:
        dependencies += ['"httpx>=0.27.0,<1.0.0"', '"certifi>=2024.8.30"']
    deps_block = ",\n    ".join(dependencies)

    return f"""[project]
name = "{slug}"
version = "0.1.0"
description = {_toml_string(project.pwa.description)}
requires-python = ">=3.10"
dependencies = [
    {deps_block},
]

[tool.flet]
org = "dev.fletforge.apps"
product = {_toml_string(project.pwa.app_name)}
copyright = "MIT License"

[tool.flet.app]
path = "."

[tool.flet.web]
pwa_short_name = {_toml_string(project.pwa.short_name[:12])}
pwa_theme_color = {_toml_string(project.pwa.theme_color)}
pwa_background_color = {_toml_string(project.pwa.background_color)}

[tool.flet.android]
split_per_abi = false
adaptive_icon_background = {_toml_string(project.pwa.background_color)}

[tool.flet.android.permission]
"android.permission.INTERNET" = true
"""


_APP_TEMPLATE = '''"""
{header}

Quelle: FletForge Studio {version} – exportiert am {exported_at}
Zielplattform: Flet >= 1.1.4 (Web/PWA, Android, Desktop)

Start:
    python main.py                 # Desktop-Fenster
    flet run --web main.py         # Web/PWA
    flet build apk --arch arm64-v8a  # Android-APK
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

import flet as ft
import httpx

try:
    import certifi
except Exception:  # pragma: no cover
    certifi = None

ENV_PATTERN = re.compile(r"\\{{\\{{ENV:([A-Z0-9_]+)\\}}\\}}")

BLUEPRINT: dict[str, Any] = json.loads({blueprint_literal})

DEFAULT_USER_AGENT = "FletForgeExport/0.3 (+https://github.com/flet-dev/flet)"
ALLOW_PRIVATE_NET = os.getenv("FLETFORGE_ALLOW_PRIVATE_NET", "false").lower() in {{
    "1",
    "true",
    "yes",
}}


def resolve_env(text: str) -> str:
    return ENV_PATTERN.sub(lambda m: os.getenv(m.group(1), ""), text or "")


def extract_path(data: Any, path: str) -> Any:
    cleaned = (path or "").strip()
    if not cleaned:
        return data
    current = data
    for part in cleaned.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.lstrip("-").isdigit():
            idx = int(part)
            if -len(current) <= idx < len(current):
                current = current[idx]
            else:
                return None
        else:
            return None
    return current


def client() -> httpx.AsyncClient:
    verify = certifi.where() if certifi else True
    return httpx.AsyncClient(timeout=12.0, follow_redirects=False, verify=verify)


async def call_integration(cfg: dict[str, Any]) -> tuple[bool, str]:
    url = resolve_env(cfg.get("url", ""))
    method = (cfg.get("method") or "GET").upper()
    headers = {{k: resolve_env(v) for k, v in (cfg.get("headers") or {{}}).items()}}
    if not any(k.lower() == "user-agent" for k in headers):
        headers["User-Agent"] = DEFAULT_USER_AGENT
    body = resolve_env(cfg.get("body_template", ""))
    try:
        async with client() as http:
            if method == "GET":
                response = await http.get(url, headers=headers)
            elif body:
                response = await http.request(method, url, headers=headers, content=body.encode("utf-8"))
            else:
                response = await http.request(method, url, headers=headers)
        if response.status_code >= 400:
            return False, f"HTTP {{response.status_code}}"
        try:
            payload = response.json()
        except ValueError:
            return True, response.text[:300]
        extracted = extract_path(payload, cfg.get("response_path", ""))
        return True, str(extracted if extracted is not None else payload)[:300]
    except Exception as exc:  # noqa: BLE001
        return False, f"Fehler: {{exc}}"


def build_block(block: dict[str, Any], integrations: dict[str, dict[str, Any]]) -> ft.Control:
    wtype = block.get("widget_type", "heading")
    title = block.get("title", "")
    props = block.get("props") or {{}}
    span = int(block.get("col_span", 6))
    inner: ft.Control

    if wtype == "heading":
        inner = ft.Column(
            spacing=4,
            controls=[
                ft.Text(props.get("text", title), size=22, weight=ft.FontWeight.BOLD),
                ft.Text(props.get("subtitle", ""), size=13, color=ft.Colors.ON_SURFACE_VARIANT),
            ],
        )
    elif wtype == "kpi_card":
        inner = ft.Column(
            spacing=6,
            controls=[
                ft.Text(title, size=12, color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Text(
                    f"{{props.get('value', '0')}} {{props.get('unit', '')}}".strip(),
                    size=28,
                    weight=ft.FontWeight.BOLD,
                ),
                ft.Text(props.get("delta", ""), size=12, color=ft.Colors.PRIMARY),
            ],
        )
    elif wtype == "progress_bar":
        try:
            percent = max(0, min(100, int(float(props.get("percent", 50)))))
        except (TypeError, ValueError):
            percent = 50
        inner = ft.Column(
            spacing=8,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[ft.Text(title, weight=ft.FontWeight.W_600), ft.Text(f"{{percent}} %")],
                ),
                ft.ProgressBar(value=percent / 100.0, bar_height=8),
                ft.Text(props.get("caption", ""), size=12, color=ft.Colors.ON_SURFACE_VARIANT),
            ],
        )
    elif wtype == "action_button":
        integration_id = props.get("integration_id", "")

        async def on_action(_: ft.Event[ft.Button]) -> None:
            if integration_id and integration_id in integrations:
                ok, message = await call_integration(integrations[integration_id])
                text = f"OK: {{message}}" if ok else message
            else:
                text = str(props.get("message", "Ausgeführt!"))
            page.show_dialog(ft.SnackBar(ft.Text(text)))

        inner = ft.Column(
            spacing=8,
            controls=[
                ft.Text(title, weight=ft.FontWeight.W_600),
                ft.Button(content=props.get("label", "Ausführen"), icon=ft.Icons.BOLT, on_click=on_action),
            ],
        )
    elif wtype == "text_input":
        inner = ft.Column(
            spacing=6,
            controls=[
                ft.Text(title, weight=ft.FontWeight.W_600),
                ft.TextField(
                    label=props.get("label", title),
                    hint_text=props.get("placeholder", ""),
                    dense=True,
                ),
            ],
        )
    elif wtype == "data_list":
        entries = [line.strip() for line in str(props.get("items", "")).splitlines() if line.strip()]
        inner = ft.Column(
            spacing=6,
            controls=[ft.Text(title, weight=ft.FontWeight.W_600)]
            + [
                ft.Row(
                    spacing=8,
                    controls=[
                        ft.Icon(ft.Icons.CHECK_CIRCLE_OUTLINE, size=16, color=ft.Colors.PRIMARY),
                        ft.Text(entry, expand=True, size=13),
                    ],
                )
                for entry in entries
            ],
        )
    elif wtype == "markdown_box":
        inner = ft.Column(
            spacing=6,
            controls=[
                ft.Text(title, weight=ft.FontWeight.W_600),
                ft.Markdown(
                    value=str(props.get("markdown", "")),
                    extension_set=ft.MarkdownExtensionSet.GITHUB_WEB,
                    selectable=True,
                ),
            ],
        )
    elif wtype == "api_live_card":
        unit = str(props.get("unit", ""))
        integration_id = str(props.get("integration_id", ""))
        value_text = ft.Text(
            f"{{props.get('fallback_value', '--')}} {{unit}}".strip(),
            size=26,
            weight=ft.FontWeight.BOLD,
        )
        meta = ft.Text("Tippe auf Aktualisieren", size=11, color=ft.Colors.ON_SURFACE_VARIANT)

        async def refresh(_: ft.Event[ft.IconButton]) -> None:
            cfg = integrations.get(integration_id)
            if not cfg:
                meta.value = "Kein Konnektor zugewiesen"
                return
            meta.value = "Lade ..."
            yield
            ok, result = await call_integration(cfg)
            if ok:
                value_text.value = f"{{result}} {{unit}}".strip()
                meta.value = f"Quelle: {{cfg.get('name', '')}}"
            else:
                meta.value = result

        inner = ft.Column(
            spacing=6,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text(title, size=12, color=ft.Colors.ON_SURFACE_VARIANT),
                        ft.IconButton(icon=ft.Icons.REFRESH, tooltip="Aktualisieren", on_click=refresh),
                    ],
                ),
                value_text,
                meta,
            ],
        )
    elif wtype == "awesome_list_browser":
        repo_name = str(props.get("repo", "sfermigier/awesome-foss-alternatives"))
        inner = ft.Column(
            spacing=6,
            controls=[
                ft.Text(title, weight=ft.FontWeight.BOLD),
                ft.Text(f"Awesome-Liste: {{repo_name}}", size=12, color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Button(
                    content="Auf GitHub öffnen",
                    icon=ft.Icons.OPEN_IN_NEW,
                    url=f"https://github.com/{{repo_name}}",
                ),
            ],
        )
    elif wtype == "resource_directory":
        inner = ft.Column(
            spacing=6,
            controls=[
                ft.Text(title, weight=ft.FontWeight.BOLD),
                ft.Text(
                    f"Plattform-Katalog (Start-Kategorie: {{props.get('default_category', 'Alle')}})",
                    size=12,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                ),
            ],
        )
    else:
        inner = ft.Divider()

    return ft.Container(
        col={{"xs": 12, "md": span}},
        padding=12,
        border_radius=12,
        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
        content=inner,
    )


def main(page: ft.Page) -> None:
    pwa = BLUEPRINT.get("pwa") or {{}}
    page.title = pwa.get("app_name", BLUEPRINT.get("name", "Flet App"))
    page.theme_mode = {theme_mode_expr}
    page.theme = ft.Theme(color_scheme_seed=BLUEPRINT.get("seed_color", "blue"))
    page.padding = 16
    page.scroll = ft.ScrollMode.AUTO

    integrations = {{i["id"]: i for i in BLUEPRINT.get("integrations", []) if i.get("id")}}
    blocks = BLUEPRINT.get("widgets") or []

    page.add(
        ft.SafeArea(
            expand=True,
            content=ft.ResponsiveRow(
                spacing=12,
                run_spacing=12,
                controls=[build_block(block, integrations) for block in blocks],
            ),
        )
    )


if __name__ == "__main__":
    ft.run(main)
'''


def generate_flet_app_code(project: Project) -> str:
    """Erzeugt eine eigenständig lauffähige Flet-App aus dem Projekt-Blueprint."""
    blueprint_json = json.dumps(project.to_dict(), ensure_ascii=False)
    blueprint_literal = json.dumps(blueprint_json, ensure_ascii=False)
    theme_mode_expr = (
        "ft.ThemeMode.DARK" if project.theme_mode == "dark" else "ft.ThemeMode.LIGHT"
    )
    safe_name = project.name.replace('"', "").replace("'", "").replace("\\", "/")
    safe_name = " ".join(safe_name.split())[:80] or "Flet-App"
    return _APP_TEMPLATE.format(
        header=f"FletForge-Export: {safe_name}",
        version="0.3.0",
        exported_at=project.updated_at,
        blueprint_literal=blueprint_literal,
        theme_mode_expr=theme_mode_expr,
    )


def export_project_bundle(project: Project, export_root: Path | str) -> Path:
    """Schreibt main.py, pyproject.toml und blueprint.json in einen Projektordner."""
    slug = sanitize_slug(project.name, fallback=project.id)
    target = Path(export_root).expanduser().resolve() / slug
    target.mkdir(parents=True, exist_ok=True)

    (target / "main.py").write_text(generate_flet_app_code(project), encoding="utf-8")
    (target / "pyproject.toml").write_text(generate_pyproject_toml(project), encoding="utf-8")
    (target / "blueprint.json").write_text(
        json.dumps(project.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return target
