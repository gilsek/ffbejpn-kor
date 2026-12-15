
from __future__ import annotations

import collections
import copy
import json
import re
import struct
from pathlib import Path

TICKET_BOUND_BANNER_IDS = frozenset({
    "99210005",
    "99210007",
    "99210008",
    "99210009",
    "99210010",
    "99210012",
    "99210013",
    "99211003",
    "99211010",
    "99920006",
    "99920024",
    "99920030",
    "99920037",
})

BANNER_ALL = "99200000"
BANNER_FP = "99100014"
NATIVE_CPK_BANNERS = {
    BANNER_FP: ("gacha_top_banner_normal_1.png", "gacha_banner_normal.png"),
    BANNER_ALL: ("gacha_top_banner_rare2_1.png", "gacha_20170515_banner_rare.png"),
}

DEVICE_SEASON_ART_REL = "exvius/data/static/client/files/ko/season_art"

FFBE_BANNER_SPECS = [
    ("99100001", "1st 시즌 - 라피스 편"),
    ("99100002", "2nd 시즌 I - 팔라디아 전반"),
    ("99100015", "2nd 시즌 II - 팔라디아 후반"),
    ("99100003", "3rd 시즌 - 할로우 편"),
    ("99100004", "4th 시즌 - 리보니아 편"),
    ("99100005", "5th 시즌 - 카오스 편"),
    ("99100006", "주년 스토리 I - 재림의 제전"),
    ("99100007", "주년 스토리 II - 망국의 역습"),
    ("99100008", "마장의 계보"),
    ("99100009", "환수·십이무구"),
    ("99100010", "수영복·여름 스페셜"),
    ("99100011", "할로윈·겨울 스페셜"),
    ("99100016", "봄·설날·발렌타인 스페셜"),
    ("99100012", "오리지널 I - 왕국의 기사"),
    ("99100013", "오리지널 II - 이계의 강자"),
    ("99100017", "GL 오리지널 I - 프리커서 & 팬페스타"),
    ("99100018", "GL 오리지널 II - 이계의 결전"),
    ("99100014", "우정 포인트 소환"),
]

COLLAB_CONSOLIDATION = [
    ("99920027", "FF 외전 콜라보 컬렉션", ["99920027", "99911011", "99920004", "99920021"]),
    ("99920029", "드래곤 퀘스트 XI S", ["99920029"]),
    ("99920006", "드래곤 퀘스트 몬스터즈 슈퍼 라이트", ["99920006"]),
    ("99920037", "드래곤 퀘스트 다이의 대모험", ["99920037"]),
    ("99920039", "드래곤 퀘스트 열전 로토의 문장", ["99920039"]),
    ("99920012", "성검전설 시리즈", ["99920011", "99920005", "99920012", "99920035", "99920049"]),
    ("99920008", "사가 시리즈", ["99920043", "99920044", "99920008", "99920045", "99920046", "99920002"]),
    ("99920033", "킹덤 하츠 시리즈", ["99920028", "99920033", "99920034"]),
    ("99920013", "브레이블리 시리즈", ["99920013", "99920015", "99920014"]),
    ("99920010", "니어: 오토마타", ["99920010"]),
    ("99920030", "시노앨리스", ["99920030"]),
    ("99920024", "제노기어스", ["99920024"]),
    ("99920022", "발키리 프로파일", ["99920022"]),
    ("99920048", "스타 오션 시리즈", ["99920048"]),
    ("99920038", "스퀘어에닉스 명작 RPG", ["99920038", "99920025", "99920036", "99920042", "99920001"]),
    ("99920032", "강철의 연금술사", ["99920032"]),
    ("99920051", "구루구루 & 파푸와군", ["99920051", "99920050"]),
    ("99920007", "몬스터 헌터 익스플로어", ["99920007"]),
    ("99920003", "브레이브 프론티어", ["99920003"]),
    ("99920023", "액션·어드벤처 콜라보", ["99920023"]),
    ("99920009", "아티스트 스페셜", ["99920009", "99920031"]),
]

JP_UNIT_MOVES = {
    "100043007": "99100009",
    "100043107": "99100009",
    "100043207": "99100009",
    "100043307": "99100009",
    "100043407": "99100009",
    "100043507": "99100009",
    "100043607": "99100009",
    "100043707": "99100009",
    "100026705": "99100010",
    "100021905": "99100016",
    "100024305": "99100016",
    "100022005": "99100016",
    "100022017": "99100016",
    "100042307": "99100016",
    "100039307": "99100016",
    "100039407": "99100016",
    "100039507": "99100016",
    "100039607": "99100016",
    "100024105": "99100016",
    "100024205": "99100016",
    "100029205": "99100016",
    "100030505": "99100016",
    "100030605": "99100016",
    "401011707": "99100016",
    "100014405": "99100017",
    "401012807": "99100017",
    "401013207": "99100017",
    "401013307": "99100017",
    "401013407": "99100017",
    "401008507": "99100018",
    "401008607": "99100018",
    "401008707": "99100018",
    "401011607": "99100018",
    "401012607": "99100018",
    "401014307": "99100018",
    "401014607": "99100018",
    "100028105": "99100018",
    "100028905": "99100018",
    "100046507": "99100001",
    "100046907": "99100002",
    "401014207": "99100015",
    "100047007": "99100003",
    "100045907": "99100009",
    "100043907": "99100012",
    "100040007": "99100013",
    "100040507": "99100013",
}

GL_TITLE_BANNER = {
    "10004": "99210004",
    "10012": "99210012",
    "11010": "99211010",
    "20003": "99920003",
    "20010": "99920010",
    "20012": "99920012",
    "20018": "99920048",
    "20032": "99920032",
    "20021": "99920027",
    "90002": "99920027",
    "20042": "99920038",
    "90010": "99920038",
    "20023": "99920023",
    "90003": "99920023",
    "90008": "99920023",
    "90004": "99920023",
    "90007": "99920023",
    "90005": "99920023",
    "20009": "99920009",
    "90001": "99920009",
    "20031": "99920009",
    "90006": "99920009",
    "90009": "99920009",
}

