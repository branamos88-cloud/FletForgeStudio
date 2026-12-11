from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.models import Project, build_template_project
from core.security import SecurityValidationError, sanitize_slug


class ProjectStorage:
    """Dateibasierte, portable JSON-Persistenz für Projekte.

    Auf Desktop/Web liegt der Speicher im Projektordner (``data/projects``),
    auf Android/iOS im schreibbaren App-Verzeichnis (``FLET_APP_STORAGE_DATA``).
    """

    def __init__(self, base_dir: Path | str) -> None:
        self.base_dir = Path(base_dir).expanduser().resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # interne Helfer
    # ------------------------------------------------------------------
    def _project_path(self, project_id: str) -> Path:
        safe_id = sanitize_slug(project_id, fallback="invalid")
        if safe_id == "invalid":
            raise SecurityValidationError("Ungültige Projekt-ID.")
        target = (self.base_dir / f"{safe_id}.json").resolve()
        if target.parent != self.base_dir:
            raise SecurityValidationError("Pfad-Traversal blockiert.")
        return target

    def _write_atomic(self, path: Path, payload: str) -> None:
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(payload, encoding="utf-8")
        tmp.replace(path)

    # ------------------------------------------------------------------
    # öffentliche API
    # ------------------------------------------------------------------
    def list_projects(self) -> list[Project]:
        projects: list[Project] = []
        for path in sorted(self.base_dir.glob("*.json")):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                projects.append(Project.from_dict(raw))
            except (OSError, json.JSONDecodeError, ValueError):
                # Defekte Dateien werden ignoriert, statt die App zu blockieren.
                continue
        projects.sort(key=lambda p: p.updated_at, reverse=True)
        return projects

    def ensure_seed_project(self) -> list[Project]:
        projects = self.list_projects()
        if not projects:
            starter = build_template_project("dashboard", "Starter KPI-Dashboard")
            self.save_project(starter)
            projects = [starter]
        return projects

    def save_project(self, project: Project) -> Path:
        project.touch()
        path = self._project_path(project.id)
        self._write_atomic(path, json.dumps(project.to_dict(), indent=2, ensure_ascii=False))
        return path

    def load_project(self, project_id: str) -> Project | None:
        path = self._project_path(project_id)
        if not path.exists():
            return None
        return Project.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def delete_project(self, project_id: str) -> bool:
        path = self._project_path(project_id)
        if path.exists():
            path.unlink()
            return True
        return False

    def duplicate_project(self, project: Project, new_name: str | None = None) -> Project:
        data: dict[str, Any] = project.to_dict()
        data["id"] = ""
        data["name"] = new_name or f"{project.name} (Kopie)"
        clone = Project.from_dict(data)
        self.save_project(clone)
        return clone

    def export_json(self, project: Project) -> str:
        return json.dumps(project.to_dict(), indent=2, ensure_ascii=False)

    def import_json(self, raw_json: str) -> Project:
        try:
            data: Any = json.loads(raw_json)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Ungültiges JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("Projekt-JSON muss ein Objekt sein.")
        project = Project.from_dict(data)
        self.save_project(project)
        return project
