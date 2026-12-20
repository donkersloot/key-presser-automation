"""Unit tests for AutoClicker lifecycle: toggle() and run_actions()."""

import json
import threading
import time

from clicker import AutoClicker


def test_toggle_flips_running(make_clicker):
    clicker = make_clicker({"hotkey": "<f8>", "actions": []})
    assert clicker.running is False

    clicker.toggle("<f8>")
    assert clicker.running is True

    clicker.toggle("<f8>")
    assert clicker.running is False


def test_toggle_reloads_config_on_start(tmp_path, fake_mouse, fake_keyboard):
    """Config is re-read every time the clicker is started, so edits apply."""
    path = tmp_path / "config.json"
    first = {"hotkey": "<f8>", "actions": [{"type": "pause", "duration": 1.0}]}
    second = {"hotkey": "<f9>", "actions": [{"type": "click", "button": "right"}]}
    path.write_text(json.dumps(first))

    clicker = AutoClicker(
        config_path=str(path),
        mouse_controller=fake_mouse,
        keyboard_controller=fake_keyboard,
    )
    assert clicker.config == first

    clicker.toggle("<f8>")  # start (reloads first)
    path.write_text(json.dumps(second))
    clicker.toggle("<f8>")  # stop
    clicker.toggle("<f8>")  # start again (reloads second)

    assert clicker.config == second


def test_run_actions_executes_actions_in_order_until_stopped(make_clicker, fake_mouse, fake_keyboard):
    """The action loop runs actions in order and halts once running is cleared."""
    clicker = make_clicker({
        "hotkey": "<f8>",
        "actions": [
            {"type": "key_press", "key": "a", "hold_time": 0},
            {"type": "click", "button": "left", "hold_time": 0},
            {"type": "key_press", "key": "b", "hold_time": 0},
        ],
    })

    # Pressing 'a' stops the clicker; the later actions must not run.
    def stop_on_a(key):
        if key == "a":
            clicker.running = False
            clicker.program_running = False

    fake_keyboard.on_press = stop_on_a
    clicker.running = True
    clicker.active_hotkey = "<f8>"

    thread = threading.Thread(target=clicker.run_actions, daemon=True)
    thread.start()
    thread.join(timeout=5.0)

    assert not thread.is_alive(), "run_actions did not stop"
    assert fake_keyboard.events == [("press", "a"), ("release", "a")]
    assert fake_mouse.events == []


def test_run_actions_loops_repeatedly_while_running(make_clicker, fake_keyboard):
    """While running, the configured actions loop continuously."""
    clicker = make_clicker({
        "hotkey": "<f8>",
        "actions": [{"type": "key_press", "key": "a", "hold_time": 0}],
    })
    clicker.running = True
    clicker.active_hotkey = "<f8>"

    # Stop after the 5th press to keep the test bounded.
    press_count = {"n": 0}

    def stop_after_five(key):
        press_count["n"] += 1
        if press_count["n"] >= 5:
            clicker.running = False
            clicker.program_running = False

    fake_keyboard.on_press = stop_after_five

    thread = threading.Thread(target=clicker.run_actions, daemon=True)
    thread.start()
    thread.join(timeout=5.0)

    assert not thread.is_alive(), "run_actions did not stop"
    assert press_count["n"] == 5


def test_run_actions_does_nothing_while_stopped(make_clicker, fake_mouse, fake_keyboard):
    clicker = make_clicker({
        "hotkey": "<f8>",
        "actions": [{"type": "click", "button": "left", "hold_time": 0}],
    })
    # running stays False

    thread = threading.Thread(target=clicker.run_actions, daemon=True)
    thread.start()
    time.sleep(0.3)
    clicker.program_running = False
    thread.join(timeout=2.0)

    assert not thread.is_alive()
    assert fake_mouse.events == []
    assert fake_keyboard.events == []


def test_run_actions_exits_when_program_running_cleared(make_clicker):
    clicker = make_clicker({"hotkey": "<f8>", "actions": []})

    thread = threading.Thread(target=clicker.run_actions, daemon=True)
    thread.start()
    time.sleep(0.1)
    clicker.program_running = False
    thread.join(timeout=2.0)

    assert not thread.is_alive()


# --- repeat option (one-shot mode) --------------------------------------------


def _wait_until_stopped(clicker, timeout=5.0):
    """Block until the clicker has stopped (running flipped back to False)."""
    deadline = time.monotonic() + timeout
    while clicker.running and time.monotonic() < deadline:
        time.sleep(0.01)
    assert clicker.running is False, "clicker did not stop within the timeout"


def test_run_actions_runs_sequence_once_when_repeat_false(make_clicker, fake_keyboard):
    """With "repeat": false, the actions run exactly one pass, then the clicker
    returns to the idle (listening) state."""
    clicker = make_clicker({
        "hotkey": "<f8>",
        "repeat": False,
        "actions": [{"type": "key_press", "key": "a", "hold_time": 0}],
    })
    clicker.running = True
    clicker.active_hotkey = "<f8>"

    thread = threading.Thread(target=clicker.run_actions, daemon=True)
    thread.start()
    _wait_until_stopped(clicker)

    # Only the sequence stopped; the program is still listening for the hotkey.
    assert clicker.program_running is True

    clicker.program_running = False
    thread.join(timeout=2.0)

    assert not thread.is_alive(), "run_actions did not stop"
    assert fake_keyboard.events == [("press", "a"), ("release", "a")]
    assert clicker.running is False


