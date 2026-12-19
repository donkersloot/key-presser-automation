"""Unit tests for AutoClicker.execute_action.

Covers the click, key_press and pause action types, including current
behaviors around defaults, unknown buttons, and the running-flag guard.
"""

import threading
import time

import pytest
from pynput import keyboard as pynput_keyboard
from pynput import mouse as pynput_mouse


# --- click actions ---------------------------------------------------------


def test_click_left_presses_then_releases(make_clicker, fake_mouse):
    clicker = make_clicker()
    clicker.running = True

    clicker.execute_action({"type": "click", "button": "left", "hold_time": 0})

    assert fake_mouse.events == [
        ("press", pynput_mouse.Button.left),
        ("release", pynput_mouse.Button.left),
    ]


def test_click_right_presses_right_button(make_clicker, fake_mouse):
    clicker = make_clicker()
    clicker.running = True

    clicker.execute_action({"type": "click", "button": "right", "hold_time": 0})

    assert fake_mouse.events == [
        ("press", pynput_mouse.Button.right),
        ("release", pynput_mouse.Button.right),
    ]


def test_click_defaults_to_left_button(make_clicker, fake_mouse):
    clicker = make_clicker()
    clicker.running = True

    clicker.execute_action({"type": "click", "hold_time": 0})

    assert fake_mouse.events == [
        ("press", pynput_mouse.Button.left),
        ("release", pynput_mouse.Button.left),
    ]


@pytest.mark.parametrize("button", ["middle", "Left", "LEFT", "btn3", None, [], 1])
def test_click_rejects_unsupported_button_values_without_clicking(make_clicker, fake_mouse, button):
    """Unsupported values must fail loudly instead of silently producing a right-click."""
    clicker = make_clicker()
    clicker.running = True

    with pytest.raises(ValueError, match="Unknown mouse button"):
        clicker.execute_action({"type": "click", "button": button, "hold_time": 0})

    assert fake_mouse.events == []


def test_click_default_hold_time_sleeps(make_clicker, fake_mouse):
    """hold_time defaults to 0.1s when omitted."""
    clicker = make_clicker()
    clicker.running = True

    start = time.monotonic()
    clicker.execute_action({"type": "click", "button": "left"})
    elapsed = time.monotonic() - start

    assert elapsed >= 0.05  # ~0.1s; loose lower bound to avoid flakiness
    assert len(fake_mouse.events) == 2


def test_execute_action_is_noop_when_not_running(make_clicker, fake_mouse, fake_keyboard):
    clicker = make_clicker()
    assert clicker.running is False

    clicker.execute_action({"type": "click", "button": "left", "hold_time": 0})
    clicker.execute_action({"type": "key_press", "key": "a", "hold_time": 0})

    assert fake_mouse.events == []
    assert fake_keyboard.events == []


# --- key_press actions -----------------------------------------------------


def test_key_press_plain_character(make_clicker, fake_keyboard):
    clicker = make_clicker()
    clicker.running = True

    clicker.execute_action({"type": "key_press", "key": "a", "hold_time": 0})

    assert fake_keyboard.events == [("press", "a"), ("release", "a")]


@pytest.mark.parametrize(
    "key_str,expected",
    [
        ("space", pynput_keyboard.Key.space),
        ("enter", pynput_keyboard.Key.enter),
        ("shift", pynput_keyboard.Key.shift),
    ],
)
def test_key_press_special_keys_resolve_to_keyboard_key_enum(make_clicker, fake_keyboard, key_str, expected):
    """Special key names are resolved via getattr(keyboard.Key, name)."""
    clicker = make_clicker()
    clicker.running = True

    clicker.execute_action({"type": "key_press", "key": key_str, "hold_time": 0})

    assert fake_keyboard.events == [("press", expected), ("release", expected)]


def test_key_press_missing_key_is_noop(make_clicker, fake_keyboard):
    """Current behavior: an action without a 'key' is silently ignored."""
    clicker = make_clicker()
    clicker.running = True

    clicker.execute_action({"type": "key_press", "hold_time": 0})

    assert fake_keyboard.events == []


def test_key_press_empty_key_string_is_noop(make_clicker, fake_keyboard):
    clicker = make_clicker()
    clicker.running = True

    clicker.execute_action({"type": "key_press", "key": "", "hold_time": 0})

    assert fake_keyboard.events == []


# --- pause actions ----------------------------------------------------------


def test_pause_waits_for_duration(make_clicker):
    clicker = make_clicker()
    clicker.running = True

    start = time.monotonic()
    clicker.execute_action({"type": "pause", "duration": 0.1})
    elapsed = time.monotonic() - start

    assert elapsed >= 0.05  # ~0.1s; loose lower bound to avoid flakiness


def test_pause_stops_early_when_running_cleared(make_clicker):
    """The pause loop checks self.running, so stopping interrupts it promptly."""
    clicker = make_clicker()
    clicker.running = True

    done = threading.Event()

    def run_pause():
        clicker.execute_action({"type": "pause", "duration": 30.0})
        done.set()

    thread = threading.Thread(target=run_pause, daemon=True)
    thread.start()

    time.sleep(0.2)
    clicker.running = False

    assert done.wait(timeout=2.0), "pause did not stop after running was cleared"


# --- unknown actions ---------------------------------------------------------


def test_unknown_action_type_is_ignored(make_clicker, fake_mouse, fake_keyboard):
    """Current behavior: unknown action types are silently ignored."""
    clicker = make_clicker()
    clicker.running = True

    clicker.execute_action({"type": "dance", "duration": 0})
    clicker.execute_action({})

    assert fake_mouse.events == []
    assert fake_keyboard.events == []