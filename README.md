# FletForge Studio

Installierbare, modulare Plattform auf Basis von **Flet 1.1.4** zum Erstellen von
**Apps, Dashboards, Widgets** – inklusive Drittanbieter-Anbindung (REST-APIs,
Webhooks, OAuth2), Plattform-/Awesome-Katalog und Export als eigenständige
Flet-App sowie als **Android-APK** (arm64-v8a).

* Web/PWA: FastAPI/Uvicorn, installierbar im Browser
* Desktop: `python src/main.py`
* Android: APK über GitHub Actions oder lokal via `flet build apk`

---

## 1. Funktionen

| Bereich | Inhalt |
| --- | --- |
| **Projekte** | 5 Vorlagen (Dev-Discovery-Hub, KPI-Dashboard, Widget-Board, API-Tool, Leere App), anlegen/öffnen/duplizieren/löschen, JSON-Import & -Export |
| **Builder** | 11 modulare Widgets, Edit-/Vorschau-Modus, Desktop/Tablet/Mobil-Breite, Eigenschaften-Inspektor, Reihenfolge & Breite (4/6/12-Raster) |
| **Live-APIs** | 11 kostenfreie Presets (GitHub, GitLab, Codeberg, PyPI, npm, crates.io, Packagist, Stack Overflow, Hacker News, Dev.to, Open-Meteo), Live-Test, JSON-Pfad-Extraktion |
| **Katalog** | 28 Plattformen (Code-Hosting, Paketmanager, Software-Archive, Entwickler-Foren) – getrennt nach *Live-API* und *Katalog* |
| **Awesome-Listen** | 21 kuratierte GitHub-Awesome-Listen, live über die GitHub-README-API, mit Suche und 15-Minuten-Cache |
| **Integrationen** | Webhook-Trigger, `{{ENV:NAME}}`-Secrets, SSRF-Schutz, Rate-Limit-Erkennung (HTTP 429), OAuth2 (GitHub + generisch) |
| **Bausteine** | Bibliothek wiederverwendbarer Module (6 mitgeliefert, eigene sicherbar): einfügen in jedes Projekt, Konnektoren werden automatisch mitgenommen oder wiederverwendet |
| **Versionen** | Automatischer Snapshot bei jeder Änderung, Wiederherstellen, Löschen, **Vergleich** zweier Stände (Module, Konnektoren, Design) |
| **Export** | `main.py` (Flet 1.1), `pyproject.toml`, `blueprint.json` – **plus vollständiges Projektarchiv** mit README, `.env.example`, `.gitignore` |
| **Erweiterbar** | Eigenes Widget per Datei in `plugins_custom/` (Funktion `register(registry)`) |

Sicherheit: kein `eval`/`exec`, keine Telemetrie, Secrets nur serverseitig,
Standard-Ausschluss privater/lokaler Ziele (opt-in via `FLETFORGE_ALLOW_PRIVATE_NET=true`).

---

## 2. Schnellstart (Web/PWA)

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env             # optional: Secrets/OAuth eintragen

python scripts/check_project.py  # Integritätsprüfung
pytest -q                        # 20 Tests

flet run --web src/main.py --port 8550
```

Im Browser `http://127.0.0.1:8550` öffnen → über das Installieren-Symbol in der
Adressleiste als PWA installieren (auf `localhost` ohne HTTPS möglich).

Alternative mit Uvicorn (Self-Hosting):

```bash
uvicorn src.main:asgi_app --host 0.0.0.0 --port 8550
```

## 3. Desktop / lokal

```bash
python src/main.py          # natives Fenster
python src/main.py --web    # startet zusätzlich den Browser
```

## 4. Android-APK

### 4a. Automatisch über GitHub Actions (empfohlen)

Der Workflow `.github/workflows/build-android-apk.yml` läuft bei Push auf `main`,
bei Tags `v*` und manuell:

1. **qualität**: `ruff check`, `scripts/check_project.py`, `pytest`, Secret-Muster-Scan
2. **apk-Build**: `flet-dev/flet-build-action@v1`, `--arch arm64-v8a`
3. **Verifikation**: ZIP-Integrität, `lib/arm64-v8a/`, `aapt2 dump badging`
   (u. a. `android.permission.INTERNET`), `apksigner verify`, SHA-256
4. **Ausgabe**: Artifact `fletforge-android-apk` + bei Tag/Release-Input ein
   GitHub-Release mit `.apk` und `.apk.sha256`

Optionale Release-Signierung (Settings → Secrets → Actions):

