"""Centralized theme token schema, presets, and live atomic sync (~/.kitsu_docker/shared_theme.json)."""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SHARED_THEME_FILE = Path.home() / ".kitsu_docker" / "shared_theme.json"
VALID_STYLE_MODES = ("studio", "hud", "liquid_glass", "deep_teal_neumorph")
_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

DEFAULT_STUDIO_TOKENS: Dict[str, str] = {
    "bg_canvas": "#18191D",
    "bg_panel": "#202227",
    "bg_card": "#23262D",
    "bg_input": "#111216",
    "bg_input_focus": "#0C0D11",
    "bg_button": "#262930",
    "bg_button_hover": "#2F333D",
    "bg_button_active": "#2D313A",
    "border": "#2E3138",
    "border_strong": "#3B404C",
    "accent_primary": "#F3C669",
    "accent_fg": "#18191D",
    "accent_selection": "#0A84FF",
    "accent_secondary": "#49C5B6",
    "text_primary": "#F0F1F4",
    "text_secondary": "#9BA1AE",
    "text_muted": "#6A707E",
    "success": "#4ADE80",
    "warning": "#F3C669",
    "danger": "#FB7185",
}

TOKEN_GROUPS: List[Tuple[str, List[Tuple[str, str, str]]]] = [
    (
        "Surfaces (Nền & Panel)",
        [
            ("bg_canvas", "Main Canvas", "Main window, table & tree background"),
            ("bg_panel", "Panel / GroupBox", "Group boxes, headers, sidebars, toolbars"),
            ("bg_card", "Card / Keycap", "Dock cards and elevated containers"),
        ],
    ),
    (
        "Sunken Inputs (Ô nhập liệu màu chìm)",
        [
            ("bg_input", "Input Well", "Copy From, Paste To, Filter shots, ComboBox, SpinBox"),
            ("bg_input_focus", "Input Focus", "Sunken background while typing"),
        ],
    ),
    (
        "Buttons (Nút bấm)",
        [
            ("bg_button", "Button Idle", "Standard push & tool buttons"),
            ("bg_button_hover", "Button Hover", "Mouse-over state"),
            ("bg_button_active", "Button Active", "Pressed / running card background"),
        ],
    ),
    (
        "Borders (Viền & Đường kẻ)",
        [
            ("border", "Hairline Border", "1px dividers, panel & input borders"),
            ("border_strong", "Hover Border", "Stronger border on hover"),
        ],
    ),
    (
        "Accents (Màu nhấn & Selection)",
        [
            ("accent_primary", "Primary Accent", "Active tabs, primary CTA buttons, focus ring"),
            ("accent_fg", "Text on Accent", "Text color inside Primary Accent buttons/pills"),
            ("accent_selection", "Row Selection", "Selected row highlight in tables/trees"),
            ("accent_secondary", "Secondary Accent", "Drop-zone dashed border, links, telemetry"),
        ],
    ),
    (
        "Typography (Chữ)",
        [
            ("text_primary", "Primary Text", "Main labels, titles, input text"),
            ("text_secondary", "Secondary Text", "Subtitles, headers, group titles"),
            ("text_muted", "Muted / Placeholder", "Hints, placeholders, disabled text"),
        ],
    ),
    (
        "Semantic Status (Trạng thái)",
        [
            ("success", "Success / Running", "Running dot, Done, Approved"),
            ("warning", "Warning / Pending", "Warnings, Cancelled, Pending"),
            ("danger", "Error / Stop", "Errors, Mismatch, Stop/Danger buttons"),
        ],
    ),
]


def _make_preset(
    *,
    bg_canvas: str,
    bg_panel: str,
    bg_card: str,
    bg_input: str,
    bg_input_focus: str,
    bg_button: str,
    bg_button_hover: str,
    bg_button_active: str,
    border: str,
    border_strong: str,
    accent_primary: str,
    accent_selection: str,
    accent_secondary: str,
    text_primary: str,
    text_secondary: str,
    text_muted: str,
    success: str,
    warning: str,
    danger: str,
    style_mode: str = "studio",
) -> Dict[str, Any]:
    tokens = {
        "bg_canvas": bg_canvas,
        "bg_panel": bg_panel,
        "bg_card": bg_card,
        "bg_input": bg_input,
        "bg_input_focus": bg_input_focus,
        "bg_button": bg_button,
        "bg_button_hover": bg_button_hover,
        "bg_button_active": bg_button_active,
        "border": border,
        "border_strong": border_strong,
        "accent_primary": accent_primary,
        "accent_fg": auto_contrast_fg(accent_primary),
        "accent_selection": accent_selection,
        "accent_secondary": accent_secondary,
        "text_primary": text_primary,
        "text_secondary": text_secondary,
        "text_muted": text_muted,
        "success": success,
        "warning": warning,
        "danger": danger,
    }
    return {"style_mode": style_mode, "tokens": tokens}


