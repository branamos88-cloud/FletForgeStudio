"""Eigenständiges Projekt-Archiv („Workspace-Export").

Ein einzelner ``main.py``-Export reicht zum Ausprobieren, aber nicht zum
Weiterarbeiten: Wer eine App aus dem Studio mit ``git`` versionieren, auf einem
anderen Rechner öffnen oder als eigenes Repository veröffentlichen will, braucht
ein vollständiges, sofort startbares Projekt.

:func:`export_workspace` erzeugt genau das:

* ``main.py`` – lauffähige Flet-App (identisch zum Tab „main.py")
* ``pyproject.toml`` – Abhängigkeiten und Flet-Build-Metadaten
* ``blueprint.json`` – vollständige Projektbeschreibung zum Wiederimport
* ``README.md`` – Start-, Build- und Sicherheitshinweise
* ``.env.example`` – alle benötigten Geheimnis-Variablen (ohne Werte)
* ``.gitignore`` – Schlüssel, Daten und Build-Artefakte bleiben draußen

Alle Dateien werden zuerst im Speicher geprüft (keine leeren Dateien, keine
Secrets) und dann in ein temporäres Verzeichnis geschrieben, das erst am Ende
an seinen Zielort umbenannt wird. Ein abgebrochener Export hinterlässt so keinen
halben Ordner.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.codegen import (
    GENERATOR_VERSION,
    generate_flet_app_code,
    generate_pyproject_toml,
)
from core.models import Project
from core.security import env_placeholder_names, sanitize_slug

WORKSPACE_VERSION = "fletforge-workspace/1"


@dataclass
class WorkspaceResult:
    """Ergebnis eines Exports."""

    path: Path
    files: list[str] = field(default_factory=list)
    missing_secrets: list[str] = field(default_factory=list)

    @property
    def file_count(self) -> int:
        return len(self.files)


def _readme(project: Project, slug: str, missing: list[str]) -> str:
    name = project.pwa.app_name or project.name
    lines = [
        f"# {name}",
        "",
        f"{project.pwa.description or project.description or 'Mit FletForge Studio erstellt.'}",
        "",
        f"Erzeugt von FletForge Studio ({GENERATOR_VERSION}) am {project.updated_at}.",
        "",
        "## Starten",
        "",
        "```bash",
        "python -m venv .venv",
        "source .venv/bin/activate      # Windows: .venv\\Scripts\\activate",
        "pip install -e .",
        "python main.py                 # Desktop-Fenster",
        "flet run --web main.py         # Web/PWA im Browser",
        "```",
        "",
        "## Android-APK (arm64-v8a)",
        "",
        "```bash",
        "flet build apk --arch arm64-v8a",
        "```",
        "",
        "Die APK landet unter `build/apk`. Für ein echtes Release müssen "
        "`FLET_ANDROID_SIGNING_KEY_STORE_BASE64`, `..._KEY_STORE_PASSWORD`, "
        "`..._KEY_ALIAS` und `..._KEY_PASSWORD` als Umgebungsvariablen bzw. "
        "CI-Secrets gesetzt sein.",
        "",
        "## Aufbau",
        "",
        "| Datei | Zweck |",
        "|---|---|",
        "| `main.py` | Die App: Module werden aus `BLUEPRINT` gerendert. |",
        "| `pyproject.toml` | Abhängigkeiten, PWA-Farben, Android-Permissions. |",
        "| `blueprint.json` | Projektstand – lässt sich im Studio wieder importieren. |",
        "| `.env.example` | Namen der benötigten Geheimnisse (ohne Werte). |",
        "",
        "## Module",
        "",
    ]
    if project.widgets:
        for block in project.widgets:
            lines.append(f"- **{block.title}** (`{block.widget_type}`, {block.col_span}/12)")
    else:
        lines.append("- _Noch keine Module._")

    lines += ["", "## Konnektoren", ""]
    if project.integrations:
        for config in project.integrations:
            secrets = env_placeholder_names(f"{config.url} {config.body_template}")
            secret_note = f" – Secrets: {', '.join(secrets)}" if secrets else " – keine Secrets"
            lines.append(f"- **{config.name}** · `{config.method} {config.url}`{secret_note}")
    else:
        lines.append("- _Keine Konnektoren._")

    lines += [
        "",
        "## Sicherheit",
        "",
        "- Zugangsdaten stehen **nie** im Code, sondern als `{{ENV:NAME}}`-Platzhalter in `.env`.",
        "- `.env` ist per `.gitignore` ausgeschlossen und darf nie committet werden.",
        "- Ausgehende Aufrufe sind standardmäßig gegen SSRF geschützt (keine privaten "
        "IP-Bereiche, kein `localhost`, kein Metadaten-Dienst). Für lokale Dienste wie "
        "Home Assistant: `FLETFORGE_ALLOW_PRIVATE_NET=true` setzen.",
        "- Weiterleitungen werden nicht automatisch verfolgt; Anmeldedaten in URLs sind verboten.",
        "",
    ]
    if missing:
        lines += [
            "## Noch zu setzen",
            "",
            "Diese Variablen werden von den Konnektoren erwartet und sind noch nicht belegt:",
            "",
            *[f"- `{name}`" for name in missing],
            "",
        ]

    lines += [
        "## Lizenz",
        "",
        "MIT – der Blueprint und die generierten Dateien gehören dir.",
        "",
    ]
    return "\n".join(lines)


def _env_example(project: Project) -> str:
    names: set[str] = set()
    for config in project.integrations:
        for text in (config.url, config.body_template, *config.headers.values()):
            names.update(env_placeholder_names(text or ""))
    lines = [
        "# FletForge Studio – Geheimnisse für dieses Projekt",
        "# Datei nach .env kopieren und Werte eintragen. NIE committen.",
        "",
    ]
    if names:
        for name in sorted(names):
            lines.append(f"{name}=")
    else:
        lines.append("# Keine Konnektoren mit Geheimnissen in diesem Projekt.")
    lines += [
        "",
        "# Optional: lokale Netze (Home Assistant, n8n) erlauben",
        "FLETFORGE_ALLOW_PRIVATE_NET=false",
        "",
    ]
    return "\n".join(lines)


GITIGNORE = """# Geheimnisse
.env
*.pem
*.jks
*.keystore

