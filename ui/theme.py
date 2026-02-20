"""Apple-like design system for the Sensitive Information Redactor."""

import customtkinter as ctk


# --- Color Palette (Light Mode) ---

WINDOW_BG = "#FAFAFA"
CARD_BG = "#FFFFFF"
CARD_BORDER = "#E5E5EA"

TEXT_PRIMARY = "#1D1D1F"
TEXT_SECONDARY = "#86868B"
TEXT_TERTIARY = "#AEAEB2"

ACCENT = "#007AFF"
ACCENT_HOVER = "#0056CC"

SUCCESS = "#34C759"
SUCCESS_HOVER = "#248A3D"

DANGER = "#FF3B30"

DROP_ZONE_BG = "#F2F2F7"
DROP_ZONE_HOVER_BG = "#E8F0FE"
DROP_ZONE_BORDER = "#D1D1D6"
DROP_ZONE_BORDER_HOVER = "#007AFF"

PROGRESS_TRACK = "#E5E5EA"
PROGRESS_FILL = "#007AFF"

# --- Spacing (8px grid) ---

PAD_XS = 4
PAD_SM = 8
PAD_MD = 16
PAD_LG = 24
PAD_XL = 32

CORNER_FRAME = 12
CORNER_BUTTON = 10
CORNER_INPUT = 8

# --- Window ---

WINDOW_WIDTH = 850
WINDOW_HEIGHT = 700
WINDOW_MIN_WIDTH = 750
WINDOW_MIN_HEIGHT = 620


def make_fonts():
    """Create and return the font dictionary. Must be called after CTk init."""
    return {
        "title": ctk.CTkFont(family="Segoe UI", size=24, weight="bold"),
        "section": ctk.CTkFont(family="Segoe UI", size=17, weight="bold"),
        "body": ctk.CTkFont(family="Segoe UI", size=14),
        "caption": ctk.CTkFont(family="Segoe UI", size=12),
        "button": ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
        "small_button": ctk.CTkFont(family="Segoe UI", size=13),
        "mono": ctk.CTkFont(family="Consolas", size=12),
    }
