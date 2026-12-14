# KITSU DOCKER — Sci-Fi Stream-Deck Pipeline Launcher

**English** | [Tiếng Việt](README.vi.md)

> **Version:** `1.35` | **Platform:** Windows, macOS, Linux (`Python 3 + PySide6`) | **License:** [MIT License](LICENSE)

**KITSU DOCKER** is an ultra-fast, crash-isolated, cross-platform **Sci-Fi Futuristic Stream-Deck Launcher Dock** uniting all **8 VIBE_CODE VFX pipeline tools** with a 3-tier hyper-launch engine, responsive 8-direction free resize, procedural vector icons, and 5 Pro Enhancements (`#1`–`#5`).

---

## Key Features

- **Zero-Freeze / Zero-Crash Isolation**: Every launched app runs in a completely detached OS process (`DETACHED_PROCESS` on Windows, `start_new_session=True` on macOS/Linux).
- **3-Tier Hyper-Speed Launch Architecture**:
  1. **Tier 1 — Instant Focus / IPC Wake (`< 10 ms`)**: Raises & focuses already-running windows via native Win32/macOS/Linux focus or TCP/HTTP IPC (`Shift+Click` forces a new instance).
  2. **Tier 2 — Hyper-Warm Standby Pool (`~80–150 ms`)**: Pre-warmed `Python + PySide6` standby worker in RAM dispatches pure-PySide6 tools over localhost loopback in `< 1 ms`.
  3. **Tier 3 — Zero-Shell Direct Spawn**: Invokes `pythonw.exe` / `.venv` executables directly with explicit `PythonLibs` `sys.path` bootstrapping.
- **8 Verified VIBE_CODE Pipeline Tools**:
  - `KPM HUB` (`PrismCore.py`), `DATA SYNC` (`data_kitsu_tools.py`), `FEEDBACK` (`kitsu_feedback.py`), `RENDER+` (`JKrender/run_app.py`), `NUKE FARM` (`NUKE RENDER MANAGER/run_app.py`), `EXR MEDIA` (`autoMedia/exr-converter/main.py`), `COLLECT` (`autocollect/autoCollect/app.py`), `AUTOWRITE` (`autowrite/autoWrite_universal/portable_preview.py`).