GL_FFBE_PREFIX_BANNER = {
    "4010166": "99100001",
    "4010206": "99100001",
    "4010035": "99100001",
    "4010033": "99100001",
    "4010076": "99100015",
    "4010156": "99100015",
    "4010157": "99100008",
    "4010053": "99100010",
    "4010054": "99100010",
    "4010055": "99100010",
    "4010056": "99100010",
    "4010135": "99100010",
    "3020007": "99100011",
    "3020008": "99100011",
    "4010002": "99100011",
    "4010003": "99100011",
    "4010004": "99100011",
    "4010005": "99100011",
    "4010020": "99100011",
    "4010021": "99100011",
    "4010022": "99100011",
    "4010026": "99100011",
    "4010027": "99100011",
    "4010028": "99100011",
    "4010057": "99100011",
    "4010059": "99100011",
    "4010060": "99100011",
    "4010061": "99100011",
    "4010062": "99100011",
    "4010072": "99100011",
    "4010083": "99100011",
    "4010101": "99100011",
    "4010102": "99100011",
    "4010122": "99100011",
    "4010125": "99100011",
    "4010137": "99100011",
    "4010140": "99100011",
    "4010202": "99100011",
    "3020009": "99100016",
    "3020010": "99100016",
    "3020011": "99100016",
    "3020012": "99100016",
    "4010037": "99100016",
    "4010038": "99100016",
    "4010039": "99100016",
    "4010066": "99100016",
    "4010067": "99100016",
    "4010088": "99100016",
    "4010089": "99100016",
    "4010090": "99100016",
    "4010112": "99100016",
    "4010127": "99100016",
    "4010141": "99100016",
    "4010155": "99100016",
    "4010160": "99100016",
    "4010203": "99100016",
    "3020013": "99100017",
    "3020014": "99100017",
    "3020015": "99100017",
    "3020016": "99100017",
    "4010006": "99100017",
    "4010007": "99100017",
    "4010008": "99100017",
    "4010009": "99100017",
    "4010010": "99100017",
    "4010017": "99100017",
    "4010018": "99100017",
    "4010034": "99100017",
    "4010044": "99100017",
    "4010045": "99100017",
    "4010046": "99100017",
    "4010047": "99100017",
    "4010048": "99100017",
    "4010064": "99100017",
    "4010068": "99100017",
    "4010069": "99100017",
    "4010071": "99100017",
    "4010077": "99100017",
    "4010079": "99100017",
    "4010080": "99100017",
    "4010081": "99100017",
    "4010082": "99100017",
    "4010104": "99100017",
    "4010105": "99100017",
    "4010106": "99100017",
    "4010107": "99100017",
    "4010108": "99100017",
    "4010109": "99100017",
    "4010129": "99100017",
    "4010130": "99100017",
    "4010136": "99100017",
    "4010150": "99100017",
    "4010152": "99100017",
    "4010158": "99100017",
    "4010161": "99100017",
    "4010163": "99100017",
    "4010167": "99100017",
    "4010070": "99100018",
    "4010084": "99100018",
    "4010098": "99100018",
    "4010099": "99100018",
    "4010100": "99100018",
    "4010113": "99100018",
    "4010119": "99100018",
    "4010121": "99100018",
    "4010123": "99100018",
    "4010131": "99100018",
    "4010148": "99100018",
    "4010149": "99100018",
    "4010151": "99100018",
    "4010159": "99100018",
    "4010162": "99100018",
    "4010164": "99100018",
    "4010165": "99100018",
    "4010201": "99100018",
    "4010204": "99100018",
    "4010205": "99100018",
    "4010207": "99100018",
    # Track B CoW GL originals: mirror the JP counterpart's restructured banner.
    "4010208": "99100018",
    "4010209": "99100016",
    "4010210": "99100017",
    "4010211": "99100017",
    "4010212": "99100017",
    "4010213": "99100017",
    "4010214": "99100013",
}

NEW_BANNER_STANDINS = {
    "99100015": (
        "gacha_20250901_SP_pickup_11ren_top.png",
        "gacha_20250901_SP_pickup.png",
    ),
    "99100016": (
        "gacha_20250901_allNV_11ren_top.png",
        "gacha_20250901_SP_pickup_11ren_01.png",
    ),
    "99100017": (
        "gacha_20250916_allNV_BS_NVplus_11ren_top.png",
        "gacha_20250901_free.png",
    ),
    "99100018": (
        "gacha_20250916_coin_top.png",
        "gacha_20250916_reprintevent_NVticket.png",
    ),
}
STANDIN_DETAIL_OVERRIDE = {
    "99210009": "gacha_20250916_reprintevent_ticket.png",
}

_DISCORD_GACHA_SUB = (
    "discord/_r_FFBraveExvius - FFBE-Japan - data_assets_dump [705109657517031591].json_Files/gacha"
)
_DISCORD_HASH_RE = re.compile(r"-[0-9a-fA-F]{16}(?=\.png$)")
_EMPTY_EXIF = b"MM\x00*\x00\x00\x00\x08\x00\x00\x00\x00\x00\x00"

COMMON_RARITIES = (3, 4)
ORIG_LOW_BANNER_IDS = ("99100012", "99100013")
PURE_SELF_FFBE_IDS = frozenset({"99100001", "99100002", "99100015", "99100012", "99100013"})
PARENT_LOW_BANNER_MAP = {
    "99211012": "99210007",
    "99211004": "99210010",
}
SELF_TIERS = {"low": 0.55, "mid": 0.30, "high": 0.15}
FRIEND_RARITY_WEIGHTS = {1: 0.50, 2: 0.50}
FILLER_BANNER_TIERS = {
    ("high", "low", "mid"): {"low": 0.25, "mid": 0.30, "high": 0.15},
    ("high", "mid"): {"mid": 0.30, "high": 0.15},
    ("low", "mid"): {"low": 0.30, "mid": 0.35},
    ("high", "low"): {"low": 0.25, "high": 0.25},
    ("high",): {"high": 0.30},
    ("mid",): {"mid": 0.35},
    ("low",): {"low": 0.40},
}