def test_repeat_false_rearms_on_every_hotkey_press(make_clicker, fake_keyboard):
    """Pressing the hotkey again re-arms a completed one-shot sequence."""
    clicker = make_clicker({
        "hotkey": "<f8>",
        "repeat": False,
        "actions": [{"type": "key_press", "key": "a", "hold_time": 0}],
    })

    thread = threading.Thread(target=clicker.run_actions, daemon=True)
    thread.start()

    clicker.toggle("<f8>")  # hotkey: start pass 1
    _wait_until_stopped(clicker)
    clicker.toggle("<f8>")  # hotkey: start pass 2
    _wait_until_stopped(clicker)

    clicker.program_running = False
    thread.join(timeout=2.0)

    assert not thread.is_alive(), "run_actions did not stop"
    assert fake_keyboard.events == [("press", "a"), ("release", "a")] * 2


def test_repeat_false_manual_stop_mid_sequence_has_no_duplicate_stopped_message(
    make_clicker, fake_keyboard, capsys
):
    """A manual hotkey stop mid-sequence prints its own STOPPED message exactly
    once; the one-shot auto-stop must not add a duplicate."""
    clicker = make_clicker({
        "hotkey": "<f8>",
        "repeat": False,
        "actions": [
            {"type": "key_press", "key": "a", "hold_time": 0},
            {"type": "pause", "duration": 5.0},
            {"type": "key_press", "key": "b", "hold_time": 0},
        ],
    })
    clicker.running = True
    clicker.active_hotkey = "<f8>"

    def stop_on_a(key):
        if key == "a":
            clicker.toggle("<f8>")  # user presses the hotkey mid-sequence

    fake_keyboard.on_press = stop_on_a

    thread = threading.Thread(target=clicker.run_actions, daemon=True)
    thread.start()
    _wait_until_stopped(clicker)

    clicker.program_running = False
    thread.join(timeout=2.0)

    assert not thread.is_alive(), "run_actions did not stop"
    assert fake_keyboard.events == [("press", "a"), ("release", "a")]

    out = capsys.readouterr().out
    assert out.count("AutoClicker STOPPED") == 1
    assert "sequence complete" not in out


# --- multiple hotkeys (exclusive toggle) ---------------------------------------


MULTI_HOTKEY_CONFIG = {
    "hotkeys": {
        "<f8>": {"repeat": True, "actions": [{"type": "key_press", "key": "a", "hold_time": 0}]},
        "<f9>": {"repeat": False, "actions": [{"type": "key_press", "key": "b", "hold_time": 0}]},
    },
}


def test_toggle_same_hotkey_twice_stops_the_routine(make_clicker):
    """Pressing the active hotkey again stops its routine and returns to idle."""
    clicker = make_clicker(MULTI_HOTKEY_CONFIG)
    assert clicker.running is False
    assert clicker.active_hotkey is None

    clicker.toggle("<f8>")
    assert clicker.running is True
    assert clicker.active_hotkey == "<f8>"

    clicker.toggle("<f8>")
    assert clicker.running is False
    assert clicker.active_hotkey is None


def test_toggle_other_hotkey_switches_to_the_new_routine(make_clicker):
    """Only one routine is active at a time: switching hotkeys swaps the active one."""
    clicker = make_clicker(MULTI_HOTKEY_CONFIG)

    clicker.toggle("<f8>")
    clicker.toggle("<f9>")

    assert clicker.running is True
    assert clicker.active_hotkey == "<f9>"


def test_run_actions_switches_routine_when_hotkey_changes(make_clicker, fake_keyboard):
    """Pressing a second hotkey mid-sequence stops the first routine's loop and
    runs the second routine instead."""
    clicker = make_clicker(MULTI_HOTKEY_CONFIG)

    press_count = {"a": 0}

    def switch_on_third_press(key):
        if key == "a":
            press_count["a"] += 1
            if press_count["a"] >= 3:
                clicker.toggle("<f9>")  # user presses the second hotkey

    fake_keyboard.on_press = switch_on_third_press

    thread = threading.Thread(target=clicker.run_actions, daemon=True)
    thread.start()

    clicker.toggle("<f8>")  # hotkey: start the looping routine
    _wait_until_stopped(clicker)

    clicker.program_running = False
    thread.join(timeout=2.0)

    assert not thread.is_alive(), "run_actions did not stop"
    assert fake_keyboard.events == (
        [("press", "a"), ("release", "a")] * 3
        + [("press", "b"), ("release", "b")]
    )


# --- action errors (the loop must survive a failing action) ----------------------


def _raise_on_multi_char_key(key):
    """Mimic pynput's controller, which rejects any key string longer than 1 char."""
    if isinstance(key, str) and len(key) != 1:
        raise ValueError(key)


