# FletForge Studio v0.3.0 — Release-Nachweis

Stand: 2026-12-11 (UTC)

## Release

| Feld | Wert |
|---|---|
| Tag | `v0.3.0` |
| Tag-Commit | `4032818a547ccd558c654c6047aa7049cbb6bed8` (= `main` HEAD, Merge von PR #1) |
| Release-Name | FletForge Studio v0.3.0 |
| Draft / Pre-Release | nein / nein |
| Erstellt | 2026-12-11T00:48:12Z |
| Workflow-Lauf | [48683869806](https://github.com/branamos88-cloud/FletForgeStudio/actions/runs/48683869806) — `completed` / `success` |

Jobs des Release-Laufs:

1. `Qualität, Tests & Sicherheit` — success
2. `APK bauen (arm64-v8a)` — success

## Assets

| Asset | Größe | GitHub-Digest (sha256) |
|---|---|---|
| `fletforge-studio-build3-arm64-v8a.apk` | 56.462.515 B | `cb764943289d96afb66172364c2f5daf5fcd3e37e0b9572e28887e9a882cbc13` |
| `fletforge-studio-build3-arm64-v8a.apk.sha256` | 104 B | `7e31c5e45490bb3512313ffdfc709327bf52b8e5c7e3bc5bacdb62f2c51889ea` |

Download:

```
https://github.com/branamos88-cloud/FletForgeStudio/releases/download/v0.3.0/fletforge-studio-build3-arm64-v8a.apk
```

Die APK ist **debug-signiert** (im Lauf protokolliert: „Keine Signing-Secrets gesetzt – es wird eine
debug-signierte Test-APK gebaut"). Für eine release-signierte APK müssen `ANDROID_KEYSTORE_BASE64`,
`ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD` als GitHub-Secrets gesetzt
werden; der Workflow signiert dann automatisch.

## Was im CI-Lauf geprüft wurde

- `pytest` und `ruff` (Job 1)
- ZIP-Integrität, ABI-Filter `arm64-v8a`, `aapt2 dump badging`, `apksigner verify`, SHA-256-Bildung
- Upload als Artifact `fletforge-android-apk` + Upload an das Release

## Was aus der Sandbox nicht geprüft werden konnte

- **Lokaler Download der Assets** (`release-assets.githubusercontent.com` → `EOF`). Die Digest-Werte oben
  stammen aus der GitHub-API (`digest`-Feld), nicht aus einem eigenen Nachrechnen der Datei.
- **Installation/Start auf dem Gerät** (Samsung SM-G973F/DS, Android 12): kein ADB-Zugriff aus der Sandbox.
- Die SHA-256-Datei selbst konnte nicht heruntergeladen und gegen den API-Digest abgeglichen werden.

## Offen: VaultLens (bewusst zurückgestellt)

Nicht in diesem Repository, nur als Chat-Code vorhanden — vollständig: Teile 1–3.
**Fehlend** (nur Überschriften, Rümpfe nie ausgeliefert):

- `app/src/main/java/dev/vaultlens/ocr/TesseractOcrEngine.kt`
- `app/src/main/java/dev/vaultlens/audio/SherpaOnnxAudioEngine.kt`
- `app/src/main/java/dev/vaultlens/security/BiometricWriteProtectionManager.kt`
- `app/src/test/java/dev/vaultlens/VaultLensCoreTest.kt`

Ebenfalls ungeprüft: `scripts/fetch_native_deps.sh`, Gradle-/NDK-Konfiguration, ADB-/USB-Pfade auf echter
Hardware. Der zugehörige Workflow `.github/workflows/build-verify-release-vaultlens-apk.yml` existiert nur
als Chat-Referenz, nicht als Datei.

---

# FletForge Studio v0.4.0 — Release-Nachweis

Stand: 2026-12-11 (UTC)

| Feld | Wert |
|---|---|
| Tag | `v0.4.0` (auf `main` HEAD `ae9c5fa`) |
| Workflow-Lauf | 48688160026 — `completed` / `success` |
| Jobs | `1 · Qualität, Tests & Sicherheit` success, `2 · APK bauen (arm64-v8a)` success |
| APK | `fletforge-studio-build6-arm64-v8a.apk`, 56.491.191 B |
| APK-Digest | `sha256:1a726b50479553f9fc8bb3d689f91972de858358a5101c489e4393e390e0562c` |
| SHA-Datei | `…apk.sha256`, 104 B, Digest `sha256:3a99a3fec9b28b4eb431ddc97a25ad6f89b0bf6b912403a11b28cab429f14343` |
| Signatur | **debug-signiert** (keine Signing-Secrets im Repo) |

Download: `https://github.com/branamos88-cloud/FletForgeStudio/releases/download/v0.4.0/fletforge-studio-build6-arm64-v8a.apk`

Inhalt dieser Version: Baustein-Bibliothek, Versionsverlauf mit Vergleich,
vollständiges Projektarchiv (6 Dateien), Prüfskript bootet exportierte Apps.

Nicht geprüft (unverändert): lokaler Asset-Download aus der Sandbox
(Blob-Storage nicht erreichbar), Installation/Start auf dem Galaxy S10 (kein ADB).
