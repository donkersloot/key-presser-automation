"""Unit tests for AutoClicker config loading (load_config).

These tests document current behavior, including the quirk that any
config-loading problem silently falls back to default config.
"""

import json

from clicker import AutoClicker


def test_valid_config_is_loaded(tmp_path, fake_mouse, fake_keyboard, capsys):
    config = {
        "description": "demo sequence",
        "hotkey": "<f9>",
        "actions": [{"type": "pause", "duration": 1.0}],
    }
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))

    clicker = AutoClicker(
        config_path=str(path),
        mouse_controller=fake_mouse,
        keyboard_controller=fake_keyboard,
    )

    assert clicker.config == config
    out = capsys.readouterr().out
    assert "<f9>" in out
    assert "demo sequence" in out


def test_missing_config_falls_back_to_defaults(tmp_path, fake_mouse, fake_keyboard, capsys):
    """Current behavior: a missing config file is not fatal; defaults are used."""
    clicker = AutoClicker(
        config_path=str(tmp_path / "does-not-exist.json"),
        mouse_controller=fake_mouse,
        keyboard_controller=fake_keyboard,
    )

    assert clicker.config == {"hotkey": "<f8>", "actions": []}
    assert "Error loading config" in capsys.readouterr().out


def test_malformed_json_falls_back_to_defaults(tmp_path, fake_mouse, fake_keyboard, capsys):
    """Current behavior: invalid JSON is not fatal; defaults are used."""
    path = tmp_path / "config.json"
    path.write_text("{not valid json!!!")

    clicker = AutoClicker(
        config_path=str(path),
        mouse_controller=fake_mouse,
        keyboard_controller=fake_keyboard,
    )

    assert clicker.config == {"hotkey": "<f8>", "actions": []}
    assert "Error loading config" in capsys.readouterr().out


def test_config_without_description_loads_fine(tmp_path, fake_mouse, fake_keyboard, capsys):
    config = {"hotkey": "<f8>", "actions": []}
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))

    clicker = AutoClicker(
        config_path=str(path),
        mouse_controller=fake_mouse,
        keyboard_controller=fake_keyboard,
    )

    assert clicker.config == config
    out = capsys.readouterr().out
    assert "<f8>" in out
    assert "Description:" not in out


def test_load_config_can_be_called_repeatedly(make_clicker, tmp_path):
    """load_config re-reads the file, so external edits are picked up."""
    clicker = make_clicker({"hotkey": "<f8>", "actions": []})
    assert clicker.config == {"hotkey": "<f8>", "actions": []}

    with open(clicker.config_path, "w") as f:
        json.dump({"hotkey": "<f1>", "actions": []}, f)
    clicker.load_config()
    assert clicker.config == {"hotkey": "<f1>", "actions": []}