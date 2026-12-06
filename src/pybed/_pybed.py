'''
pybed: Pybed dataclass definition and run entry point
'''

from __future__ import annotations

import hashlib
import json
import os
import plistlib
import re
import shlex
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TypeVar

from pybed._icon import to_icns

_T = TypeVar('_T')


# _ROOT: directory to store generated stub bundles
_ROOT = Path.home() / 'Library' / 'Application Support' / 'pybed'

# _PLACEHOLDER_ICON: icon used when the user supplies none
_PLACEHOLDER_ICON = Path(__file__).parent / 'assets' / 'pybed-logo.icns'

# _LSREGISTER: LaunchServices registration tool
_LSREGISTER = '/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister'

# _about_target: objc target whose showAbout: opens the standard About panel
_ABOUT_TARGET = None

# _STANDARD_MENUS: default top-level menu titles stripped unless listed in keep_menus
_STANDARD_MENUS = ('File', 'Edit', 'Format', 'View', 'Window', 'Help')


# Pybed: user-facing definition of the app (name, icon, etc) and how to run it
@dataclass(frozen=True)
class Pybed:
    name: str
    icon: str | os.PathLike[str] | None = None
    bundle_id: str | None = None
    show_in_dock: bool = True  # False sets LSUIElement (no dock icon or menu bar)
    keep_bundle: bool = True  # False deletes the bundle on exit
    keep_menus: tuple[str, ...] = ()  # standard menu titles to keep, e.g. ('Window', 'Help')
    about_text: str | None = None  # shown as credits in the About panel
    version: str | None = None  # shown as the version in the About panel

    # run: call main directly off macOS or inside the stub, otherwise relaunch via the stub
    def run(self, main: Callable[[], _T]) -> _T | None:
        if sys.platform != 'darwin':
            return main()
        if os.environ.get('PYBED_ACTIVE'):
            _apply_runtime_identity()
            return main()

        _ROOT.mkdir(parents=True, exist_ok=True)
        bundle = self._build()
        result = subprocess.run(['open', '-W', '-n', str(bundle), '--args', *sys.argv[1:]], check=False)
        if not self.keep_bundle:
            subprocess.run([_LSREGISTER, '-u', str(bundle)], capture_output=True, check=False)
            shutil.rmtree(bundle, ignore_errors=True)
        sys.exit(result.returncode)

    # _icon_path: resolved absolute icon path, falling back to the bundled placeholder
    def _icon_path(self) -> Path:
        if self.icon is None:
            return _PLACEHOLDER_ICON
        path = Path(self.icon).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f'icon file not found: {str(path)!r}')
        return path

    # _launch: everything about the current process which launcher bakes in
    def _launch(self) -> dict[str, str]:
        icon = self._icon_path()
        return {
            'python': sys.executable,
            'entry': shlex.join(_entry()),
            'cwd': os.getcwd(),
            'path': os.environ.get('PATH', '/usr/bin:/bin'),
            'icon_digest': hashlib.sha256(icon.read_bytes()).hexdigest(),
        }

    # _fingerprint: stable hash of the definition and launch context, decides whether to rebuild
    def _fingerprint(self, launch: dict[str, str]) -> str:
        fields = {k: str(v) for k, v in asdict(self).items()}
        payload = json.dumps([fields, launch], sort_keys=True).encode()
        return hashlib.sha256(payload).hexdigest()

    # _launcher_script: shell script used as the bundle executable
    def _launcher_script(self, launch: dict[str, str]) -> str:
        lines = [
            '#!/bin/sh',
            f'cd {shlex.quote(launch["cwd"])} || exit 1',
            f'export PATH={shlex.quote(launch["path"])}',
            'export PYBED_ACTIVE=1',
            f'export PYBED_NAME={shlex.quote(self.name)}',
            f'export PYBED_KEEP_MENUS={shlex.quote(json.dumps(list(self.keep_menus)))}',
            f'export PYBED_ABOUT_TEXT={shlex.quote(self.about_text or "")}',
            f'export PYBED_VERSION={shlex.quote(self.version or "")}',
        ]
        lines.append('export PYBED_ICON="$(dirname "$0")/../Resources/icon.icns"')
        lines.append(f'exec {shlex.quote(launch["python"])} {launch["entry"]} "$@"')
        return '\n'.join(lines) + '\n'

    # _build: create (or reuse) the stub bundle under _ROOT and return its path
    def _build(self) -> Path:
        bundle = _ROOT / f'{self.name}.app'
        stamp = bundle / 'Contents' / 'Resources' / 'pybed.json'
        launch = self._launch()
        fingerprint = self._fingerprint(launch)
        if stamp.exists() and json.loads(stamp.read_text()).get('fingerprint') == fingerprint:
            return bundle

        shutil.rmtree(bundle, ignore_errors=True)
        macos_dir = bundle / 'Contents' / 'MacOS'
        resources_dir = bundle / 'Contents' / 'Resources'
        macos_dir.mkdir(parents=True)
        resources_dir.mkdir(parents=True)

        info: dict[str, object] = {
            'CFBundleName': self.name,
            'CFBundleDisplayName': self.name,
            'CFBundleIdentifier': self.bundle_id or f'local.pybed.{_slug(self.name)}',
            'CFBundleExecutable': 'launcher',
            'CFBundleIconFile': 'icon',
            'CFBundlePackageType': 'APPL',
            'CFBundleVersion': '1.0',
            'CFBundleShortVersionString': '1.0',
            'NSHighResolutionCapable': True,
            'LSUIElement': not self.show_in_dock,
        }
        to_icns(self._icon_path(), resources_dir / 'icon.icns')
        (bundle / 'Contents' / 'Info.plist').write_bytes(plistlib.dumps(info))

        launcher = macos_dir / 'launcher'
        launcher.write_text(self._launcher_script(launch))
        launcher.chmod(0o755)
        stamp.write_text(json.dumps({'fingerprint': fingerprint}))

        # apply ad-hoc signature (Apple Silicon refuses unsigned code)
        if shutil.which('codesign'):
            subprocess.run(['codesign', '--force', '--deep', '--sign', '-', str(bundle)], check=True, capture_output=True)
        return bundle


