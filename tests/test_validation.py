"""Unit tests for config validation (validate_config), issue #6.

validate_config() returns (errors, warnings): errors are fatal at load time and
carry a location (e.g. `hotkeys["<f8>"].actions[0].type`); warnings are
cosmetic (unknown keys) and never block loading.
"""

import json
from pathlib import Path

import pytest

from clicker import AutoClicker, ConfigError, validate_config


def errors_of(config):
    return validate_config(config)[0]


def warnings_of(config):
    return validate_config(config)[1]


# --- valid configs ---------------------------------------------------------------


def test_valid_multi_hotkey_config_has_no_problems():
    config = {
        "description": "demo",
        "hotkeys": {
            "<f8>": {
                "description": "rapid clicks",
                "repeat": True,
                "actions": [
                    {"type": "click", "button": "left", "hold_time": 0.05},
                    {"type": "pause", "duration": 0.1},
                    {"type": "key_press", "key": "a"},
                    {"type": "key_press", "key": "space"},
                ],
            },
            "<f9>": {"repeat": False, "actions": []},
        },
    }
    assert validate_config(config) == ([], [])


def test_valid_legacy_config_has_no_problems():
    assert validate_config({"hotkey": "<f8>", "repeat": False, "actions": []}) == ([], [])


def test_routine_without_actions_is_allowed():
    """A routine with no actions is a harmless no-op, not an error."""
    assert validate_config({"hotkey": "<f8>"}) == ([], [])


# --- top level -------------------------------------------------------------------


@pytest.mark.parametrize("config", [[], "not-an-object", None, 42, True])
def test_non_object_top_level_is_an_error(config):
    errors, _ = validate_config(config)
    assert len(errors) == 1
    assert "must be a JSON object" in errors[0]


def test_unknown_top_level_key_is_a_warning():
    errors, warnings = validate_config({"hotkey": "<f8>", "actions": [], "hotkeyy": 1})
    assert errors == []
    assert len(warnings) == 1
    assert "hotkeyy" in warnings[0]


def test_legacy_hotkey_alongside_hotkeys_warns_but_is_not_an_error():
    config = {"hotkey": "<f1>", "hotkeys": {"<f8>": {"actions": []}}}
    errors, warnings = validate_config(config)
    assert errors == []
    assert any("'hotkey' is ignored" in w for w in warnings)


# --- hotkey strings -----------------------------------------------------------------


@pytest.mark.parametrize(
    "hotkey",
    ["invalid_syntax", "", None, 65477, "<bogus>", "a+a", "<>", "a++b", ["a"], "f13"],
)
def test_invalid_hotkey_strings_are_errors(hotkey):
    errors, _ = validate_config({"hotkey": hotkey, "actions": []})
    assert len(errors) == 1
    assert "hotkey" in errors[0]


@pytest.mark.parametrize("hotkey", ["<f8>", "<ctrl>+<alt>+s", "a", "<f13>", "<shift>+<f8>", "q", "<65477>"])
def test_valid_hotkey_strings_pass(hotkey):
    assert validate_config({"hotkey": hotkey, "actions": []}) == ([], [])


@pytest.mark.parametrize("hotkeys", [[], {}, "not-an-object", {"<f8>": "not-an-object"}])
def test_malformed_hotkeys_mapping_is_an_error(hotkeys):
    errors, _ = validate_config({"hotkey": "<f1>", "hotkeys": hotkeys})
    assert len(errors) == 1


def test_invalid_hotkey_in_multi_format_is_located():
    errors, _ = validate_config({"hotkeys": {"invalid_syntax": {"actions": []}}})
    assert len(errors) == 1
    assert 'hotkeys["invalid_syntax"]' in errors[0]


# --- action structure -----------------------------------------------------------------


@pytest.mark.parametrize("action_type", ["clyck", "", None, 42])
def test_unknown_action_type_is_an_error(action_type):
    errors, _ = validate_config({"hotkey": "<f8>", "actions": [{"type": action_type}]})
    assert len(errors) == 1
    assert "unknown action type" in errors[0]


def test_action_missing_type_is_an_error():
    errors, _ = validate_config({"hotkey": "<f8>", "actions": [{"button": "left"}]})
    assert len(errors) == 1
    assert "actions[0].type" in errors[0]


@pytest.mark.parametrize("action", ["not-an-object", 42, None, ["click"]])
def test_non_object_action_is_an_error(action):
    errors, _ = validate_config({"hotkey": "<f8>", "actions": [action]})
    assert len(errors) == 1
    assert "action must be an object" in errors[0]


@pytest.mark.parametrize("actions", ["not-a-list", {"type": "click"}, 42])
def test_non_list_actions_is_an_error(actions):
    errors, _ = validate_config({"hotkey": "<f8>", "actions": actions})
    assert len(errors) == 1


