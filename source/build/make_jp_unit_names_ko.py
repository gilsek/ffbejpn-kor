import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))

import name_coverage as NC  # noqa: E402

KO_FIX = {'악스타': '엑스타'}


def fix_ko(text):
    for a, b in KO_FIX.items():
        text = text.replace(a, b)
    return text


known, unit_ko, npc_ko, p7 = NC.name_sources()
for f in sorted((ROOT / 'translations/names-ko').glob('names_pass[0-9].json')):
    for jp, ko in json.loads(f.read_text(encoding='utf-8')).items():
        known.setdefault(jp, ko)
out, ko_n = {}, 0
for line in (ROOT / 'build/out/jp_offline/engine/static/mst_decoded/F_UNIT_MST.ndjson').open(encoding='utf-8'):
    r = json.loads(line)
    uid, jp = str(r.get('3HriTp6B') or ''), str(r.get('G4L0YIB2') or '')
    if not uid or not jp:
        continue
    ko = unit_ko.get(uid) if isinstance(unit_ko, dict) and unit_ko.get(uid) else known.get(jp)
    if ko:
        ko = fix_ko(ko)
    ko_n += bool(ko)
    out[uid] = ko or jp
# GL port units exist only in the GL overlay (not in the JP unit master), so a
# JP-only regeneration would silently drop them. Preserve any GL keys that are
# absent from the JP-derived output; existing JP keys always win.
gl_overlay = ROOT / 'build/out/v020_gl_port/overlay/jp_unit_names_ko.json'
gl_restored = 0
if gl_overlay.exists():
    gl_names = json.loads(gl_overlay.read_text(encoding='utf-8'))
    for uid, ko in gl_names.items():
        if uid not in out:
            out[uid] = ko
            gl_restored += 1
p = ROOT / 'build/engine_overlay/jp_unit_names_ko.json'
p.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
print(p, len(out), 'units,', ko_n, 'korean,', gl_restored, 'GL preserved')
