from __future__ import annotations

import contextlib
import json
from pathlib import Path
from typing import Any

import flet as ft

from core.codegen import (
    export_project_bundle,
    generate_flet_app_code,
    generate_pyproject_toml,
)
from core.components import Component, ComponentLibrary, component_from_project, insert_component
from core.models import (
    TEMPLATE_KEYS,
    IntegrationConfig,
    Project,
    WidgetBlock,
    build_template_project,
)
from core.security import allow_private_networks, env_placeholder_names, sanitize_text
from core.snapshots import SnapshotStore, diff_projects
from core.storage import ProjectStorage
from core.workspace import export_workspace, workspace_files
from integrations.catalog import get_connector_presets
from integrations.engine import execute_integration, missing_env_vars
from integrations.oauth import (
    build_generic_oauth_provider,
    build_github_provider,
    describe_auth,
    get_oauth_status,
)
from plugins.registry import PluginRegistry

COMPACT_BREAKPOINT = 820
VIEWPORTS: dict[str, int | None] = {"desktop": None, "tablet": 800, "mobile": 380}
SEED_COLORS = ["blue", "indigo", "teal", "green", "orange", "purple", "red", "pink"]

SECTIONS = [
    ("projekte", "Projekte", ft.Icons.FOLDER_OUTLINED, ft.Icons.FOLDER),
    ("builder", "Builder", ft.Icons.DASHBOARD_CUSTOMIZE_OUTLINED, ft.Icons.DASHBOARD_CUSTOMIZE),
    ("apis", "APIs", ft.Icons.HUB_OUTLINED, ft.Icons.HUB),
    ("export", "Export", ft.Icons.INSTALL_DESKTOP_OUTLINED, ft.Icons.INSTALL_DESKTOP),
    ("auth", "Auth/Plugins", ft.Icons.EXTENSION_OUTLINED, ft.Icons.EXTENSION),
]


def _panel(content: ft.Control, padding: int = 14) -> ft.Container:
    return ft.Container(
        padding=ft.Padding.all(padding),
        border_radius=ft.BorderRadius.all(12),
        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
        content=content,
    )


def _caption(text: str) -> ft.Text:
    return ft.Text(text, size=12, color=ft.Colors.ON_SURFACE_VARIANT)


