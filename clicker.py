import functools
import json
import time
import threading
from pynput import mouse, keyboard


MOUSE_BUTTONS = {"left": mouse.Button.left, "right": mouse.Button.right}
DEFAULT_HOTKEY = "<f8>"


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
                self.config = json.load(f)
            self.routines = normalize_routines(self.config)
            hotkeys = ", ".join(self.routines)
            print(f"Configuration loaded. Hotkeys: {hotkeys}")
            for hotkey_str, routine in self.routines.items():
                if 'description' in routine:
                    print(f"  {hotkey_str}: {routine['description']}")
            if 'description' in self.config:
                print(f"Description: {self.config['description']}")
        except Exception as e:
            print(f"Error loading config: {e}")
            self.config = {"hotkey": DEFAULT_HOTKEY, "actions": []}
            self.routines = normalize_routines(self.config)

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
            # Starting (or switching to) a routine; only one runs at a time.
            self.active_hotkey = hotkey_str
            self.running = True
            print(f"AutoClicker STARTED (hotkey: {hotkey_str})")
            # Reload config on start to pick up changes
            self.load_config()

    def start(self):
        # Start the action loop in a separate thread
        action_thread = threading.Thread(target=self.run_actions)
        action_thread.daemon = True
        action_thread.start()

        # Setup hotkey listener: one entry per configured routine.
        listener = keyboard.GlobalHotKeys({
            hotkey_str: functools.partial(self.toggle, hotkey_str)
            for hotkey_str in self.routines
        })

        print(f"Listening for hotkeys: {', '.join(self.routines)}")
        print("Press Ctrl+C to exit program")
        
        listener.start()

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
    args = parser.parse_args()

    clicker = AutoClicker(config_path=args.config)
    clicker.start()
