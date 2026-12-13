"""Shared fixtures. No test may touch the real %APPDATA%\\ClaudeUsageBar."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from claudeusagebar import config as cfg_mod  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    """Point config at a temp folder for every test."""
    monkeypatch.setattr(cfg_mod, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(cfg_mod, "CONFIG_FILE", tmp_path / "config.json")
    return tmp_path / "config.json"


@pytest.fixture(scope="session")
def qapp():
    from PyQt6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])
