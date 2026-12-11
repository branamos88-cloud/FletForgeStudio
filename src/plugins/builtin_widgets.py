from __future__ import annotations

import flet as ft

from core.models import Project, WidgetBlock
from integrations.engine import execute_integration, missing_env_vars
from plugins.registry import PluginRegistry, WidgetModule

CARD_PADDING = ft.Padding.all(6)


def _label(text: str) -> ft.Text:
    return ft.Text(text, size=12, color=ft.Colors.ON_SURFACE_VARIANT)


def _render_heading(block: WidgetBlock, project: Project, page: ft.Page) -> ft.Control:
    return ft.Column(
        spacing=4,
        controls=[
            ft.Text(
                str(block.props.get("text", block.title)),
                size=22,
                weight=ft.FontWeight.BOLD,
            ),
            ft.Text(
                str(block.props.get("subtitle", "")),
                size=13,
                color=ft.Colors.ON_SURFACE_VARIANT,
            ),
        ],
    )


def _render_kpi_card(block: WidgetBlock, project: Project, page: ft.Page) -> ft.Control:
    value = str(block.props.get("value", "0"))
    unit = str(block.props.get("unit", ""))
    delta = str(block.props.get("delta", ""))
    controls: list[ft.Control] = [
        _label(block.title),
        ft.Text(f"{value} {unit}".strip(), size=28, weight=ft.FontWeight.BOLD),
    ]
    if delta:
        controls.append(ft.Text(delta, size=12, color=ft.Colors.PRIMARY))
    return ft.Column(spacing=6, controls=controls)


def _render_progress_bar(block: WidgetBlock, project: Project, page: ft.Page) -> ft.Control:
    try:
        percent = max(0, min(100, int(float(block.props.get("percent", 50)))))
    except (TypeError, ValueError):
        percent = 50
    return ft.Column(
        spacing=8,
        controls=[
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Text(block.title, weight=ft.FontWeight.W_600),
                    ft.Text(f"{percent} %", weight=ft.FontWeight.BOLD),
                ],
            ),
            ft.ProgressBar(value=percent / 100.0, bar_height=8),
            ft.Text(
                str(block.props.get("caption", "")),
                size=12,
                color=ft.Colors.ON_SURFACE_VARIANT,
            ),
        ],
    )


def _render_action_button(block: WidgetBlock, project: Project, page: ft.Page) -> ft.Control:
    label = str(block.props.get("label", "Ausführen"))
    integration_id = str(block.props.get("integration_id", ""))
    status = ft.Text("Bereit", size=11, color=ft.Colors.ON_SURFACE_VARIANT)

    async def handle_click(_: ft.Event[ft.Button]) -> None:
        if not integration_id:
            message = str(block.props.get("message", "Aktion ausgeführt!"))
            status.value = message
            page.show_dialog(ft.SnackBar(ft.Text(message)))
            return
        config = project.get_integration(integration_id)
        if not config:
            status.value = "Konnektor nicht gefunden"
            page.show_dialog(ft.SnackBar(ft.Text("Zugewiesener Konnektor existiert nicht mehr.")))
            return
        missing = missing_env_vars(config)
        if missing:
            status.value = f"Fehlende Secrets: {', '.join(missing)}"
            page.show_dialog(
                ft.SnackBar(ft.Text(f"Fehlende .env-Variablen: {', '.join(missing)}"))
            )
            return
        status.value = "Sende Anfrage..."
        yield
        result = await execute_integration(config)
        if result.ok:
            status.value = f"OK ({result.status_code})"
            page.show_dialog(
                ft.SnackBar(ft.Text(f"Erfolg: {result.extracted_value[:120]}"))
            )
        else:
            status.value = result.error[:120]
            page.show_dialog(ft.SnackBar(ft.Text(result.error[:200])))

    return ft.Column(
        spacing=8,
        controls=[
            ft.Text(block.title, weight=ft.FontWeight.W_600),
            ft.Button(content=label, icon=ft.Icons.BOLT, on_click=handle_click),
            status,
        ],
    )


def _render_text_input(block: WidgetBlock, project: Project, page: ft.Page) -> ft.Control:
    return ft.Column(
        spacing=6,
        controls=[
            ft.Text(block.title, weight=ft.FontWeight.W_600),
            ft.TextField(
                label=str(block.props.get("label", "Eingabe")),
                hint_text=str(block.props.get("placeholder", "")),
                dense=True,
            ),
        ],
    )


def _render_data_list(block: WidgetBlock, project: Project, page: ft.Page) -> ft.Control:
    raw = str(block.props.get("items", ""))
    entries = [line.strip() for line in raw.splitlines() if line.strip()]
    rows: list[ft.Control] = [
        ft.Row(
            spacing=8,
            controls=[
                ft.Icon(ft.Icons.CHECK_CIRCLE_OUTLINE, size=16, color=ft.Colors.PRIMARY),
                ft.Text(entry, expand=True, size=13),
            ],
        )
        for entry in entries
    ]
    return ft.Column(
        spacing=6,
        controls=[ft.Text(block.title, weight=ft.FontWeight.W_600)]
        + (rows or [_label("Keine Einträge")]),
    )


def _render_markdown_box(block: WidgetBlock, project: Project, page: ft.Page) -> ft.Control:
    return ft.Column(
        spacing=6,
        controls=[
            ft.Text(block.title, weight=ft.FontWeight.W_600),
            ft.Markdown(
                value=str(block.props.get("markdown", "")),
                extension_set=ft.MarkdownExtensionSet.GITHUB_WEB,
                selectable=True,
            ),
        ],
    )