def test_run_actions_stops_cleanly_when_an_action_raises(make_clicker, fake_keyboard, capsys):
    """An action that raises at runtime (e.g. a key the platform rejects) must
    stop the routine cleanly instead of killing the loop thread while 'running'
    stays True. Load-time validation (issue #6) rejects known-bad values like
    this before they can be loaded, so the bad action is injected directly into
    the loaded routines to exercise the runtime guard."""
    clicker = make_clicker({"hotkey": "<f8>", "actions": []})
    clicker.routines["<f8>"]["actions"] = [{"type": "key_press", "key": "abc", "hold_time": 0}]
    clicker.running = True
    clicker.active_hotkey = "<f8>"
    fake_keyboard.on_press = _raise_on_multi_char_key

    thread = threading.Thread(target=clicker.run_actions, daemon=True)
    thread.start()
    _wait_until_stopped(clicker)

    # The routine stopped, but the loop itself is alive and still listening.
    assert thread.is_alive(), "run_actions thread died"
    assert clicker.program_running is True
    assert clicker.active_hotkey is None

    out = capsys.readouterr().out
    assert "Action failed (key_press)" in out
    assert out.count("AutoClicker STOPPED") == 1

    clicker.program_running = False
    thread.join(timeout=2.0)

    assert not thread.is_alive(), "run_actions did not stop"


def test_run_actions_stops_cleanly_on_invalid_mouse_button(make_clicker, fake_mouse, fake_keyboard, capsys):
    """The ValueError raised for an unsupported button value stops the routine
    cleanly instead of killing the loop thread. Load-time validation (issue #6)
    rejects bad button values before they can be loaded, so the bad action is
    injected directly into the loaded routines to exercise the runtime guard."""
    clicker = make_clicker({"hotkey": "<f8>", "actions": []})
    clicker.routines["<f8>"]["actions"] = [{"type": "click", "button": "middle", "hold_time": 0}]
    clicker.running = True
    clicker.active_hotkey = "<f8>"

    thread = threading.Thread(target=clicker.run_actions, daemon=True)
    thread.start()
    _wait_until_stopped(clicker)

    assert thread.is_alive(), "run_actions thread died"
    assert fake_mouse.events == []  # the invalid button was never pressed

    out = capsys.readouterr().out
    assert "Action failed (click)" in out
    assert "Unknown mouse button" in out

    clicker.program_running = False
    thread.join(timeout=2.0)

    assert not thread.is_alive(), "run_actions did not stop"


def test_toggle_rejects_invalid_config_and_reruns_after_fix(make_clicker, fake_keyboard, capsys):
    """Issue #6: a config that fails validation is rejected at load time — toggle
    prints the problems and does not start. Fixing the file and pressing the
    hotkey again runs the sequence: toggle() reloads the config on every start."""
    clicker = make_clicker({"hotkey": "<f8>", "actions": []})

    thread = threading.Thread(target=clicker.run_actions, daemon=True)
    thread.start()

    # Break the config on disk (a multi-char key is rejected by validation).
    with open(clicker.config_path, "w") as f:
        json.dump({"hotkey": "<f8>", "actions": [{"type": "key_press", "key": "abc"}]}, f)

    clicker.toggle("<f8>")  # start with the broken config: rejected, never starts
    assert clicker.running is False
    assert clicker.active_hotkey is None
    assert "Config error" in capsys.readouterr().out

    # Fix the config on disk and re-arm; the loop must pick up the new actions.
    with open(clicker.config_path, "w") as f:
        json.dump({"hotkey": "<f8>", "repeat": False,
                   "actions": [{"type": "key_press", "key": "a", "hold_time": 0}]}, f)
    clicker.toggle("<f8>")
    _wait_until_stopped(clicker)

    assert fake_keyboard.events == [("press", "a"), ("release", "a")]

    clicker.program_running = False
    thread.join(timeout=2.0)

    assert not thread.is_alive(), "run_actions did not stop"


def test_repeat_false_action_error_stops_without_duplicate_message(make_clicker, fake_keyboard, capsys):
    """A failing action in a one-shot sequence stops it exactly once; the
    one-shot auto-stop must not add a duplicate message. The bad action is
    injected directly into the loaded routines (see the note in
    test_run_actions_stops_cleanly_when_an_action_raises)."""
    clicker = make_clicker({"hotkey": "<f8>", "repeat": False, "actions": []})
    clicker.routines["<f8>"]["actions"] = [{"type": "key_press", "key": "abc", "hold_time": 0}]
    clicker.running = True
    clicker.active_hotkey = "<f8>"
    fake_keyboard.on_press = _raise_on_multi_char_key

    thread = threading.Thread(target=clicker.run_actions, daemon=True)
    thread.start()
    _wait_until_stopped(clicker)

    out = capsys.readouterr().out
    assert out.count("AutoClicker STOPPED") == 1
    assert "sequence complete" not in out

    clicker.program_running = False
    thread.join(timeout=2.0)

    assert not thread.is_alive(), "run_actions did not stop"