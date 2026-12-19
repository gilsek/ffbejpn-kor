"""화면 4 한글 그림 시안을 res 시트에 상시 합성한다 (tfa_cow.cpk 빌드 단계).

커밋되는 입력 PNG(translations/ui-ko/sprites/cow_screen4/, 생성기는
tools/cow_ref/make_cow_image_ko.py) 를 각 프레임 사각형에 덮어쓴다.
build/out/ 아래 드래프트에는 의존하지 않는다(r7u24 MEDIUM-2 수정).
build_cow_cpk.py 가 패킹 전에 호출하므로, res를 다시 카빙해도 재생성 시
한글 그림이 그대로 들어간다. plist는 바꾸지 않는다(크기 동일).

적용 범위 (사용자 결정 2026-12-12, 화면 4):
- tfa.png: 상세 / 획득 가능 보상(btn1-3) / 소비(small) / 출발하기(btn1-3)
- quest_ext3.png: 컨티뉴 불가 (JP resources.cpk quest_nocontinue 재사용 동본)

제외:
- summon_nothing.png(없음): 이번 반영에서 제외. JP resources.cpk summon.png
  소속이라 tfa_cow.cpk 경로가 아니다.
- unit_chara_label_leader.png(리더): JP resources.cpk unit.png 소속.
  apply_ko_ui 경로로 별도 반영해야 한다.
- tfa_raid_orb_prple.png(대형 80x32): 화면 2/3용 참고 시안이라 제외.
"""

from __future__ import annotations

import plistlib
import re
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
RES_ROOT = ROOT / "build" / "out" / "cow_ref" / "res"
DRAFT_DIR = ROOT / "translations" / "ui-ko" / "sprites" / "cow_screen4"

# 시트별 {대상 프레임명: 시안 파일명}
TFA_FRAMES = {
    "morale_bar_info_text.png": "morale_bar_info_text.png",
    "tfa_best_reward_btn1.png": "tfa_best_reward_btn1.png",
    "tfa_best_reward_btn2.png": "tfa_best_reward_btn2.png",
    "tfa_best_reward_btn3.png": "tfa_best_reward_btn3.png",
    "tfa_raid_orb_prple_small.png": "tfa_raid_orb_prple_small.png",
    "tfa_to_battle_btn1.png": "tfa_to_battle_btn1.png",
    "tfa_to_battle_btn2.png": "tfa_to_battle_btn2.png",
    "tfa_to_battle_btn3.png": "tfa_to_battle_btn3.png",
}
QUEST_FRAMES = {
    # 패킹 시 FRAME_RENAMES 가 tfa_nocontinue.png 로 이름만 바꾼다(코드 변경 없음).
    "quest_nocontinue.png": "tfa_nocontinue.png",
}


def _nums(s):
    return [int(v) for v in re.findall(r"-?\d+", s)]


def _sheet_piece(draft, frame):
    """시안 PNG(원본 크기 캔버스)에서 시트에 저장되는 조각을 꺼낸다."""
    sw, sh = _nums(frame["sourceSize"])
    if draft.size != (sw, sh):
        raise SystemExit(f"draft size mismatch: {draft.size} != sourceSize {(sw, sh)}")
    ox, oy, cw, ch = _nums(frame["sourceColorRect"])
    piece = draft.crop((ox, oy, ox + cw, oy + ch))
    if frame.get("rotated", False):
        piece = piece.rotate(-90, expand=True)
    return piece


def apply_to_sheet(sheet_dir, stem, mapping):
    plist_path = sheet_dir / f"{stem}.plist"
    png_path = sheet_dir / f"{stem}.png"
    frames = plistlib.loads(plist_path.read_bytes())["frames"]
    sheet = Image.open(png_path).convert("RGBA")
    changed = []
    for frame_name, draft_name in mapping.items():
        draft_path = DRAFT_DIR / draft_name
        if not draft_path.is_file():
            raise SystemExit(
                f"화면4 한글 그림 입력 PNG 없음: {draft_path} "
                f"(커밋되는 입력 경로 {DRAFT_DIR} 확인. 재생성하려면 "
                f"tools/cow_ref/make_cow_image_ko.py 실행 - build/out/cow_ref/image_ko/orig/ 크롭 전제)")
        if frame_name not in frames:
            raise SystemExit(f"frame missing in {stem}.plist: {frame_name}")
        frame = frames[frame_name]
        draft = Image.open(draft_path).convert("RGBA")
        piece = _sheet_piece(draft, frame)
        x, y, w, h = _nums(frame["frame"])
        want_w, want_h = (h, w) if frame.get("rotated", False) else (w, h)
        if piece.size != (want_w, want_h):
            raise SystemExit(f"{frame_name}: piece {piece.size} != frame rect {(want_w, want_h)}")
        before = sheet.crop((x, y, x + want_w, y + want_h))
        if before.tobytes() != piece.tobytes():
            sheet.paste(piece, (x, y))
            changed.append(frame_name)
        else:
            print(f"  image-ko unchanged {stem}:{frame_name}")
    if changed:
        sheet.save(png_path)
    for n in changed:
        print(f"  image-ko applied {stem}:{n}")
    return changed


def main():
    print("applying screen4 Korean image drafts:")
    apply_to_sheet(RES_ROOT / "image" / "ui" / "tfa", "tfa", TFA_FRAMES)
    apply_to_sheet(RES_ROOT / "image" / "ui" / "quest", "quest_ext3", QUEST_FRAMES)


if __name__ == "__main__":
    main()
