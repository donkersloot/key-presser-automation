import pytest

from clicker import AutoClicker


class RecordingController:
    """Fake pynput controller that records press/release calls in order.

    Stands in for pynput's mouse.Controller / keyboard.Controller so unit
    tests can assert on simulated input without a display or real hardware.
    """

    def __init__(self):
        self.events = []
        # Optional callback invoked with the key argument on every press.
        self.on_press = None

    def press(self, key):
        self.events.append(("press", key))
        if self.on_press is not None:
            self.on_press(key)

    def release(self, key):
        self.events.append(("release", key))


@pytest.fixture
def fake_mouse():
    return RecordingController()


@pytest.fixture
def fake_keyboard():
    return RecordingController()


@pytest.fixture
def make_clicker(tmp_path, fake_mouse, fake_keyboard):
    """Factory fixture building an AutoClicker with fake controllers.

    - config=None and no config_path: points at a missing file, so the
      clicker falls back to its default config (current behavior).
    - config=<dict>: written to a fresh tmp config file and loaded.
    - config_path: use an existing/explicit path instead of a fresh tmp file.
    """

    def _make(config=None, config_path=None):
        if config_path is None:
            config_path = tmp_path / "config.json"
            if config is not None:
                import json
                from pathlib import Path

                Path(config_path).write_text(json.dumps(config))
        return AutoClicker(
            config_path=str(config_path),
            mouse_controller=fake_mouse,
            keyboard_controller=fake_keyboard,
        )

    return _make