def test_unknown_keys_in_action_are_warnings():
    errors, warnings = validate_config(
        {"hotkey": "<f8>", "actions": [{"type": "pause", "duration": 1, "colour": "blue"}]}
    )
    assert errors == []
    assert len(warnings) == 1
    assert "colour" in warnings[0]


# --- click actions ---------------------------------------------------------------------


@pytest.mark.parametrize("button", ["middle", "Left", "LEFT", None, 1, []])
def test_unknown_button_is_an_error(button):
    errors, _ = validate_config({"hotkey": "<f8>", "actions": [{"type": "click", "button": button}]})
    assert len(errors) == 1
    assert "button" in errors[0]


@pytest.mark.parametrize("value", ["fast", None, True, -1, float("nan"), float("inf"), [], "0.1"])
def test_invalid_click_hold_time_is_an_error(value):
    errors, _ = validate_config(
        {"hotkey": "<f8>", "actions": [{"type": "click", "hold_time": value}]}
    )
    assert len(errors) == 1
    assert "hold_time" in errors[0]


@pytest.mark.parametrize("value", [0, 0.05, 10])
def test_valid_click_hold_time_passes(value):
    assert validate_config({"hotkey": "<f8>", "actions": [{"type": "click", "hold_time": value}]}) == ([], [])


# --- key_press actions ---------------------------------------------------------------------


@pytest.mark.parametrize("key", [None, "", "abc", 42, []])
def test_invalid_key_is_an_error(key):
    errors, _ = validate_config({"hotkey": "<f8>", "actions": [{"type": "key_press", "key": key}]})
    assert len(errors) == 1
    assert "key" in errors[0]


def test_missing_key_is_an_error():
    errors, _ = validate_config({"hotkey": "<f8>", "actions": [{"type": "key_press"}]})
    assert len(errors) == 1
    assert "missing required field" in errors[0]


@pytest.mark.parametrize("key", ["a", "space", "enter", "f1"])
def test_valid_keys_pass(key):
    assert validate_config({"hotkey": "<f8>", "actions": [{"type": "key_press", "key": key}]}) == ([], [])


# --- pause actions ---------------------------------------------------------------------


@pytest.mark.parametrize("value", ["fast", None, True, -1, float("nan")])
def test_invalid_pause_duration_is_an_error(value):
    errors, _ = validate_config({"hotkey": "<f8>", "actions": [{"type": "pause", "duration": value}]})
    assert len(errors) == 1
    assert "duration" in errors[0]


# --- routine fields ---------------------------------------------------------------------


@pytest.mark.parametrize("repeat", ["yes", 1, 0, None, []])
def test_invalid_repeat_is_an_error(repeat):
    errors, _ = validate_config({"hotkey": "<f8>", "repeat": repeat, "actions": []})
    assert len(errors) == 1
    assert "repeat" in errors[0]


@pytest.mark.parametrize("repeat", [True, False])
def test_valid_repeat_passes(repeat):
    assert validate_config({"hotkey": "<f8>", "repeat": repeat, "actions": []}) == ([], [])


def test_unknown_keys_in_routine_are_warnings():
    errors, warnings = validate_config({"hotkey": "<f8>", "routiney": True, "actions": []})
    assert errors == []
    assert len(warnings) == 1
    assert "routiney" in warnings[0]


# --- reporting ---------------------------------------------------------------------


def test_all_problems_are_reported_together():
    config = {
        "hotkey": "invalid_syntax",
        "actions": [
            {"type": "clyck"},
            {"type": "click", "button": "middle"},
            {"type": "key_press", "key": "abc"},
            {"type": "pause", "duration": "fast"},
        ],
    }
    errors, _ = validate_config(config)
    assert len(errors) == 5
    # Every error carries a location pointing at the offending field.
    assert all(": " in e for e in errors)


# --- load-level integration ----------------------------------------------------------------


def test_autoclicker_raises_config_error_on_invalid_config(tmp_path, fake_mouse, fake_keyboard):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"hotkey": "invalid_syntax", "actions": []}))

    with pytest.raises(ConfigError) as excinfo:
        AutoClicker(
            config_path=str(path),
            mouse_controller=fake_mouse,
            keyboard_controller=fake_keyboard,
        )
    assert "invalid_syntax" in str(excinfo.value)


def test_autoclicker_prints_warnings_for_unknown_keys(make_clicker, capsys):
    make_clicker({"hotkey": "<f8>", "actions": [], "hotkeyy": 1})
    out = capsys.readouterr().out
    assert "hotkeyy" in out
    assert "Configuration loaded" in out


def test_bundled_configs_are_valid():
    """The shipped config.json and every example must pass validation."""
    root = Path(__file__).resolve().parent.parent
    paths = [root / "config.json", *sorted((root / "examples").glob("*.json"))]
    assert paths, "no bundled configs found"
    for path in paths:
        config = json.loads(path.read_text())
        errors, _ = validate_config(config)
        assert errors == [], f"{path.name}: {errors}"
