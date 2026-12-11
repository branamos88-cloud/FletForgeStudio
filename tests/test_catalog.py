from __future__ import annotations

from pathlib import Path

from core.codegen import generate_flet_app_code
from core.models import build_template_project
from integrations.awesome_loader import (
    AwesomeItem,
    filter_items,
    parse_awesome_markdown,
)
from integrations.catalog import (
    AWESOME_REPOS,
    PLATFORM_CATALOG,
    PLATFORM_CATEGORIES,
    get_connector_presets,
)


def test_presets_are_complete_and_unique() -> None:
    presets = get_connector_presets()
    assert len(presets) >= 10
    ids = [cfg.id for cfg in presets.values()]
    assert len(ids) == len(set(ids))
    for cfg in presets.values():
        assert cfg.url.startswith("https://")
        assert cfg.method == "GET"
        assert cfg.response_path


def test_presets_are_independent_copies() -> None:
    first = get_connector_presets()
    first["preset_pypi_pkg"].url = "https://example.com/tampered"
    second = get_connector_presets()
    assert second["preset_pypi_pkg"].url.startswith("https://pypi.org/")


def test_platform_catalog_consistency() -> None:
    presets = get_connector_presets()
    assert {entry.category for entry in PLATFORM_CATALOG} == set(PLATFORM_CATEGORIES)
    names = [entry.name for entry in PLATFORM_CATALOG]
    assert len(names) == len(set(names))
    for entry in PLATFORM_CATALOG:
        assert entry.mode in ("live_api", "catalog_only")
        if entry.mode == "live_api":
            assert entry.preset_id in presets, entry.name
        assert entry.url.startswith("https://")


def test_awesome_repos_are_valid() -> None:
    assert len(AWESOME_REPOS) == 21
    for entry in AWESOME_REPOS:
        owner, _, repo = entry.repo.partition("/")
        assert owner and repo
        assert " " not in entry.repo


def test_parse_awesome_markdown() -> None:
    sample = """
# Awesome Demo

## Inhaltsverzeichnis
- [Editors](#editors)

## Editors
- [Neovim](https://neovim.io) - Hyperextensible Vim-based editor.
* [Zed](https://zed.dev): High-performance editor.
- [Badge](https://img.shields.io/badge/build-passing)

## Security
- [Ghidra](https://ghidra-sre.org) — Reverse engineering framework.
"""
    items = parse_awesome_markdown(sample)
    assert len(items) == 3
    assert items[0].section == "Editors"
    assert items[0].name == "Neovim"
    assert "Vim" in items[0].description
    assert items[1].description.startswith("High-performance")
    assert items[2].section == "Security"
    assert items[2].name == "Ghidra"


def test_filter_items() -> None:
    items = [
        AwesomeItem(section="Editors", name="Neovim", url="https://neovim.io", description="vim"),
        AwesomeItem(section="Security", name="Ghidra", url="https://ghidra-sre.org", description="RE"),
    ]
    assert [i.name for i in filter_items(items, "")] == ["Neovim", "Ghidra"]
    assert [i.name for i in filter_items(items, "ghidra")] == ["Ghidra"]
    assert filter_items(items, "doesnotexist") == []


def test_discovery_hub_template(registry) -> None:
    assert registry.get("awesome_list_browser") is not None
    assert registry.get("resource_directory") is not None

    project = build_template_project("discovery_hub")
    assert len(project.integrations) == 6
    widget_types = {w.widget_type for w in project.widgets}
    assert {"heading", "api_live_card", "awesome_list_browser", "resource_directory"} <= widget_types

    code = generate_flet_app_code(project)
    compile(code, "discovery_hub.py", "exec")


def test_custom_plugin_loading(tmp_path: Path) -> None:
    from plugins.registry import PluginRegistry

    plugin = tmp_path / "hello.py"
    plugin.write_text(
        """
import flet as ft
from plugins.registry import WidgetModule

def register(registry):
    registry.register_widget(
        WidgetModule(
            type_id="hello_custom",
            label="Custom Hallo",
            category="Custom",
            icon=ft.Icons.STAR,
            default_span=6,
            default_props={"msg": "Hallo Plugin"},
            prop_schema=[("msg", "Nachricht", "text")],
            renderer=lambda b, p, pg: ft.Text(b.props.get("msg", "")),
        )
    )
""",
        encoding="utf-8",
    )
    broken = tmp_path / "broken.py"
    broken.write_text("raise RuntimeError('kaputt')\n", encoding="utf-8")

    reg = PluginRegistry()
    loaded = reg.load_external_plugins(tmp_path)
    assert loaded == ["hello.py"]
    assert reg.get("hello_custom") is not None
    assert any("broken.py" in err for err in reg.load_errors)
