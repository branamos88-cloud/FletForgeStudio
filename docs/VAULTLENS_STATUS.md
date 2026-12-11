# VaultLens implementation and verification status

Date: 2026-12-11 (UTC). Branch: `arena/1543708b-fletforgestudio`.

## Delivered CI build (limited MVP only)

The native Android starter under `android/` is a **limited MVP**, not the full
forensic application requested. It supports local SAF single-file import,
read-only file header/extension/size/entropy assessment, and initial Kotlin
helpers for IBAN/card/German-tax-ID checks, masking, and a deny-by-default
ZoneGuard. It does not implement the broader device and forensic engines listed
below.

A GitHub Actions alternative successfully built and uploaded a debug APK:

- Successful run: https://github.com/branamos88-cloud/FletForgeStudio/actions/runs/48705437517
- APK artifact: [`vaultlens-mvp-debug-26`](https://github.com/branamos88-cloud/FletForgeStudio/actions/runs/48705437517/artifacts/16483463139)
- APK file in artifact: `vaultlens-artifact/vaultlens-mvp-debug.apk`
- APK size: **21,310,354 bytes**
- SHA-256: **`931117bd38767ca601ad890159fd4e2d66dde519054626bbfac8f9767e26924f`**
- CI result: `testDebugUnitTest`, `lintDebug`, `assembleDebug`, dependency audit,
  APK ZIP integrity, `aapt2` package check and `apksigner verify` all completed
  successfully.
- JVM tests: **7 passed, 0 failures, 0 errors, 0 skipped**.
- Runtime dependency check: no `bcprov`, `bcpkix`, or `bcutil` `jdk15to18`
  artifacts were detected.

The artifact is a **debug-signed MVP APK**, not a release-signed or complete
VaultLens product. The APK has not been downloaded into this repository; it is
available from the Actions artifact link above. No physical device was attached
for an install/launch test.

## Compatibility deviation from the requested SDK

The request specified `compileSdk = 36` and Compose BOM `2026.11.01`. Gradle
resolution showed that BOM's AndroidX artifacts require API **37.1** (including
`androidx.compose.animation:animation-android:1.13.0`); the requested biometric
artifact also required 36.1. To produce a real build without suppressing AAR
metadata checks, the MVP compiles against Android SDK 37.1. `targetSdk` remains
36 and `minSdk` remains 26. This is an explicit compile-SDK deviation from the
request. The CI toolchain uses JDK 17, Gradle 9.6.0, Android API 37.1 and Build
Tools 37.0.0. AGP 9 provides built-in Kotlin support, so the external
`org.jetbrains.kotlin.android` plugin was removed after CI surfaced the conflict.

The app has an arm64-v8a ABI filter, but it currently contains **no native
`libvaultlens_native.so`**: the requested C++/libarchive bridge is not
implemented. The app code in this MVP is Kotlin/Compose only.

## Local environment and repository checks

The sandbox itself still has no Java, Gradle, Gradle wrapper, or Android SDK, so
local Android builds cannot be run. The successful Android verification above
was performed on GitHub Actions. Existing Python checks validate the unrelated
FletForge Studio repository, not VaultLens:

```text
.venv/bin/python scripts/check_project.py
OK: Pflichtdateien, Syntax, Manifest, Icons, Rendering, Code-Export (5 Vorlagen starten headless), Projektarchiv (6 Dateien).

.venv/bin/ruff check src tests scripts
All checks passed!

.venv/bin/pytest -q
36 passed
```

## Not implemented / not hardware-tested

USB/MTP and Nokia guidance, USB/Wi-Fi ADB, Shizuku AIDL service, complete profile
studio/detector set, safe user-regex execution, archive/container engines and
native libarchive, PDF extraction/redaction, SQLite, EML/TNEF, OOXML, EXIF,
crypto/age/OpenPGP, OCR/tessdata management, six gallery modes, natural speech,
biometric-gated Yellow-zone approvals, package/tweak management, and the full
requested negative/security test matrix are not implemented. `ZoneGuard`
currently blocks every mutation; no biometric unlock path exists. There is no
sherpa-onnx AAR. The app declares no network permission and has
`allowBackup=false`.

No Galaxy S10 / Android 12, USB OTG, Nokia E72, MTP, ADB, or Shizuku hardware
test has been performed. The existing CI checks establish that the limited MVP
builds and its seven current unit tests pass; they do not validate the omitted
features or device behavior.
