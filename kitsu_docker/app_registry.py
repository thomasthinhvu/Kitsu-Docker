"""Verified 8-App VIBE_CODE registry + Macro & Custom app schemas."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional


DOCK_DIR = Path(__file__).resolve().parent.parent
VIBE_CODE_ROOT = DOCK_DIR.parent
PLUGINS_DIR = DOCK_DIR / "Plugins"


@dataclass
class AppEntry:
    """Definition of a dock button (built-in app, custom tool, or 1-click macro)."""

    id: str
    label: str
    subtitle: str
    accent_color: str
    icon_id: str
    kind: str = "app"  # "app" | "macro" | "url" | "folder"
    script_path: str = ""
    working_dir: str = ""
    runtime_mode: str = "warm_kpm"  # "warm_kpm" | "kpm_python" | "venv_python" | "system_exe"
    python_exe: str = ""
    args: List[str] = field(default_factory=list)
    env_overrides: Dict[str, str] = field(default_factory=dict)
    window_titles: List[str] = field(default_factory=list)
    ipc_kind: str = "none"  # "none" | "tcp_json" | "http_ping" | "tcp_wake" | "prism_tray"
    ipc_host: str = "127.0.0.1"
    ipc_port: int = 0
    ipc_file: str = ""
    ipc_endpoint: str = ""
    drop_extensions: List[str] = field(default_factory=list)
    drop_flag: str = "--script"
    accepts_folders: bool = False
    macro_steps: List[Dict[str, Any]] = field(default_factory=list)
    secondary_actions: List[Dict[str, Any]] = field(default_factory=list)
    icon_path: str = ""
    plugin_source: str = ""  # "" | "plugins_dir"
    enabled: bool = True
    builtin: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AppEntry":
        known = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in known}
        return cls(**filtered)


def resolve_vibe_path(rel_path: str) -> str:
    """Resolve a path relative to VIBE_CODE_ROOT if not already absolute."""
    if not rel_path:
        return ""
    p = Path(rel_path)
    if p.is_absolute():
        return str(p)
    return str((VIBE_CODE_ROOT / p).resolve())


def _find_kpm_root() -> Path:
    in_plugins = PLUGINS_DIR / "KITSU-PROJECT-manager" / "KPM 1.0"
    if (in_plugins / "Python313").is_dir():
        return in_plugins
    return VIBE_CODE_ROOT / "KITSU-PROJECT-manager" / "KPM 1.0"


def get_kpm_python_dir() -> Path:
    return _find_kpm_root() / "Python313"


def get_kpm_python_libs() -> List[str]:
    libs_root = _find_kpm_root() / "PythonLibs" / "Python3"
    return [
        str(libs_root / "PySide"),
        str(libs_root),
    ]


def get_builtin_apps() -> List[AppEntry]:
    """Return the 8 verified VIBE_CODE pipeline tools from PLAN.md."""
    kpm_root = str(VIBE_CODE_ROOT / "KITSU-PROJECT-manager" / "KPM 1.0")
    kpm_prefs = str(Path(kpm_root) / "UserPrefs")

    return [
        AppEntry(
            id="kpm",
            label="KPM HUB",
            subtitle="Kitsu Project Manager",
            accent_color="#00E5FF",
            icon_id="kpm",
            kind="app",
            script_path=resolve_vibe_path("KITSU-PROJECT-manager/KPM 1.0/Scripts/PrismCore.py"),
            working_dir=kpm_root,
            runtime_mode="kpm_python",
            env_overrides={
                "PRISM_ROOT": kpm_root,
                "PRISM_LIBS": kpm_root,
                "PRISM_USER_PREFS": kpm_prefs,
                "PRISM_USE_PLUGIN_CONFIG": "0",
            },
            window_titles=["Kitsu Project Manager", "Prism"],
            ipc_kind="none",
            drop_extensions=[".nk", ".nknc", ".nkind", ".hip", ".ma", ".mb", ".blend"],
            drop_flag="--open",
            accepts_folders=True,
            builtin=True,
        ),
        AppEntry(
            id="kitsu_data_tools",
            label="DATA SYNC",
            subtitle="Kitsu Data Tools 2.0",
            accent_color="#00FFA6",
            icon_id="kitsu_data_tools",
            kind="app",
            script_path=resolve_vibe_path("Kitsu-Data-tools2.0/data_kitsu_tools.py"),
            working_dir=resolve_vibe_path("Kitsu-Data-tools2.0"),
            runtime_mode="warm_kpm",
            window_titles=["Data Kitsu Tools", "Kitsu Data Tools"],
            drop_extensions=[".csv", ".json", ".xlsx", ".nk"],
            drop_flag="--input",
            accepts_folders=True,
            builtin=True,
        ),
        AppEntry(
            id="kitsu_feedback",
            label="FEEDBACK",
            subtitle="Kitsu Review & Notes",
            accent_color="#FF2E93",
            icon_id="kitsu_feedback",
            kind="app",
            script_path=resolve_vibe_path("Kitsu-Feedback/kitsu_feedback.py"),
            working_dir=resolve_vibe_path("Kitsu-Feedback"),
            runtime_mode="warm_kpm",
            window_titles=["Kitsu Feedback"],
            ipc_kind="tcp_json",
            ipc_file=str(Path.home() / ".kitsu-feedback" / "ipc.json"),
            drop_extensions=[".png", ".jpg", ".jpeg", ".mp4", ".mov", ".exr"],
            drop_flag="--open",
            builtin=True,
        ),
        AppEntry(
            id="jkrender",
            label="JKRENDER+",
            subtitle="Chunked Nuke Renderer",
            accent_color="#FF9500",
            icon_id="jkrender",
            kind="app",
            script_path=resolve_vibe_path("JKrender/run_app.py"),
            working_dir=resolve_vibe_path("JKrender"),
            runtime_mode="warm_kpm",
            window_titles=["JKrender+", "JKrender"],
            ipc_kind="tcp_wake",
            ipc_host="127.0.0.1",
            ipc_port=47360,
            drop_extensions=[".nk", ".nknc", ".nkind"],
            drop_flag="--script",
            builtin=True,
        ),
        AppEntry(
            id="nuke_render_mgr",
            label="NUKE FARM",
            subtitle="Nuke Render Manager",
            accent_color="#FF5500",
            icon_id="nuke_render_mgr",
            kind="app",
            script_path=resolve_vibe_path("NUKE RENDER MANAGER/run_app.py"),
            working_dir=resolve_vibe_path("NUKE RENDER MANAGER"),
            runtime_mode="warm_kpm",
            window_titles=["Nuke Render Manager"],
            ipc_kind="http_ping",
            ipc_file=str(Path.home() / ".nuke_render_manager" / "live_bridge" / "standalone.json"),
            ipc_endpoint="/ping",
            drop_extensions=[".nk", ".nknc", ".nkind"],
            drop_flag="--script",
            builtin=True,
        ),
        AppEntry(
            id="automedia",
            label="EXR MEDIA",
            subtitle="autoMedia EXR Converter",
            accent_color="#A855F7",
            icon_id="automedia",
            kind="app",
            script_path=resolve_vibe_path("autoMedia/exr-converter/main.py"),
            working_dir=resolve_vibe_path("autoMedia/exr-converter"),
            runtime_mode="venv_python",
            window_titles=["EXR Converter", "autoMedia"],
            drop_extensions=[".exr", ".mov", ".mp4", ".mxf"],
            drop_flag="--open",
            accepts_folders=True,
            builtin=True,
        ),
        AppEntry(
            id="autocollect",
            label="COLLECT",
            subtitle="autoCollect Archiver",
            accent_color="#84CC16",
            icon_id="autocollect",
            kind="app",
            script_path=resolve_vibe_path("autocollect/autoCollect/app.py"),
            working_dir=resolve_vibe_path("autocollect"),
            runtime_mode="warm_kpm",
            window_titles=["autoCollect", "AutoCollect"],
            drop_extensions=[".nk", ".nknc", ".nkind"],
            drop_flag="--script",
            accepts_folders=True,
            builtin=True,
        ),
        AppEntry(
            id="autowrite",
            label="AUTOWRITE",
            subtitle="autoWrite Universal",
            accent_color="#3B82F6",
            icon_id="autowrite",
            kind="app",
            script_path=resolve_vibe_path("autowrite/autoWrite_universal/portable_preview.py"),
            working_dir=resolve_vibe_path("autowrite/autoWrite_universal"),
            runtime_mode="warm_kpm",
            window_titles=["autoWrite", "AutoWrite"],
            secondary_actions=[
                {
                    "id": "launch_portable_nuke",
                    "label": "Launch Portable Nuke",
                    "script_path": resolve_vibe_path("autowrite/autoWrite_universal/launch_portable_nuke.bat"),
                }
            ],
            builtin=True,
        ),
    ]


def get_default_macro_apps() -> List[AppEntry]:
    """Default Page 2 (DCC & MACROS) entries for Enhancement #3."""
    return [
        AppEntry(
            id="macro_comp_session",
            label="COMP SESSION",
            subtitle="KPM + JKRender + Feedback",
            accent_color="#00E5FF",
            icon_id="macro",
            kind="macro",
            macro_steps=[
                {"app_id": "kpm", "delay_ms": 0},
                {"app_id": "jkrender", "delay_ms": 150},
                {"app_id": "kitsu_feedback", "delay_ms": 150},
            ],
            builtin=False,
        ),
        AppEntry(
            id="macro_render_pipeline",
            label="RENDER SUITE",
            subtitle="Farm + Collect + EXR Media",
            accent_color="#FF5500",
            icon_id="macro",
            kind="macro",
            macro_steps=[
                {"app_id": "nuke_render_mgr", "delay_ms": 0},
                {"app_id": "autocollect", "delay_ms": 150},
                {"app_id": "automedia", "delay_ms": 150},
            ],
            builtin=False,
        ),
        AppEntry(
            id="folder_vibe_code",
            label="VIBE ROOT",
            subtitle="Open VIBE_CODE Folder",
            accent_color="#00FFA6",
            icon_id="folder",
            kind="folder",
            working_dir=str(VIBE_CODE_ROOT),
            builtin=False,
        ),
        AppEntry(
            id="nuke_portable",
            label="PORTABLE NUKE",
            subtitle="Launch Portable Nuke",
            accent_color="#FF9500",
            icon_id="autowrite",
            kind="app",
            script_path=resolve_vibe_path("autowrite/autoWrite_universal/launch_portable_nuke.bat"),
            working_dir=resolve_vibe_path("autowrite/autoWrite_universal"),
            runtime_mode="system_exe",
            window_titles=["Nuke"],
            builtin=False,
        ),
    ]
