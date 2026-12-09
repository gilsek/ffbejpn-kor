import json
from pathlib import Path
import xml.etree.ElementTree as ET


VERSION_BUMP = {'F_RESOURCE_MAP_MST': 766, 'F_MISSION_MST': 2029}


def bump_versions(spec):
    if not isinstance(spec, dict) or not isinstance(spec.get('c1qYg84Q'), list):
        return spec
    rows = []
    for row in spec['c1qYg84Q']:
        if isinstance(row, dict) and row.get('a4hXTIm0') in VERSION_BUMP:
            new = VERSION_BUMP[row['a4hXTIm0']]
            print('JP_VERSION_BUMP %s %s -> %s' % (row['a4hXTIm0'], row.get('wM9AfX6I'), new), flush=True)
            row = dict(row, wM9AfX6I=type(row.get('wM9AfX6I'))(new) if row.get('wM9AfX6I') is not None else str(new))
        rows.append(row)
    return dict(spec, c1qYg84Q=rows)


def _load_installed_prefs(prefs_path, registry_path=None):
    try:
        return {node.attrib.get('name'): node.text for node in ET.parse(prefs_path).getroot()
                if node.tag == 'string'}
    except (OSError, ET.ParseError):
        pass
    if registry_path:
        try:
            reg = json.loads(Path(registry_path).read_text(encoding='utf-8'))
            if isinstance(reg, dict):
                return {str(k): str(v) for k, v in reg.items()}
        except (OSError, ValueError, TypeError):
            pass
    return None


def pending_versions(spec, prefs_path, registry_path=None):
    if not isinstance(spec, dict) or not isinstance(spec.get('c1qYg84Q'), list):
        return spec
    prefs = _load_installed_prefs(prefs_path, registry_path=registry_path)
    if prefs is None:
        return spec
    rows = []
    for row in spec['c1qYg84Q']:
        if not isinstance(row, dict):
            rows.append(row)
            continue
        name, version = row.get('a4hXTIm0'), row.get('wM9AfX6I')
        if (name in ('F_RSC_VERSION', 'F_MST_VERSION') or not isinstance(name, str)
                or version is None or prefs.get('key' + name) != str(version)):
            rows.append(row)
    return dict(spec, c1qYg84Q=rows)


def install(native_files):
    import ffbe_pipeline
    original = ffbe_pipeline.serve_version_table
    prefs = Path(native_files).parent / 'shared_prefs' / 'gamedata.xml'
    registry = Path(native_files) / 'exvius' / 'data' / 'registry.json'

    def serve(spec):
        full = bump_versions(original(spec))
        result = pending_versions(full, prefs, registry_path=registry)
        if isinstance(full, dict) and isinstance(full.get('c1qYg84Q'), list):
            print('JP_VERSION_DELTA full=' + str(len(full['c1qYg84Q']))
                  + ' pending=' + str(len(result['c1qYg84Q'])), flush=True)
        return result

    ffbe_pipeline.serve_version_table = serve
