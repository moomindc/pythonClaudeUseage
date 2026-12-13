"""config.py: defaults, the one-level deep merge, and the save/load round trip."""

import json

from claudeusagebar import config as cfg_mod


def test_no_file_gives_defaults():
    cfg = cfg_mod.load()
    assert cfg["display_mode"] == "floating"
    assert cfg["poll_interval_minutes"] == 5
    assert not cfg_mod.is_configured(cfg)


def test_defaults_are_a_fresh_copy_each_time():
    a = cfg_mod.load()
    a["window"]["width"] = 999
    assert cfg_mod.load()["window"]["width"] != 999


def test_save_then_load_round_trips(isolated_config):
    cfg = cfg_mod.load()
    cfg["poll_interval_minutes"] = 2
    cfg["window"]["x"] = 40
    cfg_mod.save(cfg)
    assert isolated_config.exists()
    assert cfg_mod.load() == cfg


def test_a_partial_file_is_merged_one_level_deep(isolated_config):
    isolated_config.write_text(json.dumps({"window": {"x": 5}, "rag_mode": True}),
                               encoding="utf-8")
    cfg = cfg_mod.load()
    assert cfg["window"] == {"x": 5, "y": 10, "width": 123}
    assert cfg["rag_mode"] is True
    assert cfg["colors"]["fill"] == "#14532D"


def test_a_corrupt_file_falls_back_to_defaults(isolated_config):
    isolated_config.write_text("{not json", encoding="utf-8")
    assert cfg_mod.load()["display_mode"] == "floating"


def test_configured_needs_both_key_and_org():
    cfg = cfg_mod.load()
    cfg["session_key"] = "x"
    assert not cfg_mod.is_configured(cfg)
    cfg["org_id"] = "y"
    assert cfg_mod.is_configured(cfg)
