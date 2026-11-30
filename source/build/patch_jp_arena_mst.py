"""Apply Arena v0.1.9 daily participation rewards and special rule text to F_RB_SS_MST.

Updates seasons 495, 496, and 497 in both:
  - build/out/ko_names/mst_ko/Ver435_gd74jWQn.dat (PKCS#7 padded AES-CBC)
  - build/out/jp_offline/engine/static/mst_decoded/F_RB_SS_MST.ndjson
and verifies decryption round-trip + PKCS#7 padding.

Usage:
    python -I -X utf8 build/patch_jp_arena_mst.py
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build/out/ios_engine_runtime/app'))
import decode_client_data as D  # noqa: E402
import ffbe_crypto as C  # noqa: E402

DAT_PATH = ROOT / 'build/out/ko_names/mst_ko/Ver435_gd74jWQn.dat'
NDJSON_PATH = ROOT / 'build/out/jp_offline/engine/static/mst_decoded/F_RB_SS_MST.ndjson'
MST_KEY = 'gY7NiJL8'
TARGET_SEASONS = frozenset({'495', '496', '497'})

DAILY_REWARDS = '50:1:150,20:106210200:25,50:1:150,20:106200100:15,50:1:200'
RULE_TITLE = '<size=21>이번 주 스페셜 규칙 & 보너스</size>'
RULE_BODY = (
    '<size=18>• 금지 어빌리티 없음 (모든 어빌리티 사용 가능)</size><br>'
    '<size=18>• 파티에 유닛을 편성하면 랭킹 포인트 <color=255:255:0>+100% 보너스!</color></size><br>'
    '<size=18>• 연승 시 획득 포인트 및 메달 최대 <color=255:255:0>+100% 증가!</color></size>'
)


def _patch_row(row):
    row['G4L0YIB2'] = f'제{row["6Z9DxQFf"]}회 주간 랭킹'
    row['S02HqQrc'] = '금지 어빌리티 없음'
    row['mAKED59J'] = ''
    row['vd6EMfN0'] = ''
    row['u4ZTrb8w'] = RULE_TITLE
    row['oyu0t4Cb'] = RULE_BODY
    row['FRxfBT86'] = '카테고리 유닛 편성 보너스'
    row['U53WdBSz'] = (
        '지정 카테고리를 보유한 유닛을 편성하면 랭킹 포인트에 <color=255:255:0>보너스!</color><br>'
        '※복수 편성한 경우 합계치를 보너스로 합니다<br>'
        '※복수 카테고리를 보유한 유닛은 최댓값을 보너스로 합니다'
    )
    row['dJ1g6p8h'] = DAILY_REWARDS


def main():
    raw = DAT_PATH.read_bytes()
    eol = '\r\n' if b'\r\n' in raw else '\n'
    lines = raw.decode('ascii').splitlines()
    recs = D.decode(raw, MST_KEY, localized=False)[1]
    key = C.key16(MST_KEY)

    patched_indices = []
    for idx, rec in enumerate(recs):
        if rec.get('6Z9DxQFf') not in TARGET_SEASONS:
            continue
        _patch_row(rec)
        payload = json.dumps(rec, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        pad_len = 16 - (len(payload) % 16)
        enc = C.cbc_encrypt(key, payload + bytes([pad_len]) * pad_len)
        new_line = enc.decode('ascii') if isinstance(enc, bytes) else enc
        if lines[idx] != new_line:
            lines[idx] = new_line
            patched_indices.append(idx)

    new_raw = (eol.join(lines) + eol).encode('ascii')
    if new_raw != raw:
        DAT_PATH.write_bytes(new_raw)

    # Verify PKCS#7 padding and decode on all target seasons
    verify_lines = DAT_PATH.read_bytes().decode('ascii').splitlines()
    for idx, rec in enumerate(recs):
        if rec.get('6Z9DxQFf') in TARGET_SEASONS:
            dec = C.cbc_decrypt(key, verify_lines[idx])
            pad = dec[-1]
            assert 1 <= pad <= 16 and dec[-pad:] == bytes([pad]) * pad, f'bad PKCS#7 pad on row {idx}'
            parsed = json.loads(dec[:-pad].decode('utf-8'))
            assert parsed['dJ1g6p8h'] == DAILY_REWARDS
            assert parsed['u4ZTrb8w'] == RULE_TITLE
            assert parsed['oyu0t4Cb'] == RULE_BODY

    nd_lines = NDJSON_PATH.read_text(encoding='utf-8').splitlines()
    new_nd = []
    for line in nd_lines:
        if not line.strip():
            continue
        obj = json.loads(line)
        if obj.get('6Z9DxQFf') in TARGET_SEASONS:
            _patch_row(obj)
        new_nd.append(json.dumps(obj, ensure_ascii=False, separators=(',', ':')))
    NDJSON_PATH.write_text('\n'.join(new_nd) + '\n', encoding='utf-8')

    print(
        f'patch_jp_arena_mst: dat_changed={len(patched_indices)} '
        f'sha256={hashlib.sha256(DAT_PATH.read_bytes()).hexdigest()[:12]}'
    )


if __name__ == '__main__':
    main()