# Python
__pycache__/
*.py[cod]
.venv/
venv/

# Flet-Build-Artefakte
build/
.flet/
dist/

# Laufzeitdaten
data/
exports/
*.log
"""


def workspace_files(project: Project) -> dict[str, str]:
    """Erzeugt alle Dateien als ``{relativer Pfad: Inhalt}`` (ohne Schreiben)."""
    missing = sorted(
        {
            name
            for config in project.integrations
            for text in (config.url, config.body_template, *config.headers.values())
            for name in env_placeholder_names(text or "")
            if not os.getenv(name)
        }
    )
    slug = sanitize_slug(project.pwa.app_name or project.name, fallback="flet-app")
    files = {
        "main.py": generate_flet_app_code(project),
        "pyproject.toml": generate_pyproject_toml(project),
        "blueprint.json": json.dumps(project.to_dict(), indent=2, ensure_ascii=False) + "\n",
        "README.md": _readme(project, slug, missing),
        ".env.example": _env_example(project),
        ".gitignore": GITIGNORE,
    }
    # Schutz gegen leere/unvollständige Ausgaben: lieber laut scheitern.
    for filename, content in files.items():
        if not content.strip():
            raise ValueError(f"Export-Datei '{filename}' wäre leer – Abbruch.")
    if "{{ENV:" in files["main.py"] and ".env.example" not in files:
        raise ValueError("Secrets erkannt, aber keine .env.example erzeugt – Abbruch.")
    return files


def export_workspace(
    project: Project, export_root: Path | str, overwrite: bool = False
) -> WorkspaceResult:
    """Schreibt ein vollständiges Projektarchiv und gibt Pfad + Dateiliste zurück."""
    files = workspace_files(project)
    slug = sanitize_slug(project.pwa.app_name or project.name, fallback="flet-app")
    root = Path(export_root).expanduser().resolve() / slug

    if root.exists():
        if not overwrite:
            raise FileExistsError(
                f"'{root.name}' existiert bereits. Umbenennen oder Überschreiben wählen."
            )
        shutil.rmtree(root)

    root.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{slug}-", dir=root.parent))
    try:
        for filename, content in files.items():
            target = staging / filename
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        staging.rename(root)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    missing = sorted(
        {
            name
            for config in project.integrations
            for text in (config.url, config.body_template, *config.headers.values())
            for name in env_placeholder_names(text or "")
            if not os.getenv(name)
        }
    )
    return WorkspaceResult(
        path=root, files=sorted(files.keys()), missing_secrets=missing
    )


def inspect_workspace(path: Path | str) -> dict[str, Any]:
    """Prüft ein fertiges Archiv (für die Oberfläche und Tests)."""
    root = Path(path)
    required = ["main.py", "pyproject.toml", "blueprint.json", "README.md", ".env.example"]
    present = [name for name in required if (root / name).exists()]
    sizes = {
        name: (root / name).stat().st_size for name in present if (root / name).is_file()
    }
    return {
        "path": str(root),
        "complete": len(present) == len(required),
        "missing": [name for name in required if name not in present],
        "sizes": sizes,
    }