def is_valid_hex(value: str) -> bool:
    return bool(isinstance(value, str) and _HEX_RE.match(value.strip()))


def normalize_hex(value: Any, fallback: str = "#18191D") -> str:
    if isinstance(value, str):
        s = value.strip()
        if not s.startswith("#") and len(s) == 6:
            s = "#" + s
        if _HEX_RE.match(s):
            return s.upper()
    return fallback.upper()


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    h = normalize_hex(hex_color, "#18191D").lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, r)):02X}{max(0, min(255, g)):02X}{max(0, min(255, b)):02X}"


def auto_contrast_fg(hex_color: str) -> str:
    """Return dark ink (#18191D) on bright accents or #FFFFFF on dark accents."""
    r, g, b = _hex_to_rgb(hex_color)
    luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    return "#18191D" if luminance >= 0.56 else "#FFFFFF"


def derive_sunken_input(bg_canvas: str) -> Tuple[str, str]:
    """Derive a noticeably sunken input background and focus well from bg_canvas."""
    r, g, b = _hex_to_rgb(bg_canvas)
    bg_input = _rgb_to_hex(int(r * 0.68), int(g * 0.68), int(b * 0.72))
    bg_focus = _rgb_to_hex(int(r * 0.48), int(g * 0.48), int(b * 0.54))
    return bg_input, bg_focus


