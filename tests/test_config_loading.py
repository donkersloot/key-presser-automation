"""Unit tests for AutoClicker config loading (load_config).

These tests document the loading behavior: a missing config file falls back to
the defaults, but an existing-but-invalid config raises ConfigError (issue #6:
fail fast with actionable messages instead of silently running a different
config).
"""

import json

import pytest

from clicker import AutoClicker, ConfigError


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
    """A missing config file is not fatal; defaults are used."""
    clicker = AutoClicker(
        config_path=str(tmp_path / "does-not-exist.json"),
        mouse_controller=fake_mouse,
        keyboard_controller=fake_keyboard,
    )

    assert clicker.config == {"hotkey": "<f8>", "actions": []}
    assert "Error loading config" in capsys.readouterr().out


def test_malformed_json_raises_config_error(tmp_path, fake_mouse, fake_keyboard):
    """Issue #6: invalid JSON is fatal with a clear message, not a silent fallback."""
    path = tmp_path / "config.json"
    path.write_text("{not valid json!!!")

    with pytest.raises(ConfigError, match="invalid JSON"):
        AutoClicker(
            config_path=str(path),
            mouse_controller=fake_mouse,
            keyboard_controller=fake_keyboard,
        )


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
    assert clicker.routines == {"<f8>": clicker.config}

    with open(clicker.config_path, "w") as f:
        json.dump({"hotkey": "<f1>", "actions": []}, f)
    clicker.load_config()
    assert clicker.config == {"hotkey": "<f1>", "actions": []}
    assert clicker.routines == {"<f1>": clicker.config}


# --- multi-hotkey format ---------------------------------------------------------


def test_multi_hotkey_config_loads(tmp_path, fake_mouse, fake_keyboard, capsys):
    """The "hotkeys" format maps each hotkey to its own routine."""
    config = {
        "description": "multi-routine demo",
        "hotkeys": {
            "<f8>": {"description": "rapid clicks", "repeat": True,
                     "actions": [{"type": "click", "button": "left", "hold_time": 0}]},
            "<f9>": {"description": "single click", "repeat": False,
                     "actions": [{"type": "click", "button": "right", "hold_time": 0}]},
        },
    }
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))

    clicker = AutoClicker(
        config_path=str(path),
        mouse_controller=fake_mouse,
        keyboard_controller=fake_keyboard,
    )

    # The raw config is kept as parsed; routines is the normalized view.
    assert clicker.config == config
    assert clicker.routines == config["hotkeys"]

    out = capsys.readouterr().out
    assert "<f8>" in out
    assert "<f9>" in out
    assert "rapid clicks" in out
    assert "single click" in out


def test_legacy_format_normalizes_to_single_routine(tmp_path, fake_mouse, fake_keyboard):
    """The legacy single-hotkey config is normalized to a one-entry routines map."""
    config = {"hotkey": "<f9>", "repeat": False, "actions": []}
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))

    clicker = AutoClicker(
        config_path=str(path),
        mouse_controller=fake_mouse,
        keyboard_controller=fake_keyboard,
    )

    assert clicker.config == config
    assert clicker.routines == {"<f9>": config}


def test_hotkeys_win_over_legacy_hotkey(tmp_path, fake_mouse, fake_keyboard):
    """When both formats are present, the "hotkeys" map is used."""
    legacy = {"hotkey": "<f1>", "actions": []}
    config = {"hotkey": "<f1>", "hotkeys": {"<f8>": {"actions": []}, "<f9>": {"actions": []}}}
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))

    clicker = AutoClicker(
        config_path=str(path),
        mouse_controller=fake_mouse,
        keyboard_controller=fake_keyboard,
    )

    assert set(clicker.routines) == {"<f8>", "<f9>"}


@pytest.mark.parametrize("hotkeys", [[], {}, "not-an-object", {"<f8>": "not-an-object"}])
def test_malformed_hotkeys_raises_config_error(hotkeys, tmp_path, fake_mouse, fake_keyboard):
    """Issue #6: a structurally invalid "hotkeys" value is rejected with a clear
    error instead of being swallowed by a silent fallback to defaults."""
    config = {"hotkey": "<f1>", "hotkeys": hotkeys}
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))

    with pytest.raises(ConfigError):
        AutoClicker(
            config_path=str(path),
            mouse_controller=fake_mouse,
            keyboard_controller=fake_keyboard,
        )