# _slug: lowercase identifier-safe version of a name
def _slug(name: str) -> str:
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-') or 'app'


# _entry: how to re-run the current program (module or script path)
def _entry() -> tuple[str, ...]:
    spec = getattr(sys.modules['__main__'], '__spec__', None)
    if spec is not None and spec.name:
        module = spec.name
        module = module.removesuffix('.__main__')
        return ('-m', module)
    return (str(Path(sys.argv[0]).resolve()),)


# _apply_runtime_identity: best-effort process name fix inside the stub
def _apply_runtime_identity() -> None:
    try:
        from Foundation import NSBundle, NSProcessInfo, NSTimer
    except ImportError:
        return
    name = os.environ.get('PYBED_NAME')
    if name:
        info = NSBundle.mainBundle().infoDictionary()
        info['CFBundleName'] = name
        # menu bar items (About, Hide, Quit) read the process name
        NSProcessInfo.processInfo().setProcessName_(name)
    # toolkits rebuild menus on startup, focus and window changes, so re-tidy for the app's lifetime
    def _tick(_timer: object) -> None:
        _tidy_menu_bar()
        _set_app_icon()
    NSTimer.scheduledTimerWithTimeInterval_repeats_block_(0.5, True, _tick)


# _set_app_icon: apply PYBED_ICON as the application icon (about panel and dock)
def _set_app_icon() -> None:
    icon = os.environ.get('PYBED_ICON')
    if not icon:
        return
    from AppKit import NSApplication, NSImage
    NSApplication.sharedApplication().setApplicationIconImage_(NSImage.alloc().initWithContentsOfFile_(icon))


# _about_target: lazily build the shared objc target (class defined once)
def _about_target() -> object:
    global _ABOUT_TARGET
    if _ABOUT_TARGET is None:
        from AppKit import NSApplication, NSAttributedString, NSImage, NSObject
        class _AboutTarget(NSObject):
            def showAbout_(self, _sender: object) -> None:
                options: dict[str, object] ={}
                icon = os.environ.get('PYBED_ICON')
                if icon:
                    options['ApplicationIcon'] = NSImage.alloc().initWithContentsOfFile_(icon)
                if text := os.environ.get('PYBED_ABOUT_TEXT'):
                    options['Credits'] = NSAttributedString.alloc().initWithString_(text)
                if version := os.environ.get('PYBED_VERSION'):
                    options['ApplicationVersion'] = version
                NSApplication.sharedApplication().orderFrontStandardAboutPanelWithOptions_(options)
        _ABOUT_TARGET = _AboutTarget.alloc().init()
    return _ABOUT_TARGET


# _removable_menus: indices of top-level menus to drop; index 0 (app menu) is never removed
def _removable_menus(titles: list[str], keep: set[str]) -> list[int]:
    return [i for i, title in enumerate(titles) if i > 0 and title in _STANDARD_MENUS and title not in keep]


# _tidy_menu_bar: drop standard top-level menus (unless kept), rebuild About <name>, and ignore user-added menus
def _tidy_menu_bar() -> None:
    try:
        from AppKit import NSApplication, NSMenuItem
    except ImportError:
        return
    app = NSApplication.sharedApplication()
    main_menu = app.mainMenu()
    if main_menu is None or main_menu.numberOfItems() == 0:
        return
    titles = [str(main_menu.itemAtIndex_(i).title()) for i in range(main_menu.numberOfItems())]
    keep = set(json.loads(os.environ.get('PYBED_KEEP_MENUS', '[]')))
    for i in reversed(_removable_menus(titles, keep)):
        main_menu.removeItemAtIndex_(i)
    app_menu = main_menu.itemAtIndex_(0).submenu()
    # qt re-adds its own About items; drop them so only ours remains
    for k in reversed(range(app_menu.numberOfItems())):
        if str(app_menu.itemAtIndex_(k).title()).startswith('About'):
            app_menu.removeItemAtIndex_(k)
    name = os.environ.get('PYBED_NAME', 'App')
    about = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(f'About {name}', 'showAbout:', '')
    about.setTarget_(_about_target())
    about.setEnabled_(True)
    about.setHidden_(False)
    sep = NSMenuItem.separatorItem()
    sep.setHidden_(False)
    app_menu.insertItem_atIndex_(about, 0)
    app_menu.insertItem_atIndex_(sep, 1)
