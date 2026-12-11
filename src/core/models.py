from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

SCHEMA_VERSION = "1.0"

WIDGET_TYPES = (
    "heading",
    "kpi_card",
    "api_live_card",
    "progress_bar",
    "action_button",
    "text_input",
    "data_list",
    "markdown_box",
    "divider_spacer",
    "awesome_list_browser",
    "resource_directory",
)

TEMPLATE_KEYS = ("discovery_hub", "dashboard", "widget_board", "api_tool", "app")

COL_SPANS = (4, 6, 12)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


@dataclass
class PWAConfig:
    app_name: str = "Meine Flet App"
    short_name: str = "FletApp"
    theme_color: str = "#1E293B"
    background_color: str = "#0F172A"
    description: str = "Erstellt mit FletForge Studio"

    def to_dict(self) -> dict[str, Any]:
        return {
            "app_name": self.app_name,
            "short_name": self.short_name,
            "theme_color": self.theme_color,
            "background_color": self.background_color,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> PWAConfig:
        raw = data or {}
        return cls(
            app_name=str(raw.get("app_name", "Meine Flet App")),
            short_name=str(raw.get("short_name", "FletApp")),
            theme_color=str(raw.get("theme_color", "#1E293B")),
            background_color=str(raw.get("background_color", "#0F172A")),
            description=str(raw.get("description", "Erstellt mit FletForge Studio")),
        )


@dataclass
class IntegrationConfig:
    id: str
    name: str
    kind: str = "rest_api"  # "rest_api" | "webhook"
    method: str = "GET"
    url: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    body_template: str = ""
    response_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "method": self.method,
            "url": self.url,
            "headers": dict(self.headers),
            "body_template": self.body_template,
            "response_path": self.response_path,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> IntegrationConfig:
        headers = data.get("headers") or {}
        return cls(
            id=str(data.get("id") or _new_id("int")),
            name=str(data.get("name", "Unbenannter Konnektor")),
            kind=str(data.get("kind", "rest_api")),
            method=str(data.get("method", "GET")).upper(),
            url=str(data.get("url", "")),
            headers={str(k): str(v) for k, v in headers.items()},
            body_template=str(data.get("body_template", "")),
            response_path=str(data.get("response_path", "")),
        )


@dataclass
class WidgetBlock:
    id: str
    widget_type: str
    title: str
    col_span: int = 6
    props: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "widget_type": self.widget_type,
            "title": self.title,
            "col_span": int(self.col_span),
            "props": dict(self.props),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WidgetBlock:
        try:
            span = int(data.get("col_span", 6))
        except (TypeError, ValueError):
            span = 6
        if span not in COL_SPANS:
            span = 6
        return cls(
            id=str(data.get("id") or _new_id("blk")),
            widget_type=str(data.get("widget_type", "heading")),
            title=str(data.get("title", "Neues Modul")),
            col_span=span,
            props=dict(data.get("props") or {}),
        )


@dataclass
class Project:
    id: str
    name: str
    category: str = "dashboard"
    description: str = ""
    theme_mode: str = "dark"
    seed_color: str = "blue"
    pwa: PWAConfig = field(default_factory=PWAConfig)
    widgets: list[WidgetBlock] = field(default_factory=list)
    integrations: list[IntegrationConfig] = field(default_factory=list)
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)

    def touch(self) -> None:
        self.updated_at = _utc_now()

    def get_integration(self, integration_id: str) -> IntegrationConfig | None:
        for item in self.integrations:
            if item.id == integration_id:
                return item
        return None

    def get_widget(self, widget_id: str) -> WidgetBlock | None:
        for widget in self.widgets:
            if widget.id == widget_id:
                return widget
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "description": self.description,
            "theme_mode": self.theme_mode,
            "seed_color": self.seed_color,
            "pwa": self.pwa.to_dict(),
            "widgets": [w.to_dict() for w in self.widgets],
            "integrations": [i.to_dict() for i in self.integrations],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Project:
        if not isinstance(data, dict):
            raise ValueError("Projekt-Beschreibung muss ein JSON-Objekt sein.")
        raw_widgets = data.get("widgets") or []
        raw_integrations = data.get("integrations") or []
        if not isinstance(raw_widgets, list) or not isinstance(raw_integrations, list):
            raise ValueError("'widgets' und 'integrations' müssen Listen sein.")
        widgets: list[WidgetBlock] = []
        for item in raw_widgets:
            if isinstance(item, dict):
                widgets.append(WidgetBlock.from_dict(item))
        integrations: list[IntegrationConfig] = []
        for item in raw_integrations:
            if isinstance(item, dict):
                integrations.append(IntegrationConfig.from_dict(item))
        return cls(
            id=str(data.get("id") or _new_id("prj")),
            name=str(data.get("name", "Unbenanntes Projekt")),
            category=str(data.get("category", "dashboard")),
            description=str(data.get("description", "")),
            theme_mode=str(data.get("theme_mode", "dark")),
            seed_color=str(data.get("seed_color", "blue")),
            pwa=PWAConfig.from_dict(data.get("pwa")),
            widgets=widgets,
            integrations=integrations,
            created_at=str(data.get("created_at") or _utc_now()),
            updated_at=str(data.get("updated_at") or _utc_now()),
        )


