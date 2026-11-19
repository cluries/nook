#!/usr/bin/env python3
"""Check that all configured opacity values reach the installed assets."""
import importlib.util
import json
from pathlib import Path
import tempfile

root = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('nook_install', root / 'scripts/install.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)
values = {'terminal': 0.1, 'sidebar': 0.2, 'panel': 0.3, 'pane_header': 0.4, 'machine_card': 0.5, 'machine_metrics': 0.6}
layout = json.loads(installer.install_content(root / 'layouts/nook.json', values))
assert layout['terminal_opacity'] == 0.1
assert next(c for c in layout['children'] if c['id'] == 'sidebar')['background'] == '#28282833'
for name, pairs in installer.MARKERS.items():
    output = installer.install_content(root / name, values).decode()
    for key, count in pairs.items():
        token = f'"{round(values[key] * 255):02x}" /* nook-opacity:{key} */'
        assert output.count(token) == count, (name, token)
with tempfile.TemporaryDirectory() as directory:
    installer.ROOT = Path(directory)
    (installer.ROOT / 'settings.json').write_text(json.dumps({'opacity': {**values, 'panel': 2}, 'wallpaper': {'image': None, 'fit': 'cover'}}))
    try:
        installer.load_settings()
    except ValueError:
        pass
    else:
        raise AssertionError('invalid opacity was accepted')
print('Opacity configuration: layout, mod values and validation passed')