PREVIEW_PINS = {
    "99100001": ["100046507", "401016607", "401020607", "100015805", "100000315", "100005905", "401003505"],
    "99100002": ["100046907", "100031607", "100031907", "100034307", "100010005", "100011705", "100011805"],
    "99100015": ["401014507", "401014207", "401015607", "100034407", "401007605", "100023205", "100023005", "100020005"],
    "99100003": ["100047007", "100025705", "100031507"],
    "99100004": ["100035907", "100045007", "100045107"],
    "99100005": ["100046607", "100047707", "100047507"],
    "99100006": ["100037807", "100038607", "100037907"],
    "99100007": ["100045207", "100046107", "100046007"],
    "99100008": ["100041207", "401015707", "100040607", "100041007", "100040707", "100040807"],
    "99100009": ["100045907", "100043007", "100043107", "100043207", "100043307", "100041507", "100042107"],
    "99100010": ["100035507", "401013507", "100040407", "100031707", "100037107", "100037207", "401005305", "401005405"],
    "99100011": [
        "401010107", "401013707", "401014007", "401010207",
        "401012207", "100039107", "401012507", "100039207",
        "401002005", "100033605", "401000205", "401000305",
    ],
    "99100016": [
        "100039407", "100039307", "401015507", "401011707",
        "401016007", "401014107", "100042307", "401011207",
        "100039507", "401012707", "100039607",
    ],
    "99100012": ["100043907", "100038507", "100038407", "100037707"],
    "99100013": ["401014407", "100040007", "100040507"],
    "99100017": [
        "401012807", "401016707", "401016107", "401013307",
        "401013007", "401012907", "401013607", "401016307",
        "401015807", "401015007", "401015207", "401013207",
    ],
    "99100018": [
        "401014307", "401014807", "401016407", "401016507",
        "401016207", "401014907", "401009907", "401010007",
        "401013107",
    ],
    "99210001": ["201000607", "201000807", "201000707"],
    "99210002": ["202002607", "202002707", "202002807"],
    "99210003": ["203004407", "203004207", "203004607"],
    "99210004": ["204003107", "204003507", "204003607", "204003707", "204003807"],
    "99210005": ["205001607", "205001005", "205002307", "205002407"],
    "99210006": ["206003607", "206003707", "206003807"],
    "99210007": ["207003407", "207003907", "207003807", "207004107", "207003607"],
    "99211012": ["207002807", "207002607", "207003307", "207002707"],
    "99210008": ["208002207", "208003007", "208002907", "208003107", "208003207"],
    "99210009": ["209003207", "209003807", "209003907", "209004007", "209004107"],
    "99210010": ["210003207", "210002907", "210003507", "210003407"],
    "99211004": ["249000407", "249000507", "249000607"],
    "99210011": ["211001607", "211001707", "211001507"],
    "99210012": ["212002707", "212003007", "212003107", "212002907"],
    "99210013": ["213002007", "213002107", "213002207", "213001607"],
    "99210014": ["214000605", "214000707", "214000105"],
    "99210015": ["215003707", "215003907", "215003807"],
    "99210016": ["216000107", "216000207", "216000307", "216000407"],
    "99211002": ["253001807", "253001907", "253002007"],
    "99211003": ["254002507", "254002307", "254002707"],
    "99211010": ["339001307", "339001207", "339001107", "339000907", "339001007", "401011407"],
    "99920027": ["257000205", "251000105", "255000304", "307000105", "401002905", "257000305"],
    "99920029": ["337000105", "337000205", "337000305", "337000405"],
    "99920006": ["306001407", "306001507", "306001005", "306000905", "306000105"],
    "99920037": ["344001107", "344000107", "344001307", "344000307", "344000807", "344000507", "344000707"],
    "99920039": ["346000507", "346000907", "346000807"],
    "99920012": ["304000607", "304000707", "352000107", "352000207", "401012407", "342000307", "312001007"],
    "99920008": ["348000107", "349000107", "309000507", "350000107", "351000107"],
    "99920033": ["340000107", "340000207", "340000307"],
    "99920013": ["313000205", "313000105", "313000404", "313000305"],
    "99920010": ["401013807", "401013907", "310000105", "310000505", "401001205"],
    "99920030": ["336000117", "336000217"],
    "99920024": ["331001007", "331001907", "331002007", "331001807", "331001307"],
    "99920022": ["330000105", "330000205", "330000305", "330000805", "330000605"],
    "99920048": ["317000207", "317000307", "317000407"],
    "99920038": ["345000107", "401015307", "334000205", "334000105", "343000107", "347000107", "345000207", "345000307"],
    "99920032": ["338001007", "338000607", "338001107", "338001207"],
    "99920051": ["354000107", "354000207", "353000107", "353000207"],
    "99920007": ["100000115", "100000414", "100000324", "100000513", "100000215"],
    "99920003": ["302000405", "302000605", "302000505"],
    "99920023": ["401012007", "401004905", "401004005", "332000105", "401003605", "401005005"],
    "99920009": ["401000104", "401006305", "401014707", "401002405", "401015407", "401007405", "401007305", "401007505"],
}

MAX_PREVIEW_UNITS = 12


def _find_main_repo() -> Path:
    root = Path(__file__).resolve().parents[1]
    dotgit = root / ".git"
    if dotgit.is_file():
        try:
            txt = dotgit.read_text(encoding="utf-8").strip()
            if txt.startswith("gitdir:"):
                gdir = Path(txt.split(":", 1)[1].strip())
                if not gdir.is_absolute():
                    gdir = (root / gdir).resolve()
                if gdir.parent.name == "worktrees" and gdir.parent.parent.name == ".git":
                    return gdir.parents[2]
        except OSError:
            pass
    return root


def _find_inputs_dir() -> Path | None:
    root = Path(__file__).resolve().parents[1]
    cand = root / "inputs"
    if cand.is_dir():
        return cand
    alt = _find_main_repo() / "inputs"
    return alt if alt.is_dir() else None


