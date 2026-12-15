#!/usr/bin/env python3
"""Install Nook files into a Herdr App home without removing existing files."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
# Herdr writes these into a mod folder when it loads or checks it; they are not
# project sources.
GENERATED = {".gitkeep", "gpui-kit.d.ts", "jsconfig.json"}
OPACITY_KEYS = {"terminal", "sidebar", "panel", "pane_header", "machine_card", "machine_metrics"}
MARKERS = {
    "mods/nook-files/main.js": {"panel": 1},
    "mods/nook-changes/main.js": {"panel": 1},
    "mods/nook-pane/main.js": {"pane_header": 1},
    "mods/nook-spaces/main.js": {"machine_card": 1, "machine_metrics": 3},
}


def load_settings():
    settings = json.loads((ROOT / "settings.json").read_text())
    if not isinstance(settings, dict) or set(settings) != {"opacity", "wallpaper"}:
        raise ValueError("settings.json must contain opacity and wallpaper")
    values = settings["opacity"]
    if not isinstance(values, dict) or set(values) != OPACITY_KEYS:
        raise ValueError("settings.json opacity must contain exactly: " + ", ".join(sorted(OPACITY_KEYS)))
    for key, value in values.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
            raise ValueError(f"settings.json opacity: {key} must be a number from 0 to 1")
    wallpaper = settings["wallpaper"]
    if not isinstance(wallpaper, dict) or set(wallpaper) != {"image", "fit"} or wallpaper["fit"] not in ("cover", "contain"):
        raise ValueError("settings.json wallpaper must contain image and fit (cover or contain)")
    image = wallpaper["image"]
    if image is not None and (not isinstance(image, str) or not image.strip()):
        raise ValueError("settings.json wallpaper image must be a path or null")
    return settings


def install_content(source, values, background=None):
    relative = source.relative_to(ROOT).as_posix()
    if relative == "layouts/nook.json":
        layout = json.loads(source.read_text())
        if background is not None:
            layout["background"] = background
        layout["terminal_opacity"] = values["terminal"]
        sidebar = next(child for child in layout["children"] if child.get("id") == "sidebar")
        sidebar["background"] = "#282828" + format(round(values["sidebar"] * 255), "02x")
        return (json.dumps(layout, indent=2, ensure_ascii=False) + "\n").encode()
    if relative in MARKERS:
        content = source.read_text()
        for key, expected in MARKERS[relative].items():
            pattern = r'"[0-9a-fA-F]{2}"(?= /\* nook-opacity:' + key + r' \*/)'
            content, count = re.subn(pattern, '"' + format(round(values[key] * 255), "02x") + '"', content)
            if count != expected:
                raise ValueError(f"{relative}: expected {expected} {key} markers, found {count}")
        return content.encode()
    return source.read_bytes()


def replace_file(source, target, content):
    target.parent.mkdir(parents=True, exist_ok=True)
    # Keep the old file intact until the new bytes and mode are ready.
    output = tempfile.NamedTemporaryFile(dir=target.parent, prefix=".nook-", delete=False)
    temporary = Path(output.name)
    try:
        with output:
            output.write(content)
        shutil.copymode(source, temporary)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path(os.environ.get("HERDR_APP_HOME", "~/.config/herdr-app")).expanduser(), help="Herdr App home (default: HERDR_APP_HOME or ~/.config/herdr-app)")
    parser.add_argument("--force", action="store_true", help="accepted for compatibility; differing files are overwritten by default")
    parser.add_argument("--dry-run", action="store_true", help="show changes without writing")
    args = parser.parse_args()
    try:
        settings = load_settings()
        values = settings["opacity"]
        wallpaper = settings["wallpaper"]
        image = wallpaper["image"]
        wallpaper_file = None
        background = "canvas"
        if image is not None:
            wallpaper_file = Path(image).expanduser()
            if not wallpaper_file.is_absolute():
                wallpaper_file = ROOT / wallpaper_file
            wallpaper_file = wallpaper_file.resolve()
            if not wallpaper_file.is_relative_to((ROOT / "backgrounds").resolve()):
                raise ValueError("wallpaper image must be inside the project's backgrounds directory")
            if not wallpaper_file.is_file() or wallpaper_file.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                raise ValueError(f"wallpaper image must be an existing PNG, JPEG or WebP file: {wallpaper_file}")
            image_bytes = wallpaper_file.read_bytes()
            digest = hashlib.sha256(image_bytes).hexdigest()[:16]
            image_path = f"backgrounds/nook-wallpaper-{digest}{wallpaper_file.suffix.lower()}"
            background = {"image": image_path, "fit": wallpaper["fit"]}
    except (OSError, ValueError) as error:
        parser.error(str(error))
    home = args.home.expanduser()
    files = []
    for category in ("themes", "layouts", "mods"):
        for source in sorted((ROOT / category).rglob("*")):
            if source.is_file() and source.name not in GENERATED:
                try:
                    files.append((source, home / source.relative_to(ROOT), install_content(source, values, background)))
                except (OSError, ValueError, StopIteration) as error:
                    parser.error(f"{source}: {error}")

    if wallpaper_file is not None:
        files.append((wallpaper_file, home / image_path, image_bytes))

    directories = {target.parent for _, target, _ in files}
    directories.update({parent for directory in directories for parent in directory.parents})
    for directory in sorted(directories):
        if (directory.exists() or directory.is_symlink()) and not directory.is_dir():
            print(f"conflict  {directory}: not a directory", file=sys.stderr)
            return 1

    changes = []
    conflicts = []
    for source, target, content in files:
        if target.is_symlink() or (target.exists() and not target.is_file()):
            conflicts.append((target, "not a regular file"))
        elif target.exists():
            if content == target.read_bytes():
                print(f"unchanged {target}")
            elif source == wallpaper_file:
                conflicts.append((target, "wallpaper destination already exists with different content"))
            else:
                changes.append((source, target, content))
        else:
            changes.append((source, target, content))
    if conflicts:
        for target, reason in conflicts:
            print(f"conflict  {target}: {reason}", file=sys.stderr)
        return 1
    for source, target, content in changes:
        print(f"{'would install' if args.dry_run else 'install'} {target}")
        if not args.dry_run:
            replace_file(source, target, content)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except OSError as error:
        sys.exit(f"install failed: {error}")
