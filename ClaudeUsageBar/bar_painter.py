# bar_painter.py
# Shared drawing code for every display mode. The floating bar, the taskbar strip and
# the title-bar overlays all call paint_bar() so colours, RAG thresholds and text
# formatting stay identical everywhere.

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen

# _GREY
# Muted text colour used when no live data is available or an error is shown.
_GREY = QColor("#888888")

# RAG mode — hardcoded, not user-configurable
_AMBER_FILL = "#78350F"
_AMBER_TEXT = "#FDE68A"
_RED_FILL = "#7F1D1D"
_RED_TEXT = "#FCA5A5"


# BarState
# The data every view renders: usage percentage, reset time and optional error text.
@dataclass
class BarState:
    pct: float = 0.0
    reset_at: Optional[datetime] = None
    error_text: Optional[str] = None

    # update
    # Applies a new reading. pct below zero means "keep the last known fill level"
    # (used for network errors).
    def update(self, pct: float, reset_at, error_text) -> None:
        if pct >= 0:
            self.pct = min(100.0, max(0.0, pct))
        self.reset_at = reset_at
        self.error_text = error_text


# _color
# Reads a named colour from the config's colors section, with a fallback hex value.
def _color(cfg: dict, key: str, fallback: str) -> QColor:
    return QColor(cfg.get("colors", {}).get(key, fallback))


# active_colors
# Returns (fill, text) colours for the given percentage, applying RAG overrides when
# rag_mode is on and a threshold is crossed.
def active_colors(cfg: dict, pct: float) -> tuple[QColor, QColor]:
    if cfg.get("rag_mode", False):
        t = cfg.get("rag_thresholds", {})
        if pct >= t.get("red", 90):
            return QColor(_RED_FILL), QColor(_RED_TEXT)
        if pct >= t.get("amber", 80):
            return QColor(_AMBER_FILL), QColor(_AMBER_TEXT)
    return _color(cfg, "fill", "#14532D"), _color(cfg, "text", "#86EFAC")


# reset_text
# Formats the reset countdown ("Resets in 2h 05m") or clock time ("Resets at 14:30")
# according to the reset_display setting. Returns None when no reset time is known.
def reset_text(cfg: dict, reset_at: Optional[datetime]) -> Optional[str]:
    if reset_at is None:
        return None
    remaining = (reset_at - datetime.now(timezone.utc)).total_seconds()
    if remaining <= 0:
        return "resetting…"
    if cfg.get("reset_display", "countdown") == "clock":
        return f"Resets at {reset_at.astimezone(tz=None).strftime('%H:%M')}"
    hh = int(remaining) // 3600
    mm = (int(remaining) % 3600) // 60
    return f"Resets in {hh}h {mm:02d}m"


# tooltip_text
# One-line summary used for hover tooltips, e.g. "42% used · Resets at 14:30".
def tooltip_text(cfg: dict, state: BarState) -> str:
    if state.error_text:
        return f"Claude usage: {state.error_text}"
    rt = reset_text(cfg, state.reset_at)
    return f"Claude: {state.pct:.0f}% used" + (f" · {rt}" if rt else "")


# paint_bar
# Draws the bar into rect. style selects the layout:
#   "full"    — % on the left, reset/error text on the right, border (floating / wide)
#   "compact" — % centred, border (one-caption-button-wide overlay)
#   "strip"   — fill only, no text or border (thin taskbar strip)
# rounded enables rounded corners (disabled under RDP where layered windows don't work).
# font_px overrides the default 8pt font with a pixel size (title-bar overlays).
def paint_bar(
    p: QPainter,
    rect: QRectF,
    state: BarState,
    cfg: dict,
    style: str = "full",
    rounded: bool = True,
    radius: float = 4.0,
    font_px: Optional[int] = None,
) -> None:
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    rounded = rounded and style != "strip"

    p.save()
    if rounded:
        clip = QPainterPath()
        clip.addRoundedRect(rect, radius, radius)
        p.setClipPath(clip)

    fill_color, text_color = active_colors(cfg, state.pct)

    # Background (unused tokens) then foreground (used tokens)
    p.fillRect(rect, _color(cfg, "background", "#030A05"))
    fill_w = w * state.pct / 100.0
    if style == "strip":
        fill_w = round(fill_w)
    if fill_w > 0:
        p.fillRect(QRectF(x, y, fill_w, h), fill_color)

    if style == "strip":
        p.restore()
        return

    font = QFont("Segoe UI")
    if font_px:
        font.setPixelSize(max(6, font_px))
    else:
        font.setPointSize(8)
    p.setFont(font)
    fm = QFontMetrics(font)
    baseline = y + (h - fm.height()) / 2 + fm.ascent()

    if style == "compact":
        if state.error_text:
            text, pen = "!", _GREY
        else:
            text, pen = f"{state.pct:.0f}%", text_color
        # Shrink the font until the text fits with a little padding ("100%")
        while font_px and fm.horizontalAdvance(text) > w - 4 and font.pixelSize() > 6:
            font.setPixelSize(font.pixelSize() - 1)
            p.setFont(font)
            fm = QFontMetrics(font)
        p.setPen(pen)
        p.drawText(QRectF(x, y, w, h), Qt.AlignmentFlag.AlignCenter, text)
    else:
        if state.error_text:
            text, pen = state.error_text, _GREY
        else:
            rt = reset_text(cfg, state.reset_at)
            text, pen = (rt, text_color) if rt else ("—", _GREY)
        p.setPen(pen)
        tw = fm.horizontalAdvance(text)
        p.drawText(int(x + w - tw - 6), int(baseline), text)
        if not state.error_text:
            p.setPen(text_color)
            p.drawText(int(x + 6), int(baseline), f"{state.pct:.0f}%")

    # 1px border, same colour as text
    pen = QPen(text_color)
    pen.setWidthF(1.0)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setClipping(False)
    border = QRectF(x + 0.5, y + 0.5, w - 1, h - 1)
    if rounded:
        p.drawRoundedRect(border, radius, radius)
    else:
        p.drawRect(border)
    p.restore()
