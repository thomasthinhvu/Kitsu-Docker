"""Atomic JSON configuration, pages/profiles, hotkeys, and companion API settings."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from kitsu_docker.app_registry import AppEntry, get_builtin_apps, get_default_macro_apps


CONFIG_DIR = Path.home() / ".kitsu_docker"
CONFIG_FILE = CONFIG_DIR / "config.json"


@dataclass
class DeckPage:
    """A Stream Deck page/profile holding an ordered list of app/macro IDs."""

    id: str
    name: str
    app_ids: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DeckPage":
        return cls(
            id=str(data.get("id", "page_1")),
            name=str(data.get("name", "Page")),
            app_ids=[str(x) for x in data.get("app_ids", [])],
        )


@dataclass
class DockConfig:
    """Persistent configuration for KITSU DOCKER."""

    version: str = "1.01"
    # Window geometry & behavior
    window_x: int = 120
    window_y: int = 80
    window_width: int = 860
    window_height: int = 190
    always_on_top: bool = True
    lock_geometry: bool = False
    snap_to_edges: bool = True
    snap_threshold_px: int = 12
    opacity: float = 0.96
    start_minimized: bool = False
    auto_hide_edge: bool = False
    start_with_windows: bool = False

    # Layout & Appearance
    layout_mode: str = "auto"  # auto | horizontal | vertical | grid_4x2 | grid_2x4 | grid_3x3
    theme: str = "score_studio"
    theme_style_override: str = ""  # "" | "studio" | "hud"
    theme_overrides: Dict[str, str] = field(default_factory=dict)
    custom_themes: Dict[str, Dict[str, str]] = field(default_factory=dict)
    score_studio_migrated: bool = True
    running_animation: str = "plasma_orbit"  # plasma_orbit | pulse_aura | scanline | minimal
    show_telemetry: bool = True

    # Performance & Runtime
    warm_pool_enabled: bool = True
    warm_pool_size: int = 2
    poll_interval_ms: int = 1000
    telemetry_interval_ms: int = 1800
    custom_python_exe: str = ""

    # Enhancement #2: Global Quick-Summon Hotkey
    hotkey_enabled: bool = True
    hotkey_combo: str = "Ctrl+Alt+K"
    summon_near_cursor: bool = True
    summon_auto_hide: bool = False

    # Enhancement #5: Companion HTTP API
    companion_enabled: bool = True
    companion_host: str = "127.0.0.1"
    companion_port: int = 47900
    companion_token: str = ""

    # Enhancement #3: Multi-Page / Profiles & Plugins folder
    active_page_index: int = 0
    plugins_target_page: str = "kitsu_core"  # "kitsu_core" | "plugins"
    pages: List[DeckPage] = field(default_factory=list)
    apps: List[AppEntry] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["pages"] = [p.to_dict() for p in self.pages]
        data["apps"] = [a.to_dict() for a in self.apps]
        return data

    @classmethod
    def default(cls) -> "DockConfig":
        builtins = get_builtin_apps()
        macros = get_default_macro_apps()
        all_apps = builtins + macros
        pages = [
            DeckPage(
                id="kitsu_core",
                name="KITSU CORE",
                app_ids=[a.id for a in builtins],
            ),
            DeckPage(
                id="dcc_macros",
                name="DCC & MACROS",
                app_ids=[a.id for a in macros],
            ),
        ]
        return cls(pages=pages, apps=all_apps)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DockConfig":
        defaults = cls.default()
        known = {f.name for f in cls.__dataclass_fields__.values()} - {"pages", "apps"}
        kwargs = {k: v for k, v in data.items() if k in known}
        if not data.get("score_studio_migrated", False):
            if kwargs.get("theme", "cyber_obsidian") == "cyber_obsidian":
                kwargs["theme"] = "score_studio"
            kwargs["score_studio_migrated"] = True

        raw_apps = data.get("apps")
        if isinstance(raw_apps, list) and raw_apps:
            apps = [AppEntry.from_dict(item) for item in raw_apps if isinstance(item, dict)]
            for item in apps:
                if item.id == "jkrender" and item.label in ("JKRENDER+", "TRender+", "JKrender+"):
                    item.label = "RENDER+"
        else:
            apps = defaults.apps

        # Ensure all 8 built-in apps exist and migrate broken KPM env/ipc from v1.01-1.03
        existing_ids = {a.id for a in apps}
        for b in defaults.apps:
            if b.builtin and b.id not in existing_ids:
                apps.append(b)
            elif b.id == "kpm":
                for a in apps:
                    if a.id == "kpm":
                        if a.env_overrides.get("PRISM_LIBS", "").endswith("PythonLibs"):
                            a.env_overrides = dict(b.env_overrides)
                        if a.ipc_kind == "prism_tray":
                            a.ipc_kind = "none"

        raw_pages = data.get("pages")
        if isinstance(raw_pages, list) and raw_pages:
            pages = [DeckPage.from_dict(p) for p in raw_pages if isinstance(p, dict)]
        else:
            pages = defaults.pages

        cfg = cls(**kwargs, pages=pages, apps=apps)
        if cfg.active_page_index < 0 or cfg.active_page_index >= len(cfg.pages):
            cfg.active_page_index = 0
        return cfg

    def get_app(self, app_id: str) -> Optional[AppEntry]:
        for app in self.apps:
            if app.id == app_id:
                return app
        return None

    def get_active_page(self) -> DeckPage:
        if not self.pages:
            self.pages = DockConfig.default().pages
        idx = max(0, min(self.active_page_index, len(self.pages) - 1))
        return self.pages[idx]

    def get_page_apps(self, page_index: Optional[int] = None) -> List[AppEntry]:
        if not self.pages:
            return [a for a in self.apps if a.enabled]
        idx = self.active_page_index if page_index is None else page_index
        idx = max(0, min(idx, len(self.pages) - 1))
        page = self.pages[idx]
        by_id = {a.id: a for a in self.apps if a.enabled}
        return [by_id[aid] for aid in page.app_ids if aid in by_id]


def load_config(path: Optional[Path] = None) -> DockConfig:
    """Load DockConfig from disk, falling back cleanly to defaults."""
    target = path or CONFIG_FILE
    if not target.exists():
        cfg = DockConfig.default()
        save_config(cfg, target)
        return cfg
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return DockConfig.from_dict(raw)
    except Exception:
        pass
    return DockConfig.default()


def save_config(cfg: DockConfig, path: Optional[Path] = None) -> None:
    """Atomically write DockConfig to JSON on disk."""
    target = path or CONFIG_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(cfg.to_dict(), indent=2, ensure_ascii=False)
    fd, tmp_name = tempfile.mkstemp(prefix=".kitsu_cfg_", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