```bash
keytool -genkey -v -keystore release.jks -keyalg RSA -keysize 2048 \
        -validity 10000 -alias fletforge
base64 -w 0 release.jks   # macOS: base64 -i release.jks | tr -d '\n'
```

| Secret | Inhalt |
| --- | --- |
| `FLET_ANDROID_SIGNING_KEY_STORE_BASE64` | Base64 der `release.jks` |
| `FLET_ANDROID_SIGNING_KEY_ALIAS` | `fletforge` |
| `FLET_ANDROID_SIGNING_KEY_STORE_PASSWORD` | Keystore-Passwort |
| `FLET_ANDROID_SIGNING_KEY_PASSWORD` | Key-Passwort |

Ohne Secrets entsteht eine debug-signierte Test-APK (wird im Log klar benannt).

Release auslösen: Tag pushen (`git tag v0.4.0 && git push origin v0.4.0`) oder
Workflow manuell mit `create_release=true` + `release_tag` starten.

### 4b. Lokal bauen

```bash
flet build apk --arch arm64-v8a --build-version 0.4.0
# Ergebnis: build/apk/*.apk
```

Voraussetzungen: JDK 17, Android SDK-Build-Tools, Flutter (Flet-CLI installiert
fehlende Teile beim ersten Build). Getestetes Zielgerät: Samsung Galaxy S10
(Android 12, arm64-v8a).

### 4c. Installation auf dem Gerät

```bash
sha256sum -c fletforge-studio-build*-arm64-v8a.apk.sha256
adb install -r fletforge-studio-build*-arm64-v8a.apk
adb logcat -d *:E | grep -iE "flet|python|fatal" || echo "keine kritischen Fehler"
```

Oder APK herunterladen → „Installation aus unbekannten Quellen“ erlauben → installieren.

**Android-spezifische Härtungen (bereits implementiert):**

* Speicher: `FLET_APP_STORAGE_DATA` wird automatisch als schreibbares
  Projekt-/Export-Verzeichnis genutzt (`src/bootstrap.py`), Fallback auf
  `data/projects` bzw. `exports`.
* Start: kein erzwungenes `view=WEB_BROWSER` (würde die APK beim Start crashen);
  Web-Modus nur über `--web` / `FLETFORGE_WEB_MODE=true`.
* TLS: SSL-Kontext aus System-CAs **plus** certifi (`build_ssl_context`) – auf
  Android 12 sonst häufige `CERTIFICATE_VERIFY_FAILED`.
* UI: `ft.SafeArea` gegen Punch-Hole, unter 820 px Breite automatische
  Bottom-`NavigationBar` und gestapelte Panels.
* Icon: `assets/icon.png` (1024²) + `assets/icon_android.png` (transparent).
* Manifest: nur `android.permission.INTERNET` (`[tool.flet.android.permission]`).

---

## 5. Projektstruktur

```text
src/
  main.py                     Einstieg (Web-ASGI + Desktop/Android)
  bootstrap.py                Pfade (Android-Speicher), Registry, .env
  core/
    models.py                 Projekt-/Widget-/Konnektor-Modelle + Vorlagen
    security.py               SSRF-Schutz, Slugs, {{ENV:...}}
    storage.py                JSON-Persistenz (atomar)
    codegen.py                Export: main.py, pyproject.toml, blueprint.json
    components.py             Baustein-Bibliothek (einfügen, sichern, import/export)
    snapshots.py              Versionen (Snapshot, Wiederherstellen, Diff)
    workspace.py              vollständiges Projektarchiv (6 Dateien, atomar)
  integrations/
    engine.py                 REST/Webhook-Client (httpx, SSL, 429, JSON-Pfad)
    catalog.py                11 Live-API-Presets, 28 Plattformen, 21 Awesome-Listen
    awesome_loader.py         GitHub-README-Loader + Markdown-Parser + Cache
    oauth.py                  GitHub- & generischer OAuthProvider
  plugins/
    registry.py               WidgetModule/PluginRegistry
    builtin_widgets.py        9 Basis-Widgets
    catalog_widgets.py        awesome_list_browser, resource_directory
  ui/studio_app.py            komplette Oberfläche (responsive)
plugins_custom/               eigene Widgets (optional, nicht im Repo)
tests/                        36 Tests (Core, Katalog, Codegen, Plugins,
                              Bausteine, Versionen, Archiv)
scripts/check_project.py      Integritätsprüfung (lokal + CI)
```

## 6. Bausteine, Versionen, Projektarchiv

### Bausteine (Components)

