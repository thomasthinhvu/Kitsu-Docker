# KITSU DOCKER — Sci-Fi Stream-Deck Pipeline Launcher (Master Implementation Plan)

> **Target Directory:** `C:\Users\Admin\.nuke\nuke\apps\VIBE_CODE\KITSU DOCKER`  
> **Version:** `1.01` (`- [26-12-02]`)  
> **Platforms:** Windows, macOS, Linux (Python 3 + PySide6, self-bootstrapping with `KPM 1.0\Python313` + `PythonLibs` or system Python 3)  
> **License & Docs:** MIT `LICENSE`, `VERSION`, bilingual GitHub-style `README.md` (English) & `README.vi.md` (Vietnamese) with language switcher tabs and `## My Modification update` changelog.

---

## 1. Goal & Core Engineering Pillars

Build **KITSU DOCKER** — an ultra-fast, crash-isolated, cross-platform Sci-Fi Futuristic **Stream Deck-style Launcher Dock** uniting all **8 VIBE_CODE VFX pipeline tools** plus full **v1.01 Pro Enhancements (#1–#5)**:

1. **Zero-Freeze / Zero-Crash Isolation**: Every launched app runs in a completely detached OS process (`DETACHED_PROCESS` on Windows / `start_new_session=True` on macOS & Linux). All process polling, TCP/HTTP IPC probes, window enumeration, and telemetry run in background threads (`QThread`).
2. **Hyper-Speed Launch Architecture (3 Tiers)**:
   - **Tier 1 — Instant Focus / IPC Wake (`< 10 ms`)**: Clicking an already-running app immediately raises & focuses its existing window (native TCP/HTTP IPC or OS window handle) instead of spawning duplicates. (`Shift + Click` or Right-Click -> `Launch New Instance` forces a new window.)
   - **Tier 2 — Hyper-Warm Standby Pool (`~80–150 ms`)**: A lightweight pre-warmed standby Python + `PySide6` worker process sits ready in RAM (~50 MB, toggleable in Settings). Launching pure-PySide6 tools dispatches `{script, cwd, args, env}` over localhost loopback in `< 1 ms` and asynchronously spawns the next standby slot.
   - **Tier 3 — Zero-Shell Direct Spawn**: Bypasses `.bat`/shell wrappers by invoking cached `pythonw.exe` / `.venv` executables directly.
3. **CRITICAL Python Runtime Bootstrap Note**:
   - `C:\Users\Admin\.nuke\nuke\apps\VIBE_CODE\KITSU-PROJECT-manager\KPM 1.0\Python313` is a Windows embeddable Python (`python313._pth`), which **ignores `PYTHONPATH` environment variables**.
   - Therefore, KITSU DOCKER's `main.py`, `warm_worker.py`, and `launcher.py` bootstrapper MUST explicitly insert `KPM 1.0\PythonLibs\Python3\PySide` and `KPM 1.0\PythonLibs\Python3` into `sys.path` inside Python.
   - `autoMedia\exr-converter` requires `OpenImageIO`, `PyOpenColorIO`, and `PyAV`, so it MUST launch using its own `exr-converter\.venv-portable` or `exr-converter\.venv` Python with `cwd=exr-converter` (so `pyproject.toml` resolves cleanly).
4. **0% Idle CPU**: A single shared `QTimer` drives animations *only* while at least one button is hovered, booting, or active (or telemetry HUD is visible); otherwise animation clock pauses cleanly.

---

## 2. Verified 8-App Registry & Bespoke Sci-Fi Vector Icons

All icons are rendered procedurally via `QPainterPath` so they scale infinitely with razor-sharp edges at any dock size.

| # | App ID | Deck Label | Accent Color | Bespoke Vector Icon | Entry Script & Runtime | Running / Focus Detection |
|---|---|---|---|---|---|---|
| 1 | `kpm` | `KPM HUB` | Cyber Cyan `#00E5FF` | **Hexagonal Holographic Core** (nested hexagons + orbital pipeline nodes) | `..\KITSU-PROJECT-manager\KPM 1.0\Scripts\PrismCore.py` via `KPM 1.0\Python313\pythonw.exe` (`PRISM_ROOT`, `PRISM_LIBS`, `PRISM_USER_PREFS` set) | PID + Window title `"Kitsu Project Manager"` + optional `PrismTray` port `7571` |
| 2 | `kitsu_data_tools` | `DATA SYNC` | Electric Teal `#00FFA6` | **Quantum Transfer Rings** (twin cyber arrows + high-speed data blocks) | `..\Kitsu-Data-tools2.0\data_kitsu_tools.py` (Hyper-Warm / KPM Python313) | PID + Window title `"Data Kitsu Tools"` |
| 3 | `kitsu_feedback` | `FEEDBACK` | Neon Magenta `#FF2E93` | **HUD Reticle + Laser Stylus** (viewfinder corners + glowing annotation pen) | `..\Kitsu-Feedback\kitsu_feedback.py` (Hyper-Warm / KPM Python313) | `~/.kitsu-feedback/ipc.json` TCP `{"action":"show"}` + PID + title `"Kitsu Feedback"` |
| 4 | `jkrender` | `JKRENDER+` | Reactor Amber `#FF9500` | **Chunked Fusion Reactor** (segmented progress bars + lightning core) | `..\JKrender\run_app.py` (Hyper-Warm / KPM Python313) | TCP `127.0.0.1:47360` + PID + title `"JKrender+"` |
| 5 | `nuke_render_mgr` | `NUKE FARM` | Plasma Orange `#FF5500` | **Nuclear Node Matrix** (trefoil render core + multi-worker bars) | `..\NUKE RENDER MANAGER\run_app.py` (Hyper-Warm / KPM Python313) | `~/.nuke_render_manager/live_bridge/standalone.json` `GET /ping` + PID + title `"Nuke Render Manager"` |
| 6 | `automedia` | `EXR MEDIA` | Ultraviolet `#A855F7` | **Spectral Prism Converter** (layered EXR planes + play chevron) | `..\autoMedia\exr-converter\main.py` via `.venv-portable` / `.venv` (`cwd=exr-converter`) | PID + Window title `"EXR Converter"` |
| 7 | `autocollect` | `COLLECT` | Solar Lime `#84CC16` | **Cryo-Archive Vault Cube** (isometric cyber cube + inward magnet arrows) | `..\autocollect\autoCollect\app.py` (Hyper-Warm / KPM Python313) | PID + Window title `"autoCollect"` |
| 8 | `autowrite` | `AUTOWRITE` | Holo Blue `#3B82F6` | **Pipeline Write Node + Quill** (beveled Nuke node box + glowing output beam) | `..\autowrite\autoWrite_universal\portable_preview.py` (Hyper-Warm / KPM Python313) + Right-click *Launch Portable Nuke* | PID + Window title `"autoWrite"` |

---

## 3. Sci-Fi UI, Responsive Resizing & Live Active Animations

1. **Frameless Translucent HUD & 8-Direction Free Resize**:
   - Drag any of the 4 edges or 4 corners to resize to **any** width/height or aspect ratio (`8×1` horizontal bar, `1×8` vertical rail, `4×2`, `2×4`, `3×3`, micro strip, or large HUD pad).
   - Auto-collapses the top title bar when resized ultra-thin so narrow strips remain clean.
   - Magnetic screen-edge snapping (`12 px` threshold) + optional `Always on Top` + `Lock Position & Size`.
2. **Responsive Grid Solver (`compute_optimal_grid`)**:
   - Dynamically computes `(cols, rows)` from `(item_count, width, height)` unless overridden by `layout_mode` (`auto`, `horizontal`, `vertical`, `grid_4x2`, `grid_2x4`, `grid_3x3`).
   - **4 Scale Tiers** per button: `Micro (<48px)` (icon + status LED), `Compact (48–75px)` (icon + label), `Deck (76–129px)` (chamfered keycap + glass sheen + HUD brackets + icon + label + LED), `Expanded (>=130px)` (adds subtitle, instance badge `×2`, and live RAM MB).
3. **Live Active & Booting Animations**:
   - `IDLE`: Sleek dark cyber-obsidian keycap with subtle rim.
   - `HOVER`: Illuminated neon edge + glowing corner brackets.
   - `LAUNCHING` (`BOOTING`): High-speed rotating orbital scanner arc + shimmer sweep.
   - `RUNNING`: Illuminates button tint & icon glow + selectable animation (`Plasma Orbit` traveling border beam, `Pulse Aura` breathing halo, `Scanline Sweep`, or `Minimal`) + online LED + instance count badge.
4. **Right-Click Menus & 4-Tab Settings Dialog**:
   - Per-button right-click: `Launch / Bring to Front`, `Launch New Instance`, `Restart App`, `Stop / Kill Process`, `Open Folder`, `Edit Button...`.
   - Dock right-click: `Always on Top`, `Lock Position & Size`, `Layout Mode`, `Theme Preset` (5 Sci-Fi themes), `Page / Profile Switcher`, `Settings...`, `Minimize to Tray`, `Quit`.
   - Settings tabs: **General**, **Appearance & Animation**, **Performance** (Hyper-Warm pool, poll rate, Python runtime), **Apps & Macros Manager**.

---

## 4. Merged v1.01 Pro Enhancements (#1–#5)

All 5 enhancements requested by the user are included in `v1.01`:

### Enhancement #1: Drag-and-Drop File Routing onto Dock Buttons
- Dropping `.nk` / `.nknc` / `.nkind` onto `JKRENDER+`, `NUKE FARM`, or `COLLECT` (`--script <path>`) launches/focuses that tool pre-loaded with the dropped script.
- Dropping `.exr` folders or `.mov`/`.mp4`/`.mxf` files onto `EXR MEDIA` launches `EXR Converter` with `--open <path>`.
- Dropping files onto `KPM HUB` or `DATA SYNC` opens/copies path as appropriate.
- Visual drop highlight ring illuminates the target button during drag-over.

### Enhancement #2: Global Quick-Summon Hotkey (`Ctrl+Alt+K` default, configurable)
- Cross-platform global hotkey listener:
  - Windows: `RegisterHotKey` via `ctypes` (zero extra deps, clean unregister on exit).
  - macOS / Linux: optional `pynput`/X11 hook with graceful fallback + CLI/IPC `--summon` trigger so OS-level shortcuts also work everywhere.
- Summons KITSU DOCKER centered/anchored near cursor (or remembered position), raises to front, and optionally auto-hides after launching an app (`Summon Auto-Hide` toggle in Settings).

### Enhancement #3: Multi-Page / Profiles + 1-Click Macro Buttons (Stream Deck Pages)
- Page/Profile bar (or compact page dots in micro mode) + `1..9` keyboard shortcuts & mouse wheel on page bar:
  - **Page 1 — `KITSU CORE`**: All 8 VIBE_CODE plugins.
  - **Page 2 — `DCC & MACROS`**: Editable page with **1-Click Macro Buttons** (e.g., `"Start Comp Session"` launching `KPM + JKrender+ + Kitsu Feedback` in sequence with staggered 150 ms dispatch) plus quick slots for Nuke, DaVinci Resolve, Kitsu Web, Project Root, and custom tools.
- Users can add/rename/reorder pages and create custom multi-app Macro actions in the Settings Apps Manager.

### Enhancement #4: Live Mini System Telemetry HUD (CPU / RAM / GPU %)
- Lightweight background sampler inside `monitor.py` (using `psutil` from `KPM 1.0\PythonLibs\Python3` + Windows PDH / `nvidia-smi` fallback for GPU % when available, throttled to every 1.5–2.0 s).
- Renders a compact Sci-Fi telemetry strip (`CPU 18% • RAM 42% • GPU 12%`) in the dock footer/header when the window is wide enough (auto-hides in ultra-compact mode, toggleable in Settings).

### Enhancement #5: Local HTTP / WebSocket Companion API (`127.0.0.1:47900`)
- Lightweight background `ThreadingHTTPServer` (toggleable in Settings, bound to `127.0.0.1` by default with optional LAN bind + bearer token for mobile/tablet Stream Deck control):
  - `GET /api/status` -> returns dock version, active page, all apps & live `state` / `pids` / `memory_mb`, plus system telemetry.
  - `POST /api/launch/<app_id>` -> triggers instant focus/launch (supports `{"force_new": true, "args": [...]}`).
  - `POST /api/stop/<app_id>` -> terminates running app process(es).
  - `POST /api/page/<index_or_name>` -> switches active Stream Deck page.
  - `GET /` -> serves a sleek mobile-friendly **HTML5 Sci-Fi Web Deck** so an iPad/phone on local Wi-Fi can act as a live wireless Stream Deck!

---

## 5. Planned File Structure (`C:\Users\Admin\.nuke\nuke\apps\VIBE_CODE\KITSU DOCKER\`)

```text
KITSU DOCKER/
├── PLAN.md                          # This master blueprint
├── main.py                          # Entry point, sys.path bootstrap, single-instance IPC, crash log
├── KITSU_DOCKER.bat                 # Windows launcher
├── KITSU_DOCKER.vbs                 # Zero-console Windows launcher
├── KITSU_DOCKER.sh                  # Linux launcher
├── KITSU_DOCKER.command             # macOS launcher
├── VERSION                          # 1.01
├── LICENSE                          # MIT License
├── README.md                        # English GitHub docs + My Modification update
├── README.vi.md                     # Vietnamese GitHub docs + My Modification update
├── kitsu_docker/
│   ├── __init__.py
│   ├── config.py                    # Atomic JSON settings, pages/profiles, hotkeys, companion API config
│   ├── app_registry.py              # 8 built-in VIBE_CODE apps + Macro & Custom app schemas
│   ├── platform_bridge.py           # Cross-platform PID, window enum/focus, global hotkey (Win32/macOS/Linux)
│   ├── warm_worker.py               # Standby Python+PySide6 worker for ~100ms launches
│   ├── launcher.py                  # HyperLaunchEngine (Focus -> Warm Pool -> Direct Popen + Macros + Drop routing)
│   ├── monitor.py                   # Background QThread (app states, IPC ping, per-app RAM, CPU/RAM/GPU telemetry)
│   ├── companion_server.py          # Local HTTP Companion API + mobile Web Deck UI (127.0.0.1:47900)
│   ├── themes.py                    # 5 Sci-Fi HUD palettes
│   ├── icons.py                     # Procedural QPainterPath vector icons + app/tray icon generator
│   └── widgets/
│       ├── __init__.py
│       ├── deck_button.py           # Chamfered Stream Deck keycap + animations + drag-and-drop highlight
│       ├── responsive_grid.py       # Optimal grid solver + drag-reorder
│       ├── docker_window.py         # Frameless 8-edge resize HUD + page bar + telemetry + context menu + tray
│       └── settings_dialog.py       # 4-tab Settings, Macro & App Manager dialog
└── tests/
    └── test_kitsu_docker.py         # Offline automated suite (grid, registry, icons, UI resize, companion API, QThread teardown)
```

---

## 6. Verification Plan

1. **Automated Offline Test Suite**:
   ```powershell
   & "C:\Users\Admin\.nuke\nuke\apps\VIBE_CODE\KITSU-PROJECT-manager\KPM 1.0\Python313\python.exe" -u "C:\Users\Admin\.nuke\nuke\apps\VIBE_CODE\KITSU DOCKER\tests\test_kitsu_docker.py"
   ```
   Verify: all tests pass (`OK`) with zero Qt warnings, zero `SyntaxWarning`, and zero `QThread: Destroyed while thread is still running`.
2. **Manual Verification**:
   - Launch via `KITSU_DOCKER.vbs` / `KITSU_DOCKER.bat`.
   - Resize across `8×1`, `1×8`, `4×2`, `2×4`, `3×3`, and micro sizes.
   - Test all 8 app launches, live `Booting -> Running` animations, second-click instant focus, Drag & Drop `.nk`/`.exr`, Global Hotkey `Ctrl+Alt+K`, Multi-Page + Macro button, Telemetry HUD, and Companion API `http://127.0.0.1:47900/api/status`.
