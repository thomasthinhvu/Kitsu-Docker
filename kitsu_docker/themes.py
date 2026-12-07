"""Theme presets for KITSU DOCKER (Score Studio Pro Dark + 5 Sci-Fi HUD presets)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class SciFiTheme:
    """Color palette and styling tokens for KITSU DOCKER."""

    key: str
    name: str
    bg_primary: str
    bg_secondary: str
    bg_button_idle: str
    bg_button_hover: str
    bg_button_active: str
    border_idle: str
    border_hud: str
    accent_primary: str
    accent_secondary: str
    text_primary: str
    text_secondary: str
    text_muted: str
    danger: str
    warning: str
    success: str
    style_mode: str = "hud"  # "studio" | "hud"


THEMES: Dict[str, SciFiTheme] = {
    "score_studio": SciFiTheme(
        key="score_studio",
        name="Score Studio (Pro Dark)",
        bg_primary="#18191D",
        bg_secondary="#202227",
        bg_button_idle="#23262D",
        bg_button_hover="#2A2E37",
        bg_button_active="#2D313A",
        border_idle="#2E3138",
        border_hud="#2E3138",
        accent_primary="#F3C669",
        accent_secondary="#49C5B6",
        text_primary="#F0F1F4",
        text_secondary="#9BA1AE",
        text_muted="#6A707E",
        danger="#FB7185",
        warning="#F3C669",
        success="#4ADE80",
        style_mode="studio",
    ),
    "cyber_obsidian": SciFiTheme(
        key="cyber_obsidian",
        name="Cyber Obsidian",
        bg_primary="#0B0F17",
        bg_secondary="#111827",
        bg_button_idle="#131B2B",
        bg_button_hover="#19253B",
        bg_button_active="#182B42",
        border_idle="#24324A",
        border_hud="#00E5FF",
        accent_primary="#00E5FF",
        accent_secondary="#00FFA6",
        text_primary="#E6F1FF",
        text_secondary="#94A3B8",
        text_muted="#64748B",
        danger="#FF4D6D",
        warning="#FF9500",
        success="#00FFA6",
    ),
    "neural_cyan": SciFiTheme(
        key="neural_cyan",
        name="Neural Cyan",
        bg_primary="#06121A",
        bg_secondary="#0A1D29",
        bg_button_idle="#0C2433",
        bg_button_hover="#113347",
        bg_button_active="#123D54",
        border_idle="#1A4B63",
        border_hud="#38BDF8",
        accent_primary="#38BDF8",
        accent_secondary="#22D3EE",
        text_primary="#ECFEFF",
        text_secondary="#A5F3FC",
        text_muted="#67E8F9",
        danger="#FB7185",
        warning="#FBBF24",
        success="#34D399",
    ),
    "reactor_amber": SciFiTheme(
        key="reactor_amber",
        name="Reactor Amber",
        bg_primary="#140E08",
        bg_secondary="#1F160D",
        bg_button_idle="#24190E",
        bg_button_hover="#332313",
        bg_button_active="#3D2915",
        border_idle="#4A3219",
        border_hud="#FF9500",
        accent_primary="#FF9500",
        accent_secondary="#FF5500",
        text_primary="#FFF7ED",
        text_secondary="#FDBA74",
        text_muted="#C28853",
        danger="#EF4444",
        warning="#FACC15",
        success="#84CC16",
    ),
    "ultraviolet_core": SciFiTheme(
        key="ultraviolet_core",
        name="Ultraviolet Core",
        bg_primary="#100B1C",
        bg_secondary="#19112B",
        bg_button_idle="#1E1436",
        bg_button_hover="#2A1C4B",
        bg_button_active="#312059",
        border_idle="#3F2B6E",
        border_hud="#A855F7",
        accent_primary="#A855F7",
        accent_secondary="#FF2E93",
        text_primary="#F5F3FF",
        text_secondary="#C4B5FD",
        text_muted="#8B5CF6",
        danger="#F43F5E",
        warning="#F59E0B",
        success="#10B981",
    ),
    "stealth_emerald": SciFiTheme(
        key="stealth_emerald",
        name="Stealth Emerald",
        bg_primary="#07120E",
        bg_secondary="#0B1C16",
        bg_button_idle="#0F241C",
        bg_button_hover="#153328",
        bg_button_active="#183D2F",
        border_idle="#1F4D3B",
        border_hud="#00FFA6",
        accent_primary="#00FFA6",
        accent_secondary="#84CC16",
        text_primary="#ECFDF5",
        text_secondary="#6EE7B7",
        text_muted="#34D399",
        danger="#FB7185",
        warning="#FBBF24",
        success="#00FFA6",
    ),
}


def get_theme(key: str) -> SciFiTheme:
    """Return a theme by key, defaulting to score_studio."""
    return THEMES.get(key, THEMES["score_studio"])