def _discord_gacha_verified_dims(jp_gacha_art: dict) -> dict[str, tuple[int, int, int]]:
    inputs = _find_inputs_dir()
    if not inputs:
        return {}
    gdir = inputs / _DISCORD_GACHA_SUB
    if not gdir.is_dir():
        return {}
    by_norm: dict[str, list[tuple[int, Path]]] = collections.defaultdict(list)
    for p in gdir.glob("*.png"):
        try:
            fsz = p.stat().st_size
        except OSError:
            continue
        by_norm[_DISCORD_HASH_RE.sub("", p.name)].append((fsz, p))

    def _png_wh(path: Path) -> tuple[int, int] | None:
        try:
            head = path.read_bytes()[:24]
        except OSError:
            return None
        if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
            return None
        w, h = struct.unpack(">II", head[16:24])
        return (w, h) if w > 0 and h > 0 else None

    def _empty_exif_len(path: Path) -> int:
        try:
            data = path.read_bytes()
        except OSError:
            return 0
        pos, total = 8, 0
        while pos + 8 <= len(data):
            ln, ctype = struct.unpack(">I4s", data[pos : pos + 8])
            if ctype == b"eXIf" and data[pos + 8 : pos + 8 + ln] == _EMPTY_EXIF:
                total += 12 + ln
            pos += 12 + ln
        return total

    verified: dict[str, tuple[int, int, int]] = {}
    for key, info in jp_gacha_art.items():
        sz = int(info.get("size") or 0)
        cands = by_norm.get(key)
        if not sz or not cands:
            continue
        for fsz, p in cands:
            if fsz == sz:
                wh = _png_wh(p)
                if wh:
                    verified[key] = (0, wh[0], wh[1])
                    break
        if key in verified:
            continue
        for fsz, p in cands:
            if fsz > sz and fsz - _empty_exif_len(p) == sz:
                wh = _png_wh(p)
                if wh:
                    verified[key] = (1, wh[0], wh[1])
                    break
    return verified


def tier(r: int) -> str:
    return "low" if r <= 4 else "mid" if r <= 6 else "high"


def classify_gl_banner(prefix: str, title: str, name: str = "") -> str:
    if title in GL_TITLE_BANNER:
        return GL_TITLE_BANNER[title]
    if prefix in GL_FFBE_PREFIX_BANNER:
        return GL_FFBE_PREFIX_BANNER[prefix]
    raise KeyError(f"Unclassified GL unit: prefix={prefix!r} title={title!r} name={name!r}")


def _make_template_banner(template: dict, bid: str, name: str, tab_group: str) -> dict:
    b = copy.deepcopy(template)
    b["id"] = bid
    b["detail_id"] = bid
    b["name"] = name
    b["season"] = tab_group
    b["tab_group"] = tab_group
    b["banner_pool"] = []
    b["pool"] = []
    b["preview_units"] = []
    return b


def _compute_weighted_pool(
    banner: dict,
    orig_low: dict[str, int],
    parent_low_pools: dict[str, dict[str, int]],
) -> tuple[list[dict], str, dict[str, float]]:
    by_tier: dict[str, list[dict]] = collections.defaultdict(list)
    for p in banner["banner_pool"]:
        by_tier[tier(int(p["rarity"]))].append(p)

    bid = str(banner["id"])
    tg = banner.get("tab_group") or banner.get("season")
    is_friend = bid == BANNER_FP or str(banner.get("type")) == "friend"
    is_pure_self = (
        (tg == "ffbe" and bid in PURE_SELF_FFBE_IDS)
        or (tg == "ff_series" and "low" in by_tier)
    )

    rates: dict[str, float] = collections.defaultdict(float)
    rarity: dict[str, int] = {}

    if is_friend:
        by_rar: dict[int, list[dict]] = collections.defaultdict(list)
        for p in banner["banner_pool"]:
            by_rar[int(p["rarity"])].append(p)
        total_w = sum(FRIEND_RARITY_WEIGHTS[r] for r in by_rar)
        assert total_w > 0, (bid, "empty friend rarities")
        for r, items in by_rar.items():
            share = FRIEND_RARITY_WEIGHTS[r] / total_w
            for p in items:
                uid = str(p["unit_id"])
                rates[uid] += share / len(items)
                rarity[uid] = int(p["rarity"])
        mode = "friend"
    elif is_pure_self:
        total_w = sum(SELF_TIERS[t] for t in by_tier)
        assert total_w > 0, (bid, "empty pure self tiers")
        for t, items in by_tier.items():
            share = SELF_TIERS[t] / total_w
            for p in items:
                uid = str(p["unit_id"])
                rates[uid] += share / len(items)
                rarity[uid] = int(p["rarity"])
        mode = "self"
    else:
        tkey = tuple(sorted(by_tier))
        assert tkey in FILLER_BANNER_TIERS, (bid, banner.get("name"), f"unexpected tier set {tkey}")
        tier_w = FILLER_BANNER_TIERS[tkey]
        for t, items in by_tier.items():
            share = tier_w[t] / len(items)
            for p in items:
                uid = str(p["unit_id"])
                rates[uid] += share
                rarity[uid] = int(p["rarity"])
        filler = parent_low_pools.get(bid, orig_low)
        filler_share = 1.0 - sum(tier_w.values())
        assert filler_share > 0 and filler, (bid, filler_share, len(filler))
        for uid, r in filler.items():
            rates[uid] += filler_share / len(filler)
            rarity[uid] = r
        mode = "parent" if bid in parent_low_pools else "orig_low"

    pool = sorted(
        ({"unit_id": u, "rarity": rarity[u], "rate": rates[u]} for u in rates),
        key=lambda e: (-e["rarity"], e["unit_id"]),
    )
    total_rate = sum(e["rate"] for e in pool)
    assert abs(total_rate - 1.0) < 1e-9, (bid, total_rate)

    buckets = {"low": 0.0, "mid": 0.0, "high": 0.0}
    for e in pool:
        buckets[tier(int(e["rarity"]))] += e["rate"]
    buckets = {k: round(v, 6) for k, v in buckets.items()}
    return pool, mode, buckets


def _normalize_banner_pool_rates(bp: list[dict]) -> list[dict]:
    if not bp:
        return []
    by_tier: dict[str, list[dict]] = collections.defaultdict(list)
    for p in bp:
        by_tier[tier(int(p["rarity"]))].append(p)
    w_map = {"low": 0.40, "mid": 0.30, "high": 0.30}
    total_w = sum(w_map[t] for t in by_tier)
    out = []
    for t, items in by_tier.items():
        per = (w_map[t] / total_w) / len(items)
        for p in items:
            out.append({"unit_id": str(p["unit_id"]), "rarity": int(p["rarity"]), "rate": per})
    out.sort(key=lambda e: (-e["rarity"], e["unit_id"]))
    return out


def _interleave_by_origin(uids: list[str], gl_uids: set[str]) -> list[str]:
    jp = [u for u in uids if u not in gl_uids]
    gl = [u for u in uids if u in gl_uids]
    if not jp or not gl:
        return uids
    out: list[str] = []
    i = j = 0
    while i < len(jp) or j < len(gl):
        if i < len(jp):
            out.append(jp[i])
            i += 1
        if j < len(gl):
            out.append(gl[j])
            j += 1
    return out