BUILTIN_PRESETS: Dict[str, Dict[str, Any]] = {
    "score_studio": {
        "name": "Score Studio (Pro Dark)",
        "style_mode": "studio",
        "tokens": dict(DEFAULT_STUDIO_TOKENS),
    },
    "liquid_glass": {
        "name": "Liquid Glass (Dark Smoked)",
        **_make_preset(
            bg_canvas="#0B0D12",
            bg_panel="#12151C",
            bg_card="#161922",
            bg_input="#080A0E",
            bg_input_focus="#05070A",
            bg_button="#1A1E29",
            bg_button_hover="#242938",
            bg_button_active="#241E42",
            border="#384052",
            border_strong="#64708C",
            accent_primary="#7C5CFC",
            accent_selection="#6D4AFF",
            accent_secondary="#49C5B6",
            text_primary="#F4F6FA",
            text_secondary="#9BA3B4",
            text_muted="#646D80",
            success="#4ADE80",
            warning="#FBBF24",
            danger="#FB7185",
            style_mode="liquid_glass",
        ),
    },
    "deep_teal_neumorph": {
        "name": "Deep Teal Neumorph",
        **_make_preset(
            bg_canvas="#0B3037",
            bg_panel="#0E3B44",
            bg_card="#134E5E",
            bg_input="#072227",
            bg_input_focus="#051A1E",
            bg_button="#114452",
            bg_button_hover="#165667",
            bg_button_active="#0A2B32",
            border="#1B5D6F",
            border_strong="#2B7C92",
            accent_primary="#5CE1E6",
            accent_selection="#1B7A91",
            accent_secondary="#7CE8EB",
            text_primary="#E6F4F5",
            text_secondary="#A2CFD4",
            text_muted="#669BA3",
            success="#4ADE80",
            warning="#FBBF24",
            danger="#FB7185",
            style_mode="deep_teal_neumorph",
        ),
    },
    "midnight_graphite": {
        "name": "Midnight Graphite (Blue)",
        **_make_preset(
            bg_canvas="#15171C",
            bg_panel="#1D2027",
            bg_card="#22262F",
            bg_input="#0F1014",
            bg_input_focus="#0A0B0E",
            bg_button="#262A34",
            bg_button_hover="#303542",
            bg_button_active="#2A3242",
            border="#2D323E",
            border_strong="#3E4556",
            accent_primary="#60A5FA",
            accent_selection="#2563EB",
            accent_secondary="#38BDF8",
            text_primary="#F1F5F9",
            text_secondary="#94A3B8",
            text_muted="#64748B",
            success="#4ADE80",
            warning="#FBBF24",
            danger="#FB7185",
        ),
    },
    "warm_espresso": {
        "name": "Warm Espresso (Amber)",
        **_make_preset(
            bg_canvas="#1A1715",
            bg_panel="#231F1C",
            bg_card="#292420",
            bg_input="#12100E",
            bg_input_focus="#0C0A09",
            bg_button="#2E2823",
            bg_button_hover="#39322C",
            bg_button_active="#3D3125",
            border="#38312B",
            border_strong="#4A4139",
            accent_primary="#F59E0B",
            accent_selection="#D97706",
            accent_secondary="#34D399",
            text_primary="#FAF5F0",
            text_secondary="#B8ABA0",
            text_muted="#7D7168",
            success="#4ADE80",
            warning="#FBBF24",
            danger="#F87171",
        ),
    },
    "nordic_slate": {
        "name": "Nordic Slate (Teal)",
        **_make_preset(
            bg_canvas="#181C20",
            bg_panel="#20252B",
            bg_card="#252B32",
            bg_input="#111417",
            bg_input_focus="#0B0E10",
            bg_button="#293038",
            bg_button_hover="#323B45",
            bg_button_active="#24383B",
            border="#303841",
            border_strong="#414C58",
            accent_primary="#49C5B6",
            accent_selection="#0EA5E9",
            accent_secondary="#F3C669",
            text_primary="#EEF2F6",
            text_secondary="#9BA7B4",
            text_muted="#687482",
            success="#4ADE80",
            warning="#F3C669",
            danger="#FB7185",
        ),
    },
    "cyber_obsidian": {
        "name": "Cyber Obsidian (Sci-Fi)",
        **_make_preset(
            bg_canvas="#0B0F17",
            bg_panel="#111827",
            bg_card="#131B2B",
            bg_input="#070A10",
            bg_input_focus="#05070B",
            bg_button="#162033",
            bg_button_hover="#1D2B44",
            bg_button_active="#182B42",
            border="#24324A",
            border_strong="#324666",
            accent_primary="#00E5FF",
            accent_selection="#0284C7",
            accent_secondary="#00FFA6",
            text_primary="#E6F1FF",
            text_secondary="#94A3B8",
            text_muted="#64748B",
            success="#00FFA6",
            warning="#FF9500",
            danger="#FF4D6D",
            style_mode="hud",
        ),
    },
    "neural_cyan": {
        "name": "Neural Cyan (Sci-Fi)",
        **_make_preset(
            bg_canvas="#06121A",
            bg_panel="#0A1D29",
            bg_card="#0C2433",
            bg_input="#040B10",
            bg_input_focus="#02070A",
            bg_button="#0E2B3D",
            bg_button_hover="#143A52",
            bg_button_active="#123D54",
            border="#1A4B63",
            border_strong="#256685",
            accent_primary="#38BDF8",
            accent_selection="#0284C7",
            accent_secondary="#22D3EE",
            text_primary="#ECFEFF",
            text_secondary="#A5F3FC",
            text_muted="#67E8F9",
            success="#34D399",
            warning="#FBBF24",
            danger="#FB7185",
            style_mode="hud",
        ),
    },
    "reactor_amber": {
        "name": "Reactor Amber (Sci-Fi)",
        **_make_preset(
            bg_canvas="#140E08",
            bg_panel="#1F160D",
            bg_card="#24190E",
            bg_input="#0D0905",
            bg_input_focus="#080503",
            bg_button="#291D10",
            bg_button_hover="#382715",
            bg_button_active="#3D2915",
            border="#4A3219",
            border_strong="#634321",
            accent_primary="#FF9500",
            accent_selection="#D97706",
            accent_secondary="#FF5500",
            text_primary="#FFF7ED",
            text_secondary="#FDBA74",
            text_muted="#C28853",
            success="#84CC16",
            warning="#FACC15",
            danger="#EF4444",
            style_mode="hud",
        ),
    },
    "ultraviolet_core": {
        "name": "Ultraviolet Core (Sci-Fi)",
        **_make_preset(
            bg_canvas="#100B1C",
            bg_panel="#19112B",
            bg_card="#1E1436",
            bg_input="#0A0712",
            bg_input_focus="#06040B",
            bg_button="#241840",
            bg_button_hover="#312157",
            bg_button_active="#312059",
            border="#3F2B6E",
            border_strong="#533991",
            accent_primary="#A855F7",
            accent_selection="#7C3AED",
            accent_secondary="#FF2E93",
            text_primary="#F5F3FF",
            text_secondary="#C4B5FD",
            text_muted="#8B5CF6",
            success="#10B981",
            warning="#F59E0B",
            danger="#F43F5E",
            style_mode="hud",
        ),
    },
    "stealth_emerald": {
        "name": "Stealth Emerald (Sci-Fi)",
        **_make_preset(
            bg_canvas="#07120E",
            bg_panel="#0B1C16",
            bg_card="#0F241C",
            bg_input="#040B08",
            bg_input_focus="#020705",
            bg_button="#122B22",
            bg_button_hover="#183A2E",
            bg_button_active="#183D2F",
            border="#1F4D3B",
            border_strong="#2A664E",
            accent_primary="#00FFA6",
            accent_selection="#059669",
            accent_secondary="#84CC16",
            text_primary="#ECFDF5",
            text_secondary="#6EE7B7",
            text_muted="#34D399",
            success="#00FFA6",
            warning="#FBBF24",
            danger="#FB7185",
            style_mode="hud",
        ),
    },
}


