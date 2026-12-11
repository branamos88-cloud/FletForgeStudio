from __future__ import annotations

import importlib.util
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import flet as ft

from core.models import Project, WidgetBlock

WidgetRenderer = Callable[[WidgetBlock, Project, ft.Page], ft.Control]
PropFieldType = str  # "text" | "multiline" | "number" | "integration" | "repo"


@dataclass
class WidgetModule:
    type_id: str
    label: str
    category: str
    icon: str
    default_span: int
    default_props: dict[str, Any] = field(default_factory=dict)
    prop_schema: list[tuple[str, str, str]] = field(default_factory=list)
    renderer: WidgetRenderer | None = None

    def create_block(self, block_id: str, title: str | None = None) -> WidgetBlock:
        return WidgetBlock(
            id=block_id,
            widget_type=self.type_id,
            title=title or self.label,
            col_span=self.default_span,
            props=dict(self.default_props),
        )


class PluginRegistry:
    """Zentrales Register für eingebaute und benutzerdefinierte Widget-Module."""

    def __init__(self) -> None:
        self._widgets: dict[str, WidgetModule] = {}
        self.load_errors: list[str] = []

    def register_widget(self, module: WidgetModule) -> None:
        self._widgets[module.type_id] = module

    def get(self, type_id: str) -> WidgetModule | None:
        return self._widgets.get(type_id)

    def list_widgets(self) -> list[WidgetModule]:
        return list(self._widgets.values())

    def categories(self) -> dict[str, list[WidgetModule]]:
        grouped: dict[str, list[WidgetModule]] = {}
        for module in self._widgets.values():
            grouped.setdefault(module.category, []).append(module)
        return grouped

    def load_external_plugins(self, plugin_dir: Path | str) -> list[str]:
        """Lädt optionale lokale Plugins, die eine ``register(registry)``-Funktion anbieten."""
        directory = Path(plugin_dir)
        loaded: list[str] = []
        self.load_errors.clear()
        if not directory.exists() or not directory.is_dir():
            return loaded

        for py_file in sorted(directory.glob("*.py")):
            if py_file.name.startswith("_"):
                continue
            spec = importlib.util.spec_from_file_location(
                f"fletforge_custom_{py_file.stem}", py_file
            )
            if not spec or not spec.loader:
                continue
            module = importlib.util.module_from_spec(spec)
            try:
                spec.loader.exec_module(module)
            except Exception as exc:  # noqa: BLE001 - fehlerhafte Plugins dürfen Start nicht blockieren
                self.load_errors.append(f"{py_file.name}: {exc}")
                continue
            register_fn = getattr(module, "register", None)
            if callable(register_fn):
                try:
                    register_fn(self)
                except Exception as exc:  # noqa: BLE001
                    self.load_errors.append(f"{py_file.name}: {exc}")
                    continue
                loaded.append(py_file.name)
        return loaded


registry = PluginRegistry()
