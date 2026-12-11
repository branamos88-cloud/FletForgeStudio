"""Versions-Snapshots für Projekte (Undo, Vergleich, Wiederherstellung).

Snapshots sind schlanke JSON-Dateien pro Projekt: sie enthalten den kompletten
Blueprint ohne Secrets (Konnektoren behalten ``{{ENV:NAME}}``-Platzhalter).
Damit lässt sich jede Änderung zurücknehmen und der Unterschied zwischen zwei
Ständen im Studio anzeigen.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.models import Project
from core.security import sanitize_slug

MAX_SNAPSHOTS_PER_PROJECT = 40
TIMESTAMP_PATTERN = re.compile(r"^(\d{8}T\d{6}Z)-(\d+)$")
SAFE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")


def _safe_snapshot_name(name: str) -> str:
    """Snapshot-Namen bestehen nur aus Zeitstempel und Zähler.

    Eine Slug-Umwandlung würde Großbuchstaben verlieren (``...T...Z``), deshalb
    wird hier strikt validiert statt normalisiert.
    """
    candidate = (name or "").strip()
    if candidate.endswith(".json"):
        candidate = candidate[:-5]
    if not SAFE_NAME_PATTERN.match(candidate) or ".." in candidate:
        raise ValueError(f"Ungültiger Snapshot-Name: {name!r}")
    return candidate


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


@dataclass(frozen=True)
class SnapshotInfo:
    """Metadaten eines Snapshots (ohne den Blueprint selbst)."""

    name: str
    label: str
    created_at: str
    widget_count: int
    integration_count: int
    size_bytes: int

    @property
    def timestamp(self) -> str:
        return self.created_at or self.label


class SnapshotStore:
    """Verwaltet ``<data>/snapshots/<projekt-id>/*.json``."""

    def __init__(self, base_dir: Path | str) -> None:
        self.base_dir = Path(base_dir).expanduser()

    def _project_dir(self, project_id: str) -> Path:
        safe = sanitize_slug(project_id, fallback="unbekannt")
        return self.base_dir / safe

    # -- Schreiben -------------------------------------------------------
    def create(self, project: Project, reason: str = "") -> SnapshotInfo:
        directory = self._project_dir(project.id)
        directory.mkdir(parents=True, exist_ok=True)

        payload: dict[str, Any] = {
            "snapshot_version": 1,
            "created_at": _utc_now(),
            "reason": reason,
            "project": project.to_dict(),
        }

        base_name = f"{_stamp()}-0"
        target = directory / f"{base_name}.json"
        counter = 0
        while target.exists() and counter < 1000:
            counter += 1
            base_name = f"{_stamp()}-{counter}"
            target = directory / f"{base_name}.json"

        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(target)
        self._prune(directory)

        return SnapshotInfo(
            name=base_name,
            label=base_name,
            created_at=payload["created_at"],
            widget_count=len(project.widgets),
            integration_count=len(project.integrations),
            size_bytes=target.stat().st_size,
        )

    def _prune(self, directory: Path) -> None:
        files = sorted(directory.glob("*.json"))
        for old in files[:-MAX_SNAPSHOTS_PER_PROJECT]:
            try:
                old.unlink()
            except OSError:
                continue

    # -- Lesen -----------------------------------------------------------
    def list(self, project_id: str) -> list[SnapshotInfo]:
        directory = self._project_dir(project_id)
        if not directory.exists():
            return []
        infos: list[SnapshotInfo] = []
        for path in sorted(directory.glob("*.json"), reverse=True):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            project_data = raw.get("project") if isinstance(raw, dict) else None
            if not isinstance(project_data, dict):
                continue
            infos.append(
                SnapshotInfo(
                    name=path.stem,
                    label=path.stem,
                    created_at=str(raw.get("created_at", "")),
                    widget_count=len(project_data.get("widgets") or []),
                    integration_count=len(project_data.get("integrations") or []),
                    size_bytes=path.stat().st_size,
                )
            )
        return infos

    def load(self, project_id: str, name: str) -> Project:
        path = self._project_dir(project_id) / f"{_safe_snapshot_name(name)}.json"
        if not path.exists():
            raise FileNotFoundError(f"Snapshot '{name}' existiert nicht.")
        raw = json.loads(path.read_text(encoding="utf-8"))
        return Project.from_dict(raw.get("project") or {})

    def delete(self, project_id: str, name: str) -> bool:
        path = self._project_dir(project_id) / f"{_safe_snapshot_name(name)}.json"
        if path.exists():
            path.unlink()
            return True
        return False


# ---------------------------------------------------------------------------
# Vergleich zweier Stände
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class DiffLine:
    kind: str  # "add" | "remove" | "change"
    label: str
    detail: str = ""


def _widget_signature(block: dict[str, Any]) -> str:
    """Inhaltliche Signatur eines Moduls.

    Die ``id`` gehört bewusst **nicht** dazu: Sie wird beim Einfügen eines
    Bausteins neu vergeben und ist kein inhaltlicher Unterschied.
    """
    return json.dumps(
        {
            "type": block.get("widget_type"),
            "title": block.get("title"),
            "span": block.get("col_span"),
            "props": block.get("props") or {},
        },
        sort_keys=True,
        ensure_ascii=False,
    )


def diff_projects(old: Project, new: Project) -> list[DiffLine]:
    """Vergleicht zwei Projektstände auf Module, Konnektoren und Einstellungen."""
    changes: list[DiffLine] = []

    if old.name != new.name:
        changes.append(DiffLine("change", "Projektname", f"{old.name} → {new.name}"))
    if old.theme_mode != new.theme_mode:
        changes.append(DiffLine("change", "Design", f"{old.theme_mode} → {new.theme_mode}"))
    if old.seed_color != new.seed_color:
        changes.append(DiffLine("change", "Akzentfarbe", f"{old.seed_color} → {new.seed_color}"))
    if old.pwa.to_dict() != new.pwa.to_dict():
        changes.append(DiffLine("change", "PWA-Konfiguration", "App-Name/Kurzname/Farben geändert"))

    old_by_id = {block.id: block for block in old.widgets}
    new_by_id = {block.id: block for block in new.widgets}

    for block_id, block in old_by_id.items():
        if block_id in new_by_id and _widget_signature(block.to_dict()) != _widget_signature(
            new_by_id[block_id].to_dict()
        ):
            changes.append(DiffLine("change", "Modul geändert", block.title))

    # Module ohne gemeinsame ID (z. B. frisch eingefügte Bausteine) werden in
    # ihrer Reihenfolge gegenübergestellt, damit gleiche Inhalte als unverändert
    # gelten und nur echte Abweichungen sichtbar werden.
    leftover_old = [b for b in old.widgets if b.id not in new_by_id]
    leftover_new = [b for b in new.widgets if b.id not in old_by_id]
    for position in range(max(len(leftover_old), len(leftover_new))):
        old_block = leftover_old[position] if position < len(leftover_old) else None
        new_block = leftover_new[position] if position < len(leftover_new) else None
        if old_block is None and new_block is not None:
            changes.append(DiffLine("add", "Modul hinzugefügt", new_block.title))
        elif new_block is None and old_block is not None:
            changes.append(DiffLine("remove", "Modul entfernt", old_block.title))
        elif old_block is not None and new_block is not None and _widget_signature(
            old_block.to_dict()
        ) != _widget_signature(new_block.to_dict()):
            changes.append(DiffLine("change", "Modul geändert", new_block.title))

    old_integrations = {config.id: config for config in old.integrations}
    new_integrations = {config.id: config for config in new.integrations}
    for int_id, config in old_integrations.items():
        if int_id not in new_integrations:
            changes.append(DiffLine("remove", "Konnektor entfernt", config.name))
        elif config.to_dict() != new_integrations[int_id].to_dict():
            changes.append(DiffLine("change", "Konnektor geändert", config.name))
    for int_id, config in new_integrations.items():
        if int_id not in old_integrations:
            changes.append(DiffLine("add", "Konnektor hinzugefügt", config.name))

    content_old = sorted(_widget_signature(block.to_dict()) for block in old.widgets)
    content_new = sorted(_widget_signature(block.to_dict()) for block in new.widgets)
    if content_old == content_new and [
        _widget_signature(b.to_dict()) for b in old.widgets
    ] != [_widget_signature(b.to_dict()) for b in new.widgets]:
        changes.append(DiffLine("change", "Reihenfolge der Module", "Module umsortiert"))

    return changes
