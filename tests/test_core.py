from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.codegen import (
    export_project_bundle,
    generate_flet_app_code,
    generate_pyproject_toml,
)
from core.models import Project, WidgetBlock, build_template_project
from core.security import (
    SecurityValidationError,
    env_placeholder_names,
    resolve_env_placeholders,
    sanitize_slug,
    sanitize_text,
    validate_outbound_url_sync,
)
from integrations.engine import extract_json_path, missing_env_vars


# ---------------------------------------------------------------- Sicherheit
def test_env_placeholders(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEMO_TOKEN", "s3cr3t")
    assert resolve_env_placeholders("Bearer {{ENV:DEMO_TOKEN}}") == "Bearer s3cr3t"
    assert resolve_env_placeholders("{{ENV:DOES_NOT_EXIST}}") == ""
    assert env_placeholder_names("a {{ENV:ONE}} b {{ENV:TWO}} {{ENV:ONE}}") == ["ONE", "TWO"]


def test_ssrf_blocks_dangerous_targets() -> None:
    for url in (
        "file:///etc/passwd",
        "ftp://example.com/x",
        "http://127.0.0.1:8080/admin",
        "http://192.168.1.10/api",
        "http://localhost:8000",
        "http://169.254.169.254/latest/meta-data",
        "https://user:pass@example.com/",
        "",
    ):
        with pytest.raises(SecurityValidationError):
            validate_outbound_url_sync(url, allow_private=False)

    # Opt-in für lokale Dienste (Home Assistant / n8n) funktioniert
    assert (
        validate_outbound_url_sync("http://192.168.1.10:8123/api", allow_private=True)
        == "http://192.168.1.10:8123/api"
    )


def test_sanitizers() -> None:
    assert sanitize_slug("Mein Projekt /../etc") == "mein-projekt-etc"
    assert sanitize_slug("") == "project"
    assert sanitize_text("  Hallo\nWelt\u0000  ") == "Hallo\nWelt"
    assert sanitize_text("", fallback="Fallback") == "Fallback"


# ---------------------------------------------------------------- Engine
def test_extract_json_path() -> None:
    sample = {
        "current": {"temperature_2m": 18.4},
        "items": [{"name": "Alpha"}, {"name": "Beta"}],
        "package": {"downloads": {"total": 42}},
    }
    assert extract_json_path(sample, "current.temperature_2m") == 18.4
    assert extract_json_path(sample, "items.1.name") == "Beta"
    assert extract_json_path(sample, "items.-1.name") == "Beta"
    assert extract_json_path(sample, "package.downloads.total") == 42
    assert extract_json_path(sample, "missing.key") is None
    assert extract_json_path(sample, "") == sample


def test_missing_env_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    from core.models import IntegrationConfig

    config = IntegrationConfig(
        id="x",
        name="x",
        url="https://example.com/{{ENV:PRESENT_TOKEN}}",
        headers={"Authorization": "Bearer {{ENV:MISSING_TOKEN}}"},
    )
    monkeypatch.setenv("PRESENT_TOKEN", "abc")
    monkeypatch.delenv("MISSING_TOKEN", raising=False)
    assert missing_env_vars(config) == ["MISSING_TOKEN"]


# ---------------------------------------------------------------- Storage
def test_storage_crud(storage) -> None:
    seeded = storage.ensure_seed_project()
    assert len(seeded) == 1

    project = build_template_project("api_tool", "Test API Tool")
    storage.save_project(project)
    loaded = storage.load_project(project.id)
    assert loaded is not None
    assert loaded.name == "Test API Tool"

    clone = storage.duplicate_project(loaded)
    assert clone.id != loaded.id
    assert clone.name.endswith("(Kopie)")

    exported = storage.export_json(loaded)
    reimported = storage.import_json(exported)
    assert reimported.id == loaded.id

    assert storage.delete_project(project.id) is True
    assert storage.load_project(project.id) is None


def test_storage_rejects_path_traversal(storage) -> None:
    # Pfad-Traversal wird neutralisiert: kein Zugriff außerhalb des Projektordners
    assert storage.load_project("../../etc/passwd") is None
    assert storage._project_path("../../etc/passwd").parent == storage.base_dir
    assert not (storage.base_dir.parent / "etc").exists()
    assert storage.load_project("..\\..\\windows") is None


def test_import_rejects_invalid_payload(storage) -> None:
    with pytest.raises(ValueError):
        storage.import_json("{not json")
    with pytest.raises(ValueError):
        storage.import_json("[]")


def test_project_roundtrip_tolerates_bad_fields() -> None:
    data = {
        "name": "X",
        "widgets": [{"widget_type": "heading", "col_span": "abc", "props": {"text": "T"}}, "broken"],
        "integrations": [{"name": "API"}, 5],
    }
    project = Project.from_dict(data)
    assert len(project.widgets) == 1
    assert project.widgets[0].col_span == 6
    assert len(project.integrations) == 1


# ---------------------------------------------------------------- Codegen
def test_codegen_generates_compilable_app(tmp_path: Path) -> None:
    for key in ("discovery_hub", "dashboard", "widget_board", "api_tool", "app"):
        project = build_template_project(key)
        code = generate_flet_app_code(project)
        compile(code, f"generated_{key}.py", "exec")
        assert "ft.run(main)" in code
        assert "import flet as ft" in code

        pyproject = generate_pyproject_toml(project)
        assert 'requires-python = ">=3.10"' in pyproject
        assert "[tool.flet.android]" in pyproject

        bundle = export_project_bundle(project, tmp_path / "exports")
        for filename in ("main.py", "pyproject.toml", "blueprint.json"):
            assert (bundle / filename).exists()

        blueprint = json.loads((bundle / "blueprint.json").read_text(encoding="utf-8"))
        assert blueprint["id"] == project.id


def test_codegen_escapes_quotes_and_env_placeholders() -> None:
    project = build_template_project("app", 'Tricky "Name" \\ with quotes')
    project.widgets.append(
        WidgetBlock(
            id="blk_1",
            widget_type="action_button",
            title="Hook",
            props={"label": 'Sag "Hallo"', "integration_id": "", "message": "Fertig"},
        )
    )
    code = generate_flet_app_code(project)
    compile(code, "tricky.py", "exec")
    assert code.rstrip().endswith("ft.run(main)")

    # Der eingebettete Blueprint muss sich verlustfrei zurücklesen lassen
    import ast

    marker = "BLUEPRINT: dict[str, Any] = json.loads("
    start = code.index(marker) + len(marker)
    literal = code[start : code.index("\n", start)].rstrip(")")
    restored = json.loads(ast.literal_eval(literal))
    assert restored["name"] == project.name
    assert restored["widgets"][-1]["props"]["label"] == 'Sag "Hallo"'


def test_export_bundle_is_isolated(tmp_path: Path) -> None:
    project = build_template_project("dashboard", "Same Name")
    first = export_project_bundle(project, tmp_path)
    second = export_project_bundle(project, tmp_path / "other")
    assert first != second
    assert (first / "main.py").exists() and (second / "main.py").exists()
