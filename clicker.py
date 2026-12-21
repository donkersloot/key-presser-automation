__version__ = "1.0.1"

import functools
import json
import sys
import time
import threading
from pynput import mouse, keyboard


MOUSE_BUTTONS = {"left": mouse.Button.left, "right": mouse.Button.right}
DEFAULT_HOTKEY = "<f8>"

# Config schema knowledge, used by validate_config().
VALID_ACTION_TYPES = ("click", "key_press", "pause")
VALID_BUTTONS = ("left", "right")
KNOWN_ACTION_KEYS = {"type", "button", "hold_time", "key", "duration"}
KNOWN_ROUTINE_KEYS = {"description", "repeat", "actions"}
KNOWN_TOP_LEVEL_KEYS = {"description", "hotkey", "hotkeys"}
# Legacy single-hotkey format: the config object itself is the routine.
KNOWN_LEGACY_KEYS = KNOWN_ROUTINE_KEYS | {"hotkey"}


class ConfigError(Exception):
    """Raised when a config file cannot be read or fails validation."""


def normalize_routines(config):
    """Return the canonical {hotkey: routine} mapping for a parsed config.

    Supports both the multi-hotkey format ({"hotkeys": {...}}) and the legacy
    single-hotkey format ({"hotkey": ..., "actions": [...]}). If both are
    present, "hotkeys" wins. Raises ValueError for a malformed "hotkeys" value.
    """
    hotkeys = config.get("hotkeys")
    if hotkeys is None:
        # Legacy single-routine format: the config object itself is the routine.
        return {config.get("hotkey", DEFAULT_HOTKEY): config}
    if not isinstance(hotkeys, dict) or not hotkeys:
        raise ValueError("'hotkeys' must be a non-empty object mapping hotkeys to routines")
    for hotkey_str, routine in hotkeys.items():
        if not isinstance(routine, dict):
            raise ValueError(f"routine for hotkey {hotkey_str!r} must be an object")
    return dict(hotkeys)


def _field_path(base, name):
    """Join a container path with a field name; an empty base yields the bare name."""
    return f"{base}.{name}" if base else name


def _actions_path(base, index):
    """Path of the index-th action inside the routine located at `base`."""
    actions_path = f"{base}.actions" if base else "actions"
    return f"{actions_path}[{index}]"


def _validate_hotkey(value, location, errors):
    """Validate one hotkey string using pynput's own parser.

    `location` describes where the value was found (e.g. 'hotkey' or
    'hotkeys["<f8>"]') so the error message can point at it.
    """
    if not isinstance(value, str):
        errors.append(f"{location}: hotkey must be a string, got {value!r}")
        return
    if not value:
        errors.append(f"{location}: hotkey must be a non-empty string")
        return
    try:
        # The same parser GlobalHotKeys uses, so anything that validates here
        # is guaranteed to be accepted when the listener is constructed.
        keyboard.HotKey.parse(value)
    except ValueError:
        errors.append(
            f"{location}: invalid hotkey {value!r}; expected '<name>' special keys "
            "(e.g. '<f8>'), single characters (e.g. 'a'), or '+'-combined forms "
            "(e.g. '<ctrl>+<alt>+s')"
        )


