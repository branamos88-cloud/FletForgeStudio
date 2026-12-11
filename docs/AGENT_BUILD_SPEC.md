# Auftrag: FletForge Studio prüfen und als Android-APK über GitHub bereitstellen

Diese Datei ist die verbindliche Arbeitsanweisung für einen ausführenden
Entwicklungs-Agenten (Codex, Claude Code, OpenHands, Copilot Coding Agent …).
Sie beschreibt den **Ist-Stand**, die **Prüfpflichten** und die **Abnahmekriterien**.

---

## 1. Ziel

1. Repository `branamos88-cloud/FletForgeStudio` (Branch `main`) vollständig prüfen.
2. Alle Qualitäts- und Sicherheitsprüfungen reproduzierbar ausführen.
3. Über GitHub Actions eine **installierbare APK (arm64-v8a)** bauen, verifizieren
   und als **Artifact + GitHub Release** bereitstellen.
4. Ergebnis mit konkreten Nachweisen (Run-URL, Checksummen, Logauszüge) melden.

Getestetes Zielgerät: **Samsung Galaxy S10 (SM-G973F/DS), Android 12 (API 31), arm64-v8a**.

## 2. Harte Leitplanken

* Keine kostenpflichtigen Dienste, keine Cloud-Pflicht.
* Keine Secrets im Repo: keine `.jks`, `.keystore`, `.env`, Tokens.
* Keine `eval()`/`exec()` in `src/`, `tests/`, `scripts/`.
* Kein Platzhalter-/Mock-Ergebnis: Prüfungen müssen real ausgeführt werden.
* Android-Berechtigungen bleiben minimal (`INTERNET`).

## 3. Vorhandene Voraussetzungen im Repo

| Datei | Zweck |
| --- | --- |
| `src/main.py` | Einstieg; `ft.run(main)` **ohne** erzwungenen Browser; `asgi_app` für Uvicorn |
| `src/bootstrap.py` | `FLET_APP_STORAGE_DATA`-Erkennung, Registry, `.env` |
| `src/ui/studio_app.py` | responsive UI (SafeArea, Bottom-Navigation < 820 px) |
| `src/integrations/engine.py` | httpx-Client mit System-CAs **+** certifi, 429/Redirect-Behandlung |
| `pyproject.toml` | `[tool.flet.android]` (`split_per_abi=false`, Adaptive-Icon), nur `INTERNET` |
| `assets/icon.png`, `assets/icon_android.png` | Launcher-Icons (1024²) |
| `.github/workflows/build-android-apk.yml` | CI: Lint → Tests → APK → Verifikation → Release |
| `src/core/components.py` | Baustein-Bibliothek (einfügen, sichern, Import/Export) |
| `src/core/snapshots.py` | Versionen: Snapshot, Wiederherstellen, Diff zweier Stände |
| `src/core/workspace.py` | vollständiges Projektarchiv (6 Dateien, atomar geschrieben) |
| `scripts/check_project.py` | Datei-/Syntax-/Render-/Export-/Archiv-Prüfung |

## 4. Auszuführende Prüfungen (in dieser Reihenfolge)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

python scripts/check_project.py     # muss: "OK: Pflichtdateien, Syntax, Manifest, ..."
ruff check src tests scripts        # muss: "All checks passed!"
pytest -q                           # muss: alle Tests grün (aktuell 36)
grep -rnE "\beval\(|\bexec\(" src/  # muss: keine Treffer
```

Zusätzlich (Web-Smoke-Test):

```bash
uvicorn src.main:asgi_app --host 127.0.0.1 --port 8550 &
curl -fsS http://127.0.0.1:8550/ | grep -q "FletForge Studio"
curl -fsS http://127.0.0.1:8550/manifest.json | grep -q '"display": "standalone"'
curl -fsS -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8550/icons/icon-512.png
```

## 5. APK bauen

```bash
gh workflow run build-android-apk.yml --ref main -f create_release=true -f release_tag=v0.4.0
gh run watch --exit-status
```

Erwartete Schritte im Job `2 · APK bauen (arm64-v8a)`:

1. `flet-dev/flet-build-action@v1` mit `target: apk`, `extra-args: --arch arm64-v8a`
   (Job-Name im Workflow: `2 · APK bauen (arm64-v8a)`)
2. `unzip -t` auf der APK
3. `lib/arm64-v8a/` im APK vorhanden
4. `aapt2 dump badging` → `package: name=`, `android.permission.INTERNET`
5. `apksigner verify --print-certs` (bei gesetzten Secrets zwingend erfolgreich)
6. `sha256sum` → `*.apk.sha256`
7. Upload als Artifact `fletforge-android-apk`
8. Bei Tag/`create_release`: `gh release create|upload`

Falls Signing-Secrets fehlen: Debug-APK ist zulässig, muss aber im Report
ausdrücklich als solche gekennzeichnet werden.

## 6. Abnahmekriterien (Definition of Done)

- [ ] `scripts/check_project.py`, `ruff check`, `pytest -q` fehlerfrei (Logs zitiert).
- [ ] Projektarchiv-Export geprüft: 6 Dateien, exportierte App startet headless
      (`check_workspace` in `scripts/check_project.py`).
- [ ] Workflow-Run grün, Run-ID/URL im Report.
- [ ] APK als Artifact **und** Release-Asset inkl. `.sha256` vorhanden.
- [ ] `aapt2 badging`: `native-code: 'arm64-v8a'`, `uses-permission: android.permission.INTERNET`,
      keine weiteren Berechtigungen.
- [ ] `apksigner verify` erfolgreich (oder Debug-Signatur explizit dokumentiert).
- [ ] Gerätetest (falls ADB-Gerät verfügbar):
  - App startet ohne Crash (`adb logcat` ohne `FATAL EXCEPTION`)
  - Punch-Hole überdeckt keine Bedienelemente (SafeArea aktiv)
  - Vorlage „Dev-Discovery Hub“ öffnet, Live-API-Widget lädt Werte (HTTPS)
  - Projekt anlegen → App beenden → App starten → Projekt ist noch vorhanden
    (Schreibpfad `FLET_APP_STORAGE_DATA`)
- [ ] Keine Secrets im Repo/Log; Keystore nach dem Build gelöscht.

## 7. Berichtsformat

Bitte im Ergebnis folgende Blöcke liefern:

```text
1) Checksummen
   <sha256>  <apk-name>
2) Workflow
   Run: <URL>   Status: success/failure
3) Manifest-Auszug
   package / versionName / native-code / uses-permission
4) Tests
   pytest: N passed
   ruff: All checks passed
5) Gerätetest
   Start / Layout / Netzwerk / Persistenz: je OK oder Abweichung mit Logzeile
6) Offene Punkte
   ...
```

## 8. Bekannte Grenzen

* Ohne Android-SDK + Flutter lokal ist kein APK-Build möglich – CI übernimmt das.
* `aapt2`/`apksigner` stehen nur auf Runnern mit Android-SDK bereit (im Workflow
  vorhanden, sonst übersprungen und geloggt).
* Netzwerkziele können je nach Umgebung (Proxy/TLS-Interception) abweichen;
  das betrifft nur Live-Abrufe, nie Build oder Start der App.
