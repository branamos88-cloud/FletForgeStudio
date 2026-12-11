from __future__ import annotations

from dataclasses import dataclass

from core.models import IntegrationConfig


@dataclass(frozen=True)
class PlatformEntry:
    id: str
    name: str
    category: str  # Code-Hosting | Paketmanager | Software-Archive | Entwickler-Foren
    mode: str  # "live_api" | "catalog_only"
    url: str
    description: str
    search_url: str = ""
    preset_id: str = ""


@dataclass(frozen=True)
class AwesomeRepoEntry:
    repo: str  # "owner/repo"
    category: str
    description: str


PLATFORM_CATEGORIES = (
    "Code-Hosting",
    "Paketmanager",
    "Software-Archive",
    "Entwickler-Foren",
)

# ---------------------------------------------------------------------------
# 1) Kostenfreie 1-Klick-Live-API-Vorlagen (geprüfte öffentliche JSON-Endpunkte)
# ---------------------------------------------------------------------------
_PRESET_DEFS: tuple[IntegrationConfig, ...] = (
    IntegrationConfig(
        id="preset_github_repo",
        name="GitHub API – Repository Stars",
        kind="rest_api",
        method="GET",
        url="https://api.github.com/repos/flet-dev/flet",
        headers={"Accept": "application/vnd.github+json"},
        response_path="stargazers_count",
    ),
    IntegrationConfig(
        id="preset_gitlab_project",
        name="GitLab API v4 – Öffentliches Projekt",
        kind="rest_api",
        method="GET",
        url="https://gitlab.com/api/v4/projects/gitlab-org%2Fgitlab",
        headers={"Accept": "application/json"},
        response_path="star_count",
    ),
    IntegrationConfig(
        id="preset_codeberg_repo",
        name="Codeberg API v1 – Forgejo-Repository",
        kind="rest_api",
        method="GET",
        url="https://codeberg.org/api/v1/repos/forgejo/forgejo",
        headers={"Accept": "application/json"},
        response_path="stars_count",
    ),
    IntegrationConfig(
        id="preset_pypi_pkg",
        name="PyPI JSON API – Aktuelle Paketversion",
        kind="rest_api",
        method="GET",
        url="https://pypi.org/pypi/flet/json",
        headers={"Accept": "application/json"},
        response_path="info.version",
    ),
    IntegrationConfig(
        id="preset_npm_pkg",
        name="npm Registry – Aktuelle Paketversion",
        kind="rest_api",
        method="GET",
        url="https://registry.npmjs.org/vite/latest",
        headers={"Accept": "application/json"},
        response_path="version",
    ),
    IntegrationConfig(
        id="preset_crates_io",
        name="crates.io API – Rust-Crate-Version",
        kind="rest_api",
        method="GET",
        url="https://crates.io/api/v1/crates/serde",
        headers={"Accept": "application/json"},
        response_path="crate.max_version",
    ),
    IntegrationConfig(
        id="preset_packagist_pkg",
        name="Packagist API – PHP-Paket-Downloads",
        kind="rest_api",
        method="GET",
        url="https://packagist.org/packages/symfony/symfony.json",
        headers={"Accept": "application/json"},
        response_path="package.downloads.total",
    ),
    IntegrationConfig(
        id="preset_stackoverflow_latest",
        name="Stack Overflow API 2.3 – Neueste Frage (Tag: flet)",
        kind="rest_api",
        method="GET",
        url=(
            "https://api.stackexchange.com/2.3/questions"
            "?order=desc&sort=activity&tagged=flet&site=stackoverflow&pagesize=5"
        ),
        headers={"Accept": "application/json"},
        response_path="items.0.title",
    ),
    IntegrationConfig(
        id="preset_hackernews_front",
        name="Hacker News (Algolia) – Top-Frontpage-Story",
        kind="rest_api",
        method="GET",
        url="https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=5",
        headers={"Accept": "application/json"},
        response_path="hits.0.title",
    ),
    IntegrationConfig(
        id="preset_devto_articles",
        name="Dev.to (Forem API) – Aktueller Python-Artikel",
        kind="rest_api",
        method="GET",
        url="https://dev.to/api/articles?tag=python&per_page=5",
        headers={"Accept": "application/json"},
        response_path="0.title",
    ),
    IntegrationConfig(
        id="preset_open_meteo",
        name="Open-Meteo – Live-Temperatur Berlin",
        kind="rest_api",
        method="GET",
        url=(
            "https://api.open-meteo.com/v1/forecast"
            "?latitude=52.52&longitude=13.41&current=temperature_2m"
        ),
        headers={"Accept": "application/json"},
        response_path="current.temperature_2m",
    ),
)