def _validate_number(value):
    """True for finite, non-negative JSON numbers (bools are not numbers here)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    # NaN fails `value >= 0`; infinity is caught by the explicit comparison.
    return bool(value >= 0 and value != float("inf"))


def _check_non_negative_number(action, field, base, errors):
    if field not in action:
        return
    value = action[field]
    if not _validate_number(value):
        errors.append(f"{_field_path(base, field)}: must be a finite number >= 0, got {value!r}")


def _validate_key_press_key(action, base, errors):
    path = _field_path(base, "key")
    if "key" not in action:
        errors.append(
            f"{path}: missing required field; expected a single character "
            "(e.g. 'a') or a key name (e.g. 'space', 'enter')"
        )
        return
    key = action["key"]
    if not isinstance(key, str) or not key:
        errors.append(f"{path}: must be a non-empty string, got {key!r}")
    elif len(key) > 1 and key not in keyboard.Key.__members__:
        errors.append(
            f"{path}: unknown key {key!r}; expected a single character "
            "(e.g. 'a') or a key name (e.g. 'space', 'enter')"
        )


def _validate_action(action, base, errors, warnings):
    """Validate one action object located at `base` (e.g. 'actions[0]')."""
    if not isinstance(action, dict):
        errors.append(f"{base}: action must be an object")
        return

    for key in action:
        if key not in KNOWN_ACTION_KEYS:
            warnings.append(f"unknown key {key!r} in {base} (ignored)")

    action_type = action.get("type")
    if action_type not in VALID_ACTION_TYPES:
        errors.append(
            f"{_field_path(base, 'type')}: unknown action type {action_type!r} "
            "(expected one of: click, key_press, pause)"
        )
        return

    if action_type == "click":
        if "button" in action and action["button"] not in VALID_BUTTONS:
            errors.append(
                f"{_field_path(base, 'button')}: unknown mouse button "
                f"{action['button']!r}; expected one of: 'left', 'right'"
            )
        _check_non_negative_number(action, "hold_time", base, errors)
    elif action_type == "key_press":
        _validate_key_press_key(action, base, errors)
        _check_non_negative_number(action, "hold_time", base, errors)
    else:  # pause
        _check_non_negative_number(action, "duration", base, errors)


def _validate_routine(routine, base, errors, warnings, known_keys):
    """Validate one routine object located at `base` ('' for the config root)."""
    if not isinstance(routine, dict):
        errors.append(f"{base or 'routine'}: routine must be an object")
        return

    location = base if base else "the config"
    for key in routine:
        if key not in known_keys:
            warnings.append(f"unknown key {key!r} in {location} (ignored)")

    if "repeat" in routine and not isinstance(routine["repeat"], bool):
        errors.append(f"{_field_path(base, 'repeat')}: must be a boolean (true or false)")

    if "actions" in routine:
        actions = routine["actions"]
        if not isinstance(actions, list):
            errors.append(f"{_field_path(base, 'actions')}: must be a list of actions")
        else:
            for index, action in enumerate(actions):
                _validate_action(action, _actions_path(base, index), errors, warnings)


def validate_config(config):
    """Check a parsed config and return (errors, warnings).

    Errors are problems that must be fixed before the config can run; warnings
    are cosmetic (unknown keys) and never block loading. Every problem carries
    a location (e.g. `hotkeys["<f8>"].actions[0].type`) so users can find it.
    Supports both the multi-hotkey format ({"hotkeys": {...}}) and the legacy
    single-hotkey format ({"hotkey": ..., "actions": [...]}).
    """
    errors = []
    warnings = []
    if not isinstance(config, dict):
        errors.append("the config must be a JSON object")
        return errors, warnings

    hotkeys = config.get("hotkeys")
    if hotkeys is not None:
        # Multi-hotkey format.
        for key in config:
            if key not in KNOWN_TOP_LEVEL_KEYS:
                warnings.append(f"unknown key {key!r} at the top level of the config (ignored)")
        if "hotkey" in config:
            warnings.append("'hotkey' is ignored because 'hotkeys' is present")
        if not isinstance(hotkeys, dict) or not hotkeys:
            errors.append("'hotkeys' must be a non-empty object mapping hotkey strings to routines")
        else:
            for hotkey_str, routine in hotkeys.items():
                base = f'hotkeys["{hotkey_str}"]'
                _validate_hotkey(hotkey_str, base, errors)
                _validate_routine(routine, base, errors, warnings, KNOWN_ROUTINE_KEYS)
    else:
        # Legacy single-hotkey format: the config object itself is the routine,
        # so _validate_routine() also covers unknown top-level keys here.
        if "hotkey" in config:
            _validate_hotkey(config["hotkey"], "hotkey", errors)
        _validate_routine(config, "", errors, warnings, KNOWN_LEGACY_KEYS)

    return errors, warnings


class AutoClicker:
    def __init__(self, config_path='config.json', mouse_controller=None, keyboard_controller=None):
        self.config_path = config_path
        self.running = False
        # Hotkey of the currently active routine; None while idle.
        self.active_hotkey = None
        self.program_running = True
        # Controllers can be injected for testing; defaults to real pynput controllers.
        self.mouse_controller = mouse_controller if mouse_controller is not None else mouse.Controller()
        self.keyboard_controller = keyboard_controller if keyboard_controller is not None else keyboard.Controller()
        self.load_config()

    def load_config(self):
        try:
            with open(self.config_path, 'r') as f:
                config = json.load(f)
        except FileNotFoundError:
            # A missing config file is not fatal: fall back to the defaults.
            print(f"Error loading config: {self.config_path} not found; using default config")
            self.config = {"hotkey": DEFAULT_HOTKEY, "actions": []}
            self.routines = normalize_routines(self.config)
            return
        except OSError as e:
            raise ConfigError(f"cannot read config file {self.config_path}: {e}") from e
        except ValueError as e:
            # json.JSONDecodeError (and unicode decode problems) land here.
            raise ConfigError(f"invalid JSON in {self.config_path}: {e}") from e

        errors, warnings = validate_config(config)
        for warning in warnings:
            print(f"Config warning: {warning}")
        if errors:
            plural = "s" if len(errors) != 1 else ""
            problems = "\n".join(f"  - {error}" for error in errors)
            raise ConfigError(f"{len(errors)} config problem{plural} in {self.config_path}:\n{problems}")

        self.config = config
        self.routines = normalize_routines(self.config)
        hotkeys = ", ".join(self.routines)
        print(f"Configuration loaded. Hotkeys: {hotkeys}")
        for hotkey_str, routine in self.routines.items():
            if 'description' in routine:
                print(f"  {hotkey_str}: {routine['description']}")
        if 'description' in self.config:
            print(f"Description: {self.config['description']}")

    def execute_action(self, action):
        if not self.running:
            return

        action_type = action.get('type')
        
        if action_type == 'click':
            button_str = action.get('button', 'left')
            try:
                button = MOUSE_BUTTONS[button_str]
            except (KeyError, TypeError):
                raise ValueError(
                    f"Unknown mouse button {button_str!r}; expected one of: 'left', 'right'"
                ) from None
            hold_time = action.get('hold_time', 0.1)
            
            print(f"Clicking {button_str} button (hold: {hold_time}s)")
            self.mouse_controller.press(button)
            time.sleep(hold_time)
            self.mouse_controller.release(button)
            
        elif action_type == 'key_press':
            key_str = action.get('key')
            hold_time = action.get('hold_time', 0.1)
            
            if key_str:
                print(f"Pressing key: {key_str} (hold: {hold_time}s)")
                
                # Handle special keys
                key = key_str
                if hasattr(keyboard.Key, key_str):
                    key = getattr(keyboard.Key, key_str)
                
                self.keyboard_controller.press(key)
                time.sleep(hold_time)
                self.keyboard_controller.release(key)

        elif action_type == 'pause':
            duration = action.get('duration', 1.0)
            print(f"Pausing for {duration}s")
            # Sleep in small chunks to allow immediate stopping
            end_time = time.time() + duration
            while time.time() < end_time and self.running:
                time.sleep(0.1)

    def run_actions(self):
        while self.program_running:
            if self.running:
                # Look up the active routine on every pass so hotkey switches
                # and config reloads are picked up immediately.
                hotkey = self.active_hotkey
                routine = self.routines.get(hotkey, {})
                repeat = routine.get('repeat', True)
                actions = routine.get('actions', [])
                for action in actions:
                    if not self.running or self.active_hotkey != hotkey:
                        break
                    try:
                        self.execute_action(action)
                    except Exception as e:
                        # An action raised (e.g. an invalid key/button value):
                        # stop the routine cleanly instead of letting the
                        # exception kill this thread while "running" stays True.
                        print(f"Action failed ({action.get('type')}): {e}")
                        self.running = False
                        self.active_hotkey = None
                        print("AutoClicker STOPPED (action failed)")
                        break
                if not repeat and self.running and self.active_hotkey == hotkey:
                    # One-shot mode: a completed pass returns to the idle state.
                    # The guards avoid a duplicate message when the user already
                    # stopped or switched away from the sequence via the hotkey.
                    self.running = False
                    self.active_hotkey = None
                    print("AutoClicker STOPPED (sequence complete)")
            else:
                time.sleep(0.1)

    def toggle(self, hotkey_str):
        if self.running and self.active_hotkey == hotkey_str:
            # Pressing the active hotkey again stops its routine.
            self.running = False
            self.active_hotkey = None
            print("AutoClicker STOPPED")
        else:
            # Reload and validate the config before starting, so a broken config
            # never leaves the clicker "running" with no usable routine.
            try:
                self.load_config()
            except ConfigError as e:
                print(f"Config error: {e}")
                return
            # Starting (or switching to) a routine; only one runs at a time.
            self.active_hotkey = hotkey_str
            self.running = True
            print(f"AutoClicker STARTED (hotkey: {hotkey_str})")

    def start(self):
        # Start the action loop in a separate thread
        action_thread = threading.Thread(target=self.run_actions)
        action_thread.daemon = True
        action_thread.start()

        # Setup hotkey listener: one entry per configured routine. Config
        # validation rejects hotkey strings GlobalHotKeys would refuse, so a
        # failure here is a platform problem, not a config problem.
        try:
            listener = keyboard.GlobalHotKeys({
                hotkey_str: functools.partial(self.toggle, hotkey_str)
                for hotkey_str in self.routines
            })
            listener.start()
        except Exception as e:
            print(f"Error: could not start the hotkey listener: {e}")
            self.program_running = False
            return

        print(f"Listening for hotkeys: {', '.join(self.routines)}")
        print("Press Ctrl+C to exit program")

        try:
            while self.program_running:
                time.sleep(0.1)
        except KeyboardInterrupt:
            print("\nExiting...")
            self.program_running = False
            listener.stop()
        except Exception as e:
            print(f"Error: {e}")
            self.program_running = False
            listener.stop()

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Python Auto Clicker")
    parser.add_argument("config", nargs="?", default="config.json", help="Path to the configuration file (default: config.json)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args()

    print(f"Python Auto Clicker v{__version__}")
    try:
        clicker = AutoClicker(config_path=args.config)
        clicker.start()
    except ConfigError as e:
        print(e)
        sys.exit(1)
