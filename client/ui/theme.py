"""
Visual System & Theme Definitions for HUST Exam (CustomTkinter).
Defines a clean, high-contrast academic palette, typography hierarchy, and semantic tokens.
"""

import sys

# Primary & Semantic Palette
GOOGLE_BLUE = "#2563eb"
GOOGLE_BLUE_HOVER = "#1d4ed8"
GOOGLE_BLUE_LIGHT = "#eff6ff"
GOOGLE_BLUE_ACTIVE = "#dbeafe"

CLASSROOM_GREEN = "#059669"
CLASSROOM_GREEN_HOVER = "#047857"
CLASSROOM_GREEN_LIGHT = "#ecfdf5"

GOOGLE_RED = "#dc2626"
GOOGLE_RED_HOVER = "#b91c1c"
GOOGLE_RED_LIGHT = "#fef2f2"

GOOGLE_YELLOW = "#d97706"
GOOGLE_YELLOW_LIGHT = "#fffbeb"

GOOGLE_PURPLE = "#7c3aed"
GOOGLE_PURPLE_LIGHT = "#f5f3ff"

GOOGLE_TEAL = "#0d9488"
GOOGLE_TEAL_LIGHT = "#f0fdfa"

# Neutrals (Light mode default with dark mode pairs for CustomTkinter: (light, dark))
BG_COLOR = ("#f6f8fa", "#111827")
SURFACE_COLOR = ("#ffffff", "#1f2937")
SURFACE_ALT = ("#f1f5f9", "#374151")
SURFACE_ELEVATED = ("#ffffff", "#374151")

BORDER_COLOR = ("#e2e8f0", "#374151")
BORDER_SUBTLE = ("#f1f5f9", "#1f2937")

TEXT_PRIMARY = ("#0f172a", "#f8fafc")
TEXT_SECONDARY = ("#475569", "#cbd5e1")
TEXT_MUTED = ("#64748b", "#94a3b8")

# Room Header Accent Palette (Muted, crisp academic tones)
CLASSROOM_COVERS = [
    {"bg": "#1e40af", "accent": "#3b82f6", "name": "BLUE"},
    {"bg": "#065f46", "accent": "#10b981", "name": "GREEN"},
    {"bg": "#115e59", "accent": "#14b8a6", "name": "TEAL"},
    {"bg": "#5b21b6", "accent": "#8b5cf6", "name": "PURPLE"},
    {"bg": "#92400e", "accent": "#f59e0b", "name": "AMBER"},
    {"bg": "#991b1b", "accent": "#ef4444", "name": "CRIMSON"},
]

def get_cover_for_index(idx: int) -> dict:
    return CLASSROOM_COVERS[idx % len(CLASSROOM_COVERS)]

# Typography specifications
if sys.platform.startswith("win"):
    FONT_FAMILY = "Segoe UI"
    FONT_MONO = "Consolas"
elif sys.platform == "darwin":
    FONT_FAMILY = "SF Pro Text"
    FONT_MONO = "Menlo"
else:
    FONT_FAMILY = "Noto Sans"
    FONT_MONO = "Liberation Mono"

FONT_DISPLAY = (FONT_FAMILY, 20, "bold")
FONT_TITLE = (FONT_FAMILY, 15, "bold")
FONT_SUBTITLE = (FONT_FAMILY, 13, "bold")
FONT_BODY = (FONT_FAMILY, 13)
FONT_BODY_BOLD = (FONT_FAMILY, 13, "bold")
FONT_CAPTION = (FONT_FAMILY, 11)
FONT_CAPTION_BOLD = (FONT_FAMILY, 11, "bold")
FONT_TIMER = (FONT_MONO, 18, "bold")
FONT_SCORE = (FONT_FAMILY, 34, "bold")