- **v1.01 Pro Enhancements (#1–#5)**:
  - **#1 Drag-and-Drop File Routing**: Drop `.nk` / `.nknc` / `.nkind` / `.exr` / `.mov` / folders directly onto dock buttons.
  - **#2 Global Quick-Summon Hotkey (`Ctrl+Alt+K`)**: Native Win32 `RegisterHotKey` + CLI `--summon` IPC.
  - **#3 Multi-Page Profiles & 1-Click Macros**: Switch between `KITSU CORE` and `DCC & MACROS` (or custom pages) with `1..9` keys or mouse wheel.
  - **#4 Live Mini System Telemetry HUD**: Real-time `CPU % • RAM % • GPU %` in the dock header.
  - **#5 Local HTTP Companion API & HTML5 Web Deck (`127.0.0.1:47900`)**: Control your dock wirelessly from a phone/tablet or external scripts (`GET /api/status`, `POST /api/launch/<app_id>`, `POST /api/stop/<app_id>`, `POST /api/page/<index_or_name>`).

---

## Quick Start

- **Windows (Zero-Console):** Double-click `KITSU_DOCKER.vbs` (or run `KITSU_DOCKER.bat`).
- **macOS / Linux:** Run `./KITSU_DOCKER.command` or `./KITSU_DOCKER.sh`.
- **Automated Tests:**
  ```powershell
  & "C:\Users\Admin\.nuke\nuke\apps\VIBE_CODE\KITSU-PROJECT-manager\KPM 1.0\Python313\python.exe" -u "tests\test_kitsu_docker.py"
  ```

---

## My Modification update

- [26-12-14]
  - **Version 1.35:** Rename `JKRENDER+` / `TRender+` to **`RENDER+`** across `KITSU DOCKER` (`app_registry.py`, `config.py` migration), the `JKrender/` app (`TRender.py`, `trender_ui_plus.py`, `TRender_NukeIntegration.py`, `run_app.py`, `README.md`, `README.vi.md`, `INSTALL.txt`, `RENDER+.bat`), all HTML manuals (`docs/manual/*.html` — preserving original author Jan Kanta's credit & links), `Kitsu-Data-tools2.0`, and `KPM 1.0`; also replace the lightning bolt icon with a dedicated **Render Frame + Play + 3 Chunk Bars** icon in both `icons.py` and `TRender.make_icon()`.
  - **Version 1.34:** Upgrade `Liquid Glass` to **Glossy Crystal 3D** (hollow transparent crystal icon cubes with double bevel walls, specular corner glints, and diagonal prism flares) and add a **4-layer Mechanical Switch Press Animation** (`QVariantAnimation` `75ms` press-in / `135ms` `OutBack` spring-back with recessed socket, `0.948×` perspective shrink, `+2.8px` Y-drop, concave inner shadow, and actuation rim flash) across all themes + header pill `:pressed` states (`22/22` tests OK).
  - **Version 1.33:** Rebuild `Liquid Glass` into **Liquid Glass (Dark Smoked)** matching the dark smoked glass reference: translucent smoked glass shell & cards with top sheen, bottom-right app-colored caustic glow, 3D specular rim, and 3D glossy liquid-glass icon cubes (`21/21` tests OK).
  - **Version 1.32:** Add 2 new material-rendered UI themes to **KITSU DOCKER**: **Liquid Glass (Iridescent)** (`style_mode="liquid_glass"` — frosted translucent glass shell with lavender/aqua/peach iridescent blooms, glossy specular rim, and `#7C5CFC` pill tabs) and **Deep Teal Neumorph** (`style_mode="deep_teal_neumorph"` — tactile raised/inset 2-light-source Neumorphism using the `#0B3037` ↔ `#134E5E` Deep Teal Silk palette, specular top-edge highlight, and `#5CE1E6` Aqua Silk accents), with full `ThemeStudioDialog`, `SettingsDialog`, and unit test coverage (`21/21 OK`).
- [26-12-07]
  - **Version 1.31:** Add **Global Theme & Color Studio** (`theme_sync.py`, `theme_studio_dialog.py`, header `🎨` button + right-click menu) with full color-wheel & `#RRGGBB` hex customization for every role (surfaces, sunken inputs, buttons, borders, accents with auto-contrast, typography, status), live mini-preview, custom presets + JSON import/export, and real-time `shared_theme.json` sync across `KITSU DOCKER`, HTML5 Web Deck, and all 8 VIBE_CODE plugins (`QFileSystemWatcher` hot-reload); also upgrade editable inputs (`COPY FROM`, `PASTE TO`, `Filter shots...`) to recessed sunken wells (`#111216`) and fix transparent `QCheckBox`/`QLabel` rendering inside `QGroupBox`.
  - **Version 1.30:** Redesign **KITSU DOCKER** and all **8 VIBE_CODE pipeline tools** in the unified **Score Studio (Pro Dark)** aesthetic (`#18191D` matte charcoal canvas, `#202227` header/panels, `#23262D` cards with `1px` `#2E3138` hairline borders, `#F3C669` Warm Gold active pills/CTAs, `#0A84FF` selection highlight, `#49C5B6` dashed drop-zones, and slim `6px` scrollbars): set `score_studio` as default preset in `themes.py`/`config.py` (with automatic migration from old default and 5 legacy Sci-Fi presets preserved in Settings), added rounded Pro Studio keycaps + squircle icon badges in `DeckButton`, updated `DockerWindow` and HTML5 Web Deck (`companion_server.py`), and restyled `Kitsu-Feedback`, `Kitsu-Data-tools2.0`, `JKrender+`, `NUKE RENDER MANAGER`, `autoMedia`, `autocollect`, `autowrite`, and `KPM 1.0`.

- [26-12-05]
  - **Version 1.21:** Major UX, performance & ergonomics upgrade: fix `ResponsiveDeckGrid.resizeEvent` layout cache, cache `DeckButton` chamfered `QPainterPath`, upgrade Hyper-Warm pool to 2 parallel standby slots (configurable `1–3`), add tactile button press + `×N` instance badge, add floating HUD status toast, add `Ctrl+K` / `/` Command Palette, add `Ctrl+Drag` button reordering, add per-button `Edit Button...` dialog, add optional `Auto-Hide Edge Drawer`, add 1-click `Start with Windows` (`HKCU\...\Run`), and upgrade HTML5 Web Deck with Kitsu SSO status, Force Sync, and Stop buttons.
  - **Version 1.20:** Add `Plugins/` drop-in auto-discovery engine (`plugin_loader.py` + `Plugins/README.txt`) with zero-config detection of `.bat`/`.sh`/`.py`/`.exe`/`.venv`, optional `plugin.json` manifest overrides, custom `icon.png`/`icon.ico` rendering in `DeckButton`, automatic merging into `KITSU CORE`, built-in override support for portable deployments, live `QFileSystemWatcher` hot-reload, `Open Plugins Folder` / `Rescan Plugins` menu actions, and unit tests (`test_plugin_loader.py`).
- [26-12-03]
  - **Version 1.14:** Auto-upgrade stale background `KITSU DOCKER` instances when launching `KITSU_DOCKER.bat`/`.vbs` (version-aware single-instance IPC in `main.py`), and escape `&` in `Lock Position && Size` and `Info && Changelog...` menu labels.
  - **Version 1.13:** Fix `Data Kitsu Tools` SSO startup when `session.json` is absent, preserve real Kitsu web URL in `KPM HUB` `getRemoteUrl()`, isolate `KitsuEdgeGateway` cache keys per user with automatic 7-day / 200 MB pruning, add Live Cache Stats Tooltip on the dock Kitsu button, add 1-click `Check Health` in Settings -> Apps & Macros, add live Active Project sync to `Kitsu-Feedback`, and add E2E plugin SSO tests.
  - **Version 1.12:** Make `Login Kitsu` button always visible in the dock header and add `Kitsu SSO Login / Account...`, `Force Sync Kitsu Cache`, and `Logout Kitsu` to both the dock right-click menu and system tray menu; also fix `kitsu_cfg` `NameError` in `Kitsu-Data-tools2.0/data_kitsu_tools.py` so `DATA SYNC` launches cleanly.
  - **Version 1.11:** Add centralized **Kitsu SSO & Local Edge Cache Gateway** (`kitsu_auth.py`, `kitsu_gateway.py`, `kitsu_sync.py`, `kitsu_login_dialog.py`): permanent DPAPI-encrypted login with Logout, Active Project selector & Force Sync on the dock, L1 RAM + L2 SQLite WAL + Thumbnail disk cache, Stale-While-Revalidate, Singleflight coalescing, multipart upload passthrough, Write-Through Invalidation, `Kitsu-Feedback` IPC token wake fix, and fallback-safe SSO adapters across `Kitsu-Feedback v1.10`, `Kitsu-Data-tools2.0`, `JKrender+`, and `KPM HUB`.
  - **Version 1.10:** Add a bright green circular running indicator at the bottom-right corner of active plugin icons, and boost UI responsiveness 100× via HiDPI `QPixmap` icon caching, cached font fitting, non-blocking 90 ms hover tooltips, async app launching off the GUI thread, guarded header visibility updates, and 95%-lighter candidate-only OS process scanning.
- [26-12-02]
  - **Version 1.05:** Add `Info & Changelog` button (`i`) in the dock header, tray, and context menus with `About me` (Thomas Thinh Vu contacts, Binance QR, BSC wallet copy, current version) and `Change log` tabs matching Data Kitsu Tools.
  - **Version 1.04:** Fix `KPM HUB` launch by setting `PRISM_LIBS` to `KPM 1.0`, `PRISM_USER_PREFS` to `KPM 1.0/UserPrefs`, `PRISM_USE_PLUGIN_CONFIG=0`, and removing the blocking `prism_tray` IPC short-circuit (with automatic config migration), plus add an interactive App Path & Runtime Editor (`Label`, `Subtitle`, `Script/Target`, `Working Dir`, `Python Exe`, `Runtime Mode`) in Settings -> Apps & Macros.
  - **Version 1.03:** Smooth resize performance by caching `(cols, rows)` in `ResponsiveDeckGrid.relayout()`, auto-persist window position & size on move/resize, show instant hover tooltip with plugin name on `DeckButton`, auto-shrink button label/subtitle font size to fit narrow buttons without clipping, and escape `&` in page button labels (`DCC & MACROS`).
  - **Version 1.02:** Fix multi-monitor mixed-DPI & mixed-resolution UI distortion/unresponsiveness using native OS `startSystemMove`/`startSystemResize`, `PassThrough` High-DPI policy, `QPainter` alpha opacity (removing `WS_EX_LAYERED` conflict), `screenChanged`/`DevicePixelRatioChange` backing-store refresh & screen clamping, `Alt + Drag` anywhere, and progressive header collapse.
  - **Version 1.01:** Initial complete release of KITSU DOCKER with all 8 VIBE_CODE pipeline tools, 3-tier hyper-launch engine (`warm_worker.py`), responsive 8-direction resize HUD, 5 Sci-Fi themes, procedural `QPainterPath` vector icons, and all 5 Pro Enhancements (#1 Drag-and-Drop, #2 Global Hotkey `Ctrl+Alt+K`, #3 Multi-Page & Macros, #4 Live Telemetry HUD, #5 Companion HTTP API & HTML5 Web Deck).

## License

This project is licensed under the [MIT License](LICENSE).
