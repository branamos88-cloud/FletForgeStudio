# VaultLens Android MVP (incomplete by design, not release-ready)

This repository did not contain an Android project. The `android/` directory is a
new native Kotlin/Compose starting point for `dev.vaultlens`, separate from the
existing FletForge Studio product. It currently implements only:

- A local SAF single-file picker and bounded header/extension/entropy inspection.
- A small pure-Kotlin core for IBAN, card Luhn/issuer plausibility, German tax-ID
  checksum, presentation masking, and a deny-by-default read-only ZoneGuard.
- `allowBackup=false`, no network permission, arm64-v8a ABI filter, and a
  `WindowInsets.safeDrawing`-aware starter screen.

It is **not** the requested complete forensic suite. USB/MTP/ADB/Shizuku,
profiles/regex, archive/PDF/SQLite/email/OOXML/OCR/crypto engines, gallery,
TTS, biometric approval, native libarchive, and the requested complete security
test matrix are not implemented. Yellow-zone mutations are intentionally
unavailable; no biometric or mutation path is wired. Do not install or describe
this MVP as a complete forensic product.

## Build requirements and current environment

The project targets the requested API 36 / arm64-v8a configuration and declares
the requested AGP/Kotlin/Compose versions. A local JDK 17+, Gradle wrapper,
Android SDK platform 36, Android NDK, and CMake are required to build and verify
it. None were present in the execution environment used for this change. The
Gradle/Compose dependency coordinates have consequently **not** been resolved
or tested here. There is no generated APK and no APK checksum.

The Kotlin unit tests in `app/src/test` are initial tests only; they have not
been compiled or run. Before treating the Android project as buildable, run the
full Android verification on a provisioned machine, resolve any dependency or
compiler issues, and complete the missing implementation and tests listed above.
