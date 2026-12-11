from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


@pytest.fixture()
def storage(tmp_path: Path):
    from core.storage import ProjectStorage

    return ProjectStorage(tmp_path / "projects")


@pytest.fixture()
def registry():
    from plugins.builtin_widgets import register_builtin_widgets
    from plugins.catalog_widgets import register_catalog_widgets
    from plugins.registry import PluginRegistry

    reg = PluginRegistry()
    register_builtin_widgets(reg)
    register_catalog_widgets(reg)
    return reg
