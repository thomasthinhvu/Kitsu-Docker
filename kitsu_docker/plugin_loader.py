"""Auto-discovery and manifest loader for KITSU DOCKER/Plugins/."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from kitsu_docker.app_registry import PLUGINS_DIR, AppEntry
from kitsu_docker.config import DeckPage, DockConfig


_ACCENT_PALETTE = [
    "#00E5FF",  # Cyber Cyan
    "#00FFA6",  # Electric Teal
    "#FF2E93",  # Neon Magenta
    "#FF9500",  # Reactor Amber
    "#A855F7",  # Ultraviolet
    "#84CC16",  # Solar Lime
    "#3B82F6",  # Holo Blue
    "#FF5500",  # Plasma Orange
]

_SKIP_SCRIPT_PREFIXES = ("install", "uninstall", "unins", "setup", "build", "test", "clean")

_BUILTIN_ALIASES: Dict[str, str] = {
    "kitsu-project-manager": "kpm",
    "kpm": "kpm",
    "kitsu-data-tools2.0": "kitsu_data_tools",
    "kitsu-data-tools": "kitsu_data_tools",
    "kitsu-feedback": "kitsu_feedback",
    "jkrender": "jkrender",
    "nuke render manager": "nuke_render_mgr",
    "nuke_render_manager": "nuke_render_mgr",
    "automedia": "automedia",
    "autocollect": "autocollect",
    "autowrite": "autowrite",
}


def ensure_plugins_dir(plugins_dir: Optional[Path] = None) -> Path:
    target = plugins_dir or PLUGINS_DIR
    target.mkdir(parents=True, exist_ok=True)
    return target


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", name.strip().lower()).strip("_")
    return s or "app"


def _make_label(name: str) -> str:
    clean = re.sub(r"[_\-]+", " ", name).strip()
    return clean.upper()[:14] if clean else "PLUGIN"


def _pick_accent_and_hints(name: str) -> Tuple[str, str, List[str], str, bool]:
    """Return (accent_color, icon_id, drop_extensions, drop_flag, accepts_folders)."""
    low = name.lower()
    if "nuke" in low or "graph" in low or "nk" in low:
        return ("#3B82F6", "autowrite", [".nk", ".nknc", ".nkind"], "--script", False)
    if "davinci" in low or "resolve" in low or "ae" in low:
        return ("#FF2E93", "automedia", [".xml", ".fcpxml", ".edl", ".drp", ".aep"], "--input", True)
    if "exr" in low or "media" in low or "ffmpeg" in low:
        return ("#A855F7", "automedia", [".exr", ".mov", ".mp4", ".mxf"], "--open", True)
    if "kitsu" in low:
        return ("#00FFA6", "kitsu_data_tools", [], "--open", True)
    if "render" in low:
        return ("#FF9500", "jkrender", [".nk", ".nknc", ".nkind"], "--script", False)
    digest = int(hashlib.md5(low.encode("utf-8")).hexdigest()[:8], 16)
    return (_ACCENT_PALETTE[digest % len(_ACCENT_PALETTE)], "custom", [], "--open", True)


def _find_icon_in_folder(folder: Path) -> str:
    candidates = [
        folder / "icon.png",
        folder / "icon.ico",
        folder / "icon.svg",
        folder / "logo.png",
        folder / "assets" / "icon.png",
        folder / "assets" / "logo.png",
        folder / "resources" / "icon.png",
    ]
    for c in candidates:
        if c.is_file():
            return str(c.resolve())
    return ""


def _is_ignored_script(path: Path) -> bool:
    return path.stem.lower().startswith(_SKIP_SCRIPT_PREFIXES)


def _find_entry_in_folder(folder: Path) -> Tuple[str, str]:
    """Return (entry_path, working_dir) by inspecting folder contents."""
    # 1. Platform launcher scripts in root
    if sys.platform.startswith("win"):
        patterns = ("launch*.bat", "run*.bat", "start*.bat", "*.bat", "*.cmd")
    elif sys.platform == "darwin":
        patterns = ("*.command", "run.sh", "*.sh")
    else:
        patterns = ("run.sh", "launch*.sh", "*.sh")

    for pat in patterns:
        for cand in sorted(folder.glob(pat)):
            if cand.is_file() and not _is_ignored_script(cand):
                return str(cand.resolve()), str(folder.resolve())

    # 2. Common Python entrypoints
    slug = _slugify(folder.name)
    py_candidates = [
        folder / "run_app.py",
        folder / "run.py",
        folder / "main.py",
        folder / "app.py",
        folder / f"{slug}.py",
        folder / "portable_preview.py",
        folder / "src" / "main.py",
        folder / "core" / "cli.py",
    ]
    for cand in py_candidates:
        if cand.is_file():
            return str(cand.resolve()), str(folder.resolve())

    # Any top-level .py that isn't setup.py/conftest.py
    for cand in sorted(folder.glob("*.py")):
        if cand.is_file() and cand.stem.lower() not in ("setup", "conftest", "__init__") and not _is_ignored_script(cand):
            return str(cand.resolve()), str(folder.resolve())

    # 3. Executables in root or dist/
    for pat in ("*.exe", "dist/*.exe", "dist/*/*.exe"):
        for cand in sorted(folder.glob(pat)):
            if cand.is_file() and not _is_ignored_script(cand):
                return str(cand.resolve()), str(folder.resolve())

    return "", str(folder.resolve())


def _infer_runtime_mode(entry_path: str, working_dir: str) -> str:
    if not entry_path.lower().endswith(".py"):
        return "system_exe"
    wd = Path(working_dir) if working_dir else Path(entry_path).parent
    if (wd / ".venv-portable").is_dir() or (wd / ".venv").is_dir():
        return "venv_python"
    return "warm_kpm"


def _load_from_folder(folder: Path) -> Optional[AppEntry]:
    manifest_file = None
    for name in ("plugin.json", "kitsu_plugin.json"):
        cand = folder / name
        if cand.is_file():
            manifest_file = cand
            break

    manifest: Dict[str, Any] = {}
    if manifest_file is not None:
        try:
            raw = json.loads(manifest_file.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                manifest = raw
        except Exception:
            manifest = {}

    entry_raw = str(manifest.get("entry") or manifest.get("script_path") or "").strip()
    if entry_raw:
        ep = Path(entry_raw)
        entry_path = str(ep if ep.is_absolute() else (folder / ep).resolve())
        wd_raw = str(manifest.get("working_dir") or "").strip()
        working_dir = str((folder / wd_raw).resolve()) if wd_raw and not Path(wd_raw).is_absolute() else (wd_raw or str(folder.resolve()))
    else:
        entry_path, working_dir = _find_entry_in_folder(folder)

    if not entry_path:
        return None

    alias_target = _BUILTIN_ALIASES.get(folder.name.strip().lower(), "")
    slug = _slugify(folder.name)
    app_id = str(manifest.get("id") or alias_target or f"plugin_{slug}")

    default_color, default_icon_id, default_exts, default_flag, default_folders = _pick_accent_and_hints(folder.name)
    icon_raw = str(manifest.get("icon") or manifest.get("icon_path") or "").strip()
    if icon_raw:
        ip = Path(icon_raw)
        icon_path = str(ip if ip.is_absolute() else (folder / ip).resolve())
    else:
        icon_path = _find_icon_in_folder(folder)

    runtime_mode = str(manifest.get("runtime_mode") or _infer_runtime_mode(entry_path, working_dir))
    label = str(manifest.get("label") or _make_label(folder.name))
    subtitle = str(manifest.get("subtitle") or folder.name)

    return AppEntry(
        id=app_id,
        label=label,
        subtitle=subtitle,
        accent_color=str(manifest.get("accent_color") or default_color),
        icon_id=str(manifest.get("icon_id") or default_icon_id),
        icon_path=icon_path,
        kind=str(manifest.get("kind") or "app"),
        script_path=entry_path,
        working_dir=working_dir,
        runtime_mode=runtime_mode,
        python_exe=str(manifest.get("python_exe") or ""),
        args=[str(x) for x in manifest.get("args", [])] if isinstance(manifest.get("args"), list) else [],
        window_titles=[str(x) for x in manifest.get("window_titles", [folder.name, label])] if isinstance(manifest.get("window_titles"), list) else [folder.name, label],
        drop_extensions=[str(x) for x in manifest.get("drop_extensions", default_exts)],
        drop_flag=str(manifest.get("drop_flag") or default_flag),
        accepts_folders=bool(manifest.get("accepts_folders", default_folders)),
        plugin_source="plugins_dir",
        enabled=bool(manifest.get("enabled", True)),
        builtin=bool(alias_target),
    )


def _load_from_file(file_path: Path) -> Optional[AppEntry]:
    ext = file_path.suffix.lower()
    if ext not in (".bat", ".cmd", ".exe", ".py", ".sh", ".command", ".lnk"):
        return None
    if _is_ignored_script(file_path):
        return None
    slug = _slugify(file_path.stem)
    color, icon_id, exts, flag, folders = _pick_accent_and_hints(file_path.stem)
    runtime = "warm_kpm" if ext == ".py" else "system_exe"
    return AppEntry(
        id=f"plugin_{slug}",
        label=_make_label(file_path.stem),
        subtitle=file_path.name,
        accent_color=color,
        icon_id=icon_id,
        kind="app",
        script_path=str(file_path.resolve()),
        working_dir=str(file_path.parent.resolve()),
        runtime_mode=runtime,
        window_titles=[file_path.stem],
        drop_extensions=exts,
        drop_flag=flag,
        accepts_folders=folders,
        plugin_source="plugins_dir",
        enabled=True,
        builtin=False,
    )


def discover_plugins(plugins_dir: Optional[Path] = None) -> List[AppEntry]:
    """Scan KITSU DOCKER/Plugins/ and return discovered AppEntry objects."""
    root = ensure_plugins_dir(plugins_dir)
    discovered: List[AppEntry] = []
    seen_ids: set[str] = set()

    for item in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if item.name.startswith(".") or item.name == "__pycache__":
            continue
        if item.is_dir():
            entry = _load_from_folder(item)
        elif item.is_file():
            if item.name.lower().startswith("readme"):
                continue
            entry = _load_from_file(item)
        else:
            entry = None

        if entry is not None and entry.id not in seen_ids:
            seen_ids.add(entry.id)
            discovered.append(entry)
    return discovered


def sync_plugins_into_config(cfg: DockConfig, plugins_dir: Optional[Path] = None) -> bool:
    """Synchronize Plugins/ folder apps into DockConfig. Returns True if config changed."""
    discovered = discover_plugins(plugins_dir)
    discovered_by_id = {d.id: d for d in discovered}
    changed = False

    # 1. Remove stale plugins_dir entries no longer present on disk
    new_apps: List[AppEntry] = []
    removed_ids: set[str] = set()
    for app in cfg.apps:
        if app.plugin_source == "plugins_dir" and app.id not in discovered_by_id:
            if app.builtin:
                # Revert built-in flag if removed from Plugins/
                app.plugin_source = ""
                new_apps.append(app)
            else:
                removed_ids.add(app.id)
                changed = True
            continue
        new_apps.append(app)

    if removed_ids:
        for p in cfg.pages:
            before = len(p.app_ids)
            p.app_ids = [aid for aid in p.app_ids if aid not in removed_ids]
            if len(p.app_ids) != before:
                changed = True

    # 2. Add new or update existing entries
    existing_by_id = {a.id: a for a in new_apps}
    target_page_id = cfg.plugins_target_page or "kitsu_core"

    target_page = next((p for p in cfg.pages if p.id == target_page_id), None)
    if target_page is None and target_page_id == "plugins" and discovered:
        target_page = DeckPage(id="plugins", name="PLUGINS", app_ids=[])
        cfg.pages.append(target_page)
        changed = True
    if target_page is None and cfg.pages:
        target_page = cfg.pages[0]

    for d in discovered:
        cur = existing_by_id.get(d.id)
        if cur is None:
            new_apps.append(d)
            existing_by_id[d.id] = d
            if target_page is not None and d.id not in target_page.app_ids:
                target_page.app_ids.append(d.id)
            changed = True
        else:
            # Update paths/runtime if pointing to Plugins/ (or overriding built-in)
            if cur.script_path != d.script_path or cur.working_dir != d.working_dir or cur.icon_path != d.icon_path or cur.plugin_source != "plugins_dir":
                cur.script_path = d.script_path
                cur.working_dir = d.working_dir
                cur.runtime_mode = d.runtime_mode
                cur.icon_path = d.icon_path
                cur.plugin_source = "plugins_dir"
                changed = True
            if target_page is not None and not cur.builtin and d.id not in any_page_ids(cfg):
                target_page.app_ids.append(d.id)
                changed = True

    cfg.apps = new_apps
    return changed


def any_page_ids(cfg: DockConfig) -> set[str]:
    out: set[str] = set()
    for p in cfg.pages:
        out.update(p.app_ids)
    return out
