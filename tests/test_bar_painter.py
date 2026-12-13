"""bar_painter.py: the state, the colours and the text every view shares."""

from datetime import datetime, timedelta, timezone

from claudeusagebar import config as cfg_mod
from claudeusagebar.bar_painter import BarState, active_colors, reset_text, tooltip_text


def test_update_clamps_to_0_100():
    s = BarState()
    s.update(150, None, None)
    assert s.pct == 100
    s.update(-0.0, None, None)
    assert s.pct == 0


def test_negative_pct_keeps_the_last_fill():
    s = BarState()
    s.update(42, None, None)
    s.update(-1, None, "network error")
    assert s.pct == 42
    assert s.error_text == "network error"


def test_countdown_text():
    cfg = cfg_mod.load()
    at = datetime.now(timezone.utc) + timedelta(hours=2, minutes=5, seconds=30)
    assert reset_text(cfg, at) == "Resets in 2h 05m"


def test_clock_text():
    cfg = cfg_mod.load()
    cfg["reset_display"] = "clock"
    assert reset_text(cfg, datetime.now(timezone.utc) + timedelta(hours=1)).startswith("Resets at ")


def test_past_reset_and_unknown_reset():
    cfg = cfg_mod.load()
    assert reset_text(cfg, datetime.now(timezone.utc) - timedelta(seconds=1)) == "resetting…"
    assert reset_text(cfg, None) is None


def test_tooltip_shows_error_instead_of_usage():
    cfg = cfg_mod.load()
    s = BarState(pct=42, error_text="Auth failed")
    assert tooltip_text(cfg, s) == "Claude usage: Auth failed"
    s.error_text = None
    assert tooltip_text(cfg, s) == "Claude: 42% used"


def test_rag_colours_only_when_enabled(qapp):
    cfg = cfg_mod.load()
    normal = active_colors(cfg, 95)
    cfg["rag_mode"] = True
    red = active_colors(cfg, 95)
    amber = active_colors(cfg, 85)
    assert red != normal
    assert amber not in (red, normal)
    assert active_colors(cfg, 10) == normal