def _render_api_live_card(block: WidgetBlock, project: Project, page: ft.Page) -> ft.Control:
    integration_id = str(block.props.get("integration_id", ""))
    unit = str(block.props.get("unit", ""))
    fallback = str(block.props.get("fallback_value", "--"))

    value_text = ft.Text(f"{fallback} {unit}".strip(), size=26, weight=ft.FontWeight.BOLD)
    meta = _label("Tippe auf Aktualisieren für Live-Daten")

    async def refresh(_: ft.Event[ft.IconButton]) -> None:
        config = project.get_integration(integration_id)
        if not config:
            meta.value = "Kein Konnektor ausgewählt"
            return
        missing = missing_env_vars(config)
        if missing:
            meta.value = f"Fehlende Secrets: {', '.join(missing)}"
            return
        meta.value = f"Rufe {config.name} ab..."
        yield
        result = await execute_integration(config)
        if result.ok:
            value_text.value = f"{result.extracted_value} {unit}".strip()
            meta.value = f"HTTP {result.status_code} • {config.name}"
        else:
            meta.value = result.error[:160]

    return ft.Column(
        spacing=6,
        controls=[
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    _label(block.title),
                    ft.IconButton(
                        icon=ft.Icons.REFRESH,
                        tooltip="Live-Daten abrufen",
                        on_click=refresh,
                    ),
                ],
            ),
            value_text,
            meta,
        ],
    )


def _render_divider(block: WidgetBlock, project: Project, page: ft.Page) -> ft.Control:
    return ft.Column(
        spacing=4,
        controls=[_label(block.title), ft.Divider(height=1)],
    )


def register_builtin_widgets(target: PluginRegistry) -> None:
    modules = [
        WidgetModule(
            type_id="heading",
            label="Überschrift",
            category="Layout",
            icon=ft.Icons.TITLE,
            default_span=12,
            default_props={"text": "Neuer Abschnitt", "subtitle": "Kurze Beschreibung"},
            prop_schema=[("text", "Haupttitel", "text"), ("subtitle", "Untertitel", "text")],
            renderer=_render_heading,
        ),
        WidgetModule(
            type_id="kpi_card",
            label="KPI-Karte",
            category="Dashboard",
            icon=ft.Icons.INSIGHTS,
            default_span=4,
            default_props={"value": "1.240", "unit": "Nutzer", "delta": "+12 %"},
            prop_schema=[
                ("value", "Kennzahl", "text"),
                ("unit", "Einheit", "text"),
                ("delta", "Trend / Hinweis", "text"),
            ],
            renderer=_render_kpi_card,
        ),
        WidgetModule(
            type_id="api_live_card",
            label="Live-API-Widget",
            category="Integration",
            icon=ft.Icons.CLOUD_SYNC,
            default_span=4,
            default_props={"integration_id": "", "unit": "", "fallback_value": "--"},
            prop_schema=[
                ("integration_id", "API-Konnektor", "integration"),
                ("unit", "Einheit", "text"),
                ("fallback_value", "Standardwert", "text"),
            ],
            renderer=_render_api_live_card,
        ),
        WidgetModule(
            type_id="progress_bar",
            label="Fortschrittsbalken",
            category="Dashboard",
            icon=ft.Icons.LINEAR_SCALE,
            default_span=6,
            default_props={"percent": 65, "caption": "Statusbeschreibung"},
            prop_schema=[
                ("percent", "Prozent (0-100)", "number"),
                ("caption", "Beschreibung", "text"),
            ],
            renderer=_render_progress_bar,
        ),
        WidgetModule(
            type_id="action_button",
            label="Button / Webhook",
            category="Eingabe & Aktion",
            icon=ft.Icons.SMART_BUTTON,
            default_span=6,
            default_props={"label": "Aktion starten", "integration_id": "", "message": "Ausgeführt!"},
            prop_schema=[
                ("label", "Button-Text", "text"),
                ("integration_id", "Optionaler Webhook/API-Konnektor", "integration"),
                ("message", "Meldung (ohne Konnektor)", "text"),
            ],
            renderer=_render_action_button,
        ),
        WidgetModule(
            type_id="text_input",
            label="Eingabefeld",
            category="Eingabe & Aktion",
            icon=ft.Icons.INPUT,
            default_span=6,
            default_props={"label": "Feldname", "placeholder": "Wert eingeben..."},
            prop_schema=[
                ("label", "Beschriftung", "text"),
                ("placeholder", "Platzhalter", "text"),
            ],
            renderer=_render_text_input,
        ),
        WidgetModule(
            type_id="data_list",
            label="Datenliste",
            category="Dashboard",
            icon=ft.Icons.LIST_ALT,
            default_span=6,
            default_props={"items": "Eintrag 1\nEintrag 2\nEintrag 3"},
            prop_schema=[("items", "Einträge (eine Zeile pro Punkt)", "multiline")],
            renderer=_render_data_list,
        ),
        WidgetModule(
            type_id="markdown_box",
            label="Markdown-Block",
            category="Layout",
            icon=ft.Icons.ARTICLE,
            default_span=6,
            default_props={"markdown": "### Hinweis\nModulare Inhalte mit **Markdown**."},
            prop_schema=[("markdown", "Markdown-Inhalt", "multiline")],
            renderer=_render_markdown_box,
        ),
        WidgetModule(
            type_id="divider_spacer",
            label="Trennlinie",
            category="Layout",
            icon=ft.Icons.HORIZONTAL_RULE,
            default_span=12,
            default_props={},
            prop_schema=[],
            renderer=_render_divider,
        ),
    ]
    for module in modules:
        target.register_widget(module)
