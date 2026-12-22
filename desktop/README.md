# Apex desktop app

A small native app (Tauri 2, Rust) around the Apex engine. It gives Apex a real window,
a tray icon, an installer and updates, and it keeps your data in your own app-data folder.
The engine is still the Python app, packaged and bundled inside; it is ported to Rust
step by step later (see the roadmap).

## How it works

1. The app opens a window with a short "Starting Apex" screen (`splash/`).
2. It starts the engine on a free local port (127.0.0.1 only), with your data in
   `%APPDATA%\com.apex.desktop` on Windows (`APEX_HOME`) and a random token made for this
   launch (`APEX_DESKTOP_TOKEN`). The engine answers nothing without it
   (`server/desktop_gate.py`): typing its address into a browser gets "Apex runs in its own window".
3. When the engine answers, the window lets itself in with the token and loads the UI. Links to
   job postings and other sites open in your normal browser. Application forms are filled in a
   browser window the engine's built-in runner opens (the browser you pick in Settings).
4. Closing the window keeps Apex running in the tray, so queued applications and the daily
   search keep going.
   **Quit Apex** in the tray menu stops it. If the app ever crashes, the engine notices
   and stops itself within a few seconds.
5. In an installed build, Apex checks for updates on start and asks before installing one.

The engine's pages get no access to Tauri commands (`src-tauri/capabilities/`).

## Run it while developing

Prerequisites: Rust (rustup), Node 20.9+, and the Apex Python environment from the main README.
On Windows the MSVC toolchain is the one Tauri supports and the release build uses
(`rustup default stable-x86_64-pc-windows-msvc`, with Visual Studio Build Tools' "Desktop
development with C++"). The GNU toolchain (MinGW / WinLibs) works too, as long as the
crate stays rlib-only (see Cargo.toml).

```powershell
cd desktop
npm install
npm run dev
```

A debug build runs the repository's `main.py` with `.venv\Scripts\python.exe` (or
`APEX_ENGINE_PYTHON`, or `python` on PATH) and uses the repository's own `data/` folder.
Build the UI once first (`cd frontend && npm run build`).

## Build the installer (Windows)

```powershell
.venv\Scripts\activate
.\desktop\scripts\build-engine.ps1     # builds the UI, packages the engine into desktop\src-tauri\engine\
cd desktop
npm install
npm run build
```

The installers are in `desktop\src-tauri\target\release\bundle\` (`nsis\Apex_*_x64-setup.exe`
and `msi\Apex_*_x64_en-US.msi`). The packaged engine is about 390 MB on disk and the
installer about 170 MB, mostly the Python runtime and the Playwright driver; both shrink
as parts move to Rust.

To build in "Apex account & sync" for a local build, set `APEX_CLOUD_URL` and
`APEX_CLOUD_ANON_KEY` in the terminal before `npm run build` (they are compiled into the app;
a fresh install has no `.env` to read them from).

Pushing a version tag (`git tag v0.1.0 && git push --tags`) builds the same thing on GitHub
(`.github/workflows/desktop-release.yml`) and attaches everything to a
draft release.

## Before the first public release

[docs/LAUNCH.md](../docs/LAUNCH.md) walks through all of it, in order.

- **Releases repository.** Once the app repository is private, nobody else can download from
  its releases. Create a public repository for releases, set the `RELEASES_REPO` variable and
  a `RELEASES_TOKEN` secret, and the workflow publishes there.
- **Updates.** Run `npx tauri signer generate -w apex-updater.key`, keep the private key
  safe, add it as the `TAURI_SIGNING_PRIVATE_KEY` secret (and its password as
  `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`), and the public key as the `TAURI_UPDATER_PUBKEY`
  variable. The workflow sets the update address and key at build time; `tauri.conf.json`
  keeps placeholders, so local builds find no updates.
- **Code signing.** Unsigned installers make Windows SmartScreen warn people. Azure Trusted
  Signing is the low-cost route: create an account and certificate profile, then add to
  `bundle.windows` in `tauri.conf.json`:
  `"signCommand": "trusted-signing-cli -e <endpoint> -a <account> -c <profile> %1"`
  and the `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`, `AZURE_TENANT_ID` secrets in the workflow.
- **Version.** Bump `version` in `src-tauri/tauri.conf.json`, `src-tauri/Cargo.toml`,
  `package.json` and `VERSION` in `core/config.py` together (a test checks they match), then tag
  the same number.

## Files

| Path | What it is |
|---|---|
| `src-tauri/src/lib.rs` | Window, tray, link handling, update check |
| `src-tauri/src/engine.rs` | Starting, watching and stopping the engine |
| `src-tauri/tauri.conf.json` | App name, installer, icons, updater |
| `splash/index.html` | The "Starting Apex" screen |
| `engine/apex-engine.spec` | PyInstaller recipe for the engine |
| `scripts/build-engine.ps1`, `.sh` | Build the UI and the engine for bundling |
| `icon-source.png` | The 1024 px source for every icon size (`npm run icons`) |