def _compute_preview_units(
    bid: str,
    bp: list[dict],
    nvplus_fams: set[str],
    nva_uids: set[str],
    gl_uids: set[str],
    mst_by_uid: dict[str, dict],
) -> list[str]:
    if bid in (BANNER_FP, BANNER_ALL):
        return []
    bp_by_id = {str(p["unit_id"]): int(p["rarity"]) for p in bp}
    if not bp_by_id:
        return []

    chosen: list[str] = []
    seen: set[str] = set()
    seen_fams: set[str] = set()

    def add_list(cands: list[str]) -> None:
        for u in cands:
            if len(chosen) >= MAX_PREVIEW_UNITS:
                return
            fam = str(mst_by_uid.get(u, {}).get("woghJa61") or u)
            if u in bp_by_id and u not in seen and fam not in seen_fams:
                seen.add(u)
                seen_fams.add(fam)
                chosen.append(u)

    add_list(PREVIEW_PINS.get(bid, []))

    nvplus_base = sorted(
        (u for u, r in bp_by_id.items() if r == 7 and u not in nva_uids and u in nvplus_fams and u not in seen),
        key=lambda u: int(u),
        reverse=True,
    )
    pure_base_nv = sorted(
        (u for u, r in bp_by_id.items() if r == 7 and u not in nva_uids and u not in nvplus_fams and u not in seen),
        key=lambda u: int(u),
        reverse=True,
    )
    nvas = sorted(
        (u for u, r in bp_by_id.items() if r == 7 and u in nva_uids and u not in seen),
        key=lambda u: int(u),
        reverse=True,
    )
    five_stars = sorted(
        (u for u, r in bp_by_id.items() if r in (5, 6) and u not in seen),
        key=lambda u: int(u),
        reverse=True,
    )

    add_list(_interleave_by_origin(nvplus_base, gl_uids))
    add_list(_interleave_by_origin(pure_base_nv, gl_uids))
    add_list(_interleave_by_origin(nvas, gl_uids))
    add_list(_interleave_by_origin(five_stars, gl_uids))

    if not chosen:
        fallback = sorted(bp_by_id, key=lambda u: (-bp_by_id[u], -int(u)))
        add_list(fallback)
    return chosen


