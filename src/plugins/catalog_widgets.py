from __future__ import annotations

import os

import flet as ft

from core.models import Project, WidgetBlock
from integrations.awesome_loader import AwesomeItem, fetch_awesome_list, filter_items
from integrations.catalog import (
    AWESOME_REPOS,
    PLATFORM_CATALOG,
    PLATFORM_CATEGORIES,
    awesome_repo_choices,
)
from plugins.registry import PluginRegistry, WidgetModule

ROW_PADDING = ft.Padding.symmetric(horizontal=10, vertical=8)
BADGE_PADDING = ft.Padding.symmetric(horizontal=6, vertical=2)


def _row_container(content: ft.Control) -> ft.Container:
    return ft.Container(
        padding=ROW_PADDING,
        border_radius=ft.BorderRadius.all(8),
        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
        content=content,
    )


def _render_awesome_browser(block: WidgetBlock, project: Project, page: ft.Page) -> ft.Control:
    choices = awesome_repo_choices()
    valid_repos = {repo for repo, _ in choices}
    default_repo = str(block.props.get("repo", choices[0][0]))
    if default_repo not in valid_repos:
        default_repo = choices[0][0]
    try:
        max_rows = max(3, min(100, int(block.props.get("max_rows", 20))))
    except (TypeError, ValueError):
        max_rows = 20

    loaded: list[AwesomeItem] = []

    repo_dropdown = ft.Dropdown(
        label="Awesome-Liste (GitHub)",
        value=default_repo,
        options=[ft.dropdown.Option(key=repo, text=text) for repo, text in choices],
        expand=True,
    )
    search_field = ft.TextField(
        label="Einträge filtern",
        hint_text="z. B. editor, security, android, backup ...",
        dense=True,
        expand=True,
    )
    status = ft.Text(
        "Wähle eine Liste und tippe auf 'Live laden'.",
        size=12,
        color=ft.Colors.ON_SURFACE_VARIANT,
    )
    results = ft.Column(spacing=6, scroll=ft.ScrollMode.AUTO, height=300)

    def render_results() -> None:
        results.controls.clear()
        filtered = filter_items(loaded, search_field.value or "", limit=max_rows)
        for item in filtered:
            results.controls.append(
                _row_container(
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Column(
                                spacing=2,
                                expand=True,
                                controls=[
                                    ft.Text(
                                        f"{item.name}  •  {item.section}",
                                        weight=ft.FontWeight.W_600,
                                        size=13,
                                    ),
                                    ft.Text(
                                        item.description or item.url,
                                        size=11,
                                        color=ft.Colors.ON_SURFACE_VARIANT,
                                        max_lines=2,
                                    ),
                                ],
                            ),
                            ft.IconButton(
                                icon=ft.Icons.OPEN_IN_NEW,
                                tooltip="Im Browser öffnen",
                                url=item.url,
                            ),
                        ],
                    )
                )
            )
        if not results.controls:
            results.controls.append(
                ft.Text(
                    "Keine Einträge geladen oder kein Treffer für den Filter.",
                    size=12,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                )
            )

    async def load_click(_: ft.Event[ft.Button]) -> None:
        nonlocal loaded
        chosen = repo_dropdown.value or default_repo
        status.value = f"Lade {chosen} von GitHub ..."
        yield
        result = await fetch_awesome_list(chosen, github_token=os.getenv("GITHUB_TOKEN"))
        if not result.ok:
            status.value = result.error
            render_results()
            return
        loaded = result.items
        cache_note = "Cache" if result.from_cache else "live"
        status.value = f"{len(loaded)} Einträge aus {result.repo} geladen ({cache_note})."
        render_results()

    search_field.on_change = lambda _: render_results()
    render_results()

    return ft.Column(
        spacing=10,
        controls=[
            ft.Text(block.title, weight=ft.FontWeight.BOLD, size=15),
            ft.Row(
                spacing=8,
                controls=[
                    repo_dropdown,
                    ft.Button(content="Live laden", icon=ft.Icons.CLOUD_DOWNLOAD, on_click=load_click),
                ],
            ),
            search_field,
            status,
            results,
        ],
    )


