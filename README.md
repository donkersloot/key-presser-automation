# Python Auto Clicker

A customizable, JSON-configured auto clicker with hotkey support.

## Installation

1.  **Install Python**: Ensure you have Python 3.x installed (`python --version` on Windows, `python3 --version` on Linux/macOS).

2.  **Create a virtual environment** (keeps dependencies isolated and avoids permission errors):

    *   **Windows:**
        ```
        py -m venv .venv
        .venv\Scripts\activate
        ```
    *   **Linux / macOS:**
        ```bash
        python3 -m venv .venv
        source .venv/bin/activate
        ```

3.  **Install dependencies** (with the virtual environment activated):
    ```bash
    pip install -r requirements.txt
    ```

> **Platform notes:**
> *   **Linux**: Global hotkeys require an **X11** session — `pynput` cannot capture global input on Wayland. If hotkeys aren't detected, log in to an "Xorg" session or grant your user input access (varies by distribution).
> *   **macOS**: Grant Accessibility permission to your terminal app (System Settings → Privacy & Security → Accessibility) so the hotkey listener and mouse control work.
> *   When you're done working on the project, run `deactivate` to leave the virtual environment.

### Prebuilt binary (Linux)

Prefer not to set up Python? Every push to `main` and every version tag builds a
self-contained Linux executable with [PyInstaller](https://pyinstaller.org):

*   Download `auto-clicker-linux-*` from the
    [Releases page](https://github.com/donkersloot/key-presser-automation/releases)
    (or from the artifacts of the latest successful `build` workflow run).
*   Make it executable and run it:
    ```bash
    chmod +x auto-clicker-linux-*
    ./auto-clicker-linux-* [config.json]
    ```

The binary reads `config.json` from the current directory (or the path you pass)
and, like the source version, needs an X11 session for global hotkeys. To build
it yourself, run `./build.sh`.

## Configuration

Edit the `config.json` file to define your click routines. Each hotkey maps to its own routine, so one config can drive several different sequences.

**Example `config.json` (multiple hotkeys):**
```json
{
  "description": "My custom sequences",
  "hotkeys": {
    "<f8>": {
      "description": "Rapid left clicks",
      "repeat": true,
      "actions": [
        { "type": "click", "button": "left", "hold_time": 0.05 },
        { "type": "pause", "duration": 0.05 }
      ]
    },
    "<f9>": {
      "description": "Single right click",
      "repeat": false,
      "actions": [
        { "type": "click", "button": "right", "hold_time": 1.5 }
      ]
    }
  }
}
```

*   **description**: Optional. A short text describing what this config does.
*   **hotkeys**: An object mapping each hotkey (e.g., `<f8>`, `<ctrl>+<alt>+s`) to its own routine. Every hotkey must be unique; pressing a hotkey starts its routine (see Usage for the toggle behavior).
*   Each routine supports the same fields:
    *   **description**: Optional. A short text describing what this routine does (shown at startup).
    *   **repeat**: Optional. `true` (default) loops the action list continuously while running; `false` runs it exactly once per hotkey press, then returns to the idle state.
    *   **actions**: A list of actions to perform in a loop.
        *   **click**: Simulates a mouse click.
            *   `button`: "left" or "right" (case-sensitive; unsupported values raise a `ValueError`).
            *   `hold_time`: How long to hold the button down (seconds).
        *   **key_press**: Simulates a keyboard key press.
            *   `key`: The key to press (e.g., "a", "space", "enter", "shift").
            *   `hold_time`: How long to hold the key down (seconds).
        *   **pause**: Waits for a specified duration.
            *   `duration`: Time to wait (seconds).

> **Legacy format**: The older single-hotkey config (`{"hotkey": "<f8>", "actions": [...]}`) is still supported and is treated as a single routine bound to `hotkey`. If both `hotkey` and `hotkeys` are present, `hotkeys` wins.

> **Validation**: Every config is checked when it is loaded (and again whenever you start a routine). All problems are reported at once, each with the exact location of the offending field (e.g. `hotkeys["<f8>"].actions[0].type`). Validation covers hotkey syntax in both config formats, action `type` values, mouse `button` values, `key` names, and the numeric fields (`hold_time`/`duration` must be numbers ≥ 0; `repeat` must be a boolean). An invalid config is fatal: the problems are printed and the program exits with status 1 — it will not silently run a different config. Unknown keys produce a warning but never block loading. A *missing* config file, by contrast, still falls back to the built-in defaults.

## Usage

> **Note**: Make sure your virtual environment is activated first (see Installation, step 2).

1.  Run the program:
    ```bash
    python clicker.py [config_file]
    ```
    *   `[config_file]`: Optional. Path to your JSON config file (defaults to `config.json`).
2.  Press a configured **hotkey** (default: F8) to START its routine.
3.  Press the same **hotkey** again to STOP it.
4.  Press **Ctrl+C** in the terminal to exit the program completely.

> **Note**: Only one routine runs at a time. Pressing a different hotkey stops the currently running routine and starts the new one; pressing the active hotkey again stops it.

> **Note**: The configuration is reloaded every time you start a routine, so you can edit `config.json` while the script is running (just stop and start to apply changes). Changing the set of hotkeys requires restarting the program.

> **Note**: If an action fails (e.g. an unsupported `button` value or a key the platform rejects), the routine stops with a message naming the failing action. Fix the config and press the hotkey again to re-arm — no restart needed.

> **One-shot sequences**: With `"repeat": false` in a routine, a single hotkey press runs the sequence exactly once and automatically returns to the idle state — press the hotkey again to run it once more.

## Development

### Running the tests

Unit tests use [pytest](https://docs.pytest.org) and need no real display, mouse, or keyboard — the input controllers are injected as fakes. (On a fully headless machine, `pynput` still needs an X server present to import, so run the tests with `xvfb-run pytest` there.)

With your virtual environment activated, from the project root:

```bash
pip install -r requirements-dev.txt
pytest
```

## Versioning and releases

This project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html) with `v`-prefixed tags (`vMAJOR.MINOR.PATCH`). The config JSON schema is part of the public API, so changes to it follow the same rules:

| Bump | When |
|---|---|
| **MAJOR** | Breaking config changes: removing or renaming action types, fields, or the legacy `hotkey` format; behavior changes that break existing user configs |
| **MINOR** | Backward-compatible additions: new action types, new config options |
| **PATCH** | Bug fixes, validation improvements, docs, CI |

### Cutting a release

1. Merge the changes to `main`.
2. Bump `__version__` in `clicker.py` to the new version on `main`.
3. Tag that commit and push:
     ```bash
     git tag -a vX.Y.Z -m "vX.Y.Z"
     git push origin vX.Y.Z
     ```
4. The `build` workflow runs the tests, builds the Linux binary, checks that the tag matches `__version__`, and creates a GitHub release (with auto-generated notes) attaching the binary.