def restructure_gacha_and_art(
    base_gacha: dict,
    base_banner_art: dict,
    jp_gacha_art: dict,
    merged_units: list[dict],
    ported_unit_rows: list[dict],
    gl_banner_units: dict[str, set[str]],
    unit_names_ko: dict[str, str],
) -> tuple[dict, dict, dict]:
    mst_by_uid = {str(r.get("3HriTp6B")): r for r in merged_units}
    fam_min_rar: dict[str, int] = {}
    nvplus_fams: set[str] = set()
    for uid, r in mst_by_uid.items():
        fam = str(r.get("woghJa61") or uid)
        rar = int(r.get("9fW0TePj") or 0)
        if rar > 0:
            fam_min_rar[fam] = min(fam_min_rar.get(fam, 99), rar)
        if str(r.get("5Mgpv8hJ") or "0") == "2":
            nvplus_fams.add(fam)

    def is_nva(uid: str) -> bool:
        r = mst_by_uid.get(uid)
        if not r:
            return False
        if int(r.get("9fW0TePj") or 0) != 7:
            return False
        fam = str(r.get("woghJa61") or uid)
        return fam != uid or fam_min_rar.get(fam, 7) < 7

    gl_uids = {str(r.get("3HriTp6B")) for r in ported_unit_rows}
    base_banners = base_gacha["banners"]
    assert len(base_banners) == 79, f"expected 79 base banners, got {len(base_banners)}"
    base_by_id = {str(b["id"]): b for b in base_banners}

    new_banners_by_id: dict[str, dict] = {}
    template_ffbe = base_by_id["99100011"]

    for bid, name in FFBE_BANNER_SPECS:
        if bid in base_by_id:
            b = copy.deepcopy(base_by_id[bid])
            b["name"] = name
            b["banner_pool"] = []
            b["pool"] = []
            b["preview_units"] = []
        else:
            b = _make_template_banner(template_ffbe, bid, name, "ffbe")
        new_banners_by_id[bid] = b

    s2_orig = base_by_id["99100002"]["banner_pool"]
    s2_non_nva = [p for p in s2_orig if not is_nva(str(p["unit_id"]))]
    s2_nva_removed = len(s2_orig) - len(s2_non_nva)
    s2_by_rar: dict[int, list[dict]] = collections.defaultdict(list)
    for p in s2_non_nva:
        s2_by_rar[int(p["rarity"])].append(p)
    for rar, items in s2_by_rar.items():
        items.sort(key=lambda p: str(p["unit_id"]))
        split_idx = (len(items) + 1) // 2
        for p in items[:split_idx]:
            new_banners_by_id["99100002"]["banner_pool"].append(
                {"unit_id": str(p["unit_id"]), "rarity": int(p["rarity"])}
            )
        for p in items[split_idx:]:
            new_banners_by_id["99100015"]["banner_pool"].append(
                {"unit_id": str(p["unit_id"]), "rarity": int(p["rarity"])}
            )

    for orig_bid in (
        "99100001", "99100003", "99100004", "99100005", "99100006", "99100007",
        "99100008", "99100009", "99100010", "99100011", "99100012", "99100013", "99100014",
    ):
        for p in base_by_id[orig_bid]["banner_pool"]:
            uid = str(p["unit_id"])
            target_bid = JP_UNIT_MOVES.get(uid, orig_bid)
            new_banners_by_id[target_bid]["banner_pool"].append(
                {"unit_id": uid, "rarity": int(p["rarity"])}
            )

    ff_series_ids: list[str] = []
    for b in base_banners:
        if b.get("tab_group") == "ff_series":
            bid = str(b["id"])
            ff_series_ids.append(bid)
            nb = copy.deepcopy(b)
            nb["banner_pool"] = [
                {"unit_id": str(p["unit_id"]), "rarity": int(p["rarity"])}
                for p in (b.get("banner_pool") or b.get("pool") or [])
            ]
            nb["pool"] = []
            nb["preview_units"] = []
            new_banners_by_id[bid] = nb

    all_src_collabs = {str(b["id"]) for b in base_banners if b.get("tab_group") == "collaborations"}
    covered_collabs: set[str] = set()
    collab_ids: list[str] = []
    for target_bid, name, src_ids in COLLAB_CONSOLIDATION:
        assert target_bid in base_by_id, f"missing base collab banner {target_bid}"
        collab_ids.append(target_bid)
        nb = copy.deepcopy(base_by_id[target_bid])
        nb["name"] = name
        nb["banner_pool"] = []
        nb["pool"] = []
        nb["preview_units"] = []
        seen_c: set[str] = set()
        for sid in src_ids:
            assert sid in base_by_id, f"missing source collab banner {sid}"
            covered_collabs.add(sid)
            for p in base_by_id[sid]["banner_pool"]:
                uid = str(p["unit_id"])
                if uid not in seen_c:
                    seen_c.add(uid)
                    nb["banner_pool"].append({"unit_id": uid, "rarity": int(p["rarity"])})
        new_banners_by_id[target_bid] = nb
    assert covered_collabs == all_src_collabs, (
        f"collab partition mismatch: missing={all_src_collabs - covered_collabs}, "
        f"extra={covered_collabs - all_src_collabs}"
    )

    for bid, uids in gl_banner_units.items():
        if bid == BANNER_ALL:
            continue
        assert bid in new_banners_by_id, f"GL target banner not found: {bid}"
        bp = new_banners_by_id[bid]["banner_pool"]
        have = {str(p["unit_id"]) for p in bp}
        for uid in sorted(uids):
            if uid not in have:
                rar = int(mst_by_uid[uid]["9fW0TePj"])
                bp.append({"unit_id": uid, "rarity": rar})
                have.add(uid)

    ordered_ids = [bid for bid, _ in FFBE_BANNER_SPECS] + ff_series_ids + collab_ids
    assert len(ordered_ids) == 61, f"expected 61 banners, got {len(ordered_ids)}"

    nva_removed_total = s2_nva_removed
    nva_kept_banners: dict[str, list[str]] = {}
    all_nva_uids = {uid for uid in mst_by_uid if is_nva(uid)}

    category_rare_uids: set[str] = set()
    category_rare_fams: dict[str, str] = {}
    for bid in ordered_ids:
        if bid in (BANNER_ALL, BANNER_FP):
            continue
        b = new_banners_by_id[bid]
        bp = b["banner_pool"]
        base_nvs = [p for p in bp if int(p["rarity"]) == 7 and not is_nva(str(p["unit_id"]))]
        nvas = [p for p in bp if is_nva(str(p["unit_id"]))]
        if len(base_nvs) == 0 and len(nvas) > 0:
            nva_kept_banners[bid] = [str(p["unit_id"]) for p in nvas]
            cleaned = bp
        else:
            cleaned = [p for p in bp if not is_nva(str(p["unit_id"]))]
            nva_removed_total += len(bp) - len(cleaned)
        b["banner_pool"] = _normalize_banner_pool_rates(cleaned)

        for p in b["banner_pool"]:
            uid = str(p["unit_id"])
            if is_nva(uid):
                continue
            fam = str(mst_by_uid[uid].get("woghJa61") or uid)
            assert uid not in category_rare_uids, f"Duplicate rare unit {uid} in {bid}"
            assert fam not in category_rare_fams, (
                f"Duplicate family {fam} in {category_rare_fams[fam]} and {bid}"
            )
            category_rare_uids.add(uid)
            category_rare_fams[fam] = bid

    all_bp = [
        {"unit_id": uid, "rarity": int(mst_by_uid[uid]["9fW0TePj"])}
        for uid in sorted(category_rare_uids)
    ]
    new_banners_by_id[BANNER_ALL]["banner_pool"] = _normalize_banner_pool_rates(all_bp)
    new_banners_by_id[BANNER_FP]["banner_pool"] = _normalize_banner_pool_rates(
        new_banners_by_id[BANNER_FP]["banner_pool"]
    )

    orig_low: dict[str, int] = {}
    for oid in ORIG_LOW_BANNER_IDS:
        for p in new_banners_by_id[oid]["banner_pool"]:
            r = int(p["rarity"])
            if r in COMMON_RARITIES:
                orig_low[str(p["unit_id"])] = r
    assert len(orig_low) > 0, "empty orig_low pool"

    parent_low_pools: dict[str, dict[str, int]] = {}
    for child_id, parent_id in PARENT_LOW_BANNER_MAP.items():
        parent_low_pools[child_id] = {
            str(p["unit_id"]): int(p["rarity"])
            for p in new_banners_by_id[parent_id]["banner_pool"]
            if tier(int(p["rarity"])) == "low"
        }
        assert parent_low_pools[child_id], f"empty parent low pool on {parent_id}"

    old_ba_art = base_banner_art.get("art") or {}
    preserved_non_season = {
        k: copy.deepcopy(v)
        for k, v in old_ba_art.items()
        if not (isinstance(v, dict) and str(v.get("path", "")).startswith(f"{DEVICE_SEASON_ART_REL}/"))
    }
    old_season_by_bid: dict[str, dict[str, tuple[str, dict]]] = collections.defaultdict(dict)
    for k, v in old_ba_art.items():
        if not isinstance(v, dict):
            continue
        m = re.search(r"season_art/(\d+)_(list|detail)\.png$", str(v.get("path", "")))
        if m:
            old_season_by_bid[m.group(1)][m.group(2)] = (k, copy.deepcopy(v))

    new_ba_art = dict(preserved_non_season)
    used_art_keys = set(new_ba_art) | {fn for pair in NATIVE_CPK_BANNERS.values() for fn in pair}
    used_art_sizes = {
        int(v["size"]) for v in new_ba_art.values() if isinstance(v, dict) and v.get("size")
    }
    reserved_keys = set(used_art_keys)
    reserved_sizes = set(used_art_sizes)
    for bid in ordered_ids:
        if bid in NATIVE_CPK_BANNERS or bid in NEW_BANNER_STANDINS:
            continue
        for kind in ("list", "detail"):
            if kind == "detail" and bid in STANDIN_DETAIL_OVERRIDE:
                continue
            pk, _ = old_season_by_bid[bid][kind]
            reserved_keys.add(pk)
            if pk in jp_gacha_art:
                reserved_sizes.add(int(jp_gacha_art[pk]["size"]))

    discord_verified = _discord_gacha_verified_dims(jp_gacha_art)
    gacha_sz_counts = collections.Counter(int(v["size"]) for v in jp_gacha_art.values())

    def pick_verified_standin(preferred: str, kind: str) -> str:
        def _dims_ok(w: int, h: int) -> bool:
            return (w, h) == (640, 320) if kind == "list" else (w == 626 and h in (184, 186))

        def _is_usable(k: str, require_discord: bool) -> bool:
            if k not in jp_gacha_art or k in reserved_keys:
                return False
            sz = int(jp_gacha_art[k]["size"])
            if sz in reserved_sizes:
                return False
            if require_discord:
                if gacha_sz_counts[sz] != 1 or k not in discord_verified:
                    return False
                _, w, h = discord_verified[k]
                return _dims_ok(w, h)
            return True

        if not discord_verified or _is_usable(preferred, require_discord=True):
            chosen = preferred
        else:
            cands = [
                (discord_verified[k][0], k)
                for k in sorted(discord_verified)
                if _is_usable(k, require_discord=True)
            ]
            cands.sort()
            chosen = cands[0][1] if cands else preferred
        reserved_keys.add(chosen)
        reserved_sizes.add(int(jp_gacha_art[chosen]["size"]))
        return chosen

    def register_standin(bid: str, kind: str, key: str, old_entry: dict | None = None) -> tuple[str, str]:
        assert key in jp_gacha_art, f"stand-in key {key} missing from jp_gacha_art.json"
        sz = int(jp_gacha_art[key]["size"])
        assert key not in used_art_keys, f"duplicate stand-in key {key} for {bid}_{kind}"
        assert sz not in used_art_sizes, f"duplicate stand-in size {sz} ({key}) for {bid}_{kind}"
        used_art_keys.add(key)
        used_art_sizes.add(sz)
        rel_path = f"{DEVICE_SEASON_ART_REL}/{bid}_{kind}.png"
        entry: dict[str, object] = {"path": rel_path, "size": sz}
        if old_entry and old_entry.get("global") and key == (old_entry.get("global")):
            entry["global"] = old_entry["global"]
        new_ba_art[key] = entry
        return key, rel_path

    final_banners: list[dict] = []
    manifest_banners: list[dict] = []
    total_banners = len(ordered_ids)
    gl_rep_count = len({u for bid, uids in gl_banner_units.items() if bid != BANNER_ALL for u in uids})
    is_full_mode = gl_rep_count >= 155

    for idx, bid in enumerate(ordered_ids):
        b = new_banners_by_id[bid]
        bp = b["banner_pool"]

        if bid != BANNER_FP:
            max_r = max(int(p["rarity"]) for p in bp)
            assert max_r >= 5, f"Rare banner {bid} ({b['name']}) has max_rarity={max_r} < 5"
            if is_full_mode:
                assert len(bp) >= 4, f"Banner {bid} ({b['name']}) has too few units: {len(bp)}"

        pool, rate_mode, rate_buckets = _compute_weighted_pool(b, orig_low, parent_low_pools)
        b["pool"] = pool
        b["preview_units"] = _compute_preview_units(bid, bp, nvplus_fams, all_nva_uids, gl_uids, mst_by_uid)
        if is_full_mode and bid not in (BANNER_FP, BANNER_ALL):
            assert bid in PREVIEW_PINS, f"Missing PREVIEW_PINS for {bid} ({b['name']})"
            pins = PREVIEW_PINS[bid]
            bp_ids = {str(p["unit_id"]) for p in bp}
            missing_pins = [u for u in pins if u not in bp_ids]
            assert not missing_pins, f"PREVIEW_PINS not in banner_pool for {bid}: {missing_pins}"
            assert b["preview_units"][:len(pins)] == pins, (
                f"preview_units order mismatch for {bid}: got {b['preview_units'][:len(pins)]}, want {pins}"
            )
        b.setdefault("schedule", {})["disp_order"] = total_banners - idx

        if bid in NATIVE_CPK_BANNERS:
            lk, dk = NATIVE_CPK_BANNERS[bid]
            ko_list = None
            ko_detail = None
        elif bid in NEW_BANNER_STANDINS:
            pref_lk, pref_dk = NEW_BANNER_STANDINS[bid]
            lk = pick_verified_standin(pref_lk, "list")
            dk = pick_verified_standin(pref_dk, "detail")
            _, ko_list = register_standin(bid, "list", lk)
            _, ko_detail = register_standin(bid, "detail", dk)
        else:
            prev_list_key, prev_list_entry = old_season_by_bid[bid]["list"]
            prev_det_key, prev_det_entry = old_season_by_bid[bid]["detail"]
            lk = prev_list_key
            dk = (
                pick_verified_standin(STANDIN_DETAIL_OVERRIDE[bid], "detail")
                if bid in STANDIN_DETAIL_OVERRIDE
                else prev_det_key
            )
            _, ko_list = register_standin(bid, "list", lk, prev_list_entry)
            _, ko_detail = register_standin(
                bid, "detail", dk, None if bid in STANDIN_DETAIL_OVERRIDE else prev_det_entry
            )

        b.setdefault("art", {})
        b["art"]["banner"] = lk
        b["art"]["detail_banner"] = dk

        rar_counts = dict(sorted(collections.Counter(int(p["rarity"]) for p in bp).items()))
        base_nv_cnt = sum(1 for p in bp if int(p["rarity"]) == 7 and not is_nva(str(p["unit_id"])))
        nva_cnt = sum(1 for p in bp if is_nva(str(p["unit_id"])))
        nvplus_cnt = sum(
            1 for p in bp
            if int(p["rarity"]) == 7 and not is_nva(str(p["unit_id"])) and str(p["unit_id"]) in nvplus_fams
        )
        gl_cnt = sum(1 for p in bp if str(p["unit_id"]) in gl_uids)

        final_banners.append(b)
        manifest_banners.append({
            "id": bid,
            "tab_group": b["tab_group"],
            "name": b["name"],
            "bp_count": len(bp),
            "pool_count": len(pool),
            "gl_count": gl_cnt,
            "rarity_counts": {str(k): v for k, v in rar_counts.items()},
            "base_nv_count": base_nv_cnt,
            "nva_count": nva_cnt,
            "nvplus_count": nvplus_cnt,
            "rate_mode": rate_mode,
            "rate_buckets": rate_buckets,
            "has_nv": (base_nv_cnt + nva_cnt) > 0,
            "preview_units": [
                {
                    "unit_id": u,
                    "name": unit_names_ko.get(u) or mst_by_uid.get(u, {}).get("G4L0YIB2", u),
                    "rarity": int(mst_by_uid.get(u, {}).get("9fW0TePj") or 0),
                    "is_nvplus": u in nvplus_fams,
                    "is_nva": is_nva(u),
                    "is_gl": u in gl_uids,
                }
                for u in b["preview_units"]
            ],
            "standin_list": lk,
            "standin_detail": dk,
            "ko_list_png": ko_list,
            "ko_detail_png": ko_detail,
        })

    final_ids = {b["id"] for b in final_banners}
    assert TICKET_BOUND_BANNER_IDS <= final_ids, (
        f"missing ticket-bound banners: {sorted(TICKET_BOUND_BANNER_IDS - final_ids)}"
    )
    gl_rep_count = len({u for bid, uids in gl_banner_units.items() if bid != BANNER_ALL for u in uids})
    expected_rare = 1056 + gl_rep_count
    assert len(new_banners_by_id[BANNER_ALL]["banner_pool"]) == expected_rare, (
        f"expected {expected_rare} rare families in 99200000, got {len(new_banners_by_id[BANNER_ALL]['banner_pool'])}"
    )
    assert len(new_banners_by_id[BANNER_FP]["banner_pool"]) == 26, (
        f"expected 26 FP families in 99100014, got {len(new_banners_by_id[BANNER_FP]['banner_pool'])}"
    )

    gacha_out = copy.deepcopy(base_gacha)
    gacha_out["banners"] = final_banners

    banner_art_out = copy.deepcopy(base_banner_art)
    banner_art_out["art"] = new_ba_art

    by_tab = collections.Counter(b["tab_group"] for b in final_banners)
    retired_ids = sorted(set(base_by_id) - final_ids)
    added_ids = sorted(final_ids - set(base_by_id))

    manifest = {
        "version": "v0.2.0",
        "total_banners": len(final_banners),
        "by_tab_group": dict(by_tab),
        "rare_families": len(category_rare_fams),
        "fp_families": len(new_banners_by_id[BANNER_FP]["banner_pool"]),
        "orig_low_pool_count": len(orig_low),
        "nva_removed_category_count": nva_removed_total,
        "nva_preserved_zero_base_nv_banners": nva_kept_banners,
        "ticket_bound_ids_preserved": sorted(TICKET_BOUND_BANNER_IDS),
        "added_banner_ids": added_ids,
        "retired_banner_ids": retired_ids,
        "season_art_entries": sum(
            1 for v in new_ba_art.values()
            if isinstance(v, dict) and str(v.get("path", "")).startswith(f"{DEVICE_SEASON_ART_REL}/")
        ),
        "banners": manifest_banners,
    }
    return gacha_out, banner_art_out, manifest


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    main_repo = _find_main_repo()
    out = root / "build" / "out" / "v020_gl_port"
    main_overlay = main_repo / "build" / "engine_overlay"

    base_gacha = json.loads((main_overlay / "gacha_authored.json").read_text(encoding="utf-8"))
    base_banner_art = json.loads((main_overlay / "jp_banner_art.json").read_text(encoding="utf-8"))
    jp_gacha_art = json.loads((root / "build" / "jp_gacha_art.json").read_text(encoding="utf-8"))

    merged_units = [
        json.loads(ln)
        for ln in (out / "static" / "mst_decoded" / "F_UNIT_MST.ndjson").read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    jp_mst_path = main_repo / "build" / "out" / "jp_offline" / "engine" / "static" / "mst_decoded" / "F_UNIT_MST.ndjson"
    jp_uids = {
        str(json.loads(ln)["3HriTp6B"])
        for ln in jp_mst_path.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    }
    ported_unit_rows = [r for r in merged_units if str(r["3HriTp6B"]) not in jp_uids]
    unit_names_ko = json.loads((out / "overlay" / "jp_unit_names_ko.json").read_text(encoding="utf-8"))

    by_pref: dict[str, list[dict]] = collections.defaultdict(list)
    for r in ported_unit_rows:
        by_pref[str(r["3HriTp6B"])[:7]].append(r)

    gl_banner_units: dict[str, set[str]] = collections.defaultdict(set)
    for pref, rows in by_pref.items():
        rep = min(rows, key=lambda r: (int(r.get("9fW0TePj") or 99), str(r["3HriTp6B"])))
        bid = classify_gl_banner(pref, str(rep.get("taQ69cIx") or ""), str(rep.get("G4L0YIB2") or ""))
        uid = str(rep["3HriTp6B"])
        gl_banner_units[bid].add(uid)
        gl_banner_units[BANNER_ALL].add(uid)

    gacha_out, banner_art_out, manifest = restructure_gacha_and_art(
        base_gacha=base_gacha,
        base_banner_art=base_banner_art,
        jp_gacha_art=jp_gacha_art,
        merged_units=merged_units,
        ported_unit_rows=ported_unit_rows,
        gl_banner_units=gl_banner_units,
        unit_names_ko=unit_names_ko,
    )

    existing_ba_path = out / "overlay" / "jp_banner_art.json"
    if existing_ba_path.is_file():
        assert json.loads(existing_ba_path.read_text(encoding="utf-8")) == banner_art_out, (
            "jp_banner_art.json drift detected; rerun full build if stand-ins changed"
        )

    gacha_text = json.dumps(gacha_out, ensure_ascii=False, indent=1)
    (out / "overlay" / "gacha_authored.json").write_text(gacha_text, encoding="utf-8")
    (root / "build" / "engine_overlay" / "gacha_authored.json").write_text(gacha_text, encoding="utf-8")
    (out / "gacha_restructure_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(
        f"PASS: regenerated {manifest['total_banners']} banners "
        f"({manifest['by_tab_group']}), rare_families={manifest['rare_families']}, "
        f"pinned_banners={len(PREVIEW_PINS)}/59, synced overlay & engine_overlay gacha_authored.json"
    )


if __name__ == "__main__":
    main()
