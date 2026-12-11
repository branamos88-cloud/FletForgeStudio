"""Wiederverwendbare Baustein-Bibliothek („Components") für FletForge Studio.

Ein *Component* ist eine benannte Teilmenge von Widget-Blöcken inklusive der
Konnektoren, die diese Blöcke benutzen. Components machen aus dem einmaligen
Zusammenklicken einen Baukasten: eine Kopfzeile, ein KPI-Trio oder ein
Live-API-Kärtchen lässt sich in jedes Projekt einsetzen, ohne die Konfiguration
neu zu tippen.

Bewusste Festlegungen
---------------------
* **Kein ``eval``/``exec``**: Components sind reine JSON-Daten, keine Skripte.
* **IDs bleiben stabil**: Beim Einsetzen werden alle Block- und Konnektor-IDs
  neu vergeben, damit ein Component mehrfach im selben Projekt landen kann.
* **Secrets werden nie mitgespeichert**: Konnektoren behalten ihre
  ``{{ENV:NAME}}``-Platzhalter, echte Werte bleiben in der ``.env``.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.models import IntegrationConfig, Project, WidgetBlock
from core.security import SecurityValidationError, sanitize_slug, sanitize_text

MAX_COMPONENTS = 200
MAX_NAME_LENGTH = 60


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Component:
    """Ein benannter, wiederverwendbarer Satz von Widgets + Konnektoren."""

    id: str
    name: str
    category: str = "Eigene"
    description: str = ""
    widgets: list[dict[str, Any]] = field(default_factory=list)
    integrations: list[dict[str, Any]] = field(default_factory=list)
    created_at: str = field(default_factory=_utc_now)

    @property
    def widget_count(self) -> int:
        return len(self.widgets)

    @property
    def integration_count(self) -> int:
        return len(self.integrations)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "description": self.description,
            "widgets": [dict(w) for w in self.widgets],
            "integrations": [dict(i) for i in self.integrations],
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Component:
        if not isinstance(data, dict):
            raise ValueError("Component muss ein JSON-Objekt sein.")
        raw_widgets = data.get("widgets") or []
        raw_integrations = data.get("integrations") or []
        if not isinstance(raw_widgets, list) or not isinstance(raw_integrations, list):
            raise ValueError("'widgets' und 'integrations' müssen Listen sein.")
        widgets = [dict(w) for w in raw_widgets if isinstance(w, dict) and w.get("widget_type")]
        integrations = [
            dict(i)
            for i in raw_integrations
            if isinstance(i, dict) and i.get("url") and i.get("id")
        ]
        name = sanitize_text(str(data.get("name", "")), fallback="Unbenannter Baustein")
        return cls(
            id=sanitize_slug(str(data.get("id", "")), fallback="") or _new_component_id(),
            name=name[:MAX_NAME_LENGTH],
            category=sanitize_text(str(data.get("category", "Eigene")), fallback="Eigene")[:30],
            description=sanitize_text(str(data.get("description", "")), fallback="", max_length=200),
            widgets=widgets,
            integrations=integrations,
            created_at=str(data.get("created_at") or _utc_now()),
        )


def _new_component_id() -> str:
    return f"cmp_{uuid.uuid4().hex[:8]}"


def component_from_project(
    project: Project,
    name: str,
    block_ids: list[str],
    category: str = "Eigene",
    description: str = "",
) -> Component:
    """Schneidet die ausgewählten Blöcke (samt benötigter Konnektoren) heraus."""
    chosen = [block for block in project.widgets if block.id in set(block_ids)]
    if not chosen:
        raise ValueError("Es wurde kein Modul ausgewählt.")

    needed_integrations: list[dict[str, Any]] = []
    used_ids = {
        str(block.props.get("integration_id", ""))
        for block in chosen
        if block.props.get("integration_id")
    }
    for integration_id in used_ids:
        config = project.get_integration(integration_id)
        if config:
            needed_integrations.append(config.to_dict())

    clean_name = sanitize_text(name, fallback="Neuer Baustein")[:MAX_NAME_LENGTH]
    return Component(
        id=_new_component_id(),
        name=clean_name,
        category=sanitize_text(category, fallback="Eigene")[:30],
        description=sanitize_text(description, fallback="", max_length=200),
        widgets=[block.to_dict() for block in chosen],
        integrations=needed_integrations,
    )


def insert_component(
    project: Project, component: Component, selected_ids: list[str] | None = None
) -> list[str]:
    """Fügt einen Component in ein Projekt ein und liefert die neuen Block-IDs.

    Konnektoren, die bereits identisch (Name + URL + Methode) vorhanden sind,
    werden wiederverwendet, statt Duplikate anzulegen. ``selected_ids`` erlaubt
    es, nur einen Teil der Blöcke zu übernehmen (Reihenfolge bleibt erhalten).
    """
    allowed = set(selected_ids) if selected_ids is not None else None

    id_map: dict[str, str] = {}
    for raw in component.integrations:
        config = IntegrationConfig.from_dict(raw)
        existing = _find_equivalent_integration(project, config)
        if existing:
            id_map[config.id] = existing.id
            continue
        config.id = f"int_{uuid.uuid4().hex[:10]}"
        id_map[config.id] = config.id
        project.integrations.append(config)

    created: list[str] = []
    for raw in component.widgets:
        block = WidgetBlock.from_dict(raw)
        if allowed is not None and block.id not in allowed:
            continue
        block.id = f"blk_{uuid.uuid4().hex[:10]}"
        old_integration = str(block.props.get("integration_id", ""))
        if old_integration and old_integration in id_map:
            block.props["integration_id"] = id_map[old_integration]
        project.widgets.append(block)
        created.append(block.id)
    if not created:
        raise ValueError("Der Baustein enthält keine passenden Module.")
    project.touch()
    return created


def _find_equivalent_integration(project: Project, config: IntegrationConfig) -> IntegrationConfig | None:
    for existing in project.integrations:
        if (
            existing.name == config.name
            and existing.url == config.url
            and (existing.method or "").upper() == (config.method or "").upper()
        ):
            return existing
    return None


# ---------------------------------------------------------------------------
# Bibliothek auf der Platte
# ---------------------------------------------------------------------------
BUILTIN_COMPONENTS: tuple[dict[str, Any], ...] = (
    {
        "name": "Header & Untertitel",
        "category": "Layout",
        "description": "Kopfzeile mit Titel und Erklärzeile – überall wiederverwendbar.",
        "widgets": [
            {
                "id": "hdr",
                "widget_type": "heading",
                "title": "Kopfzeile",
                "col_span": 12,
                "props": {"text": "Meine App", "subtitle": "Kurze Beschreibung des Zwecks"},
            }
        ],
    },
    {
        "name": "KPI-Trio",
        "category": "Dashboard",
        "description": "Drei Kennzahlen nebeneinander (je 4/12 Spalten).",
        "widgets": [
            {
                "id": "k1",
                "widget_type": "kpi_card",
                "title": "Kennzahl 1",
                "col_span": 4,
                "props": {"value": "0", "unit": "", "delta": ""},
            },
            {
                "id": "k2",
                "widget_type": "kpi_card",
                "title": "Kennzahl 2",
                "col_span": 4,
                "props": {"value": "0", "unit": "", "delta": ""},
            },
            {
                "id": "k3",
                "widget_type": "kpi_card",
                "title": "Kennzahl 3",
                "col_span": 4,
                "props": {"value": "0", "unit": "", "delta": ""},
            },
        ],
    },
    {
        "name": "Live-API-Kärtchen",
        "category": "Integration",
        "description": "Kärtchen mit Aktualisieren-Knopf, das den Konnektor des Projekts nutzt.",
        "widgets": [
            {
                "id": "live",
                "widget_type": "api_live_card",
                "title": "Live-Wert",
                "col_span": 4,
                "props": {"integration_id": "", "unit": "", "fallback_value": "--"},
            }
        ],
    },
    {
        "name": "Checkliste & Notizen",
        "category": "Layout",
        "description": "Halbbreite Checkliste plus Markdown-Notizblock.",
        "widgets": [
            {
                "id": "list",
                "widget_type": "data_list",
                "title": "Checkliste",
                "col_span": 6,
                "props": {"items": "Erster Punkt\nZweiter Punkt"},
            },
            {
                "id": "notes",
                "widget_type": "markdown_box",
                "title": "Notizen",
                "col_span": 6,
                "props": {"markdown": "### Notizen\n- Punkt eins\n- Punkt zwei"},
            },
        ],
    },
    {
        "name": "Fortschritt",
        "category": "Dashboard",
        "description": "Fortschrittsbalken mit Prozentanzeige und Bildunterschrift.",
        "widgets": [
            {
                "id": "prog",
                "widget_type": "progress_bar",
                "title": "Fortschritt",
                "col_span": 12,
                "props": {"percent": 50, "caption": "Beschreibung des Fortschritts"},
            }
        ],
    },
    {
        "name": "Formular + Aktion",
        "category": "Eingabe & Aktion",
        "description": "Eingabefeld und Aktionsknopf nebeneinander.",
        "widgets": [
            {
                "id": "inp",
                "widget_type": "text_input",
                "title": "Eingabe",
                "col_span": 6,
                "props": {"label": "Wert", "placeholder": "Wert eingeben ..."},
            },
            {
                "id": "btn",
                "widget_type": "action_button",
                "title": "Aktion",
                "col_span": 6,
                "props": {"label": "Ausführen", "integration_id": "", "message": "Ausgeführt!"},
            },
        ],
    },
)


def builtin_components() -> list[Component]:
    """Frische Kopien der mitgelieferten Bausteine (ohne Konnektoren)."""
    result: list[Component] = []
    for index, entry in enumerate(BUILTIN_COMPONENTS):
        component = Component(
            id=f"cmp_builtin_{index}",
            name=str(entry["name"]),
            category=str(entry["category"]),
            description=str(entry.get("description", "")),
            widgets=[dict(w) for w in entry["widgets"]],
            integrations=[],
        )
        result.append(component)
    return result


class ComponentLibrary:
    """Dateibasierte Bibliothek: mitgelieferte plus eigene Bausteine."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path).expanduser()

    # -- Lesen -----------------------------------------------------------
    def custom_components(self) -> list[Component]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        entries = raw.get("components") if isinstance(raw, dict) else raw
        if not isinstance(entries, list):
            return []
        components: list[Component] = []
        for entry in entries:
            try:
                components.append(Component.from_dict(entry))
            except ValueError:
                continue
        return components

    def all_components(self) -> list[Component]:
        return builtin_components() + self.custom_components()

    def get(self, component_id: str) -> Component | None:
        for component in self.all_components():
            if component.id == component_id:
                return component
        return None

    # -- Schreiben -------------------------------------------------------
    def _write(self, components: list[Component]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": 1,
            "updated_at": _utc_now(),
            "components": [c.to_dict() for c in components[:MAX_COMPONENTS]],
        }
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def add(self, component: Component) -> Component:
        if not component.widgets:
            raise ValueError("Ein Baustein ohne Module wird nicht gespeichert.")
        components = [c for c in self.custom_components() if c.id != component.id]
        if any(c.name.lower() == component.name.lower() for c in components):
            raise ValueError(f"Ein Baustein namens '{component.name}' existiert bereits.")
        components.insert(0, component)
        self._write(components)
        return component

    def remove(self, component_id: str) -> bool:
        components = self.custom_components()
        remaining = [c for c in components if c.id != component_id]
        if len(remaining) == len(components):
            return False
        self._write(remaining)
        return True

    def rename(self, component_id: str, new_name: str) -> bool:
        components = self.custom_components()
        clean = sanitize_text(new_name, fallback="")[:MAX_NAME_LENGTH]
        if not clean:
            raise SecurityValidationError("Name darf nicht leer sein.")
        changed = False
        for component in components:
            if component.id == component_id:
                component.name = clean
                changed = True
        if changed:
            self._write(components)
        return changed

    def export_component(self, component_id: str) -> str:
        component = self.get(component_id)
        if not component:
            raise KeyError(f"Baustein '{component_id}' nicht gefunden.")
        return json.dumps(component.to_dict(), indent=2, ensure_ascii=False)

    def import_component(self, raw_json: str) -> Component:
        try:
            data = json.loads(raw_json)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Ungültiges JSON: {exc}") from exc
        component = Component.from_dict(data)
        component.id = _new_component_id()
        existing_names = {c.name.lower() for c in self.custom_components()}
        if component.name.lower() in existing_names:
            component.name = f"{component.name} (importiert)"[:MAX_NAME_LENGTH]
        return self.add(component)
