# -*- coding: utf-8 -*-
"""튜토리얼 안내 팝업 PNG 264장을 접촉 시트(contact sheet) PNG로 만든다.

- 입력: popup_dec/*.png (수정하지 않음), popup_manifest.csv (file,cpk,group,page,...)
- 정렬: group 숫자순(tuto1000, tuto2000, ...) 뒤 숫자 없는 그룹은 알파벳순,
        같은 group 안에서는 page 순.
- 배치: 6열 x 5행 = 시트당 30장, 이미지 폭 240px, 칸 여백 8px, 흰 배경,
        칸 아래 파일 이름(확장자 제외) 검은 글씨 14px 이상.
- 출력: sheets/popup_sheet_NN.png (각 3MB 이하)

사용: python -I make_popup_sheets.py
"""
import csv
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFont

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
POPUP_DIR = os.path.join(BASE_DIR, "popup_dec")
MANIFEST = os.path.join(BASE_DIR, "popup_manifest.csv")
OUT_DIR = os.path.join(BASE_DIR, "sheets")

COLS = 6
ROWS = 5
PER_SHEET = COLS * ROWS
CELL_W = 240
GAP = 8
MARGIN = 16
TITLE_H = 44
LABEL_H = 26
LABEL_SIZE = 16
LABEL_MIN_SIZE = 14
MAX_BYTES = 3 * 1024 * 1024


def load_font(size):
    for path in (r"C:\Windows\Fonts\malgun.ttf", r"C:\Windows\Fonts\arial.ttf"):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                pass
    return ImageFont.load_default()


def page_key(page):
    s = (page or "").strip()
    if s.isdigit():
        return (0, int(s))
    return (1, 0)


def group_key(group):
    m = re.search(r"(\d+)", group or "")
    if m and group == "tuto" + m.group(1):
        return (0, int(m.group(1)), "")
    return (1, 0, group or "")


def load_entries():
    with open(MANIFEST, "r", encoding="utf-8-sig", newline="") as fp:
        rows = list(csv.DictReader(fp))
    rows.sort(key=lambda r: (group_key(r["group"]), page_key(r["page"])))
    return rows


def fit_label(draw, text):
    """폭 240 안에 들어가는 가장 큰 글씨(>=14px). 안 들어가면 14px에서 말줄임."""
    size = LABEL_SIZE
    font = load_font(size)
    while size > LABEL_MIN_SIZE and draw.textlength(text, font=font) > CELL_W:
        size -= 1
        font = load_font(size)
    if draw.textlength(text, font=font) > CELL_W:
        while text and draw.textlength(text + "…", font=font) > CELL_W:
            text = text[:-1]
        text = text + "…"
    return text, font


def build_sheet(entries, index, total_sheets):
    n = len(entries)
    rows = (n + COLS - 1) // COLS

    # 칸 높이는 이 시트 이미지들의 최대 축소 높이로 통일
    images = []
    cell_img_h = 0
    for e in entries:
        im = Image.open(os.path.join(POPUP_DIR, e["file"]))
        if im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        w, h = im.size
        nh = max(1, round(h * CELL_W / w))
        if nh > cell_img_h:
            cell_img_h = nh
        images.append((im, im.resize((CELL_W, nh), Image.LANCZOS)))

    cell_h = cell_img_h + LABEL_H
    sheet_w = MARGIN * 2 + COLS * CELL_W + (COLS - 1) * GAP
    sheet_h = MARGIN + TITLE_H + rows * cell_h + (rows - 1) * GAP + MARGIN

    sheet = Image.new("RGB", (sheet_w, sheet_h), "white")
    draw = ImageDraw.Draw(sheet)

    start = entries[0]["file"].rsplit(".", 1)[0]
    end = entries[-1]["file"].rsplit(".", 1)[0]
    title = "튜토리얼 팝업 %d/%d (%s~%s)" % (index, total_sheets, start, end)
    draw.text((MARGIN, MARGIN + (TITLE_H - 20) // 2), title,
              fill="black", font=load_font(20))

    for i, (orig, thumb) in enumerate(images):
        r, c = divmod(i, COLS)
        x = MARGIN + c * (CELL_W + GAP)
        y = MARGIN + TITLE_H + r * (cell_h + GAP)
        sheet.paste(thumb, (x, y + (cell_img_h - thumb.size[1]) // 2))
        label, font = fit_label(draw, entries[i]["file"].rsplit(".", 1)[0])
        draw.text((x, y + cell_img_h + (LABEL_H - LABEL_SIZE) // 2),
                  label, fill="black", font=font)
        orig.close()

    return sheet


def save_sheet(sheet, path):
    sheet.save(path, "PNG", optimize=True)
    if os.path.getsize(path) > MAX_BYTES:
        # 색 수를 줄여 크기를 확보한다(3MB 초과 방지)
        sheet.convert("P", palette=Image.ADAPTIVE, colors=256).save(
            path, "PNG", optimize=True)
    return os.path.getsize(path)


def main():
    rows = load_entries()
    files = sorted(r["file"] for r in rows)
    if len(set(files)) != len(files):
        print("오류: 매니페스트에 중복 파일이 있습니다.")
        return 1
    on_disk = {f for f in os.listdir(POPUP_DIR) if f.lower().endswith(".png")}
    missing = [f for f in files if f not in on_disk]
    if missing:
        print("오류: popup_dec에 없는 파일:", missing[:10])
        return 1

    total = len(rows)
    total_sheets = (total + PER_SHEET - 1) // PER_SHEET
    os.makedirs(OUT_DIR, exist_ok=True)

    placed = []
    for s in range(total_sheets):
        chunk = rows[s * PER_SHEET:(s + 1) * PER_SHEET]
        path = os.path.join(OUT_DIR, "popup_sheet_%02d.png" % (s + 1))
        sheet = build_sheet(chunk, s + 1, total_sheets)
        size = save_sheet(sheet, path)
        w, h = sheet.size
        print("popup_sheet_%02d.png: %dx%d, %.2f MB, %d장 (%s ~ %s)" % (
            s + 1, w, h, size / (1024 * 1024), len(chunk),
            chunk[0]["file"].rsplit(".", 1)[0],
            chunk[-1]["file"].rsplit(".", 1)[0]))
        placed.extend(r["file"] for r in chunk)
        sheet.close()
        if size > MAX_BYTES:
            print("오류: %s가 3MB를 넘습니다." % path)
            return 1

    print("총 %d장 / 시트 %d장" % (len(placed), total_sheets))
    ok = len(placed) == total and sorted(placed) == files
    print("검증: 매니페스트 %d장, 시트에 들어간 장수 %d, 누락 %d, 중복 %d -> %s" % (
        total, len(placed), total - len(set(placed) & set(files)),
        len(placed) - len(set(placed)), "통과" if ok else "실패"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