class StudioApp:
    """Modulare Web-/Desktop-/Android-Oberfläche von FletForge Studio."""

    def __init__(
        self,
        page: ft.Page,
        storage: ProjectStorage,
        export_dir: Path,
        registry: PluginRegistry,
        loaded_plugins: list[str],
        library: ComponentLibrary | None = None,
        snapshots: SnapshotStore | None = None,
    ) -> None:
        self.page = page
        self.storage = storage
        self.export_dir = export_dir
        self.registry = registry
        self.loaded_plugins = loaded_plugins
        base = Path(storage.base_dir)
        self.library = library or ComponentLibrary(base / "components.json")
        self.snapshots = snapshots or SnapshotStore(base / "snapshots")

        self.projects: list[Project] = storage.ensure_seed_project()
        self.project: Project = self.projects[0]
        self.selected_block_id: str | None = (
            self.project.widgets[0].id if self.project.widgets else None
        )
        self.selected_integration_id: str | None = (
            self.project.integrations[0].id if self.project.integrations else None
        )

        self.section = "builder"
        self.preview_mode = False
        self.viewport = "desktop"
        self.export_kind = "python"
        self.last_test_output = ""
        self.last_build_message = ""
        self._compact: bool | None = None

        self.root = ft.Container(expand=True)
        self.body = ft.Container(expand=True, padding=ft.Padding.all(12))

    # ------------------------------------------------------------------
    # Lebenszyklus
    # ------------------------------------------------------------------
    def mount(self) -> None:
        self.page.title = "FletForge Studio"
        self.page.padding = 0
        self.page.theme_mode = (
            ft.ThemeMode.DARK if self.project.theme_mode == "dark" else ft.ThemeMode.LIGHT
        )
        self.page.theme = ft.Theme(color_scheme_seed=self.project.seed_color)
        self.page.on_login = self._on_login
        self.page.on_logout = self._on_logout
        self.page.on_resize = self._on_resize
        self.page.on_error = self._on_error

        self.page.add(ft.SafeArea(expand=True, content=self.root))
        self.render()

    def _on_error(self, e: Any) -> None:
        message = getattr(e, "data", "") or "Unbekannter Fehler"
        with contextlib.suppress(Exception):
            self.page.show_dialog(ft.SnackBar(ft.Text(f"Fehler: {message}")))

    def _on_resize(self, _: Any) -> None:
        compact = bool(self.page.width and self.page.width < COMPACT_BREAKPOINT)
        if compact != self._compact:
            self.render()

    def _on_login(self, e: Any) -> None:
        error = getattr(e, "error", None)
        if error:
            self.notify(f"Login-Fehler: {error}")
        self.render()

    def _on_logout(self, _: Any) -> None:
        self.notify("Abgemeldet.")
        self.render()

    # ------------------------------------------------------------------
    # Basis-Helfer
    # ------------------------------------------------------------------
    @property
    def compact(self) -> bool:
        width = self.page.width or 1200
        return width < COMPACT_BREAKPOINT

    def notify(self, message: str) -> None:
        self.page.show_dialog(ft.SnackBar(ft.Text(message)))

    def _save(self, notify: bool = False, snapshot_reason: str | None = None) -> None:
        self.storage.save_project(self.project)
        if snapshot_reason is not None:
            with contextlib.suppress(OSError):
                self.snapshots.create(self.project, reason=snapshot_reason)
        self.projects = self.storage.list_projects()
        if notify:
            hint = " (Version gesichert)" if snapshot_reason else ""
            self.notify(f"'{self.project.name}' gespeichert{hint}.")

    def selected_block(self) -> WidgetBlock | None:
        if not self.selected_block_id:
            return None
        return self.project.get_widget(self.selected_block_id)

    def selected_integration(self) -> IntegrationConfig | None:
        if not self.selected_integration_id:
            return None
        return self.project.get_integration(self.selected_integration_id)

    def switch_project(self, project: Project) -> None:
        self.project = project
        self.selected_block_id = project.widgets[0].id if project.widgets else None
        self.selected_integration_id = (
            project.integrations[0].id if project.integrations else None
        )
        self.page.theme_mode = (
            ft.ThemeMode.DARK if project.theme_mode == "dark" else ft.ThemeMode.LIGHT
        )
        self.page.theme = ft.Theme(color_scheme_seed=project.seed_color)
        self.render()

    def set_section(self, section: str) -> None:
        self.section = section
        self.render()

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def render(self) -> None:
        """Baut die komplette Oberfläche neu auf und schiebt sie an den Client.

        ``self.page.update()`` ist nötig, weil ``main()`` genau einmal pro
        Sitzung läuft: ohne expliziten Patch nach dem Aufbau würde der Client nur
        das leere Root-Gerüst erhalten.
        """
        compact = self.compact
        self._compact = compact
        self.page.appbar = self._build_appbar()
        content = self._build_section()

        if compact:
            self.root.content = ft.Column(
                expand=True,
                spacing=0,
                controls=[
                    self.body,
                    ft.NavigationBar(
                        selected_index=self._section_index(),
                        on_change=self._on_nav_change,
                        destinations=[
                            ft.NavigationBarDestination(
                                icon=icon, selected_icon=sel, label=label
                            )
                            for _, label, icon, sel in SECTIONS
                        ],
                    ),
                ],
            )
        else:
            self.root.content = ft.Row(
                expand=True,
                spacing=0,
                vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.NavigationRail(
                        selected_index=self._section_index(),
                        label_type=ft.NavigationRailLabelType.ALL,
                        min_width=92,
                        min_extended_width=170,
                        on_change=self._on_nav_change,
                        destinations=[
                            ft.NavigationRailDestination(
                                icon=icon, selected_icon=sel, label=label
                            )
                            for _, label, icon, sel in SECTIONS
                        ],
                    ),
                    ft.VerticalDivider(width=1),
                    self.body,
                ],
            )
        self.body.content = content
        with contextlib.suppress(Exception):
            self.page.update()

    def _section_index(self) -> int:
        for index, (key, *_rest) in enumerate(SECTIONS):
            if key == self.section:
                return index
        return 1

    def _on_nav_change(self, e: Any) -> None:
        index = e.control.selected_index or 0
        self.section = SECTIONS[index][0]
        self.render()

    def _build_appbar(self) -> ft.AppBar:
        is_pwa = bool(getattr(self.page, "pwa", False))
        badge = ft.Container(
            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
            border_radius=ft.BorderRadius.all(20),
            bgcolor=ft.Colors.PRIMARY_CONTAINER,
            content=ft.Text(
                "PWA" if is_pwa else "Web",
                size=10,
                weight=ft.FontWeight.W_600,
            ),
        )

        def toggle_theme(_: Any) -> None:
            dark = self.page.theme_mode == ft.ThemeMode.DARK
            self.page.theme_mode = ft.ThemeMode.LIGHT if dark else ft.ThemeMode.DARK
            self.project.theme_mode = "light" if dark else "dark"
            self._save()
            self.render()

        return ft.AppBar(
            title=ft.Row(
                spacing=8,
                controls=[
                    ft.Icon(ft.Icons.WIDGETS, color=ft.Colors.PRIMARY, size=20),
                    ft.Text("FletForge", weight=ft.FontWeight.BOLD, size=16),
                ],
            ),
            actions=[
                badge,
                ft.IconButton(
                    icon=ft.Icons.SAVE_OUTLINED,
                    tooltip="Projekt speichern",
                    on_click=lambda _: self._save(notify=True),
                ),
                ft.IconButton(
                    icon=(
                        ft.Icons.LIGHT_MODE_OUTLINED
                        if self.page.theme_mode == ft.ThemeMode.DARK
                        else ft.Icons.DARK_MODE_OUTLINED
                    ),
                    tooltip="Hell/Dunkel",
                    on_click=toggle_theme,
                ),
                ft.Container(width=4),
            ],
        )

    def _build_section(self) -> ft.Control:
        if self.section == "projekte":
            return self._view_projects()
        if self.section == "builder":
            return self._view_builder()
        if self.section == "apis":
            return self._view_integrations()
        if self.section == "export":
            return self._view_export()
        return self._view_auth()

    # ==================================================================
    # Ansicht: Projekte
    # ==================================================================
    def _view_projects(self) -> ft.Control:
        name_field = ft.TextField(
            label="Projektname (optional)",
            hint_text="z. B. Heimnetz-Dashboard",
            dense=True,
            width=None if self.compact else 280,
        )

        def create(template_key: str) -> None:
            custom = sanitize_text(name_field.value or "", fallback="") or None
            project = build_template_project(template_key, custom)
            self.storage.save_project(project)
            self.projects = self.storage.list_projects()
            self.project = project
            self.section = "builder"
            self.notify(f"Projekt '{project.name}' erstellt.")
            self.switch_project(project)

        templates = [
            (
                "Dev-Discovery Hub",
                "Live-APIs, 21 Awesome-Listen und Plattform-Katalog",
                ft.Icons.AUTO_AWESOME,
                "discovery_hub",
            ),
            (
                "KPI-Dashboard",
                "Kennzahlen, Fortschritt, Live-API-Karten",
                ft.Icons.INSIGHTS,
                "dashboard",
            ),
            (
                "Widget-Board",
                "Checklisten, Notizen, kompakte Widgets",
                ft.Icons.WIDGETS,
                "widget_board",
            ),
            (
                "API & Webhook-Tool",
                "Formulare, REST-Abfragen, Webhook-Buttons",
                ft.Icons.HUB,
                "api_tool",
            ),
            ("Leere App", "Freie Komposition", ft.Icons.ADD_BOX_OUTLINED, "app"),
        ]
        if not TEMPLATE_KEYS:  # pragma: no cover - Schutz gegen leere Konfiguration
            templates = []

        template_cards = ft.Row(
            wrap=True,
            spacing=10,
            run_spacing=10,
            controls=[
                ft.Container(
                    width=None if self.compact else 240,
                    padding=ft.Padding.all(12),
                    border_radius=ft.BorderRadius.all(12),
                    border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                    content=ft.Column(
                        spacing=6,
                        controls=[
                            ft.Row(
                                spacing=8,
                                controls=[
                                    ft.Icon(icon, color=ft.Colors.PRIMARY, size=18),
                                    ft.Text(title, weight=ft.FontWeight.BOLD, size=13),
                                ],
                            ),
                            _caption(desc),
                            ft.OutlinedButton(
                                content="Erstellen",
                                on_click=lambda _, key=key: create(key),
                            ),
                        ],
                    ),
                )
                for title, desc, icon, key in templates
            ],
        )

        project_rows: list[ft.Control] = []
        for project in self.projects:
            is_active = project.id == self.project.id

            def open_project(_, target: Project = project) -> None:
                self.section = "builder"
                self.switch_project(target)

            def duplicate_project(_, target: Project = project) -> None:
                clone = self.storage.duplicate_project(target)
                self.projects = self.storage.list_projects()
                self.notify(f"Kopie '{clone.name}' erstellt.")
                self.render()

            def delete_project(_, target: Project = project) -> None:
                if len(self.projects) <= 1:
                    self.notify("Mindestens ein Projekt muss bestehen bleiben.")
                    return
                self.storage.delete_project(target.id)
                self.projects = self.storage.list_projects()
                if self.project.id == target.id:
                    self.project = self.projects[0]
                self.notify(f"Projekt '{target.name}' gelöscht.")
                self.render()

            def export_json(_, target: Project = project) -> None:
                payload = self.storage.export_json(target)
                dialog = ft.AlertDialog(
                    title=ft.Text(f"JSON: {target.name}"),
                    content=ft.TextField(value=payload, multiline=True, min_lines=12, max_lines=20),
                    actions=[ft.TextButton(content="Schließen", on_click=lambda _: self.page.pop_dialog())],
                )
                self.page.show_dialog(dialog)

            project_rows.append(
                _panel(
                    ft.Column(
                        spacing=6,
                        controls=[
                            ft.Row(
                                spacing=8,
                                wrap=True,
                                controls=[
                                    ft.Text(
                                        project.name + (" (aktiv)" if is_active else ""),
                                        weight=ft.FontWeight.BOLD,
                                    ),
                                    ft.Container(
                                        padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                                        border_radius=ft.BorderRadius.all(6),
                                        bgcolor=(
                                            ft.Colors.PRIMARY_CONTAINER
                                            if is_active
                                            else ft.Colors.SURFACE_CONTAINER_HIGHEST
                                        ),
                                        content=ft.Text(project.category, size=10),
                                    ),
                                ],
                            ),
                            _caption(
                                f"{len(project.widgets)} Module • "
                                f"{len(project.integrations)} Integrationen • "
                                f"aktualisiert {project.updated_at}"
                            ),
                            ft.Row(
                                spacing=6,
                                wrap=True,
                                controls=[
                                    ft.Button(content="Öffnen", on_click=open_project),
                                    ft.OutlinedButton(content="JSON", on_click=export_json),
                                    ft.IconButton(
                                        icon=ft.Icons.CONTENT_COPY,
                                        tooltip="Duplizieren",
                                        on_click=duplicate_project,
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.DELETE_OUTLINE,
                                        tooltip="Löschen",
                                        on_click=delete_project,
                                    ),
                                ],
                            ),
                        ],
                    )
                )
            )

        def open_import(_: Any) -> None:
            field = ft.TextField(
                label="JSON-Blueprint einfügen",
                multiline=True,
                min_lines=10,
                max_lines=18,
            )

            def do_import(__: Any) -> None:
                try:
                    imported = self.storage.import_json(field.value or "")
                except ValueError as exc:
                    self.notify(str(exc))
                    return
                self.page.pop_dialog()
                self.projects = self.storage.list_projects()
                self.section = "builder"
                self.switch_project(imported)

            self.page.show_dialog(
                ft.AlertDialog(
                    title=ft.Text("Projekt importieren"),
                    content=field,
                    actions=[
                        ft.TextButton(
                            content="Abbrechen", on_click=lambda _: self.page.pop_dialog()
                        ),
                        ft.Button(content="Importieren", on_click=do_import),
                    ],
                )
            )

        header_controls: list[ft.Control] = [name_field]
        if not self.compact:
            header_controls.append(
                ft.OutlinedButton(
                    content="JSON importieren", icon=ft.Icons.UPLOAD_FILE, on_click=open_import
                )
            )

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=14,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    wrap=True,
                    controls=[
                        ft.Text("Projekte & Vorlagen", size=20, weight=ft.FontWeight.BOLD),
                        ft.Row(spacing=8, wrap=True, controls=header_controls),
                    ],
                ),
                ft.Text("Neues Projekt aus Vorlage", weight=ft.FontWeight.W_600, size=13),
                template_cards,
                ft.Button(
                    content="JSON importieren",
                    icon=ft.Icons.UPLOAD_FILE,
                    on_click=open_import,
                    visible=self.compact,
                ),
                ft.Divider(),
                ft.Text("Gespeicherte Projekte", weight=ft.FontWeight.W_600, size=13),
                ft.Column(spacing=10, controls=project_rows),
            ],
        )

    # ==================================================================
    # Ansicht: Builder
    # ==================================================================
    def _view_builder(self) -> ft.Control:
        toolbar = self._builder_toolbar()
        canvas = self._canvas()

        if self.preview_mode:
            return ft.Column(
                expand=True, spacing=10, controls=[toolbar, canvas]
            )

        if self.compact:
            return ft.Column(
                expand=True,
                spacing=10,
                controls=[toolbar, canvas],
            )

        return ft.Column(
            expand=True,
            spacing=10,
            controls=[
                toolbar,
                ft.Row(
                    expand=True,
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[
                        ft.Container(width=210, content=self._palette()),
                        ft.Container(expand=True, content=canvas),
                        ft.Container(width=280, content=self._inspector()),
                    ],
                ),
            ],
        )

    def _builder_toolbar(self) -> ft.Control:
        def set_mode(preview: bool) -> None:
            self.preview_mode = preview
            self.render()

        mode_buttons = ft.Row(
            spacing=6,
            controls=[
                ft.Button(content="Bearbeiten", icon=ft.Icons.EDIT_OUTLINED, on_click=lambda _: set_mode(False))
                if not self.preview_mode
                else ft.OutlinedButton(
                    content="Bearbeiten", icon=ft.Icons.EDIT_OUTLINED, on_click=lambda _: set_mode(False)
                ),
                ft.Button(content="Vorschau", icon=ft.Icons.PLAY_ARROW, on_click=lambda _: set_mode(True))
                if self.preview_mode
                else ft.OutlinedButton(
                    content="Vorschau", icon=ft.Icons.PLAY_ARROW, on_click=lambda _: set_mode(True)
                ),
            ],
        )

        viewport_controls: list[ft.Control] = []
        if not self.compact and not self.preview_mode:
            viewport_controls = [
                ft.Text("Breite:", size=11, color=ft.Colors.ON_SURFACE_VARIANT),
                ft.IconButton(
                    icon=ft.Icons.DESKTOP_WINDOWS,
                    tooltip="Desktop",
                    icon_color=ft.Colors.PRIMARY if self.viewport == "desktop" else None,
                    on_click=lambda _: self._set_viewport("desktop"),
                ),
                ft.IconButton(
                    icon=ft.Icons.TABLET_MAC,
                    tooltip="Tablet",
                    icon_color=ft.Colors.PRIMARY if self.viewport == "tablet" else None,
                    on_click=lambda _: self._set_viewport("tablet"),
                ),
                ft.IconButton(
                    icon=ft.Icons.PHONE_ANDROID,
                    tooltip="Mobil",
                    icon_color=ft.Colors.PRIMARY if self.viewport == "mobile" else None,
                    on_click=lambda _: self._set_viewport("mobile"),
                ),
            ]

        add_button = ft.IconButton(
            icon=ft.Icons.ADD_CIRCLE,
            tooltip="Modul hinzufügen",
            visible=self.compact and not self.preview_mode,
            on_click=lambda _: self._open_widget_picker(),
        )
        settings_button = ft.IconButton(
            icon=ft.Icons.TUNE,
            tooltip="Eigenschaften",
            visible=self.compact and not self.preview_mode,
            on_click=lambda _: self._open_inspector_dialog(),
        )
        library_button = ft.IconButton(
            icon=ft.Icons.EXTENSION,
            tooltip="Bausteine (Components) einfügen oder sichern",
            visible=not self.preview_mode,
            on_click=lambda _: self._open_component_picker(),
        )
        history_button = ft.IconButton(
            icon=ft.Icons.HISTORY,
            tooltip="Versionsverlauf & Vorschau",
            visible=not self.preview_mode,
            on_click=lambda _: self._open_history_dialog(),
        )

        return ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            wrap=True,
            controls=[
                ft.Row(
                    spacing=8,
                    wrap=True,
                    controls=[
                        mode_buttons,
                        add_button,
                        settings_button,
                        history_button,
                        library_button,
                    ],
                ),
                ft.Row(spacing=2, wrap=True, controls=viewport_controls),
            ],
        )

    def _set_viewport(self, viewport: str) -> None:
        self.viewport = viewport
        self.render()

    def _palette(self) -> ft.Control:
        controls: list[ft.Control] = [
            ft.Text("Module", weight=ft.FontWeight.BOLD, size=13)
        ]
        for category, modules in self.registry.categories().items():
            controls.append(
                ft.Text(
                    category.upper(),
                    size=10,
                    weight=ft.FontWeight.W_600,
                    color=ft.Colors.PRIMARY,
                )
            )
            for module in modules:
                controls.append(
                    ft.OutlinedButton(
                        content=module.label,
                        icon=module.icon,
                        expand=True,
                        on_click=lambda _, type_id=module.type_id: self._add_widget(type_id),
                    )
                )
        return ft.Container(
            padding=ft.Padding.all(10),
            border_radius=ft.BorderRadius.all(12),
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            content=ft.Column(scroll=ft.ScrollMode.AUTO, spacing=6, controls=controls),
        )

    def _add_widget(self, type_id: str) -> None:
        module = self.registry.get(type_id)
        if not module:
            return
        block = module.create_block(f"blk_{len(self.project.widgets)}_{abs(hash(type_id)) % 9999:04d}")
        self.project.widgets.append(block)
        self.selected_block_id = block.id
        self._save()
        self.notify(f"'{module.label}' hinzugefügt.")
        self.render()

    # ------------------------------------------------------------------
    # Baustein-Bibliothek (Components)
    # ------------------------------------------------------------------
    def _insert_component(self, component: Component, selected_ids: list[str] | None = None) -> None:
        try:
            new_ids = insert_component(self.project, component, selected_ids)
        except ValueError as exc:
            self.notify(str(exc))
            return
        self.selected_block_id = new_ids[-1]
        self._save(snapshot_reason=f"Baustein '{component.name}' eingefügt")
        self.notify(f"'{component.name}' eingefügt ({len(new_ids)} Module).")
        self.render()

    def _open_component_picker(self) -> None:
        components = self.library.all_components()
        rows: list[ft.Control] = []

        def insert_and_close(component: Component) -> None:
            self.page.pop_dialog()
            self._insert_component(component)

        for category in sorted({c.category for c in components}):
            rows.append(ft.Text(category.upper(), size=10, weight=ft.FontWeight.W_600,
                                color=ft.Colors.PRIMARY))
            for component in [c for c in components if c.category == category]:
                hint = f"{component.widget_count} Module"
                if component.integration_count:
                    hint += f" · {component.integration_count} Konnektoren"
                if not component.id.startswith("cmp_builtin_"):
                    hint += " · eigene"
                rows.append(
                    ft.Container(
                        border_radius=ft.BorderRadius.all(8),
                        padding=ft.Padding.all(8),
                        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                        content=ft.Row(
                            controls=[
                                ft.Column(
                                    spacing=2,
                                    expand=True,
                                    controls=[
                                        ft.Text(component.name, weight=ft.FontWeight.W_600, size=13),
                                        _caption(component.description or hint),
                                    ],
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.ADD,
                                    tooltip="In dieses Projekt einfügen",
                                    on_click=lambda _, c=component: insert_and_close(c),
                                ),
                            ]
                        ),
                    )
                )

        if not components:
            rows.append(_caption("Keine Bausteine verfügbar."))

        def save_selection(_: Any) -> None:
            self.page.pop_dialog()
            self._open_save_component_dialog()
        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Bausteine"),
                content=ft.Container(
                    width=400,
                    height=460,
                    content=ft.Column(scroll=ft.ScrollMode.AUTO, spacing=6, controls=rows),
                ),
                actions=[
                    ft.Button(content="Auswahl als Baustein sichern", icon=ft.Icons.BOOKMARK_ADD,
                              on_click=save_selection),
                    ft.TextButton(content="Schließen", on_click=lambda _: self.page.pop_dialog()),
                ],
            )
        )

    def _open_save_component_dialog(self) -> None:
        if not self.project.widgets:
            self.notify("Das Projekt enthält noch keine Module.")
            return

        name_field = ft.TextField(label="Name des Bausteins", dense=True,
                                  hint_text="z. B. Kopfzeile Quartalsbericht")
        description_field = ft.TextField(label="Beschreibung (optional)", dense=True)
        category_field = ft.TextField(label="Kategorie", value="Eigene", dense=True)
        choice = ft.Dropdown(
            label="Umfang",
            value="all",
            options=[
                ft.dropdown.Option(key="all", text="Ganzes Projekt"),
                ft.dropdown.Option(key="selected", text="Nur ausgewähltes Modul"),
            ],
        )

        def do_save(_: Any) -> None:
            block_ids = (
                [self.selected_block_id]
                if choice.value == "selected" and self.selected_block_id
                else [block.id for block in self.project.widgets]
            )
            try:
                component = component_from_project(
                    self.project,
                    name=name_field.value or "",
                    block_ids=[b for b in block_ids if b],
                    category=category_field.value or "Eigene",
                    description=description_field.value or "",
                )
                self.library.add(component)
            except (ValueError, OSError) as exc:
                self.notify(f"Baustein nicht gesichert: {exc}")
                return
            self.page.pop_dialog()
            self.notify(f"Baustein '{component.name}' gesichert.")
            self.render()

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Baustein sichern"),
                content=ft.Container(
                    width=380,
                    content=ft.Column(
                        spacing=8,
                        controls=[name_field, description_field, category_field, choice],
                    ),
                ),
                actions=[
                    ft.TextButton(content="Abbrechen", on_click=lambda _: self.page.pop_dialog()),
                    ft.Button(content="Sichern", icon=ft.Icons.SAVE, on_click=do_save),
                ],
            )
        )

    # ------------------------------------------------------------------
    # Versionsverlauf (Snapshots)
    # ------------------------------------------------------------------
    def _open_history_dialog(self) -> None:
        snapshots = self.snapshots.list(self.project.id)
        rows: list[ft.Control] = []
        compare_dropdown = ft.Dropdown(
            label="Vergleichen mit",
            value=snapshots[0].name if snapshots else None,
            options=[ft.dropdown.Option(key=s.name, text=s.created_at or s.name) for s in snapshots],
            dense=True,
        )

        def restore(name: str) -> None:
            try:
                restored = self.snapshots.load(self.project.id, name)
            except (FileNotFoundError, ValueError) as exc:
                self.notify(f"Wiederherstellen fehlgeschlagen: {exc}")
                return
            restored.id = self.project.id
            self.project = restored
            self.storage.save_project(restored)
            self.selected_block_id = restored.widgets[0].id if restored.widgets else None
            self.selected_integration_id = (
                restored.integrations[0].id if restored.integrations else None
            )
            self.page.pop_dialog()
            self.notify(f"Stand '{name}' wiederhergestellt.")
            self.render()

        def remove(name: str) -> None:
            self.snapshots.delete(self.project.id, name)
            self.page.pop_dialog()
            self._open_history_dialog()

        def compare(_: Any) -> None:
            name = compare_dropdown.value
            if not name:
                self.notify("Kein Vergleichsstand gewählt.")
                return
            try:
                old = self.snapshots.load(self.project.id, name)
            except (FileNotFoundError, ValueError) as exc:
                self.notify(f"Vergleich fehlgeschlagen: {exc}")
                return
            changes = diff_projects(old, self.project)
            if not changes:
                self.notify("Keine Unterschiede zum gewählten Stand.")
                return
            symbols = {"add": "+", "remove": "−", "change": "~"}
            lines = []
            for change in changes[:40]:
                detail = f" – {change.detail}" if change.detail else ""
                lines.append(f"{symbols.get(change.kind, '•')} {change.label}{detail}")
            self.page.show_dialog(
                ft.AlertDialog(
                    title=ft.Text(f"Unterschiede zu {name}"),
                    content=ft.Container(
                        width=420,
                        content=ft.Column(
                            scroll=ft.ScrollMode.AUTO,
                            spacing=2,
                            controls=[
                                ft.Text(line, size=12, font_family="monospace", selectable=True)
                                for line in lines
                            ],
                        ),
                    ),
                    actions=[ft.TextButton(content="Schließen",
                                           on_click=lambda _: self.page.pop_dialog())],
                )
            )

        if snapshots:
            rows = [
                ft.Container(
                    padding=ft.Padding.all(6),
                    border_radius=ft.BorderRadius.all(8),
                    border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                    content=ft.Row(
                        controls=[
                            ft.Column(
                                spacing=2,
                                expand=True,
                                controls=[
                                    ft.Text(snapshot.created_at or snapshot.name, size=12,
                                            weight=ft.FontWeight.W_600),
                                    _caption(
                                        f"{snapshot.widget_count} Module · "
                                        f"{snapshot.integration_count} Konnektoren · "
                                        f"{snapshot.size_bytes // 1024} KB"
                                    ),
                                ],
                            ),
                            ft.IconButton(icon=ft.Icons.RESTORE, tooltip="Wiederherstellen",
                                          on_click=lambda _, n=snapshot.name: restore(n)),
                            ft.IconButton(icon=ft.Icons.DELETE_OUTLINE, tooltip="Löschen",
                                          on_click=lambda _, n=snapshot.name: remove(n)),
                        ]
                    ),
                )
                for snapshot in snapshots
            ]
        else:
            rows = [_caption("Noch keine Version gesichert – jede Änderung im Builder "
                             "legt automatisch einen Stand an.")]

        def snapshot_now(_: Any) -> None:
            self._save(snapshot_reason="manuell gesichert")
            self.page.pop_dialog()
            self._open_history_dialog()

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Versionsverlauf"),
                content=ft.Container(
                    width=440,
                    height=460,
                    content=ft.Column(
                        scroll=ft.ScrollMode.AUTO,
                        spacing=6,
                        controls=[*rows, ft.Divider(), compare_dropdown],
                    ),
                ),
                actions=[
                    ft.Button(content="Vergleichen", icon=ft.Icons.COMPARE_ARROWS,
                              on_click=compare, disabled=not snapshots),
                    ft.OutlinedButton(
                        content="Jetzt sichern",
                        icon=ft.Icons.BOOKMARK_ADD,
                        on_click=snapshot_now,
                    ),
                    ft.TextButton(content="Schließen", on_click=lambda _: self.page.pop_dialog()),
                ],
            )
        )

    def _open_widget_picker(self) -> None:
        async def pick(type_id: str) -> None:
            self.page.pop_dialog()
            self._add_widget(type_id)

        rows: list[ft.Control] = []
        for category, modules in self.registry.categories().items():
            rows.append(ft.Text(category.upper(), size=10, color=ft.Colors.PRIMARY))
            for module in modules:
                rows.append(
                    ft.OutlinedButton(
                        content=module.label,
                        icon=module.icon,
                        expand=True,
                        on_click=lambda _, type_id=module.type_id: pick(type_id),
                    )
                )
        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Modul hinzufügen"),
                content=ft.Container(
                    width=340,
                    height=420,
                    content=ft.Column(scroll=ft.ScrollMode.AUTO, spacing=6, controls=rows),
                ),
                actions=[
                    ft.TextButton(content="Schließen", on_click=lambda _: self.page.pop_dialog())
                ],
            )
        )

    def _canvas(self) -> ft.Control:
        cards: list[ft.Control] = []
        widgets = self.project.widgets

        for index, block in enumerate(widgets):
            module = self.registry.get(block.widget_type)
            if module and module.renderer:
                rendered = module.renderer(block, self.project, self.page)
            else:
                rendered = _caption(f"Unbekannter Modultyp: {block.widget_type}")

            selected = (not self.preview_mode) and block.id == self.selected_block_id

            if self.preview_mode:
                inner = rendered
            else:
                def move(_, idx: int = index, delta: int = -1) -> None:
                    target = idx + delta
                    if 0 <= target < len(self.project.widgets):
                        items = self.project.widgets
                        items[idx], items[target] = items[target], items[idx]
                        self._save()
                        self.render()

                def remove(_, block_id: str = block.id) -> None:
                    self.project.widgets = [w for w in self.project.widgets if w.id != block_id]
                    if self.selected_block_id == block_id:
                        self.selected_block_id = (
                            self.project.widgets[0].id if self.project.widgets else None
                        )
                    self._save()
                    self.render()

                def select(_, block_id: str = block.id) -> None:
                    self.selected_block_id = block_id
                    self.render()

                header = ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.GestureDetector(
                            on_tap=select,
                            content=ft.Text(
                                f"{block.title}  ({block.col_span}/12)",
                                size=11,
                                weight=ft.FontWeight.W_600,
                                color=(
                                    ft.Colors.PRIMARY
                                    if selected
                                    else ft.Colors.ON_SURFACE_VARIANT
                                ),
                            ),
                        ),
                        ft.Row(
                            spacing=0,
                            controls=[
                                ft.IconButton(
                                    icon=ft.Icons.ARROW_UPWARD,
                                    icon_size=16,
                                    tooltip="Nach oben",
                                    disabled=index == 0,
                                    on_click=lambda e, i=index: move(e, i, -1),
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.ARROW_DOWNWARD,
                                    icon_size=16,
                                    tooltip="Nach unten",
                                    disabled=index == len(widgets) - 1,
                                    on_click=lambda e, i=index: move(e, i, 1),
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.TUNE,
                                    icon_size=16,
                                    tooltip="Eigenschaften",
                                    on_click=lambda e, b=block.id: self._edit_block(b),
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.DELETE_OUTLINE,
                                    icon_size=16,
                                    tooltip="Entfernen",
                                    on_click=remove,
                                ),
                            ],
                        ),
                    ],
                )
                inner = ft.Column(
                    spacing=6,
                    controls=[header, ft.Divider(height=1), rendered],
                )

            col_spec: Any = {"xs": 12} if (self.compact or self.viewport == "mobile") else {"xs": 12, "md": block.col_span}
            cards.append(
                ft.Container(
                    col=col_spec,
                    padding=ft.Padding.all(12),
                    border_radius=ft.BorderRadius.all(12),
                    border=ft.Border.all(
                        2 if selected else 1,
                        ft.Colors.PRIMARY if selected else ft.Colors.OUTLINE_VARIANT,
                    ),
                    on_click=None if self.preview_mode else (lambda e, b=block.id: self._select(b)),
                    content=inner,
                )
            )

        grid = (
            ft.ResponsiveRow(spacing=10, run_spacing=10, controls=cards)
            if cards
            else ft.Container(
                padding=ft.Padding.all(28),
                alignment=ft.Alignment.CENTER,
                content=_caption("Noch keine Module. Füge links oder über + ein Modul hinzu."),
            )
        )

        width = None if self.compact else VIEWPORTS.get(self.viewport)
        canvas_box = ft.Container(
            width=width,
            padding=ft.Padding.all(12),
            border_radius=ft.BorderRadius.all(14),
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            content=ft.Column(scroll=ft.ScrollMode.AUTO, controls=[grid]),
        )
        return ft.Container(
            expand=True,
            alignment=ft.Alignment.TOP_CENTER if width else None,
            content=canvas_box,
        )

    def _select(self, block_id: str) -> None:
        self.selected_block_id = block_id
        self.render()

    def _edit_block(self, block_id: str) -> None:
        self.selected_block_id = block_id
        if self.compact:
            self._open_inspector_dialog()
        else:
            self.render()

    def _open_inspector_dialog(self) -> None:
        block = self.selected_block()
        if not block:
            self.notify("Wähle zuerst ein Modul auf dem Canvas aus.")
            return
        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Eigenschaften"),
                content=ft.Container(width=360, content=self._inspector(block)),
                actions=[ft.TextButton(content="Schließen", on_click=lambda _: self.page.pop_dialog())],
            )
        )

    def _inspector(self, block: WidgetBlock | None = None) -> ft.Control:
        block = block or self.selected_block()
        if not block:
            return ft.Container(
                padding=ft.Padding.all(12),
                border_radius=ft.BorderRadius.all(12),
                border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                content=_caption("Kein Modul ausgewählt."),
            )

        module = self.registry.get(block.widget_type)
        title_field = ft.TextField(label="Modultitel", value=block.title, dense=True)
        span_field = ft.Dropdown(
            label="Breite (12er-Raster)",
            value=str(block.col_span),
            options=[
                ft.dropdown.Option(key="4", text="Drittel (4/12)"),
                ft.dropdown.Option(key="6", text="Halb (6/12)"),
                ft.dropdown.Option(key="12", text="Volle Breite (12/12)"),
            ],
        )

        inputs: dict[str, ft.Control] = {}
        fields: list[ft.Control] = [title_field, span_field]

        if module:
            for key, label, field_type in module.prop_schema:
                current = str(block.props.get(key, ""))
                if field_type == "multiline":
                    control: ft.Control = ft.TextField(
                        label=label,
                        value=current,
                        multiline=True,
                        min_lines=3,
                        max_lines=6,
                        dense=True,
                    )
                elif field_type == "integration":
                    options = [ft.dropdown.Option(key="", text="— Keine —")] + [
                        ft.dropdown.Option(key=i.id, text=f"{i.name} ({i.method})")
                        for i in self.project.integrations
                    ]
                    control = ft.Dropdown(label=label, value=current, options=options)
                else:
                    control = ft.TextField(label=label, value=current, dense=True)
                inputs[key] = control
                fields.append(control)

        def apply(_: Any) -> None:
            block.title = sanitize_text(title_field.value or "", fallback=block.title)
            try:
                block.col_span = int(span_field.value or "6")
            except ValueError:
                block.col_span = 6
            for key, control in inputs.items():
                value = getattr(control, "value", "")
                block.props[key] = "" if value is None else str(value)
            self._save()
            self.notify("Modul aktualisiert.")
            self.render()

        fields.append(
            ft.Button(content="Übernehmen", icon=ft.Icons.CHECK, on_click=apply, expand=True)
        )

        return ft.Container(
            padding=ft.Padding.all(10),
            border_radius=ft.BorderRadius.all(12),
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            content=ft.Column(scroll=ft.ScrollMode.AUTO, spacing=8, controls=fields),
        )

    # ==================================================================
    # Ansicht: APIs / Integrationen
    # ==================================================================
    def _view_integrations(self) -> ft.Control:
        presets = get_connector_presets()

        def add_connector(kind: str) -> None:
            config = IntegrationConfig(
                id=f"int_{len(self.project.integrations)}_{abs(hash(kind)) % 9999:04d}",
                name="Neue REST-API" if kind == "rest_api" else "Neuer Webhook",
                kind=kind,
                method="GET" if kind == "rest_api" else "POST",
                url=(
                    "https://api.github.com/repos/flet-dev/flet"
                    if kind == "rest_api"
                    else "https://httpbin.org/post"
                ),
                headers=(
                    {"Accept": "application/json"}
                    if kind == "rest_api"
                    else {"Content-Type": "application/json"}
                ),
                body_template="" if kind == "rest_api" else '{"event": "ping"}',
                response_path="stargazers_count" if kind == "rest_api" else "url",
            )
            self.project.integrations.append(config)
            self.selected_integration_id = config.id
            self._save()
            self.render()

        def add_preset(preset_id: str) -> None:
            template = presets.get(preset_id)
            if not template:
                return
            clone = IntegrationConfig.from_dict(template.to_dict())
            if self.project.get_integration(clone.id):
                clone.id = f"{clone.id}_{len(self.project.integrations)}"
            self.project.integrations.append(clone)
            self.selected_integration_id = clone.id
            self._save()
            self.notify(f"Vorlage '{clone.name}' hinzugefügt.")
            self.render()

        list_controls: list[ft.Control] = [
            ft.Text("Konnektoren", weight=ft.FontWeight.BOLD, size=13),
            ft.Row(
                spacing=6,
                wrap=True,
                controls=[
                    ft.Button(content="+ REST", on_click=lambda _: add_connector("rest_api")),
                    ft.OutlinedButton(content="+ Webhook", on_click=lambda _: add_connector("webhook")),
                ],
            ),
            ft.Divider(height=1),
            ft.Text("Live-API-Vorlagen", weight=ft.FontWeight.W_600, size=12),
        ]
        for preset_id, preset in presets.items():
            list_controls.append(
                ft.OutlinedButton(
                    content=preset.name,
                    expand=True,
                    on_click=lambda _, pid=preset_id: add_preset(pid),
                )
            )
        list_controls.append(ft.Divider(height=1))

        for config in self.project.integrations:
            selected = config.id == self.selected_integration_id

            def pick(_, cid: str = config.id) -> None:
                self.selected_integration_id = cid
                self.render()

            list_controls.append(
                ft.Container(
                    padding=ft.Padding.all(8),
                    border_radius=ft.BorderRadius.all(8),
                    border=ft.Border.all(
                        2 if selected else 1,
                        ft.Colors.PRIMARY if selected else ft.Colors.OUTLINE_VARIANT,
                    ),
                    on_click=pick,
                    content=ft.Column(
                        spacing=1,
                        controls=[
                            ft.Text(config.name, weight=ft.FontWeight.W_600, size=12),
                            _caption(f"{config.kind} • {config.method}"),
                        ],
                    ),
                )
            )

        editor = self._integration_editor()

        if self.compact:
            body: ft.Control = ft.Column(
                expand=True,
                scroll=ft.ScrollMode.AUTO,
                spacing=12,
                controls=[
                    _panel(ft.Column(spacing=6, controls=list_controls)),
                    _panel(editor),
                ],
            )
        else:
            body = ft.Row(
                expand=True,
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Container(width=290, content=_panel(ft.Column(
                        scroll=ft.ScrollMode.AUTO, spacing=6, controls=list_controls
                    ))),
                    ft.Container(expand=True, content=_panel(editor)),
                ],
            )
        return body

    def _integration_editor(self) -> ft.Control:
        config = self.selected_integration()
        if not config:
            return ft.Column(
                spacing=8,
                controls=[
                    ft.Text("Konnektor konfigurieren", size=16, weight=ft.FontWeight.BOLD),
                    _caption("Lege links einen Konnektor an oder wähle eine Live-API-Vorlage."),
                ],
            )

        name_field = ft.TextField(label="Name", value=config.name, dense=True)
        kind_field = ft.Dropdown(
            label="Typ",
            value=config.kind,
            options=[
                ft.dropdown.Option(key="rest_api", text="REST-API (Datenquelle)"),
                ft.dropdown.Option(key="webhook", text="Webhook (Aktion)"),
            ],
        )
        method_field = ft.Dropdown(
            label="Methode",
            value=config.method,
            options=[
                ft.dropdown.Option(key=m, text=m)
                for m in ("GET", "POST", "PUT", "PATCH", "DELETE")
            ],
        )
        url_field = ft.TextField(label="URL", value=config.url, dense=True)
        headers_field = ft.TextField(
            label='Header (JSON, z. B. {"Authorization": "Bearer {{ENV:MY_TOKEN}}"})',
            value=json.dumps(config.headers, indent=2, ensure_ascii=False),
            multiline=True,
            min_lines=3,
            max_lines=5,
            dense=True,
        )
        body_field = ft.TextField(
            label="Body (POST/PUT/PATCH)",
            value=config.body_template,
            multiline=True,
            min_lines=2,
            max_lines=4,
            dense=True,
        )
        path_field = ft.TextField(
            label="JSON-Pfad (Punkt-Notation, z. B. current.temperature_2m)",
            value=config.response_path,
            dense=True,
        )
        output = ft.TextField(
            label="Live-Testergebnis",
            value=self.last_test_output,
            read_only=True,
            multiline=True,
            min_lines=4,
            max_lines=8,
        )

        def apply_form() -> bool:
            try:
                headers = json.loads(headers_field.value or "{}")
                if not isinstance(headers, dict):
                    raise ValueError("Header müssen ein JSON-Objekt sein.")
            except ValueError as exc:
                self.notify(f"Ungültiges Header-JSON: {exc}")
                return False
            config.name = sanitize_text(name_field.value or "", fallback=config.name)
            config.kind = kind_field.value or "rest_api"
            config.method = (method_field.value or "GET").upper()
            config.url = (url_field.value or "").strip()
            config.headers = {str(k): str(v) for k, v in headers.items()}
            config.body_template = body_field.value or ""
            config.response_path = (path_field.value or "").strip()
            self._save()
            return True

        def save(_: Any) -> None:
            if apply_form():
                self.notify("Konnektor gespeichert.")
                self.render()

        async def test(_: Any) -> None:
            if not apply_form():
                return
            missing = missing_env_vars(config)
            if missing:
                output.value = f"Fehlende Umgebungsvariablen: {', '.join(missing)}"
                self.last_test_output = output.value
                return
            output.value = "Sende Anfrage ..."
            yield
            result = await execute_integration(config)
            if result.ok:
                text = (
                    f"HTTP {result.status_code}\n"
                    f"Wert ({config.response_path or 'Rohdaten'}): {result.extracted_value}\n"
                    f"--- Vorschau ---\n{result.raw_preview[:800]}"
                )
            else:
                text = f"Fehler: {result.error}\n{result.raw_preview[:500]}"
            self.last_test_output = text
            output.value = text

        def delete(_: Any) -> None:
            self.project.integrations = [
                item for item in self.project.integrations if item.id != config.id
            ]
            self.selected_integration_id = (
                self.project.integrations[0].id if self.project.integrations else None
            )
            self._save()
            self.notify("Konnektor gelöscht.")
            self.render()

        private_ok = allow_private_networks()
        return ft.Column(
            spacing=8,
            controls=[
                ft.Text("Konnektor konfigurieren & testen", size=16, weight=ft.FontWeight.BOLD),
                _caption(
                    "Secrets ausschließlich über {{ENV:NAME}} aus .env referenzieren. "
                    f"Private Netze: {'erlaubt' if private_ok else 'blockiert (SSRF-Schutz)'}."
                ),
                name_field,
                ft.Row(
                    spacing=8,
                    controls=[
                        ft.Container(expand=True, content=kind_field),
                        ft.Container(expand=True, content=method_field),
                    ],
                ),
                url_field,
                headers_field,
                body_field,
                path_field,
                ft.Row(
                    spacing=8,
                    wrap=True,
                    controls=[
                        ft.Button(content="Speichern", icon=ft.Icons.SAVE, on_click=save),
                        ft.OutlinedButton(content="Live testen", icon=ft.Icons.PLAY_ARROW, on_click=test),
                        ft.TextButton(content="Löschen", on_click=delete),
                    ],
                ),
                output,
            ],
        )

    # ==================================================================
    # Ansicht: Export & PWA
    # ==================================================================
    def _view_export(self) -> ft.Control:
        project = self.project
        app_name = ft.TextField(label="App-Name", value=project.pwa.app_name, dense=True)
        short_name = ft.TextField(label="Kurzname (Homescreen)", value=project.pwa.short_name, dense=True)
        theme_color = ft.TextField(label="Theme-Farbe (#RRGGBB)", value=project.pwa.theme_color, dense=True)
        bg_color = ft.TextField(label="Hintergrundfarbe", value=project.pwa.background_color, dense=True)
        description = ft.TextField(label="Beschreibung", value=project.pwa.description, dense=True)
        seed = ft.Dropdown(
            label="Akzentfarbe",
            value=project.seed_color,
            options=[ft.dropdown.Option(key=c, text=c) for c in SEED_COLORS],
        )

        def save_pwa(_: Any) -> None:
            project.pwa.app_name = sanitize_text(app_name.value or "", fallback=project.name)
            project.pwa.short_name = sanitize_text(short_name.value or "", fallback="FletApp")[:12]
            project.pwa.theme_color = (theme_color.value or "#1E293B").strip()
            project.pwa.background_color = (bg_color.value or "#0F172A").strip()
            project.pwa.description = sanitize_text(
                description.value or "", fallback="", max_length=200
            )
            project.seed_color = seed.value or "blue"
            self.page.theme = ft.Theme(color_scheme_seed=project.seed_color)
            self._save(notify=True)
            self.render()

        def write_bundle(_: Any) -> None:
            try:
                target = export_project_bundle(project, self.export_dir)
            except OSError as exc:
                self.notify(f"Export fehlgeschlagen: {exc}")
                return
            self.last_build_message = f"Export nach: {target}"
            self.notify(f"Projekt exportiert nach {target}")

        def write_workspace(_: Any) -> None:
            try:
                result = export_workspace(project, self.export_dir, overwrite=True)
            except (OSError, ValueError) as exc:
                self.notify(f"Archiv-Export fehlgeschlagen: {exc}")
                return
            note = f"Archiv: {result.path} · {result.file_count} Dateien"
            if result.missing_secrets:
                note += f" · offene Secrets: {', '.join(result.missing_secrets)}"
            self.last_build_message = note
            self.notify(f"Projektarchiv geschrieben nach {result.path}")
            self.render()

        def preview_workspace(_: Any) -> None:
            try:
                files = workspace_files(project)
            except ValueError as exc:
                self.notify(f"Vorschau nicht möglich: {exc}")
                return
            listing = "\n".join(
                f"{name:<16} {len(content.splitlines()):>4} Zeilen"
                for name, content in sorted(files.items())
            )
            self.page.show_dialog(
                ft.AlertDialog(
                    title=ft.Text("Projektarchiv (Vorschau)"),
                    content=ft.Container(
                        width=420,
                        content=ft.Text(listing, font_family="monospace", size=12, selectable=True),
                    ),
                    actions=[ft.TextButton(content="Schließen",
                                           on_click=lambda _: self.page.pop_dialog())],
                )
            )

        total_widgets = len(project.widgets)
        total_integrations = len(project.integrations)
        secrets_needed = sorted(
            {
                name
                for config in project.integrations
                for text in (config.url, config.body_template, *config.headers.values())
                for name in env_placeholder_names(text or "")
            }
        )

        if self.export_kind == "python":
            preview = generate_flet_app_code(project)
            filename = "main.py"
        elif self.export_kind == "pyproject":
            preview = generate_pyproject_toml(project)
            filename = "pyproject.toml"
        else:
            preview = self.storage.export_json(project)
            filename = "blueprint.json"

        async def copy(_: Any) -> None:
            await ft.Clipboard().set(preview)
            self.notify(f"{filename} in die Zwischenablage kopiert.")

        def switch(kind: str) -> None:
            self.export_kind = kind
            self.render()

        tabs = ft.Row(
            spacing=6,
            wrap=True,
            controls=[
                ft.Button(content="main.py", on_click=lambda _: switch("python"))
                if self.export_kind == "python"
                else ft.OutlinedButton(content="main.py", on_click=lambda _: switch("python")),
                ft.Button(content="pyproject.toml", on_click=lambda _: switch("pyproject"))
                if self.export_kind == "pyproject"
                else ft.OutlinedButton(
                    content="pyproject.toml", on_click=lambda _: switch("pyproject")
                ),
                ft.Button(content="blueprint.json", on_click=lambda _: switch("json"))
                if self.export_kind == "json"
                else ft.OutlinedButton(content="blueprint.json", on_click=lambda _: switch("json")),
            ],
        )

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            controls=[
                ft.Text("Export & PWA-Konfiguration", size=20, weight=ft.FontWeight.BOLD),
                _panel(
                    ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("PWA- & Design-Einstellungen", weight=ft.FontWeight.BOLD, size=13),
                            app_name,
                            ft.Row(
                                spacing=8,
                                controls=[
                                    ft.Container(expand=True, content=short_name),
                                    ft.Container(expand=True, content=theme_color),
                                ],
                            ),
                            ft.Row(
                                spacing=8,
                                controls=[
                                    ft.Container(expand=True, content=bg_color),
                                    ft.Container(expand=True, content=seed),
                                ],
                            ),
                            description,
                            ft.Row(
                                spacing=8,
                                wrap=True,
                                controls=[
                                    ft.Button(content="Speichern", icon=ft.Icons.SAVE, on_click=save_pwa),
                                    ft.OutlinedButton(
                                        content="Nur main.py + pyproject",
                                        icon=ft.Icons.FOLDER_ZIP,
                                        on_click=write_bundle,
                                    ),
                                ],
                            ),
                        ],
                    )
                ),
                _panel(
                    ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("Vollständiges Projektarchiv", weight=ft.FontWeight.BOLD, size=13),
                            _caption(
                                "Startbares Projekt zum Weiterarbeiten: main.py, pyproject.toml, "
                                "blueprint.json, README.md, .env.example und .gitignore – direkt "
                                "versionierbar oder als eigenes Repository nutzbar."
                            ),
                            ft.Row(
                                spacing=10,
                                wrap=True,
                                controls=[
                                    _caption(f"Module: {total_widgets}"),
                                    _caption(f"Konnektoren: {total_integrations}"),
                                    _caption(f"Versionen: {len(self.snapshots.list(project.id))}"),
                                    _caption(
                                        "Secrets: "
                                        + (", ".join(secrets_needed) if secrets_needed else "keine")
                                    ),
                                ],
                            ),
                            ft.Row(
                                spacing=8,
                                wrap=True,
                                controls=[
                                    ft.Button(
                                        content="Archiv schreiben",
                                        icon=ft.Icons.INVENTORY_2,
                                        on_click=write_workspace,
                                    ),
                                    ft.OutlinedButton(
                                        content="Inhalt anzeigen",
                                        icon=ft.Icons.VISIBILITY_OUTLINED,
                                        on_click=preview_workspace,
                                    ),
                                ],
                            ),
                        ],
                    )
                ),
                _panel(
                    ft.Column(
                        spacing=6,
                        controls=[
                            ft.Text("Android-APK (arm64-v8a)", weight=ft.FontWeight.BOLD, size=13),
                            _caption(
                                "Im Archiv steckt ein vollständiges Flet-Projekt. Baue die APK lokal mit "
                                "`flet build apk --arch arm64-v8a` – oder nutze den mitgelieferten "
                                "GitHub-Actions-Workflow (.github/workflows/build-android-apk.yml)."
                            ),
                            ft.Text(
                                "cd <archiv> && flet build apk --arch arm64-v8a",
                                size=11,
                                font_family="monospace",
                                selectable=True,
                            ),
                        ],
                    )
                ),
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    wrap=True,
                    controls=[
                        tabs,
                        ft.OutlinedButton(content="Kopieren", icon=ft.Icons.COPY, on_click=copy),
                    ],
                ),
                ft.TextField(
                    value=preview,
                    read_only=True,
                    multiline=True,
                    min_lines=14,
                    max_lines=22,
                    text_style=ft.TextStyle(font_family="monospace", size=11),
                ),
                _caption(self.last_build_message) if self.last_build_message else ft.Container(),
            ],
        )

    # ==================================================================
    # Ansicht: Auth & Plugins
    # ==================================================================
    def _view_auth(self) -> ft.Control:
        status = get_oauth_status()

        async def login_github(_: Any) -> None:
            provider = build_github_provider()
            if not provider:
                self.notify("Bitte GITHUB_CLIENT_ID und GITHUB_CLIENT_SECRET in .env setzen.")
                return
            self.page.login(provider)

        async def login_generic(_: Any) -> None:
            provider = build_generic_oauth_provider()
            if not provider:
                self.notify("Bitte GENERIC_OAUTH_* Variablen in .env setzen.")
                return
            self.page.login(provider)

        def logout(_: Any) -> None:
            self.page.logout()

        modules = self.registry.list_widgets()
        plugin_rows: list[ft.Control] = [
            ft.Row(
                spacing=6,
                wrap=True,
                controls=[
                    ft.Text(module.label, size=12, weight=ft.FontWeight.W_600),
                    _caption(f"({module.type_id} • {module.category})"),
                ],
            )
            for module in modules
        ]

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            controls=[
                ft.Text("OAuth2 & Plugin-System", size=20, weight=ft.FontWeight.BOLD),
                _panel(
                    ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("OAuth2-Anbindung", weight=ft.FontWeight.BOLD, size=13),
                            ft.Text(f"Status: {describe_auth(self.page)}"),
                            _caption(
                                f"Callback-URL: {status.redirect_url}\n"
                                f"GitHub konfiguriert: {'ja' if status.github_configured else 'nein (.env)'}"
                                f" • Generisch: {'ja' if status.generic_configured else 'nein (.env)'}"
                            ),
                            ft.Row(
                                spacing=8,
                                wrap=True,
                                controls=[
                                    ft.Button(
                                        content="Mit GitHub anmelden",
                                        icon=ft.Icons.LOGIN,
                                        disabled=not status.github_configured,
                                        on_click=login_github,
                                    ),
                                    ft.OutlinedButton(
                                        content="Generisches OAuth2",
                                        icon=ft.Icons.SECURITY,
                                        disabled=not status.generic_configured,
                                        on_click=login_generic,
                                    ),
                                    ft.TextButton(content="Abmelden", on_click=logout),
                                ],
                            ),
                        ],
                    )
                ),
                _panel(
                    ft.Column(
                        spacing=6,
                        controls=[
                            ft.Text(
                                f"Registrierte Widget-Module ({len(modules)})",
                                weight=ft.FontWeight.BOLD,
                                size=13,
                            ),
                            _caption(
                                "Eigene Plugins: "
                                + (
                                    ", ".join(self.loaded_plugins)
                                    if self.loaded_plugins
                                    else "keine Datei in plugins_custom/ geladen"
                                )
                            ),
                            *plugin_rows,
                            *([_caption(f"Plugin-Fehler: {e}") for e in self.registry.load_errors]),
                        ],
                    )
                ),
                _panel(
                    ft.Column(
                        spacing=6,
                        controls=[
                            ft.Text("Über FletForge Studio", weight=ft.FontWeight.BOLD, size=13),
                            _caption(
                                "Flet 1.1.4 • MIT-Lizenz • keine Telemetrie • keine Cloud-Pflicht. "
                                "Alle Daten bleiben lokal im Projekt- oder App-Verzeichnis."
                            ),
                            ft.Row(
                                spacing=8,
                                wrap=True,
                                controls=[
                                    ft.OutlinedButton(
                                        content="flet-dev/flet",
                                        icon=ft.Icons.OPEN_IN_NEW,
                                        url="https://github.com/flet-dev/flet",
                                    ),
                                    ft.OutlinedButton(
                                        content="Flet-Dokumentation",
                                        icon=ft.Icons.MENU_BOOK,
                                        url="https://flet.dev/docs",
                                    ),
                                ],
                            ),
                        ],
                    )
                ),
            ],
        )
