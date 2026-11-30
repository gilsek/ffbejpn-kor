#!/usr/bin/env python3
"""Extract, classify, localize-audit, and visualize all button-like UI sprites.

Reads read-only game archives and translation manifests, extracts button-like
sprites to build/out/button_sprites/, checks localization status and state-pair
mismatches, and emits catalog.json, summary.json, gallery.html, and PNG sheets.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import plistlib
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "vendor"))
from cricodecs import cpk  # noqa: E402

CPK_DIR = ROOT / "build" / "out" / "jp_offline" / "dec" / "assets" / "cpk"
SPRITES_KO_DIR = ROOT / "translations" / "ui-ko" / "sprites"
OCR_JSON_PATH = ROOT / "build" / "out" / "sprite_work" / "ocr.json"
WORLD_RAW_DIR = ROOT / "build" / "out" / "world_icon" / "raw"
WORLD_DUMP_TSV = ROOT / "build" / "out" / "world_icon" / "dump_list.tsv"
BUTTON_BASES_LIST = ROOT / "build" / "out" / "button_bases" / "list.json"
BUTTON_BASES_HELD = ROOT / "build" / "out" / "button_bases" / "held.txt"

OUT_DIR = ROOT / "build" / "out" / "button_sprites"
JP_ORIG_DIR = OUT_DIR / "jp_orig"
CURRENT_DIR = OUT_DIR / "current"
SHEETS_DIR = OUT_DIR / "sheets"

# Exact KEEP_JP set mirrored from build/apply_ko_ui.py
KEEP_JP = {
    "window_caption.png",
    "window_section.png",
    "window_line_under.png",
    "element_bg.png",
    "title_bg.png",
    "menu_option_border.png",
    "bottomline.png",
    "menu_line.png",
    "line_silver.png",
    "positionmark_bg.png",
    "gradation.png",
    "common_rb_frame_eff.png",
    "windowR_headlineBg.png",
    "commonR_btnH90_bg-navy-off.png",
    "commonR_btnM_bg-navy-off.png",
    "commonR_btnS_bg-navy-off.png",
    "commonR_btnSquare-on.png",
    "commonR_btnSquare-M.png",
    "commonR_btnSquare-L.png",
    "commonR_btnDiamondM-on.png",
    "commonR_btnDiamondL-on.png",
}

CATEGORIES = [
    "A_label_overlay",
    "B_baked_button",
    "C_tab_button",
    "D_icon_menu_banner_btn",
    "E_base_or_symbol_btn",
    "F_layout_only_btn",
]

# Non-button status/rank/resist/stat overlays to exclude unless referenced as button
EXCLUDE_NON_BUTTON_RE = re.compile(
    r"^(?:"
    r"unit_status_label_|"
    r"unit_rating_label_|"
    r"unit_resist_label_|"
    r"fellow_status_label_|"
    r"gacha_label_rarity|"
    r"quest_label_(?:brilliant|champion|clear|complete|deluxe|great|hard|master|normal)"
    r")",
    re.I,
)

# Standalone / frame button-like filename matcher
BUTTON_NAME_RE = re.compile(
    r"(?:"
    r"btn|button|_label_|txtlabel|^sort_label_|^cre_label_|^sq_label_|"
    r"middlebtn_label_|unit_tower_label_tap_|footer|tab(?:_|btn|navi|page|[0-9])|"
    r"_tab(?:_|\.|$)|^mypage_(?:icon_|colosseum|craft|darkvisions|summon|world|center_)|"
    r"^menu_icon|iconbutton|party_icon|"
    r"(?:advent|another|bonus|conditions|escape|eventpt|eg_uniqueability|home_mainmenu|home_submenu)_icon|"
    r"homebanner|campaignannounce|testbanner|telepo_btn|"
    r"battle_com_|battle_flick|battle_list_return|"
    r"checkbox|tabnavi|sq_arrow|"
    r"^(?:notfriend|unavailable_|od_limit|attackonly|quest_nocontinue|quest_required|quest_unit_limit)\.png$"
    r")",
    re.I,
)

LAYOUT_BTN_NODE_RE = re.compile(
    r"(?:btn|button|tab|footer|menu|icon|banner|switch|toggle|check|radio|close|back|ok|cancel|start)",
    re.I,
)

# Generic blank button bases / non-text symbol frames
BLANK_BASE_NAME_RE = re.compile(
    r"(?:"
    r"^(?:ex)?largebutton_square_icon_off\.png$|"
    r"^button_(?:large|middle|mini|small|exlarge|square|circle|long|short|red|blue|green|gray|yellow|orange|purple|off|on)(?:[_\-].*)?\.png$|"
    r"^commonr_btn(?:h90|m|s|square|diamond)[_\-](?:bg[_\-]?(?:blue|red|green|gray|navy|gold|purple|orange)?[_\-]?(?:on|off)?|on|off|m|l)\.png$|"
    r"^offline_button_long[12]\.png$|"
    r"^tabnavi_bar.*\.png$|"
    r"^checkbox.*\.png$|"
    r"^sq_arrow.*\.png$|"
    r"^battle_flickarrow.*\.png$|"
    r"^iconcheckstar.*\.png$|"
    r"^button_trust_frame\.png$|"
    r"^button_ability_rank[12]_[12]\.png$|"
    r"^commonr_btn.*_text(?:shadow|glow).*\.png$|"
    r"^commonr_btns_bg-inactive-on\.png$"
    r")",
    re.I,
)

# Un-OCRed or size-mismatch-excluded JP text buttons (visually verified)
KNOWN_JP_UNPATCHED_CANDIDATES = {
    "homeBanner_05.png",
    "middlebutton_label_flick.png",
    "middlebutton_verylong_label_batchdownload.png",
    "minibutton_label_review.png",
    "minibutton_label_selectmulti.png",
    "minislimbuttonverylong_label_copy.png",
    "testbanner_01.png",
    "testbanner_02.png",
    "testbanner_03.png",
    "testbanner_04.png",
}

# Unpatched items visually verified on contact sheets as English, stars, or blank frames
VISUALLY_VERIFIED_NON_JP_UNPATCHED = {
    "sort_label_exlv_l1.png",
    "sort_label_rare4_s1.png",
    "sort_label_rare5_s1.png",
    "sort_label_rare7_s1.png",
    "sort_label_rare8_s1.png",
    "unit_button_mini_long_boostskill1.png",
    "unit_button_mini_long_boostskill2.png",
    "unit_button_ss_boost1.png",
    "unit_button_ss_boost2.png",
    "town_telepo_btn1.png",
    "town_telepo_btn2.png",
    "unit_tower_label_tap_off.png",
    "unit_tower_label_tap_on.png",
    "offline_txtlabel_info.png",
    "offline_btn_braveshift.png",
    "offline_btn_braveshift_on.png",
    "4th_unopened_off.png",
    "4th_unopened_on.png",
    "4th_unopened_unopened.png",
    "new5th_unopened.png",
}

JA_CHAR_RE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")


def parse_rect(text: str) -> tuple[int, int, int, int]:
    """Parse plist rect string into (x, y, w, h)."""
    n = [int(float(x)) for x in re.findall(r"-?\d+(?:\.\d+)?", text)]
    return n[0], n[1], n[2], n[3]


def frame_info(meta: dict) -> tuple[tuple[int, int, int, int], bool]:
    """Extract (rect, rotated) from a plist frame metadata dict."""
    if "textureRect" in meta:
        return parse_rect(meta["textureRect"]), bool(meta.get("textureRotated", False))
    if "frame" in meta:
        return parse_rect(meta["frame"]), bool(meta.get("rotated", False))
    return tuple(int(meta.get(k, 0)) for k in ("x", "y", "width", "height")), False


def crop_atlas_frame(atlas: Image.Image, meta: dict) -> tuple[Image.Image, bool, int, int]:
    """Crop and un-rotate a single sprite frame from a Cocos2d plist atlas."""
    (x, y, w, h), rot = frame_info(meta)
    crop = atlas.crop((x, y, x + (h if rot else w), y + (w if rot else h)))
    if rot:
        crop = crop.rotate(90, expand=True)
    return crop.convert("RGBA"), rot, w, h


def load_ocr_map() -> dict[str, dict]:
    """Load OCR index from build/out/sprite_work/ocr.json keyed by frame name."""
    if not OCR_JSON_PATH.exists():
        return {}
    rows = json.loads(OCR_JSON_PATH.read_text("utf-8"))
    return {r["name"]: r for r in rows if "name" in r}


def load_manifests() -> tuple[dict, dict, dict, dict, dict]:
    """Load official, custom, labels, generated, and campaign_ui sprite manifests."""
    labels_manifest = json.loads((SPRITES_KO_DIR / "labels_manifest.json").read_text("utf-8"))
    generated_manifest = json.loads((SPRITES_KO_DIR / "generated_manifest.json").read_text("utf-8"))
    campaign_manifest = json.loads((SPRITES_KO_DIR / "campaign_ui" / "manifest.json").read_text("utf-8"))
    official_rows = json.loads((SPRITES_KO_DIR / "official_index.json").read_text("utf-8"))

    # Key official rows by (plist_norm, sprite) and also track sprite-only fallback info
    official_by_plist_frame: dict[tuple[str, str], dict] = {}
    official_by_sprite: dict[str, list[dict]] = defaultdict(list)
    for row in official_rows:
        plist_norm = row["plist"].replace("\\", "/")
        official_by_plist_frame[(plist_norm, row["sprite"])] = row
        official_by_sprite[row["sprite"]].append(row)

    custom_files: dict[str, Path] = {}
    custom_dir = SPRITES_KO_DIR / "custom"
    if custom_dir.exists():
        for p in sorted(custom_dir.glob("*.png")):
            custom_files[p.name] = p

    return (
        labels_manifest,
        generated_manifest,
        campaign_manifest,
        {"by_pf": official_by_plist_frame, "by_sprite": official_by_sprite},
        custom_files,
    )


def load_button_base_hints() -> set[str]:
    """Load known button base names from build/out/button_bases/ if available."""
    hints: set[str] = set()
    if BUTTON_BASES_LIST.exists():
        data = json.loads(BUTTON_BASES_LIST.read_text("utf-8"))
        if isinstance(data, list):
            for item in data:
                if isinstance(item, str):
                    hints.add(item)
                elif isinstance(item, dict) and item.get("name"):
                    hints.add(item["name"])
    if BUTTON_BASES_HELD.exists():
        for line in BUTTON_BASES_HELD.read_text("utf-8").splitlines():
            line = line.strip()
            if line.endswith(".png") and not line.startswith("#"):
                hints.add(line)
    return hints


def load_world_icon_metadata() -> dict[str, str]:
    """Map world_icon/raw filenames to source downloaded CPK names."""
    mapping: dict[str, str] = {}
    if WORLD_DUMP_TSV.exists():
        for line in WORLD_DUMP_TSV.read_text("utf-8").splitlines():
            parts = [p.strip() for p in line.split("\t")]
            cpk_name = next((p for p in parts if p.endswith(".cpk")), "")
            png_part = next((p for p in parts if p.endswith(".png")), "")
            if cpk_name and png_part:
                mapping[Path(png_part).name] = cpk_name
    return mapping


def scan_apk_cpks() -> tuple[dict[str, dict], dict[str, list[dict]], dict[str, list[dict]]]:
    """Scan common.cpk, resources.cpk, and layout.cpk in memory (read-only)."""
    frames_data: dict[str, dict] = {}
    standalone_data: dict[str, list[dict]] = defaultdict(list)

    for cpk_name in ("common.cpk", "resources.cpk"):
        cpk_path = CPK_DIR / cpk_name
        archive = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="cp932")
        entries: dict[str, object] = {}
        for info in archive.file_infos():
            entries[info.full_path.replace("\\", "/")] = info

        atlas_textures_used: set[str] = set()
        loaded_atlases: dict[str, Image.Image] = {}

        # First pass: parse all plists and crop frames
        for path_str, info in sorted(entries.items()):
            if not path_str.lower().endswith(".plist"):
                continue
            pl = plistlib.loads(archive.file_bytes(info.toc_index))
            meta_dict = pl.get("metadata") or {}
            tex_name = meta_dict.get("textureFileName") or Path(path_str).with_suffix(".png").name
            tex_path = (Path(path_str).parent / tex_name).as_posix()
            atlas_textures_used.add(tex_path)
            if tex_path not in entries:
                continue
            if tex_path not in loaded_atlases:
                raw_tex = archive.file_bytes(entries[tex_path].toc_index)
                loaded_atlases[tex_path] = Image.open(io.BytesIO(raw_tex)).convert("RGBA")
            atlas_img = loaded_atlases[tex_path]

            for frame_name, fmeta in (pl.get("frames") or {}).items():
                crop, rot, w, h = crop_atlas_frame(atlas_img, fmeta)
                placement = {
                    "source": cpk_name,
                    "plist": path_str,
                    "atlas": tex_path,
                    "w": crop.width,
                    "h": crop.height,
                    "rotated": rot,
                    "storage": "atlas_frame",
                }
                if frame_name not in frames_data:
                    frames_data[frame_name] = {
                        "image": crop,
                        "placements": [placement],
                    }
                else:
                    frames_data[frame_name]["placements"].append(placement)

        # Second pass: collect standalone PNGs outside plist atlases
        for path_str, info in sorted(entries.items()):
            if not path_str.lower().endswith(".png") or path_str in atlas_textures_used:
                continue
            raw_bytes = archive.file_bytes(info.toc_index)
            img = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
            standalone_data[path_str].append(
                {
                    "source": cpk_name,
                    "path": path_str,
                    "basename": Path(path_str).name,
                    "w": img.width,
                    "h": img.height,
                    "image": img,
                    "storage": "standalone_png",
                }
            )

    # Scan layout.cpk CSV references
    layout_refs: dict[str, list[dict]] = defaultdict(list)
    layout_archive = cpk.Cpk.load_bytes((CPK_DIR / "layout.cpk").read_bytes(), encoding="cp932")
    for info in layout_archive.file_infos():
        p = info.full_path.replace("\\", "/")
        if not p.lower().endswith(".csv"):
            continue
        text = layout_archive.file_bytes(info.toc_index).decode("utf-8", errors="replace")
        for row in csv.reader(io.StringIO(text)):
            if len(row) <= 6:
                continue
            img_ref = row[6].strip().replace("\\", "/")
            if not img_ref.lower().endswith(".png"):
                continue
            node_name = row[5].strip() if len(row) > 5 else ""
            layout_refs[img_ref].append({"csv": p, "node": node_name})

    return frames_data, standalone_data, layout_refs


def is_blank_base_name(name: str, has_text_signal: bool) -> bool:
    """Return True if filename denotes a blank/9-slice button frame or symbol without baked text."""
    if name in KEEP_JP or BLANK_BASE_NAME_RE.match(name):
        return True
    if has_text_signal:
        return False
    # Catch patterns like button_large1.png, button_middle_long2.png, etc.,
    # but do NOT mark specific gameplay-word buttons like button_item1.png
    m = re.match(r"^(?:ex)?largebutton_(.+)\.png$|^button_(.+)\.png$|^minibutton_(.+)\.png$", name, re.I)
    if m:
        body = next(g for g in m.groups() if g is not None).lower()
        tokens = set(re.split(r"[_-]", re.sub(r"\d+$", "", body)))
        generic_tokens = {
            "", "1", "2", "3", "on", "off", "bg", "base", "frame",
            "large", "middle", "mini", "small", "exlarge", "slim",
            "verylong", "mediumlong", "long", "short", "round", "square",
            "circle", "red", "blue", "green", "gray", "grey", "yellow",
            "orange", "purple", "navy", "gold", "silver", "white", "black",
            "icon", "normal", "disable", "active", "press", "select",
        }
        if tokens and tokens.issubset(generic_tokens):
            return True
    return False


def classify_category(
    name: str,
    *,
    is_world_or_campaign: bool,
    is_layout_only: bool,
    has_text_signal: bool,
    base_hints: set[str],
) -> str:
    """Assign each included sprite to one of the 6 button categories."""
    if is_layout_only:
        return "F_layout_only_btn"

    low = name.lower()

    if is_world_or_campaign or re.search(
        r"(?:^footer_btn_|^offline_footerbtn_|^mypage_(?:icon_|colosseum|craft|darkvisions|summon|world|center_)|"
        r"^menu_icon|_iconbutton_|_party_icon|"
        r"(?:^advent_|^another_|^bonus_|^conditions_|^escape_|^eventpt_|^eg_uniqueability_|^home_mainmenu_|^home_submenu_).*icon|"
        r"^homebanner_|^campaignannounce_|^testbanner_)",
        low,
    ):
        return "D_icon_menu_banner_btn"

    if "_tab" in low or low.startswith("tab_") or low.startswith("tabbtn") or (
        "tabnavi" in low and "bar" not in low
    ):
        return "C_tab_button"

    if (
        "_label_" in low
        or "txtlabel" in low
        or low.startswith(("sort_label_", "cre_label_", "sq_label_", "middlebtn_label_", "unit_tower_label_tap_"))
        or name in {
            "notfriend.png",
            "od_limit.png",
            "attackonly.png",
            "quest_nocontinue.png",
            "quest_required.png",
            "quest_required_items.png",
            "quest_unit_limit.png",
        }
        or low.startswith("unavailable_")
    ):
        return "A_label_overlay"

    if is_blank_base_name(name, has_text_signal) or (name in base_hints and not has_text_signal):
        return "E_base_or_symbol_btn"

    # Default remaining button sprites -> B_baked_button or D if pure icon/banner
    if re.search(r"(?:btn|button|battle_com_|battle_flick|telepo|pausebutton|playbutton|close_btn)", low):
        return "B_baked_button"

    if has_text_signal:
        return "A_label_overlay"
    return "E_base_or_symbol_btn"


def is_en_temp_entry(entry: dict) -> bool:
    """Determine if a labels_manifest.json entry is an EN temporary replacement."""
    tr = str(entry.get("translation", ""))
    src = str(entry.get("source", ""))
    return tr == "EN" or tr.startswith("EN<-") or ("영어 그대로" in src)


def classify_labels_sub_origin(entry: dict) -> str:
    """Identify how a KO_LABELS sprite was produced."""
    if entry.get("method") == "image_gen":
        return "image_gen"
    if entry.get("origin"):
        return "official_relocated"
    if entry.get("review_source"):
        return "unit_review"
    src = str(entry.get("source", ""))
    if "footer9/make.py" in src:
        return "gmarket_footer"
    return "rendered"


def images_visually_identical(img_a: Image.Image, img_b: Image.Image) -> bool:
    """Fast exact or near-identical check (resizing img_b to img_a if needed)."""
    if img_a.size != img_b.size:
        b_cmp = img_b.convert("RGBA").resize(img_a.size, Image.Resampling.LANCZOS)
    else:
        b_cmp = img_b.convert("RGBA")
    a_cmp = img_a.convert("RGBA")
    # Check max channel difference across bytes
    ab = a_cmp.tobytes()
    bb = b_cmp.tobytes()
    if ab == bb:
        return True
    diff = sum(abs(x - y) for x, y in zip(ab, bb))
    return (diff / max(1, len(ab))) < 1.5


def resolve_localization(
    name: str,
    jp_img: Image.Image | None,
    placements: list[dict],
    category: str,
    manifests: tuple,
    ocr_entry: dict | None,
    is_world_cpk: bool,
) -> dict:
    """Apply build/apply_ko_ui.py precedence (official -> custom -> labels -> campaign_ui)."""
    labels_manifest, generated_manifest, campaign_manifest, official_maps, custom_files = manifests
    official_by_pf = official_maps["by_pf"]

    applied_patch = None
    patch_file: Path | None = None
    resized_on_patch = False

    # Step 1: official_index (requires exact plist+frame match and not in KEEP_JP)
    official_row = None
    if name not in KEEP_JP:
        for pl in placements:
            plist_path = pl.get("plist", "")
            if plist_path and (plist_path, name) in official_by_pf:
                official_row = official_by_pf[(plist_path, name)]
                break

    if official_row is not None:
        cand = SPRITES_KO_DIR.parent / official_row["file"]
        if cand.exists():
            applied_patch = "official"
            patch_file = cand

    # Step 2: custom overrides official
    if name in custom_files:
        applied_patch = "custom"
        patch_file = custom_files[name]

    # Step 3: labels overrides custom and official
    if name in labels_manifest:
        cand = SPRITES_KO_DIR / "labels" / name
        if cand.exists():
            applied_patch = "labels"
            patch_file = cand

    # Step 4: Frida campaign_ui runtime override (homeBanner_02*.png)
    if name.startswith("homeBanner_02") and (SPRITES_KO_DIR / "campaign_ui" / name).exists():
        applied_patch = "campaign_ui"
        patch_file = SPRITES_KO_DIR / "campaign_ui" / name

    # Load current image
    current_img: Image.Image | None = None
    if patch_file is not None:
        p_img = Image.open(patch_file).convert("RGBA")
        if jp_img is not None and p_img.size != jp_img.size and applied_patch in ("official", "custom"):
            p_img = p_img.resize(jp_img.size, Image.Resampling.LANCZOS)
            resized_on_patch = True
        current_img = p_img
    elif jp_img is not None:
        current_img = jp_img.copy()

    # Determine semantic status & sub_origin
    has_ocr_ja = bool(ocr_entry and JA_CHAR_RE.search(str(ocr_entry.get("ja", ""))))
    is_keep_jp = name in KEEP_JP

    if applied_patch == "campaign_ui":
        status = "KO_OVERRIDE"
        sub_origin = "campaign_override"
    elif applied_patch == "labels":
        lentry = labels_manifest[name]
        if is_en_temp_entry(lentry):
            status = "EN_TEMP"
            sub_origin = "en_memorial"
        else:
            status = "KO_LABELS"
            sub_origin = classify_labels_sub_origin(lentry)
    elif applied_patch == "custom":
        status = "KO_CUSTOM"
        sub_origin = "custom"
    elif applied_patch == "official":
        if category == "E_base_or_symbol_btn":
            status = "NON_TEXT_OR_ORIG_EN"
            sub_origin = "official_non_text_base"
        elif jp_img is not None and current_img is not None and images_visually_identical(jp_img, current_img):
            # Official image byte/pixel-identical to JP original (already EN, numeric, or symbol)
            status = "NON_TEXT_OR_ORIG_EN"
            sub_origin = "official_identical_to_jp"
        else:
            status = "KO_OFFICIAL"
            sub_origin = "official_direct"
    else:
        # Unpatched
        if name in VISUALLY_VERIFIED_NON_JP_UNPATCHED:
            status = "NON_TEXT_OR_ORIG_EN"
            sub_origin = "orig_en_or_symbol"
        elif is_world_cpk:
            status = "JP_REMAINING"
            sub_origin = "world_cpk_jp"
        elif has_ocr_ja:
            status = "JP_REMAINING"
            sub_origin = "ocr_jp"
        elif name in KNOWN_JP_UNPATCHED_CANDIDATES:
            status = "JP_REMAINING"
            sub_origin = "unpatched_candidate"
        elif is_keep_jp:
            status = "NON_TEXT_OR_ORIG_EN"
            sub_origin = "keep_jp"
        elif category == "E_base_or_symbol_btn":
            status = "NON_TEXT_OR_ORIG_EN"
            sub_origin = "blank_or_symbol"
        elif category == "F_layout_only_btn":
            status = "NON_TEXT_OR_ORIG_EN"
            sub_origin = "layout_ref_no_cpk_asset"
        else:
            status = "NON_TEXT_OR_ORIG_EN"
            sub_origin = "orig_en_or_symbol"

    return {
        "applied_patch": applied_patch,
        "patch_file": patch_file.relative_to(ROOT).as_posix() if patch_file else None,
        "resized_on_patch": resized_on_patch,
        "keep_jp": is_keep_jp,
        "status": status,
        "sub_origin": sub_origin,
        "current_img": current_img,
        "in_generated_manifest": name in generated_manifest,
    }


def make_pair_key(name: str) -> tuple[str, bool] | None:
    """Derive a state-pair normalization key and return (key, is_strict_state_suffix)."""
    stem = name[:-4] if name.lower().endswith(".png") else name
    # Skip campaign numbered variants homeBanner_02_w1..7 or numbered world icons home_world_1..10
    if re.search(r"(?:_w\d+|banner_\d+|_\d{2,})$", stem, re.I):
        return None

    m = re.match(r"^(.*?)(?:[_-](on|off|normal|active|disable|disabled|s[12]|l[12]))$", stem, re.I)
    if m:
        return m.group(1), True

    # Digit state 1/2 (e.g. button_item1/2, _label_foo_1/_2, gacha_boxtab_green_1_1/_2)
    m_sep = re.match(r"^(.*?)[_-]([12])$", stem)
    if m_sep and m_sep.group(1):
        return m_sep.group(1), False
    m_raw = re.match(r"^(.*?)([12])$", stem)
    if m_raw and m_raw.group(1) and not m_raw.group(1)[-1].isdigit():
        return m_raw.group(1), False

    return None


def analyze_state_pairs(records: list[dict]) -> dict:
    """Group state variants by stem and detect localization status mismatches."""
    by_name = {r["name"]: r for r in records}
    groups: dict[str, list[dict]] = defaultdict(list)
    strict_flags: dict[str, bool] = {}

    for r in records:
        pk = make_pair_key(r["name"])
        if pk is None:
            continue
        stem_key, is_strict = pk
        groups[stem_key].append(r)
        strict_flags[stem_key] = strict_flags.get(stem_key, False) or is_strict

    # Discard series like menu_icon1..9 where sibling 3..9 exists (and no -on/-off)
    # Wait: check against ALL record stems starting with stem_key + [3-9]
    all_stems = {n[:-4] for n in by_name}
    filtered_groups: dict[str, list[dict]] = {}
    for stem_key, members in groups.items():
        if len(members) < 2:
            continue
        if not strict_flags[stem_key]:
            has_series_sibling = any(
                re.match(rf"^{re.escape(stem_key)}[_-]?[3-9]$", s) for s in all_stems
            )
            if has_series_sibling:
                continue
        filtered_groups[stem_key] = sorted(members, key=lambda x: x["name"])

    mismatches_all = []
    mismatches_strict = []
    for stem_key, members in sorted(filtered_groups.items()):
        statuses = {m["status"] for m in members}
        if len(statuses) <= 1:
            continue
        # Simplify KO family vs KO family check: flag both raw status diff and cross-family diff
        families = {
            ("KO" if s.startswith("KO_") else s) for s in statuses
        }
        entry = {
            "pair_key": stem_key,
            "strict_state_suffix": strict_flags[stem_key],
            "cross_language_family_mismatch": len(families) > 1,
            "statuses": sorted(statuses),
            "members": [
                {
                    "name": m["name"],
                    "category": m["category"],
                    "status": m["status"],
                    "sub_origin": m["sub_origin"],
                    "translation": m.get("ko_translation"),
                    "ocr_ja": m.get("ocr_ja"),
                }
                for m in members
            ],
        }
        mismatches_all.append(entry)
        if len(families) > 1:
            mismatches_strict.append(entry)

    return {
        "total_pair_groups": len(filtered_groups),
        "raw_status_mismatches": mismatches_all,
        "cross_language_mismatches": mismatches_strict,
    }


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load Korean-capable system font with graceful fallback."""
    candidates = (
        [
            "C:/Windows/Fonts/malgunbd.ttf",
            "C:/Windows/Fonts/NanumGothicBold.ttf",
            "C:/Windows/Fonts/malgun.ttf",
        ]
        if bold
        else [
            "C:/Windows/Fonts/malgun.ttf",
            "C:/Windows/Fonts/NanumGothic.ttf",
            "C:/Windows/Fonts/malgunbd.ttf",
        ]
    )
    for fp in candidates:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size=size)
            except OSError:
                pass
    return ImageFont.load_default()


