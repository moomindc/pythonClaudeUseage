"""--selfcheck, the smoke test packaging/build.ps1 runs on every build."""

from claudeusagebar import config as cfg_mod
from claudeusagebar import main as main_mod
from claudeusagebar import selfcheck


def test_selfcheck_passes(qapp, capsys):
    assert selfcheck.run() == 0
    assert "self-check OK" in capsys.readouterr().out


def test_selfcheck_never_writes_the_config_it_is_given(isolated_config):
    before = cfg_mod.CONFIG_DIR, cfg_mod.CONFIG_FILE
    selfcheck.run()
    assert (cfg_mod.CONFIG_DIR, cfg_mod.CONFIG_FILE) == before
    assert not isolated_config.exists()


def test_main_hands_the_flag_to_the_selfcheck(monkeypatch):
    monkeypatch.setattr(selfcheck, "run", lambda: 42)
    assert main_mod.main(["--selfcheck"]) == 42