def _weather_connector() -> IntegrationConfig:
    return IntegrationConfig(
        id="int_open_meteo",
        name="Open-Meteo Berlin (kostenfrei)",
        kind="rest_api",
        method="GET",
        url=(
            "https://api.open-meteo.com/v1/forecast"
            "?latitude=52.52&longitude=13.41&current=temperature_2m,wind_speed_10m"
        ),
        headers={"Accept": "application/json"},
        response_path="current.temperature_2m",
    )


def _github_connector() -> IntegrationConfig:
    return IntegrationConfig(
        id="int_github_flet",
        name="GitHub API: flet-dev/flet Stars",
        kind="rest_api",
        method="GET",
        url="https://api.github.com/repos/flet-dev/flet",
        headers={"Accept": "application/vnd.github+json"},
        response_path="stargazers_count",
    )


def _webhook_connector() -> IntegrationConfig:
    return IntegrationConfig(
        id="int_webhook_demo",
        name="Eigener Webhook (POST)",
        kind="webhook",
        method="POST",
        url="https://httpbin.org/post",
        headers={"Content-Type": "application/json"},
        body_template='{"source": "fletforge", "event": "manual_trigger"}',
        response_path="url",
    )


def build_template_project(template_key: str, custom_name: str | None = None) -> Project:
    """Erzeugt ein sofort nutzbares Projekt aus einer der eingebauten Vorlagen."""
    pid = _new_id("prj")
    weather_conn = _weather_connector()
    github_conn = _github_connector()
    webhook_conn = _webhook_connector()

    if template_key == "discovery_hub":
        # Import hier, um einen Import-Zyklus (catalog -> models) zu vermeiden.
        from integrations.catalog import get_connector_presets

        presets = get_connector_presets()
        name = custom_name or "Software- & Dev-Discovery Hub"
        return Project(
            id=pid,
            name=name,
            category="dashboard",
            description=(
                "Live-APIs (GitHub, PyPI, npm, crates.io, Stack Overflow, Hacker News), "
                "21 GitHub-Awesome-Listen und der 28-Plattformen-Katalog."
            ),
            pwa=PWAConfig(app_name=name, short_name="DevHub"),
            integrations=[
                presets["preset_github_repo"],
                presets["preset_pypi_pkg"],
                presets["preset_npm_pkg"],
                presets["preset_crates_io"],
                presets["preset_stackoverflow_latest"],
                presets["preset_hackernews_front"],
            ],
            widgets=[
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="heading",
                    title="Header",
                    col_span=12,
                    props={
                        "text": "Software- & Open-Source Discovery Hub",
                        "subtitle": (
                            "Live-APIs für Code- & Paketplattformen plus durchsuchbare "
                            "Awesome-Listen und der Plattform-Katalog"
                        ),
                    },
                ),
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="api_live_card",
                    title="PyPI: flet Version",
                    col_span=4,
                    props={"integration_id": "preset_pypi_pkg", "unit": "", "fallback_value": "--"},
                ),
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="api_live_card",
                    title="npm: vite Version",
                    col_span=4,
                    props={"integration_id": "preset_npm_pkg", "unit": "", "fallback_value": "--"},
                ),
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="api_live_card",
                    title="crates.io: serde",
                    col_span=4,
                    props={"integration_id": "preset_crates_io", "unit": "", "fallback_value": "--"},
                ),
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="awesome_list_browser",
                    title="GitHub Awesome-Listen Explorer (21 kuratierte Listen)",
                    col_span=12,
                    props={"repo": "sfermigier/awesome-foss-alternatives", "max_rows": 25},
                ),
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="resource_directory",
                    title="Software-Plattformen, Registries & Foren",
                    col_span=12,
                    props={"default_category": "Alle"},
                ),
            ],
        )

    if template_key == "dashboard":
        name = custom_name or "KPI & Live-Dashboard"
        return Project(
            id=pid,
            name=name,
            category="dashboard",
            description="Modulares Dashboard mit KPI-Karten, Fortschritt und Live-API-Daten.",
            pwa=PWAConfig(app_name=name, short_name="Dashboard"),
            integrations=[weather_conn, github_conn, webhook_conn],
            widgets=[
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="heading",
                    title="Kopfzeile",
                    col_span=12,
                    props={
                        "text": "Operations & Live-Dashboard",
                        "subtitle": "Echtzeit-Übersicht mit austauschbaren Modulen",
                    },
                ),
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="kpi_card",
                    title="Aktive Module",
                    col_span=4,
                    props={"value": "12", "unit": "Widgets", "delta": "+3 heute"},
                ),
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="api_live_card",
                    title="Temperatur Berlin (Live)",
                    col_span=4,
                    props={"integration_id": weather_conn.id, "unit": "°C", "fallback_value": "--"},
                ),
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="api_live_card",
                    title="Flet GitHub Stars",
                    col_span=4,
                    props={"integration_id": github_conn.id, "unit": "Stars", "fallback_value": "--"},
                ),
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="progress_bar",
                    title="Sprint-Fortschritt",
                    col_span=6,
                    props={"percent": 74, "caption": "MVP-Meilensteine abgeschlossen"},
                ),
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="action_button",
                    title="Webhook-Aktion",
                    col_span=6,
                    props={
                        "label": "Webhook jetzt auslösen",
                        "integration_id": webhook_conn.id,
                        "message": "Aktion ausgelöst!",
                    },
                ),
            ],
        )

    if template_key == "widget_board":
        name = custom_name or "Widget-Baukasten"
        return Project(
            id=pid,
            name=name,
            category="widget_board",
            description="Kompakte Sammlung wiederverwendbarer Widgets.",
            pwa=PWAConfig(app_name=name, short_name="Widgets"),
            integrations=[weather_conn],
            widgets=[
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="heading",
                    title="Widget-Board",
                    col_span=12,
                    props={
                        "text": "Persönliches Widget-Board",
                        "subtitle": "Kompakt & installierbar als PWA oder APK",
                    },
                ),
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="data_list",
                    title="Schnell-Checkliste",
                    col_span=6,
                    props={
                        "items": "PWA-Manifest prüfen\nAPI-Konnektor testen\nPython-Export herunterladen"
                    },
                ),
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="markdown_box",
                    title="Notizen",
                    col_span=6,
                    props={"markdown": "### Schnellnotiz\n- Modular aufgebaut\n- **Flet 1.1** kompatibel"},
                ),
            ],
        )

    if template_key == "api_tool":
        name = custom_name or "API & Webhook-Werkzeug"
        return Project(
            id=pid,
            name=name,
            category="api_tool",
            description="Frontend für REST-APIs, Formulare und Webhook-Automatisierungen.",
            pwa=PWAConfig(app_name=name, short_name="APITool"),
            integrations=[github_conn, webhook_conn],
            widgets=[
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="heading",
                    title="API-Steuerzentrale",
                    col_span=12,
                    props={
                        "text": "Drittanbieter-Steuerzentrale",
                        "subtitle": "REST-Abfragen & Webhook-Trigger",
                    },
                ),
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="text_input",
                    title="Eingabe-Parameter",
                    col_span=6,
                    props={"label": "Notiz / Payload-Text", "placeholder": "Wert eingeben..."},
                ),
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="action_button",
                    title="Webhook senden",
                    col_span=6,
                    props={
                        "label": "POST an Webhook senden",
                        "integration_id": webhook_conn.id,
                        "message": "Webhook erfolgreich gesendet",
                    },
                ),
                WidgetBlock(
                    id=_new_id("blk"),
                    widget_type="api_live_card",
                    title="GitHub Repository-Abfrage",
                    col_span=12,
                    props={"integration_id": github_conn.id, "unit": "Stars", "fallback_value": "--"},
                ),
            ],
        )

    name = custom_name or "Neue modulare App"
    return Project(
        id=pid,
        name=name,
        category="app",
        description="Leere App-Vorlage zum freien Zusammenstellen.",
        pwa=PWAConfig(app_name=name, short_name="MeineApp"),
        integrations=[weather_conn, webhook_conn],
        widgets=[
            WidgetBlock(
                id=_new_id("blk"),
                widget_type="heading",
                title="Willkommen",
                col_span=12,
                props={"text": name, "subtitle": "Füge links neue Module hinzu."},
            )
        ],
    )