def draw_checkerboard(img: Image.Image, box: tuple[int, int, int, int], tile: int = 8) -> None:
    """Draw a dark charcoal checkerboard inside box so white & black UI art both pop."""
    x0, y0, x1, y1 = box
    draw = ImageDraw.Draw(img)
    c1 = (34, 38, 46)
    c2 = (46, 51, 62)
    for yy in range(y0, y1, tile):
        for xx in range(x0, x1, tile):
            col = c1 if ((xx // tile + yy // tile) % 2 == 0) else c2
            draw.rectangle((xx, yy, min(xx + tile, x1), min(yy + tile, y1)), fill=col)
    draw.rectangle((x0, y0, x1, y1), outline=(72, 80, 96), width=1)


def fit_paste(canvas: Image.Image, sprite_path: str | None, box: tuple[int, int, int, int]) -> None:
    """Paste sprite centered & proportionally scaled inside box without upscaling tiny sprites too aggressively."""
    x0, y0, x1, y1 = box
    draw_checkerboard(canvas, box)
    if not sprite_path:
        return
    p = ROOT / sprite_path
    if not p.exists():
        return
    spr = Image.open(p).convert("RGBA")
    max_w = max(4, x1 - x0 - 6)
    max_h = max(4, y1 - y0 - 6)
    scale = min(max_w / max(1, spr.width), max_h / max(1, spr.height), 2.0)
    nw = max(1, int(round(spr.width * scale)))
    nh = max(1, int(round(spr.height * scale)))
    if (nw, nh) != spr.size:
        resample = Image.Resampling.NEAREST if scale > 1.0 else Image.Resampling.LANCZOS
        spr = spr.resize((nw, nh), resample)
    px = x0 + (x1 - x0 - nw) // 2
    py = y0 + (y1 - y0 - nh) // 2
    canvas.paste(spr, (px, py), spr)


STATUS_COLORS = {
    "KO_LABELS": (34, 150, 83),
    "KO_CUSTOM": (26, 132, 168),
    "KO_OFFICIAL": (56, 128, 210),
    "KO_OVERRIDE": (124, 92, 214),
    "EN_TEMP": (214, 134, 24),
    "JP_REMAINING": (205, 58, 58),
    "NON_TEXT_OR_ORIG_EN": (92, 102, 118),
}


def trunc_text(text: str, max_chars: int) -> str:
    return text if len(text) <= max_chars else text[: max_chars - 1] + "…"


def render_comparison_sheet(
    items: list[dict],
    title: str,
    subtitle: str,
    base_filename: str,
    max_per_page: int = 80,
) -> list[str]:
    """Render 4-column comparison contact sheets (JP -> Current) and return written relative paths."""
    SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    font_h = load_font(20, bold=True)
    font_sub = load_font(13, bold=False)
    font_name = load_font(12, bold=True)
    font_meta = load_font(11, bold=False)

    if not items:
        items = []

    pages = [items[i : i + max_per_page] for i in range(0, max(1, len(items)), max_per_page)]
    out_paths: list[str] = []
    cols = 4
    card_w, card_h = 430, 122
    gap_x, gap_y = 14, 12
    pad = 16
    header_h = 62

    for page_idx, chunk in enumerate(pages, start=1):
        rows = max(1, math.ceil(len(chunk) / cols))
        width = pad * 2 + cols * card_w + (cols - 1) * gap_x
        height = pad + header_h + rows * card_h + (rows - 1) * gap_y + pad
        canvas = Image.new("RGBA", (width, height), (18, 20, 26, 255))
        draw = ImageDraw.Draw(canvas)

        page_tag = f" ({page_idx}/{len(pages)})" if len(pages) > 1 else ""
        draw.text((pad, pad), f"{title}{page_tag}", font=font_h, fill=(242, 246, 252))
        draw.text((pad, pad + 28), subtitle, font=font_sub, fill=(170, 180, 198))

        for idx, rec in enumerate(chunk):
            r = idx // cols
            c = idx % cols
            cx = pad + c * (card_w + gap_x)
            cy = pad + header_h + r * (card_h + gap_y)

            draw.rounded_rectangle(
                (cx, cy, cx + card_w, cy + card_h),
                radius=6,
                fill=(26, 29, 37, 255),
                outline=(58, 65, 80, 255),
                width=1,
            )

            # Status pill & filename
            st = rec["status"]
            pill_col = STATUS_COLORS.get(st, (90, 96, 110))
            short_st = st.replace("NON_TEXT_OR_ORIG_EN", "NON_TEXT")
            pill_w = min(110, 14 + len(short_st) * 7)
            draw.rounded_rectangle(
                (cx + card_w - pill_w - 6, cy + 5, cx + card_w - 6, cy + 23),
                radius=4,
                fill=pill_col,
            )
            draw.text((cx + card_w - pill_w - 1, cy + 7), short_st, font=font_meta, fill=(255, 255, 255))

            max_name_chars = 36
            draw.text((cx + 8, cy + 6), trunc_text(rec["name"], max_name_chars), font=font_name, fill=(230, 236, 245))

            # Two boxes: JP -> Current
            box_y0, box_y1 = cy + 28, cy + 96
            left_box = (cx + 8, box_y0, cx + 196, box_y1)
            right_box = (cx + 234, box_y0, cx + 422, box_y1)
            fit_paste(canvas, rec.get("jp_orig_path"), left_box)
            fit_paste(canvas, rec.get("current_path"), right_box)
            draw.text((cx + 206, cy + 54), "->", font=font_name, fill=(140, 152, 175))
            draw.text((cx + 12, box_y0 + 2), "JP", font=font_meta, fill=(170, 180, 200))
            draw.text((cx + 238, box_y0 + 2), "CUR", font=font_meta, fill=(170, 180, 200))

            # Bottom info line
            dim = f"{rec.get('w', '?')}x{rec.get('h', '?')}"
            cat_short = rec["category"].split("_")[0]
            note = rec.get("ko_translation") or rec.get("ocr_ja") or rec.get("sub_origin") or ""
            footer = f"[{cat_short}] {dim} | {rec['source']} | {trunc_text(str(note), 32)}"
            draw.text((cx + 8, cy + 101), footer, font=font_meta, fill=(176, 186, 204))

        stem, ext = Path(base_filename).stem, Path(base_filename).suffix
        fname = base_filename if len(pages) == 1 else f"{stem}_p{page_idx}{ext}"
        out_path = SHEETS_DIR / fname
        canvas.convert("RGB").save(out_path, optimize=True)
        out_paths.append(out_path.relative_to(ROOT).as_posix())

    return out_paths


def render_mismatch_sheet(
    mismatches: list[dict],
    by_name: dict[str, dict],
    base_filename: str = "02_state_pair_mismatches.png",
    max_groups_per_page: int = 20,
) -> list[str]:
    """Render paired state-mismatch sheet showing all members of each pair side-by-side."""
    SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    font_h = load_font(20, bold=True)
    font_sub = load_font(13, bold=False)
    font_name = load_font(12, bold=True)
    font_meta = load_font(11, bold=False)

    pages = [
        mismatches[i : i + max_groups_per_page]
        for i in range(0, max(1, len(mismatches)), max_groups_per_page)
    ]
    out_paths: list[str] = []
    width = 1780
    pad = 16
    header_h = 62
    member_w = 408
    row_h = 128

    for page_idx, chunk in enumerate(pages, start=1):
        height = pad + header_h + len(chunk) * (row_h + 10) + pad
        canvas = Image.new("RGBA", (width, height), (18, 20, 26, 255))
        draw = ImageDraw.Draw(canvas)

        page_tag = f" ({page_idx}/{len(pages)})" if len(pages) > 1 else ""
        draw.text(
            (pad, pad),
            f"02. State-Pair Language Mismatches{page_tag} — Total {len(mismatches)} pairs",
            font=font_h,
            fill=(242, 246, 252),
        )
        draw.text(
            (pad, pad + 28),
            "Same button state family (e.g. _1/_2, -on/-off, _s1/_s2) with mismatched localization status across states",
            font=font_sub,
            fill=(170, 180, 198),
        )

        y = pad + header_h
        for grp in chunk:
            draw.rounded_rectangle(
                (pad, y, width - pad, y + row_h),
                radius=6,
                fill=(26, 29, 37, 255),
                outline=(80, 68, 72, 255),
                width=1,
            )
            tag = "[CROSS-LANG]" if grp["cross_language_family_mismatch"] else "[KO-STYLE-MIX]"
            draw.text(
                (pad + 10, y + 6),
                f"{tag} {grp['pair_key']}  |  statuses: {', '.join(grp['statuses'])}",
                font=font_name,
                fill=(252, 204, 120) if grp["cross_language_family_mismatch"] else (180, 210, 245),
            )

            mx = pad + 10
            for idx, m_info in enumerate(grp["members"][:4]):
                rec = by_name[m_info["name"]]
                bx = mx + idx * (member_w + 12)
                by = y + 26
                draw.rectangle((bx, by, bx + member_w, by + 94), fill=(21, 24, 31, 255), outline=(54, 60, 74))
                st = rec["status"]
                draw.rounded_rectangle(
                    (bx + member_w - 94, by + 4, bx + member_w - 4, by + 20),
                    radius=3,
                    fill=STATUS_COLORS.get(st, (90, 96, 110)),
                )
                draw.text(
                    (bx + member_w - 90, by + 5),
                    st.replace("NON_TEXT_OR_ORIG_EN", "NON_TEXT"),
                    font=font_meta,
                    fill=(255, 255, 255),
                )
                draw.text((bx + 6, by + 4), trunc_text(rec["name"], 38), font=font_meta, fill=(228, 234, 245))
                fit_paste(canvas, rec.get("jp_orig_path"), (bx + 6, by + 24, bx + 188, by + 76))
                fit_paste(canvas, rec.get("current_path"), (bx + 220, by + 24, bx + 402, by + 76))
                draw.text((bx + 195, by + 42), "->", font=font_meta, fill=(140, 152, 175))
                note = rec.get("ko_translation") or rec.get("ocr_ja") or rec["sub_origin"]
                draw.text((bx + 6, by + 78), trunc_text(str(note), 48), font=font_meta, fill=(170, 182, 200))

            y += row_h + 10

        stem, ext = Path(base_filename).stem, Path(base_filename).suffix
        fname = base_filename if len(pages) == 1 else f"{stem}_p{page_idx}{ext}"
        out_path = SHEETS_DIR / fname
        canvas.convert("RGB").save(out_path, optimize=True)
        out_paths.append(out_path.relative_to(ROOT).as_posix())

    return out_paths


def build_gallery_html(summary: dict, records: list[dict], mismatches: dict) -> str:
    """Generate standalone dark-theme HTML gallery with embedded JSON data."""
    payload = json.dumps(
        {"summary": summary, "records": records, "mismatches": mismatches},
        ensure_ascii=False,
    )
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>FFBE KO UI Button Sprites Inspector</title>
<style>
  :root {{
    --bg: #11141a; --panel: #1a1f28; --border: #2e3646; --text: #e7ecf4; --muted: #9aa6bc;
    --ko: #229653; --custom: #1a84a8; --official: #3880d2; --override: #7c5cd6;
    --en: #d68618; --jp: #cd3a3a; --nontext: #5c6676;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: "Malgun Gothic", "Segoe UI", sans-serif; background: var(--bg); color: var(--text); }}
  header {{ padding: 18px 24px; background: #151922; border-bottom: 1px solid var(--border); position: sticky; top: 0; z-index: 10; }}
  h1 {{ margin: 0 0 8px 0; font-size: 20px; }}
  .stats {{ display: flex; flex-wrap: wrap; gap: 10px; font-size: 13px; color: var(--muted); margin-bottom: 12px; }}
  .stat-pill {{ background: var(--panel); border: 1px solid var(--border); padding: 4px 10px; border-radius: 999px; }}
  .controls {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }}
  input, select {{ background: #0d1016; color: var(--text); border: 1px solid var(--border); padding: 7px 10px; border-radius: 6px; font-size: 13px; }}
  label.chk {{ display: flex; gap: 6px; align-items: center; font-size: 13px; color: var(--muted); cursor: pointer; }}
  main {{ padding: 18px 24px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(410px, 1fr)); gap: 12px; }}
  .card {{ background: var(--panel); border: 1px solid var(--border); border-radius: 8px; padding: 10px; display: flex; flex-direction: column; gap: 8px; }}
  .card-top {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; }}
  .fname {{ font-family: Consolas, monospace; font-size: 12px; font-weight: 700; word-break: break-all; }}
  .badge {{ font-size: 11px; padding: 2px 7px; border-radius: 4px; color: #fff; font-weight: 700; white-space: nowrap; }}
  .KO_LABELS {{ background: var(--ko); }} .KO_CUSTOM {{ background: var(--custom); }}
  .KO_OFFICIAL {{ background: var(--official); }} .KO_OVERRIDE {{ background: var(--override); }}
  .EN_TEMP {{ background: var(--en); }} .JP_REMAINING {{ background: var(--jp); }}
  .NON_TEXT_OR_ORIG_EN {{ background: var(--nontext); }}
  .compare {{ display: grid; grid-template-columns: 1fr 20px 1fr; align-items: center; gap: 6px; }}
  .imgbox {{
    height: 76px; border: 1px solid #3c4456; border-radius: 4px;
    display: flex; align-items: center; justify-content: center; overflow: hidden; padding: 4px;
    background-image: linear-gradient(45deg, #242832 25%, transparent 25%),
      linear-gradient(-45deg, #242832 25%, transparent 25%),
      linear-gradient(45deg, transparent 75%, #242832 75%),
      linear-gradient(-45deg, transparent 75%, #242832 75%);
    background-size: 16px 16px; background-position: 0 0, 0 8px, 8px -8px, -8px 0; background-color: #2c313d;
  }}
  .imgbox img {{ max-width: 100%; max-height: 100%; object-fit: contain; }}
  .arrow {{ text-align: center; color: var(--muted); font-weight: bold; }}
  .meta {{ font-size: 12px; color: var(--muted); display: flex; flex-direction: column; gap: 2px; }}
  .countbar {{ margin-bottom: 10px; font-size: 13px; color: var(--muted); }}
</style>
</head>
<body>
<header>
  <h1>FFBE KO UI Button Sprites Gallery &amp; Localization Audit</h1>
  <div id="summary-stats" class="stats"></div>
  <div class="controls">
    <input id="q" type="search" placeholder="파일명 / JA OCR / KO 번역 검색..." style="min-width:260px" />
    <select id="cat"><option value="">All Categories</option></select>
    <select id="status"><option value="">All Statuses</option></select>
    <select id="source"><option value="">All Sources</option></select>
    <label class="chk"><input id="mismatchOnly" type="checkbox" /> 상태쌍 불일치만 보기</label>
  </div>
</header>
<main>
  <div id="countbar" class="countbar"></div>
  <div id="grid" class="grid"></div>
</main>
<script id="catalog-data" type="application/json">{payload}</script>
<script>
const DATA = JSON.parse(document.getElementById('catalog-data').textContent);
const mismatchNames = new Set();
for (const g of DATA.mismatches.raw_status_mismatches) {{
  for (const m of g.members) mismatchNames.add(m.name);
}}
const stStats = document.getElementById('summary-stats');
for (const [k, v] of Object.entries(DATA.summary.status_counts)) {{
  const span = document.createElement('span');
  span.className = 'stat-pill';
  span.textContent = `${{k}}: ${{v}}`;
  stStats.appendChild(span);
}}
const fillSel = (id, vals) => {{
  const sel = document.getElementById(id);
  for (const v of vals) {{ const o = document.createElement('option'); o.value = v; o.textContent = v; sel.appendChild(o); }}
}};
fillSel('cat', Object.keys(DATA.summary.category_counts));
fillSel('status', Object.keys(DATA.summary.status_counts));
fillSel('source', Object.keys(DATA.summary.source_counts));

function relAsset(p) {{
  if (!p) return '';
  return p.replace(/^build\\/out\\/button_sprites\\//, '');
}}

function render() {{
  const q = document.getElementById('q').value.trim().toLowerCase();
  const cat = document.getElementById('cat').value;
  const st = document.getElementById('status').value;
  const src = document.getElementById('source').value;
  const mm = document.getElementById('mismatchOnly').checked;

  const filtered = DATA.records.filter(r => {{
    if (cat && r.category !== cat) return false;
    if (st && r.status !== st) return false;
    if (src && r.source !== src) return false;
    if (mm && !mismatchNames.has(r.name)) return false;
    if (q) {{
      const hay = `${{r.name}} ${{r.ocr_ja||''}} ${{r.ko_translation||''}} ${{r.sub_origin}}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }}
    return true;
  }});

  document.getElementById('countbar').textContent = `Showing ${{filtered.length}} / ${{DATA.records.length}} sprites (first 600 rendered if > 600)`;
  const grid = document.getElementById('grid');
  grid.innerHTML = '';
  for (const r of filtered.slice(0, 600)) {{
    const card = document.createElement('div');
    card.className = 'card';
    const jpSrc = relAsset(r.jp_orig_path);
    const curSrc = relAsset(r.current_path);
    card.innerHTML = `
      <div class="card-top">
        <span class="fname">${{r.name}}</span>
        <span class="badge ${{r.status}}">${{r.status}}</span>
      </div>
      <div class="compare">
        <div class="imgbox">${{jpSrc ? `<img loading="lazy" src="${{jpSrc}}" alt="JP" />` : '<span style="color:#778">No APK asset</span>'}}</div>
        <div class="arrow">→</div>
        <div class="imgbox">${{curSrc ? `<img loading="lazy" src="${{curSrc}}" alt="CUR" />` : '<span style="color:#778">No CUR asset</span>'}}</div>
      </div>
      <div class="meta">
        <div>${{r.category}} | ${{r.w ?? '?'}}x${{r.h ?? '?'}} | src: ${{r.source}} | origin: ${{r.sub_origin}}</div>
        <div>JA: ${{r.ocr_ja || '-'}} | KO: ${{r.ko_translation || '-'}}</div>
      </div>
    `;
    grid.appendChild(card);
  }}
}}
for (const id of ['q', 'cat', 'status', 'source', 'mismatchOnly']) {{
  document.getElementById(id).addEventListener('input', render);
  document.getElementById(id).addEventListener('change', render);
}}
render();
</script>
</body>
</html>
"""


def main() -> int:
    for d in (JP_ORIG_DIR, CURRENT_DIR, SHEETS_DIR):
        shutil.rmtree(d, ignore_errors=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for cat in CATEGORIES:
        (JP_ORIG_DIR / cat).mkdir(parents=True, exist_ok=True)
        (CURRENT_DIR / cat).mkdir(parents=True, exist_ok=True)

    manifests = load_manifests()
    labels_manifest, generated_manifest, campaign_manifest, official_maps, custom_files = manifests
    ocr_map = load_ocr_map()
    base_hints = load_button_base_hints()
    world_src_map = load_world_icon_metadata()

    frames_data, standalone_data, layout_refs = scan_apk_cpks()

    # Build lookup for standalone PNGs by basename and full path
    standalone_by_basename: dict[str, list[dict]] = defaultdict(list)
    for spath, entries in standalone_data.items():
        for e in entries:
            standalone_by_basename[e["basename"]].append(e)

    # Track which button-node layout refs exist vs missing
    btn_node_refs_by_name: dict[str, list[dict]] = defaultdict(list)
    all_layout_refs_by_basename: dict[str, list[dict]] = defaultdict(list)
    for img_ref, refs in layout_refs.items():
        bname = Path(img_ref).name
        for ref in refs:
            all_layout_refs_by_basename[bname].append({"img_ref": img_ref, **ref})
            if LAYOUT_BTN_NODE_RE.search(ref["node"]):
                btn_node_refs_by_name[img_ref].append(ref)

    # Assemble candidate sprites keyed by unique sprite name
    candidates: dict[str, dict] = {}

    # 1. Atlas frames from common.cpk and resources.cpk
    for fname, fdata in sorted(frames_data.items()):
        if EXCLUDE_NON_BUTTON_RE.match(fname):
            continue
        has_btn_layout_node = any(
            LAYOUT_BTN_NODE_RE.search(r["node"]) for r in all_layout_refs_by_basename.get(fname, [])
        )
        in_ko_text_sources = (
            fname in ocr_map
            or fname in labels_manifest
            or fname in custom_files
            or fname in official_maps["by_sprite"]
        )
        # Strict inclusion: button-like name, KEEP_JP button frame, button_bases, OR btn-node ref with button/icon context
        if (
            BUTTON_NAME_RE.search(fname)
            or fname in KEEP_JP
            or fname in base_hints
            or fname in KNOWN_JP_UNPATCHED_CANDIDATES
            or (has_btn_layout_node and in_ko_text_sources)
        ):
            candidates[fname] = {
                "name": fname,
                "jp_img": fdata["image"],
                "placements": fdata["placements"],
                "source": fdata["placements"][0]["source"],
                "is_world_or_campaign": False,
                "is_layout_only": False,
            }

    # 2. Standalone PNGs in common.cpk / resources.cpk matching button/banner names or btn layout nodes
    for spath, entries in sorted(standalone_data.items()):
        for e in entries:
            bname = e["basename"]
            if EXCLUDE_NON_BUTTON_RE.match(bname):
                continue
            has_btn_node = any(
                LAYOUT_BTN_NODE_RE.search(r["node"]) for r in all_layout_refs_by_basename.get(bname, [])
            )
            if BUTTON_NAME_RE.search(bname) or bname in KNOWN_JP_UNPATCHED_CANDIDATES or (
                has_btn_node and re.search(r"(btn|button|tab|menu|footer|banner|announce|close)", bname, re.I)
            ):
                if bname not in candidates:
                    candidates[bname] = {
                        "name": bname,
                        "jp_img": e["image"],
                        "placements": [
                            {
                                "source": e["source"],
                                "path": e["path"],
                                "w": e["w"],
                                "h": e["h"],
                                "storage": "standalone_png",
                            }
                        ],
                        "source": e["source"],
                        "is_world_or_campaign": False,
                        "is_layout_only": False,
                    }

    # 3. Downloaded CPKs (world_icon/raw from campaign_ui.cpk and world2.cpk) + campaign_ui overrides
    if WORLD_RAW_DIR.exists():
        for png_path in sorted(WORLD_RAW_DIR.glob("*.png")):
            fname = png_path.name
            img = Image.open(png_path).convert("RGBA")
            src_cpk = world_src_map.get(fname, "campaign_ui_or_world2.cpk")
            candidates[fname] = {
                "name": fname,
                "jp_img": img,
                "placements": [
                    {
                        "source": src_cpk,
                        "path": png_path.relative_to(ROOT).as_posix(),
                        "w": img.width,
                        "h": img.height,
                        "storage": "downloaded_cpk_raw",
                    }
                ],
                "source": src_cpk,
                "is_world_or_campaign": True,
                "is_layout_only": False,
            }

    # Also add campaign_ui manifest overrides (e.g. homeBanner_02_w1..w7.png)
    for fname in sorted(campaign_manifest.keys()):
        if fname in candidates:
            continue
        p = SPRITES_KO_DIR / "campaign_ui" / fname
        if p.exists():
            img = Image.open(p).convert("RGBA")
            candidates[fname] = {
                "name": fname,
                "jp_img": None,
                "placements": [
                    {
                        "source": "campaign_ui.cpk (frida_override)",
                        "path": p.relative_to(ROOT).as_posix(),
                        "w": img.width,
                        "h": img.height,
                        "storage": "frida_override",
                    }
                ],
                "source": "campaign_ui.cpk",
                "is_world_or_campaign": True,
                "is_layout_only": False,
            }

    # 4. Layout-only button-node refs absent from common.cpk / resources.cpk
    for img_ref, refs in sorted(btn_node_refs_by_name.items()):
        bname = Path(img_ref).name
        if bname in candidates or bname in frames_data or bname in standalone_by_basename:
            continue
        if EXCLUDE_NON_BUTTON_RE.match(bname):
            continue
        # Only pull genuine button/tab/footer/banner/menu/close/play/pause layout refs (skip dummy/item/unit icons)
        if not BUTTON_NAME_RE.search(bname) and not re.search(
            r"(pause|play|return|attack|defense|special|summon|change|reset|btn|button|tab|banner|footer)",
            bname,
            re.I,
        ):
            continue
        candidates[bname] = {
            "name": bname,
            "raw_layout_ref": img_ref,
            "jp_img": None,
            "placements": [
                {"source": "layout.cpk", "img_ref": img_ref, "storage": "layout_only_missing_in_apk_cpk"}
            ],
            "source": "layout.cpk",
            "is_world_or_campaign": False,
            "is_layout_only": True,
        }

    # Classify, resolve localization, save PNGs, and build records
    records: list[dict] = []
    for fname in sorted(candidates.keys()):
        item = candidates[fname]
        ocr_entry = ocr_map.get(fname)
        lentry = labels_manifest.get(fname)
        has_text_signal = bool(
            (ocr_entry and JA_CHAR_RE.search(str(ocr_entry.get("ja", ""))))
            or (lentry and not is_en_temp_entry(lentry) and lentry.get("translation"))
            or (lentry and str(lentry.get("translation", "")).startswith("EN<-"))
            or fname in custom_files
            or fname in KNOWN_JP_UNPATCHED_CANDIDATES
            or re.search(
                r"(?:_label_|txtlabel|^button_(?:item|limit|eg|hiddenskill|ability|braveability|latentability|mini_bs)|"
                r"^extrabutton_|^extralongbutton_|^middlebutton_|^minibutton_|^exlargebutton_label_|^largebutton_label_|"
                r"^titlebutton_|^eg_button_|^cre_button_|^offline_btn_braveshift)",
                fname,
                re.I,
            )
        )

        category = classify_category(
            fname,
            is_world_or_campaign=item["is_world_or_campaign"],
            is_layout_only=item["is_layout_only"],
            has_text_signal=has_text_signal,
            base_hints=base_hints,
        )

        loc = resolve_localization(
            fname,
            item["jp_img"],
            item["placements"],
            category,
            manifests,
            ocr_entry,
            is_world_cpk=item["is_world_or_campaign"],
        )

        safe_png_name = fname.replace("/", "__")
        jp_out = JP_ORIG_DIR / category / safe_png_name
        cur_out = CURRENT_DIR / category / safe_png_name
        jp_path_rel = None
        cur_path_rel = None

        if item["jp_img"] is not None:
            item["jp_img"].save(jp_out, optimize=True)
            jp_path_rel = jp_out.relative_to(ROOT).as_posix()

        if loc["current_img"] is not None:
            loc["current_img"].save(cur_out, optimize=True)
            cur_path_rel = cur_out.relative_to(ROOT).as_posix()

        w = (
            item["jp_img"].width
            if item["jp_img"] is not None
            else (loc["current_img"].width if loc["current_img"] is not None else None)
        )
        h = (
            item["jp_img"].height
            if item["jp_img"] is not None
            else (loc["current_img"].height if loc["current_img"] is not None else None)
        )

        l_refs = all_layout_refs_by_basename.get(fname, [])
        records.append(
            {
                "name": fname,
                "category": category,
                "source": item["source"],
                "w": w,
                "h": h,
                "status": loc["status"],
                "sub_origin": loc["sub_origin"],
                "applied_patch": loc["applied_patch"],
                "patch_file": loc["patch_file"],
                "resized_on_patch": loc["resized_on_patch"],
                "keep_jp": loc["keep_jp"],
                "in_generated_manifest": loc["in_generated_manifest"],
                "ocr_ja": ocr_entry.get("ja") if ocr_entry else None,
                "ocr_ko_hint": ocr_entry.get("ko") if ocr_entry else None,
                "ko_translation": lentry.get("translation") if lentry else None,
                "jp_orig_path": jp_path_rel,
                "current_path": cur_path_rel,
                "placements": item["placements"],
                "layout_ref_count": len(l_refs),
                "layout_refs_sample": l_refs[:10],
            }
        )

    by_name = {r["name"]: r for r in records}
    mismatch_report = analyze_state_pairs(records)

    # Render contact sheets
    jp_remaining_apk = [
        r for r in records if r["status"] == "JP_REMAINING" and r["source"] in ("common.cpk", "resources.cpk")
    ]
    sheet_paths = {}
    sheet_paths["01_jp_remaining_buttons"] = render_comparison_sheet(
        jp_remaining_apk,
        "01. JP Remaining Button Sprites (common.cpk / resources.cpk)",
        f"Unpatched JP text / candidate buttons ({len(jp_remaining_apk)} total)",
        "01_jp_remaining_buttons.png",
        max_per_page=88,
    )

    sheet_paths["02_state_pair_mismatches"] = render_mismatch_sheet(
        mismatch_report["raw_status_mismatches"],
        by_name,
        "02_state_pair_mismatches.png",
        max_groups_per_page=18,
    )

    # Representative KO sample across all KO sub-origins
    ko_records = [r for r in records if r["status"].startswith("KO_")]
    ko_sample: list[dict] = []
    seen_so: dict[str, int] = Counter()
    # prioritize diversity of sub_origin & category
    for target_so in (
        "campaign_override",
        "gmarket_footer",
        "custom",
        "image_gen",
        "unit_review",
        "official_relocated",
        "official_direct",
        "rendered",
    ):
        for r in ko_records:
            if r["sub_origin"] == target_so and seen_so[target_so] < 10:
                ko_sample.append(r)
                seen_so[target_so] += 1
    sheet_paths["03_ko_translated_sample"] = render_comparison_sheet(
        ko_sample[:80],
        "03. KO Translated Button Sprites (Sample across origins)",
        f"KO_LABELS={sum(r['status']=='KO_LABELS' for r in records)}, KO_OFFICIAL={sum(r['status']=='KO_OFFICIAL' for r in records)}, KO_CUSTOM={sum(r['status']=='KO_CUSTOM' for r in records)}, KO_OVERRIDE={sum(r['status']=='KO_OVERRIDE' for r in records)}",
        "03_ko_translated_sample.png",
        max_per_page=80,
    )

    en_temp_records = [r for r in records if r["status"] == "EN_TEMP"]
    # Pick diverse prefixes for EN_TEMP sample (max 80)
    en_sample: list[dict] = []
    prefix_counts: dict[str, int] = Counter()
    for r in en_temp_records:
        pfx = r["name"].split("_")[0]
        if prefix_counts[pfx] < 3:
            en_sample.append(r)
            prefix_counts[pfx] += 1
        if len(en_sample) >= 80:
            break
    if len(en_sample) < 80:
        for r in en_temp_records:
            if r not in en_sample:
                en_sample.append(r)
            if len(en_sample) >= 80:
                break
    sheet_paths["04_en_temp_buttons_sample"] = render_comparison_sheet(
        en_sample,
        "04. EN Temporary Replacement Buttons (Sample)",
        f"Showing {len(en_sample)} of {len(en_temp_records)} EN_TEMP button sprites (EN memorial v208 fallback)",
        "04_en_temp_buttons_sample.png",
        max_per_page=80,
    )

    base_records = [r for r in records if r["category"] == "E_base_or_symbol_btn"]
    keep_jp_first = [r for r in base_records if r["keep_jp"]] + [r for r in base_records if not r["keep_jp"]]
    sheet_paths["05_button_bases_and_frames"] = render_comparison_sheet(
        keep_jp_first[:80],
        "05. Button Bases, 9-Slice Frames & KEEP_JP (Sample)",
        f"Showing {min(80, len(base_records))} of {len(base_records)} Category E blank bases/frames/symbols",
        "05_button_bases_and_frames.png",
        max_per_page=80,
    )

    world_records = [
        r for r in records if "world2.cpk" in r["source"] or "campaign_ui" in r["source"]
    ]
    sheet_paths["06_downloaded_cpk_world_buttons"] = render_comparison_sheet(
        world_records,
        "06. Downloaded CPK World/Campaign Buttons & Frida Overrides",
        f"world2.cpk + campaign_ui.cpk ({len(world_records)} items including homeBanner_02_w* runtime overrides)",
        "06_downloaded_cpk_world_buttons.png",
        max_per_page=80,
    )

    # Cross-tabulate counts
    cat_counts = Counter(r["category"] for r in records)
    status_counts = Counter(r["status"] for r in records)
    sub_origin_counts = Counter(r["sub_origin"] for r in records)
    source_counts = Counter(r["source"] for r in records)

    cat_status_matrix: dict[str, dict[str, int]] = {}
    for cat in CATEGORIES:
        cat_status_matrix[cat] = dict(
            Counter(r["status"] for r in records if r["category"] == cat)
        )

    summary = {
        "total_extracted_records": len(records),
        "unique_atlas_frames_common_resources": len(frames_data),
        "standalone_pngs_common_resources": sum(len(v) for v in standalone_data.values()),
        "layout_btn_node_unique_refs": len(btn_node_refs_by_name),
        "category_counts": {k: cat_counts.get(k, 0) for k in CATEGORIES},
        "status_counts": dict(status_counts),
        "sub_origin_counts": dict(sub_origin_counts),
        "source_counts": dict(source_counts),
        "category_by_status": cat_status_matrix,
        "jp_remaining_apk_list": [
            {
                "name": r["name"],
                "category": r["category"],
                "source": r["source"],
                "sub_origin": r["sub_origin"],
                "ocr_ja": r["ocr_ja"],
                "w": r["w"],
                "h": r["h"],
                "layout_ref_count": r["layout_ref_count"],
            }
            for r in jp_remaining_apk
        ],
        "state_pair_mismatches_summary": {
            "total_pair_groups": mismatch_report["total_pair_groups"],
            "raw_status_mismatch_count": len(mismatch_report["raw_status_mismatches"]),
            "cross_language_mismatch_count": len(mismatch_report["cross_language_mismatches"]),
            "cross_language_mismatches": mismatch_report["cross_language_mismatches"],
            "raw_status_mismatches": mismatch_report["raw_status_mismatches"],
        },
        "sheets": sheet_paths,
    }

    (OUT_DIR / "catalog.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (OUT_DIR / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (OUT_DIR / "gallery.html").write_text(
        build_gallery_html(summary, records, mismatch_report), encoding="utf-8"
    )

    print(f"Total button-like records: {len(records)}")
    print("Categories:", json.dumps(summary["category_counts"], ensure_ascii=False))
    print("Statuses:", json.dumps(summary["status_counts"], ensure_ascii=False))
    print("Sources:", json.dumps(summary["source_counts"], ensure_ascii=False))
    print(
        "State-pair mismatches:",
        summary["state_pair_mismatches_summary"]["cross_language_mismatch_count"],
        "cross-lang /",
        summary["state_pair_mismatches_summary"]["raw_status_mismatch_count"],
        "raw",
    )
    print("Sheets:", json.dumps(sheet_paths, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