def get_connector_presets() -> dict[str, IntegrationConfig]:
    """Frische Kopien aller Live-API-Vorlagen, damit Nutzer sie gefahrlos ändern können."""
    return {
        cfg.id: IntegrationConfig.from_dict(cfg.to_dict()) for cfg in _PRESET_DEFS
    }


# ---------------------------------------------------------------------------
# 2) Plattform-Katalog (Live-API vs. reiner Katalog/Web)
# ---------------------------------------------------------------------------
PLATFORM_CATALOG: tuple[PlatformEntry, ...] = (
    # Code-Hosting, Repositories & Open Source
    PlatformEntry(
        "github", "GitHub", "Code-Hosting", "live_api",
        "https://github.com", "Weltweit größte Git-Plattform für Open Source & Entwicklung.",
        "https://github.com/search?q=", "preset_github_repo",
    ),
    PlatformEntry(
        "gitlab", "GitLab", "Code-Hosting", "live_api",
        "https://gitlab.com", "Umfassende DevOps-Plattform (Cloud & Self-Hosted).",
        "https://gitlab.com/explore/projects", "preset_gitlab_project",
    ),
    PlatformEntry(
        "sourceforge", "SourceForge", "Code-Hosting", "catalog_only",
        "https://sourceforge.net", "Traditionsreiches Open-Source-Verzeichnis mit Downloads.",
        "https://sourceforge.net/directory/?q=",
    ),
    PlatformEntry(
        "codeberg", "Codeberg", "Code-Hosting", "live_api",
        "https://codeberg.org", "Gemeinnützige europäische Git-Plattform auf Forgejo-Basis.",
        "https://codeberg.org/explore/repos", "preset_codeberg_repo",
    ),
    PlatformEntry(
        "bitbucket", "Bitbucket", "Code-Hosting", "catalog_only",
        "https://bitbucket.org", "Code-Hosting von Atlassian für Teams & Unternehmen.",
    ),
    # Paketmanager & Programmiersprachen-Bibliotheken
    PlatformEntry(
        "npm", "npm", "Paketmanager", "live_api",
        "https://www.npmjs.com", "Zentrales Verzeichnis für JavaScript- und Node.js-Pakete.",
        "https://www.npmjs.com/search?q=", "preset_npm_pkg",
    ),
    PlatformEntry(
        "pypi", "PyPI", "Paketmanager", "live_api",
        "https://pypi.org", "Offizieller Python Package Index.",
        "https://pypi.org/search/?q=", "preset_pypi_pkg",
    ),
    PlatformEntry(
        "maven", "Maven Central", "Paketmanager", "catalog_only",
        "https://central.sonatype.com", "Zentrales Repository für Java- und JVM-Bibliotheken.",
        "https://central.sonatype.com/search?q=",
    ),
    PlatformEntry(
        "nuget", "NuGet", "Paketmanager", "catalog_only",
        "https://www.nuget.org", "Paketmanager für die .NET-Plattform.",
        "https://www.nuget.org/packages?q=",
    ),
    PlatformEntry(
        "packagist", "Packagist", "Paketmanager", "live_api",
        "https://packagist.org", "Hauptverzeichnis für PHP-Pakete (Composer).",
        "https://packagist.org/?query=", "preset_packagist_pkg",
    ),
    PlatformEntry(
        "crates", "crates.io", "Paketmanager", "live_api",
        "https://crates.io", "Offizielle Paket-Registry für Rust (max. 1 Req/s).",
        "https://crates.io/search?q=", "preset_crates_io",
    ),
    PlatformEntry(
        "dockerhub", "Docker Hub", "Paketmanager", "catalog_only",
        "https://hub.docker.com", "Größte Bibliothek für Container-Images.",
        "https://hub.docker.com/search?q=",
    ),
    # Software-Archive & Verzeichnisse
    PlatformEntry(
        "archive_org", "Internet Archive (Software)", "Software-Archive", "catalog_only",
        "https://archive.org/details/software", "Riesige Sammlung historischer Software.",
    ),
    PlatformEntry(
        "alternativeto", "AlternativeTo", "Software-Archive", "catalog_only",
        "https://alternativeto.net", "Findet kostenlose & Open-Source-Alternativen zu Software.",
        "https://alternativeto.net/browse/search/?q=",
    ),
    PlatformEntry(
        "fdroid", "F-Droid", "Software-Archive", "catalog_only",
        "https://f-droid.org", "Reines Verzeichnis für freie Android-Apps.",
        "https://search.f-droid.org/?q=",
    ),
    PlatformEntry(
        "filehippo", "FileHippo", "Software-Archive", "catalog_only",
        "https://filehippo.com", "Software-Downloads inklusive älterer Programmversionen.",
    ),
    PlatformEntry(
        "oldversion", "OldVersion", "Software-Archive", "catalog_only",
        "https://www.oldversion.com", "Archiv älterer Software-Versionen.",
    ),
    PlatformEntry(
        "heise_dl", "heise Download", "Software-Archive", "catalog_only",
        "https://www.heise.de/download", "Deutschsprachiges Portal mit geprüften Downloads.",
    ),
    PlatformEntry(
        "chip_dl", "Chip.de", "Software-Archive", "catalog_only",
        "https://www.chip.de/downloads", "Deutschsprachiges Software- und Testportal.",
    ),
    PlatformEntry(
        "g2", "G2", "Software-Archive", "catalog_only",
        "https://www.g2.com", "Bewertungs- und Vergleichsportal für Business-Software.",
    ),
    PlatformEntry(
        "capterra", "Capterra", "Software-Archive", "catalog_only",
        "https://www.capterra.com", "Verzeichnis und Bewertungen für Unternehmenssoftware.",
    ),
    # Entwickler-Foren & Wissens-Plattformen
    PlatformEntry(
        "stackoverflow", "Stack Overflow", "Entwickler-Foren", "live_api",
        "https://stackoverflow.com", "Weltweit größtes Q&A-Portal für Softwareentwicklung.",
        "https://stackoverflow.com/search?q=", "preset_stackoverflow_latest",
    ),
    PlatformEntry(
        "hackernews", "Hacker News", "Entwickler-Foren", "live_api",
        "https://news.ycombinator.com", "Tech- und Software-Community (Y Combinator).",
        "https://hn.algolia.com/?q=", "preset_hackernews_front",
    ),
    PlatformEntry(
        "reddit", "Reddit (Dev/FOSS)", "Entwickler-Foren", "catalog_only",
        "https://www.reddit.com/r/opensource",
        "Fach-Communities wie r/programming, r/opensource, r/selfhosted.",
    ),
    PlatformEntry(
        "devto", "Dev.to", "Entwickler-Foren", "live_api",
        "https://dev.to", "Offene Entwickler-Community für Tutorials & Artikel.",
        "https://dev.to/search?q=", "preset_devto_articles",
    ),
    PlatformEntry(
        "xda", "XDA Developers", "Entwickler-Foren", "catalog_only",
        "https://xdaforums.com", "Führendes Forum für mobile Software & Custom-ROMs.",
    ),
    PlatformEntry(
        "computerbase", "ComputerBase Forum", "Entwickler-Foren", "catalog_only",
        "https://www.computerbase.de/forum", "Großes deutschsprachiges Forum für IT & Software.",
    ),
    PlatformEntry(
        "heise_forum", "Heise Forum", "Entwickler-Foren", "catalog_only",
        "https://www.heise.de/forum", "Deutschsprachige Diskussionen zu IT, Software & News.",
    ),
)