Der Knopf **Bausteine** in der Builder-Werkzeugleiste öffnet die Bibliothek:
sechs mitgelieferte Bausteine (Kopfzeile, KPI-Trio, Live-API-Kärtchen,
Checkliste & Notizen, Fortschritt, Formular + Aktion) sowie eigene.

* **Einfügen**: Konnektoren, die ein Baustein braucht, werden übernommen – ist ein
  identischer Konnektor (Name + URL + Methode) schon im Projekt, wird er
  wiederverwendet statt dupliziert.
* **Sichern**: „Auswahl als Baustein sichern" nimmt das ganze Projekt oder nur das
  ausgewählte Modul auf. Gespeichert wird unter `data/projects/components.json`
  (Secrets bleiben als `{{ENV:NAME}}`-Platzhalter, nie im Klartext).

### Versionen

Jede Änderung im Builder legt automatisch einen Stand an (max. 40 pro Projekt,
ältere werden verworfen). Der Knopf **Versionsverlauf** erlaubt Wiederherstellen,
Löschen und **Vergleichen**: Module hinzugefügt/entfernt/geändert, Konnektoren,
Design und Projektname werden gegenübergestellt.

### Projektarchiv

„Archiv schreiben" erzeugt im Export-Ordner einen Ordner mit sechs Dateien:

| Datei | Inhalt |
|---|---|
| `main.py` | lauffähige App (identisch zum Export-Tab) |
| `pyproject.toml` | Abhängigkeiten, PWA-Farben, Android-Permissions |
| `blueprint.json` | Projektstand zum Wiederimport ins Studio |
| `README.md` | Start, APK-Build, Modul- und Konnektorliste, offene Secrets |
| `.env.example` | alle benötigten Variablen (ohne Werte) |
| `.gitignore` | schließt `.env`, `*.jks`, Build- und Datenordner aus |

Der Export läuft atomar (temporärer Ordner, dann Umbenennen) – ein Abbruch
hinterlässt keinen halben Ordner.

## 7. Eigene Widgets

`plugins_custom/mein_widget.py`:

```python
import flet as ft
from plugins.registry import WidgetModule


def register(registry):
    registry.register_widget(
        WidgetModule(
            type_id="mein_widget",
            label="Mein Widget",
            category="Custom",
            icon=ft.Icons.STAR,
            default_span=6,
            default_props={"text": "Hallo"},
            prop_schema=[("text", "Text", "text")],
            renderer=lambda block, project, page: ft.Text(block.props.get("text", "")),
        )
    )
```

Beim nächsten Start erscheint das Modul in der Palette; fehlerhafte Plugins
werden protokolliert (Tab *Auth/Plugins*), ohne den Start zu blockieren.

## 8. Konfiguration (`.env`)

| Variable | Zweck |
| --- | --- |
| `FLETFORGE_HOST` / `FLETFORGE_PORT` | Bind-Adresse/Port im Web-Modus |
| `FLETFORGE_DATA_DIR` / `FLETFORGE_EXPORT_DIR` | Speicherorte (optional) |
| `FLETFORGE_ALLOW_PRIVATE_NET` | `true` erlaubt LAN-Ziele (Home Assistant, n8n, Node-RED) |
| `GITHUB_TOKEN` | höheres Rate-Limit für Awesome-Listen |
| `GITHUB_CLIENT_ID/SECRET`, `OAUTH_REDIRECT_URL` | GitHub-Login |
| `GENERIC_OAUTH_*` | beliebiger OAuth2-Provider |

Secrets werden in Konnektoren als `{{ENV:MY_API_TOKEN}}` referenziert – nie im
Blueprint, nie im Export.

## 9. Grenzen

* Der APK-Build läuft in dieser Umgebung nicht (kein Android-SDK/Flutter);
  Workflow und `flet build`-Aufruf sind gegen Flet 1.1.4 geprüft, der echte
  Build erfolgt in GitHub Actions (Beleg: Release v0.3.0).
* Die App-Startprüfung (`check_project.py`) bootet exportierte Apps headless mit
  einer Trockenverbindung: Sie beweist, dass alle Module gebaut werden, nicht dass
  das Layout auf jedem Gerät gut aussieht.
* Netzwerkziele hängen von der Erreichbarkeit im jeweiligen Netz ab; in
  Sandboxes mit TLS-Interception können einzelne Hosts fehlschlagen.
* Für PWA-Installation außerhalb von `localhost` ist HTTPS (Reverse-Proxy) nötig.

## 10. Lizenz

MIT – verwendet Flet (Apache-2.0), httpx (BSD-3), certifi (MPL-2.0),
python-dotenv (BSD-3).
