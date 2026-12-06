# pybed

Run Python scripts as macOS apps with no packaging.

pybed wraps a Python GUI script in a generated `.app` bundle, so it shows up in Finder, the Dock and Cmd-Tab using its own name and icon, without needing an Xcode project, a `setup.py` for py2app, or a PyInstaller spec.

![hello-pybed-example running as a macOS app](https://raw.githubusercontent.com/holsam/pybed/main/assets/hello-pybed-example.png)


## Installation

### Requirements
- Python >= 3.10

### Install
```sh
pip install pybed
# or
uv add pybed
```

### Quick start

```python
# hello-pybed.py
import tkinter as tk

from pybed import Pybed


def main() -> None:
    root = tk.Tk()
    root.title('Hello')
    tk.Label(root, text='Hello from a Mac app').pack(padx=40, pady=40)
    root.mainloop()


if __name__ == '__main__':
    Pybed('Hello').run(main)
```

Run it:

```sh
python hello.py
```

The first run builds and launches a stub `.app`, then runs the script inside that app. Later runs can reuse the same stubbed `.app` bundle unless something it depends on has changed (in which case it is regenerated).

![hello-pybed-example running as a macOS app](https://raw.githubusercontent.com/holsam/pybed/main/assets/hello-pybed-example.png)

To configure the `.app` options separately from the call:

```python
pm = Pybed('My App', icon='path/to/icon.png')
pm.run(main)
```

### Supported toolkits
pybed has been tested with `tkinter`, `PySide6` and `PyQt` GUI toolkits, but is expected to work with others.

## How it works

`Pybed(...).run(main)` does one of two things:

- **On macOS, outside the stub:** builds (or reuses) a `.app` bundle whose executable re-runs your script with the same interpreter, working directory and `PATH`, then launches it with `open -W` and waits for it to exit.
- **On macOS, inside the stub, or on any other platform:** calls `main()` directly.

Scripts written this way run on every platform. Only the wrapper, icon and menu behaviour are macOS-specific.

### Options

`Pybed` is a frozen dataclass which supports the following keyword arguments:

Option | Default | Purpose
-- | -- | --
`name` | required | App name shown in the menu bar, Dock and About panel. |
`icon` | bundled pybed logo | Path to an image (`.png` or `.icns`) used as the app icon *(relative paths resolve against the working directory when `run()` is called therefore absolute paths are recommended)*.
`bundle_id` | `local.pybed.<slug of name>` | `CFBundleIdentifier`.
`show_in_dock` | `True` | `False` hides the Dock icon and menu bar.
`keep_bundle` | `True` | `False` deletes the generated bundle when the app exits.
`keep_menus` | `()` | Standard menus to keep, for example `('Window', 'Help')`. pybed removes 'File', 'Edit', 'Format', 'View', 'Window' and 'Help' unless listed here.
`about_text` | `None` | Credits text shown in the About panel.
`version` | `None` | Version shown in the About panel.

Example:

```python
Pybed(
    'My Tool',
    icon='assets/icon.png',
    about_text='Renames photos by date',
    version='1.2.0',
    keep_menus=('Window',),
).run(main)
```

## Comparison with other tools

&nbsp; | pybed | py2app | PyInstaller | Briefcase
-- | -- | -- | -- | --
**Build config needed** | None | `setup.py` or `setup.cfg` | Spec file or CLI flags | `pyproject.toml` section
**Output** | `.app` generated at first run | Standalone `.app` | Executable or `.app` | `.app` or installer
**Bundles Python** | No, uses the interpreter that runs the script | Yes | Yes | Yes
**Platforms** | macOS (app wrapper), any OS (script runs) | macOS only | macOS, Windows, Linux | macOS, Windows, Linux, iOS, Android
**Best for** | Giving a GUI script its own app identity (name, icon, menus, About panel) with no build step | Distributing a Mac app | Distributing a single executable across platforms | Distributing a GUI app with its own packaging
**Setup effort** | Add one `Pybed(...).run(main)` call | Write and maintain a build script | Write and tune a spec or long CLI command | Configure a project and packaging metadata

pybed is a simple alternative for styling a GUI without needing to run any packaging steps like other tools. The generated app runs with the Python and packages on the machine that built it, so the generated `.app` is not distributable (e.g. to somebody without a Python setup), but will be generated for users on their own machines.

## Licence

pybed is free, open source software made available under the MIT license. See [`./LICENSE`](LICENSE) for more information.