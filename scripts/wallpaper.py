#!/usr/bin/env python3
"""Update the wallpaper selection in Nook settings."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent.parent
SETTINGS = ROOT / 'settings.json'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--image', type=Path, help='PNG, JPEG or WebP image')
    group.add_argument('--clear', action='store_true', help='restore the theme canvas')
    parser.add_argument('--fit', choices=('cover', 'contain'), default='cover')
    args = parser.parse_args()
    settings = json.loads(SETTINGS.read_text())
    if args.clear:
        settings['wallpaper']['image'] = None
    else:
        image = args.image.expanduser().resolve(strict=True)
        if not image.is_file() or image.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.webp'):
            parser.error('image must be a PNG, JPEG or WebP file')
        backgrounds = ROOT / 'backgrounds'
        backgrounds.mkdir(exist_ok=True)
        if not image.is_relative_to(backgrounds.resolve()):
            digest = hashlib.sha256(image.read_bytes()).hexdigest()[:16]
            dest = backgrounds / f'wallpaper-{digest}{image.suffix.lower()}'
            if dest.is_symlink() or (dest.exists() and (not dest.is_file() or dest.read_bytes() != image.read_bytes())):
                parser.error(f'wallpaper destination is not available: {dest}')
            if not dest.exists():
                shutil.copyfile(image, dest)
            image = dest
        settings['wallpaper']['image'] = str(image.relative_to(ROOT))
        settings['wallpaper']['fit'] = args.fit
    SETTINGS.write_text(json.dumps(settings, indent=2) + '\n')
    print('Updated settings.json. Review the installer dry run, then install.')


if __name__ == '__main__':
    main()