def _render_resource_directory(block: WidgetBlock, project: Project, page: ft.Page) -> ft.Control:
    initial = str(block.props.get("default_category", "Alle"))
    category_options = ["Alle", *PLATFORM_CATEGORIES]
    if initial not in category_options:
        initial = "Alle"

    category_dropdown = ft.Dropdown(
        label="Kategorie",
        value=initial,
        options=[ft.dropdown.Option(key=c, text=c) for c in category_options],
        width=210,
    )
    mode_dropdown = ft.Dropdown(
        label="Integrationstyp",
        value="Alle",
        options=[
            ft.dropdown.Option(key="Alle", text="Alle"),
            ft.dropdown.Option(key="live_api", text="Live-API verfügbar"),
            ft.dropdown.Option(key="catalog_only", text="Nur Katalog / Web"),
        ],
        width=200,
    )
    search_field = ft.TextField(
        label="Plattform suchen", hint_text="z. B. PyPI, F-Droid, GitHub ...", dense=True, expand=True
    )
    listing = ft.Column(spacing=6, scroll=ft.ScrollMode.AUTO, height=320)

    def refresh(_: object = None) -> None:
        category = category_dropdown.value or "Alle"
        mode = mode_dropdown.value or "Alle"
        needle = (search_field.value or "").strip().lower()
        listing.controls.clear()
        for entry in PLATFORM_CATALOG:
            if category != "Alle" and entry.category != category:
                continue
            if mode != "Alle" and entry.mode != mode:
                continue
            if needle and needle not in entry.name.lower() and needle not in entry.description.lower():
                continue
            live = entry.mode == "live_api"
            listing.controls.append(
                _row_container(
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Column(
                                spacing=2,
                                expand=True,
                                controls=[
                                    ft.Row(
                                        spacing=8,
                                        wrap=True,
                                        controls=[
                                            ft.Text(entry.name, weight=ft.FontWeight.W_600),
                                            ft.Container(
                                                padding=BADGE_PADDING,
                                                border_radius=ft.BorderRadius.all(6),
                                                bgcolor=(
                                                    ft.Colors.PRIMARY_CONTAINER
                                                    if live
                                                    else ft.Colors.SURFACE_CONTAINER_HIGHEST
                                                ),
                                                content=ft.Text(
                                                    "Live-API" if live else "Katalog",
                                                    size=10,
                                                    weight=ft.FontWeight.W_600,
                                                ),
                                            ),
                                            ft.Text(
                                                entry.category,
                                                size=11,
                                                color=ft.Colors.ON_SURFACE_VARIANT,
                                            ),
                                        ],
                                    ),
                                    ft.Text(
                                        entry.description,
                                        size=11,
                                        color=ft.Colors.ON_SURFACE_VARIANT,
                                    ),
                                ],
                            ),
                            ft.IconButton(
                                icon=ft.Icons.OPEN_IN_NEW,
                                tooltip=f"{entry.name} öffnen",
                                url=entry.url,
                            ),
                        ],
                    )
                )
            )
        if not listing.controls:
            listing.controls.append(
                ft.Text("Keine passenden Plattformen gefunden.", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
            )

    category_dropdown.on_select = refresh
    mode_dropdown.on_select = refresh
    search_field.on_change = refresh
    refresh()

    return ft.Column(
        spacing=10,
        controls=[
            ft.Text(block.title, weight=ft.FontWeight.BOLD, size=15),
            ft.Row(wrap=True, spacing=8, controls=[category_dropdown, mode_dropdown, search_field]),
            listing,
        ],
    )


def register_catalog_widgets(target: PluginRegistry) -> None:
    target.register_widget(
        WidgetModule(
            type_id="awesome_list_browser",
            label="Awesome-Listen Browser",
            category="Integration",
            icon=ft.Icons.AUTO_AWESOME,
            default_span=12,
            default_props={"repo": AWESOME_REPOS[0].repo, "max_rows": 25},
            prop_schema=[
                ("repo", "Standard-Repo (owner/repo)", "text"),
                ("max_rows", "Max. angezeigte Einträge", "number"),
            ],
            renderer=_render_awesome_browser,
        )
    )
    target.register_widget(
        WidgetModule(
            type_id="resource_directory",
            label="Plattform-Katalog",
            category="Dashboard",
            icon=ft.Icons.MENU_BOOK,
            default_span=12,
            default_props={"default_category": "Alle"},
            prop_schema=[("default_category", "Start-Kategorie", "text")],
            renderer=_render_resource_directory,
        )
    )
