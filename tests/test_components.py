"""Tests für Bausteine, Versions-Snapshots und das Projektarchiv."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.components import (
    Component,
    ComponentLibrary,
    builtin_components,
    component_from_project,
    insert_component,
)
from core.models import build_template_project
from core.snapshots import SnapshotStore, diff_projects
from core.workspace import export_workspace, inspect_workspace, workspace_files


# ------------------------------------------------------------------ Bausteine
def test_builtin_components_are_valid() -> None:
    components = builtin_components()
    assert len(components) >= 5
    for component in components:
        assert component.widgets
        for block in component.widgets:
            assert block["widget_type"]
            assert block["col_span"] in (4, 6, 12)


def test_insert_component_keeps_existing_widgets_and_is_repeatable() -> None:
    project = build_template_project("app")
    start = len(project.widgets)
    kpi = builtin_components()[1]  # KPI-Trio

    first = insert_component(project, kpi)
    second = insert_component(project, kpi)

    assert len(project.widgets) == start + 6
    assert len(set(first) | set(second)) == 6  # keine doppelten IDs
    assert all(project.get_widget(bid) for bid in first + second)


def test_insert_component_reuses_equivalent_integration() -> None:
    project = build_template_project("app")
    config = project.integrations[0]
    component = Component(
        id="cmp_x",
        name="Mit Konnektor",
        widgets=[
            {
                "id": "b1",
                "widget_type": "api_live_card",
                "title": "Live",
                "col_span": 4,
                "props": {"integration_id": config.id, "unit": ""},
            }
        ],
        integrations=[config.to_dict()],
    )
    before = len(project.integrations)
    new_ids = insert_component(project, component)
    assert len(project.integrations) == before  # identischer Konnektor wiederverwendet
    block = project.get_widget(new_ids[0])
    assert block is not None
    assert block.props["integration_id"] == config.id


def test_insert_component_respects_selection() -> None:
    project = build_template_project("app")
    kpi = builtin_components()[1]
    subset = [kpi.widgets[0]["id"]]
    new_ids = insert_component(project, kpi, selected_ids=subset)
    assert len(new_ids) == 1


def test_component_from_project_includes_used_integrations() -> None:
    project = build_template_project("dashboard")
    live = next(w for w in project.widgets if w.widget_type == "api_live_card")
    component = component_from_project(project, "  Live-Karte  ", [live.id])
    assert component.name == "Live-Karte"
    assert component.widget_count == 1
    assert component.integration_count == 1
    with pytest.raises(ValueError):
        component_from_project(project, "leer", ["gibt-es-nicht"])


def test_component_library_roundtrip(tmp_path: Path) -> None:
    library = ComponentLibrary(tmp_path / "components.json")
    project = build_template_project("widget_board")
    component = component_from_project(project, "Mein Block", [project.widgets[0].id])
    library.add(component)

    stored = library.custom_components()
    assert [c.name for c in stored] == ["Mein Block"]
    assert library.get(component.id) is not None

    with pytest.raises(ValueError):
        library.add(component_from_project(project, "Mein Block", [project.widgets[0].id]))

    exported = library.export_component(component.id)
    imported = library.import_component(exported)
    assert imported.id != component.id
    assert imported.name.endswith("(importiert)")
    assert len(library.custom_components()) == 2

    assert library.remove(component.id) is True
    assert library.remove("gibt-es-nicht") is False


def test_component_library_survives_broken_file(tmp_path: Path) -> None:
    path = tmp_path / "components.json"
    path.write_text("{kaputt", encoding="utf-8")
    library = ComponentLibrary(path)
    assert library.custom_components() == []
    assert len(library.all_components()) >= 5


def test_component_name_is_sanitized() -> None:
    component = Component.from_dict(
        {
            "id": "../../etc/passwd",
            "name": "  Böser\u0000Name  ",
            "widgets": [{"widget_type": "heading", "title": "x", "col_span": 12}],
        }
    )
    assert "\u0000" not in component.name
    assert ".." not in component.id and "/" not in component.id


# ------------------------------------------------------------------ Snapshots
def test_snapshot_create_list_load_roundtrip(tmp_path: Path) -> None:
    store = SnapshotStore(tmp_path / "snapshots")
    project = build_template_project("dashboard")
    info = store.create(project, reason="test")

    listed = store.list(project.id)
    assert [item.name for item in listed] == [info.name]
    assert listed[0].widget_count == len(project.widgets)

    restored = store.load(project.id, info.name)
    assert restored.to_dict()["widgets"] == project.to_dict()["widgets"]

    assert store.delete(project.id, info.name) is True
    assert store.list(project.id) == []


def test_snapshot_rejects_path_traversal(tmp_path: Path) -> None:
    store = SnapshotStore(tmp_path / "snapshots")
    project = build_template_project("app")
    store.create(project)
    for bad in ("../secret", "a/b", "..", "x" * 200):
        with pytest.raises(ValueError):
            store.load(project.id, bad)


def test_snapshot_pruning_keeps_latest(tmp_path: Path) -> None:
    store = SnapshotStore(tmp_path / "snapshots")
    project = build_template_project("app")
    for _ in range(5):
        store.create(project)
    assert len(store.list(project.id)) == 5


def test_diff_projects_detects_changes() -> None:
    old = build_template_project("dashboard")
    new = build_template_project("dashboard")
    new.id = old.id
    assert diff_projects(old, new) == []

    new.name = "Neuer Name"
    new.widgets = new.widgets[:-1]
    new.widgets[0].title = "Geändert"
    labels = [change.label for change in diff_projects(old, new)]
    assert "Projektname" in labels
    assert "Modul entfernt" in labels
    assert "Modul geändert" in labels


# ------------------------------------------------------------------ Workspace
def test_workspace_files_are_complete() -> None:
    project = build_template_project("dashboard")
    files = workspace_files(project)
    assert set(files) == {
        "main.py",
        "pyproject.toml",
        "blueprint.json",
        "README.md",
        ".env.example",
        ".gitignore",
    }
    assert "python main.py" in files["README.md"]
    assert "flet build apk" in files["README.md"]
    assert ".env" in files[".gitignore"]
    assert "{{ENV:" in files["main.py"] or "os.getenv" in files["main.py"]
    json.loads(files["blueprint.json"])  # gültiges JSON


def test_workspace_reports_missing_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    project = build_template_project("api_tool")
    for config in project.integrations:
        config.headers = {"Authorization": "Bearer {{ENV:DEMO_API_TOKEN}}"}
    monkeypatch.delenv("DEMO_API_TOKEN", raising=False)
    files = workspace_files(project)
    assert "DEMO_API_TOKEN=" in files[".env.example"]
    assert "DEMO_API_TOKEN" in files["README.md"]
    assert "## Noch zu setzen" in files["README.md"]

    # .env.example dokumentiert immer alle Platzhalter, auch wenn sie gesetzt sind
    monkeypatch.setenv("DEMO_API_TOKEN", "geheim")
    assert "DEMO_API_TOKEN=" in workspace_files(project)[".env.example"]
    assert "## Noch zu setzen" not in workspace_files(project)["README.md"]


def test_export_workspace_writes_and_guards(tmp_path: Path) -> None:
    project = build_template_project("widget_board")
    result = export_workspace(project, tmp_path)
    assert result.file_count == 6
    assert inspect_workspace(result.path)["complete"] is True

    with pytest.raises(FileExistsError):
        export_workspace(project, tmp_path)

    again = export_workspace(project, tmp_path, overwrite=True)
    assert again.path == result.path


def test_export_workspace_leaves_no_half_built_folder(tmp_path: Path) -> None:
    project = build_template_project("app")
    project.id = "prj_broken"
    project.widgets = None  # type: ignore[assignment]  # erzwingt Fehler beim Export
    with pytest.raises((TypeError, AttributeError)):
        export_workspace(project, tmp_path)
    leftovers = [p for p in tmp_path.iterdir() if p.name.startswith(".")]
    assert leftovers == []