# ---------------------------------------------------------------------------
# 3) Kuratierte GitHub-Awesome-Listen
# ---------------------------------------------------------------------------
AWESOME_REPOS: tuple[AwesomeRepoEntry, ...] = (
    AwesomeRepoEntry("jaywcjlove/awesome-mac", "macOS", "Kuratierte Sammlung großartiger macOS-Software"),
    AwesomeRepoEntry("iCHAIT/awesome-macOS", "macOS", "Beliebte macOS-Apps, Tools & Utilities"),
    AwesomeRepoEntry("abordage/awesome-mac", "macOS", "Weitere kuratierte macOS-App-Übersicht"),
    AwesomeRepoEntry("xyNNN/awesome-mac", "macOS", "Sammlung nützlicher Mac-Werkzeuge"),
    AwesomeRepoEntry("enzo-zsh/awesome-apple-ecosystem", "Apple-Ökosystem", "Ressourcen rund um das Apple-Ökosystem"),
    AwesomeRepoEntry("hamishtaplin/tvos-resources", "tvOS", "Entwickler-Ressourcen für Apple tvOS"),
    AwesomeRepoEntry("mbcrump/awesome-tvos", "tvOS", "Awesome-Liste für tvOS-Bibliotheken & Apps"),
    AwesomeRepoEntry("sanketfirodiya/tvOS", "tvOS", "tvOS-Ressourcen und Beispielprojekte"),
    AwesomeRepoEntry("lgg/awesome-ios-sideloading", "iOS", "Übersicht zu iOS-Sideloading-Tools"),
    AwesomeRepoEntry("fiedri/awesome-android-apps", "Android", "Sammlung guter Android-Apps"),
    AwesomeRepoEntry("binaryshrey/Awesome-Android-Open-Source-Projects", "Android", "Quelloffene Android-Projekte"),
    AwesomeRepoEntry("jstumpp/awesome-android", "Android", "Kuratierte Android-Bibliotheken & Frameworks"),
    AwesomeRepoEntry("yongjhih/awesome-android-awesomeness", "Android", "Umfangreiche Android-Bibliotheksliste"),
    AwesomeRepoEntry("jbro129/android-modding", "Android Modding", "Ressourcen rund um Android-Modding"),
    AwesomeRepoEntry("user1342/Awesome-Android-Reverse-Engineering", "Security & RE", "Android Reverse-Engineering-Tools"),
    AwesomeRepoEntry("OshekharO/Reverse-Engineering", "Security & RE", "Allgemeine Reverse-Engineering-Sammlung"),
    AwesomeRepoEntry("michalmalik/osx-re-101", "Security & RE", "macOS Reverse-Engineering-Ressourcen"),
    AwesomeRepoEntry("morluto/awesome-reverse-engineering", "Security & RE", "Kuratierte Reverse-Engineering-Liste"),
    AwesomeRepoEntry("Cy-clon3/awesome-ios-security", "Security & RE", "iOS-Security-Werkzeuge und Dokumentation"),
    AwesomeRepoEntry("sfermigier/awesome-foss-alternatives", "FOSS & COSS", "Open-Source-Alternativen zu kommerzieller Software"),
    AwesomeRepoEntry("sereneblue/awesome-oss", "FOSS & COSS", "Sammlung freier Open-Source-Software"),
)


def awesome_repo_choices() -> list[tuple[str, str]]:
    """(repo, anzeigename) – für Dropdowns in der Oberfläche."""
    return [(r.repo, f"[{r.category}] {r.repo}") for r in AWESOME_REPOS]