def resolve_tokens(
    preset_key: str = "score_studio",
    overrides: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    base = BUILTIN_PRESETS.get(preset_key, BUILTIN_PRESETS["score_studio"])["tokens"]
    merged = dict(DEFAULT_STUDIO_TOKENS)
    merged.update(base)
    if isinstance(overrides, dict):
        for k, v in overrides.items():
            if k in merged and is_valid_hex(v):
                merged[k] = normalize_hex(v, merged[k])
    return merged


def load_shared_theme(path: Optional[Path] = None) -> Dict[str, Any]:
    target = path or SHARED_THEME_FILE
    if target.exists():
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                preset = str(raw.get("preset") or "score_studio")
                style_mode = str(raw.get("style_mode") or BUILTIN_PRESETS.get(preset, {}).get("style_mode", "studio"))
                tokens = resolve_tokens(preset, raw.get("tokens") if isinstance(raw.get("tokens"), dict) else None)
                return {
                    "version": 1,
                    "preset": preset,
                    "style_mode": style_mode,
                    "tokens": tokens,
                }
        except Exception:
            pass
    return {
        "version": 1,
        "preset": "score_studio",
        "style_mode": "studio",
        "tokens": dict(DEFAULT_STUDIO_TOKENS),
    }


def save_shared_theme(
    preset: str,
    style_mode: str,
    tokens: Dict[str, str],
    path: Optional[Path] = None,
) -> Path:
    target = path or SHARED_THEME_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    clean_tokens = resolve_tokens(preset, tokens)
    payload = json.dumps(
        {
            "version": 1,
            "preset": preset,
            "style_mode": style_mode if style_mode in VALID_STYLE_MODES else "studio",
            "tokens": clean_tokens,
        },
        indent=2,
        ensure_ascii=False,
    )
    fd, tmp_name = tempfile.mkstemp(prefix=".kitsu_theme_", suffix=".tmp", dir=str(target.parent))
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
    return target


def build_preview_qss(t: Dict[str, str]) -> str:
    """Generate clean Score Studio QSS with sunken editable wells and transparent labels."""
    return f"""
    QWidget#previewRoot {{
        background-color: {t["bg_canvas"]};
        color: {t["text_primary"]};
        border: 1px solid {t["border"]};
        border-radius: 10px;
    }}
    QLabel, QCheckBox, QRadioButton {{
        background-color: transparent;
        color: {t["text_primary"]};
    }}
    QLabel#mutedLbl {{
        color: {t["text_muted"]};
        font-size: 11px;
    }}
    QGroupBox {{
        background-color: {t["bg_panel"]};
        border: 1px solid {t["border"]};
        border-radius: 8px;
        margin-top: 10px;
        padding: 12px 10px 10px 10px;
        font-weight: 600;
        color: {t["text_secondary"]};
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 10px;
        padding: 0 5px;
    }}
    QLineEdit, QComboBox {{
        background-color: {t["bg_input"]};
        color: {t["text_primary"]};
        border: 1px solid {t["border"]};
        border-top-color: #0B0C10;
        border-radius: 6px;
        padding: 5px 9px;
    }}
    QLineEdit:focus, QComboBox:focus {{
        background-color: {t["bg_input_focus"]};
        border: 1px solid {t["accent_primary"]};
    }}
    QPushButton {{
        background-color: {t["bg_button"]};
        color: {t["text_primary"]};
        border: 1px solid {t["border"]};
        border-radius: 6px;
        padding: 5px 12px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: {t["bg_button_hover"]};
        border-color: {t["border_strong"]};
    }}
    QPushButton#primaryBtn {{
        background-color: {t["accent_primary"]};
        color: {t["accent_fg"]};
        border: none;
        font-weight: 700;
    }}
    QPushButton#pillActive {{
        background-color: {t["accent_primary"]};
        color: {t["accent_fg"]};
        border: none;
        border-radius: 11px;
        padding: 3px 11px;
        font-weight: 700;
        font-size: 11px;
    }}
    QPushButton#pillIdle {{
        background-color: {t["bg_button"]};
        color: {t["text_secondary"]};
        border: 1px solid {t["border"]};
        border-radius: 11px;
        padding: 3px 11px;
        font-weight: 600;
        font-size: 11px;
    }}
    QTreeWidget {{
        background-color: {t["bg_canvas"]};
        border: 1px solid {t["border"]};
        border-radius: 8px;
        outline: 0;
    }}
    QTreeWidget::item:selected {{
        background-color: {t["accent_selection"]};
        color: #FFFFFF;
    }}
    QHeaderView::section {{
        background-color: {t["bg_panel"]};
        color: {t["text_secondary"]};
        border: none;
        border-bottom: 1px solid {t["border"]};
        padding: 4px 8px;
        font-weight: 600;
    }}
    """
