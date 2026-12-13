"""Every module imports as part of the package (the flat-import layout is gone)."""

import importlib

import pytest

import claudeusagebar

MODULES = [
    "bar_painter",
    "bar_window",
    "claude_client",
    "config",
    "main",
    "notifier",
    "selfcheck",
    "settings_dialog",
    "taskbar_bar",
    "titlebar_dock",
    "tray",
    "win32",
    "wizard",
]


@pytest.mark.parametrize("name", MODULES)
def test_module_imports(name):
    importlib.import_module(f"claudeusagebar.{name}")


def test_version_is_the_single_source():
    from importlib.metadata import version

    assert claudeusagebar.__version__
    assert version("claudeusagebar") == claudeusagebar.__version__
