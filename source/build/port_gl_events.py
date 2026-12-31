
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build'))
from common_inputs import upstream_server  # noqa: E402

DEFAULT_MAIN_ROOT = Path(r"C:\Users\USER\Documents\Projects\exvius-offline-ko")
DEFAULT_UPSTREAM = upstream_server()
DEFAULT_V020_DIR = ROOT / "build" / "out" / "v020_gl_port"
DEFAULT_OUT_DIR = ROOT / "build" / "out" / "v021_gl_events"
DEFAULT_V022_STORY_DIR = ROOT / "build" / "out" / "v022_story_restore"
DEFAULT_V020_WORKTREE_FALLBACK = Path(os.environ.get("EXVKR_V020_WORKTREE_FALLBACK", str(ROOT / "build" / "out")))
DEFAULT_KO_DIR = ROOT / "translations" / "gl-events-ko"
DEFAULT_OVERLAY_DIR = ROOT / "build" / "engine_overlay"

sys.path.insert(0, str(ROOT / "build" / "engine_overlay"))
import port_gl_units as P  # noqa: E402
from jp_versions import VERSION_BUMP  # noqa: E402

SPEC_COLLIDING_AREAS = frozenset({
    "7100", "7101", "970", "1007", "1104",
    "906", "912", "913", "960", "964", "966", "967", "968", "969",
    "975", "979", "981", "983", "984", "985", "995", "1004", "1006",
    "1101", "1102", "1103", "1108",
})
SPEC_SHARED_AREAS = frozenset({"899", "1199"})
SPLIT_GL_DUNGEON_TO_AREA: dict[str, str] = {
    "90002": "9812",
    "90003": "9813",
    "90004": "9814",
    "90005": "9815",
}
SPLIT_GL_AREA_SPEC: dict[str, tuple[str, str, str]] = {
    "9812": ("90002", "망자의 성 (GL)", "1600000002"),
    "9813": ("90003", "펌킨 라이더의 습격 (GL)", "9000003"),
    "9814": ("90004", "펌프킹 리퍼 등장 (GL)", "9000004"),
    "9815": ("90005", "혹한의 공세 (GL)", "9000005"),
}
OP1027_ABILITY_IDS = frozenset({str(x) for x in range(918284, 918293)} | {"918378"})
SPEC_FIELD_EFFECT_IDS = frozenset({"900000008", "900000009", "900000010", "900000015", "900000018", "900000032"})

STALE_COW_S1_CHALLENGES = frozenset(
    f"7100010{tier}{slot}" for tier in range(1, 6) for slot in range(0, 4)
)
COW_S1_RAW_MISSIONS = frozenset({f"7100010{tier}" for tier in range(1, 6)})


def cow_progressive_bg_id(raw_area_id: str, tier: int) -> str:
    t = max(1, min(5, int(tier)))
    return str(1000059 + t) if str(raw_area_id) == "9500" else str(1000051 + t)

MISSION_9000405_FALLBACK_REWARD = "22:1500000005:1:100"
MISSION_10660804_FALLBACK_REWARDS = (
    "20:1209001433:140:100",
    "20:1209001434:140:100",
    "20:1209001435:140:100",
    "20:1209001436:140:100",
)

EXTRA_ITEM_KO = {
    "1209001163": {
        "name": "데일리 코인",
        "short": "교환소에서 아이템과 교환할 수 있는 코인.",
        "long": "교환소에서 아이템과 교환할 수 있는 코인. 일일 퀘스트 및 차원의 틈 클리어로 획득.",
    },
    "1209000976": {
        "name": "자수정 코인",
        "short": "자수정 코인",
        "long": "자수정 코인",
    },
    "1209001443": {
        "name": "상시 비전 카드 선택 티켓",
        "short": "상시 비전 카드와 교환할 수 있는 티켓.",
        "long": "교환소에서 상시 비전 카드와 교환할 수 있는 티켓.",
    },
    "1209001713": {
        "name": "교환 코인 (2B EX 어빌리티)",
        "short": "2B 전용 EX 어빌리티와 교환할 수 있는 코인.",
        "long": "교환소에서 2B (네오 비전) 전용 EX 어빌리티와 교환할 수 있는 코인.",
    },
    "1209001714": {
        "name": "교환 코인 (A2 EX 어빌리티)",
        "short": "A2 전용 EX 어빌리티와 교환할 수 있는 코인.",
        "long": "교환소에서 A2 (네오 비전) 전용 EX 어빌리티와 교환할 수 있는 코인.",
    },
}

EXTRA_RECIPE_KO = {
    "1000000240": {
        "book": "권위자의 의지의 천청석 왕관 되돌리기",
        "desc": "권위자의 의지의 천청석 왕관을 소모해 의지의 천청석 왕관으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000241": {
        "book": "통치자의 의지의 천청석 왕관 되돌리기",
        "desc": "통치자의 의지의 천청석 왕관을 소모해 의지의 천청석 왕관으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000242": {
        "book": "무덤지기의 의지의 천청석 왕관 되돌리기",
        "desc": "무덤지기의 의지의 천청석 왕관을 소모해 의지의 천청석 왕관으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000247": {
        "book": "각면 오브 (천상의 구슬)",
        "desc": "천상의 구슬을 각면 오브로 변환하는 제작법",
    },
    "1000000248": {
        "book": "지배자의 의지의 천청석 왕관 되돌리기",
        "desc": "지배자의 의지의 천청석 왕관을 소모해 의지의 천청석 왕관으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000249": {
        "book": "투사의 의지의 천청석 왕관 되돌리기",
        "desc": "투사의 의지의 천청석 왕관을 소모해 의지의 천청석 왕관으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000270": {
        "book": "질주자의 의지의 천청석 예복 되돌리기",
        "desc": "질주자의 의지의 천청석 예복을 소모해 의지의 천청석 예복으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000271": {
        "book": "권위자의 의지의 천청석 예복 되돌리기",
        "desc": "권위자의 의지의 천청석 예복을 소모해 의지의 천청석 예복으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000272": {
        "book": "통치자의 의지의 천청석 예복 되돌리기",
        "desc": "통치자의 의지의 천청석 예복을 소모해 의지의 천청석 예복으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000273": {
        "book": "사냥꾼의 의지의 천청석 예복 되돌리기",
        "desc": "사냥꾼의 의지의 천청석 예복을 소모해 의지의 천청석 예복으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000274": {
        "book": "소환사의 의지의 천청석 예복 되돌리기",
        "desc": "소환사의 의지의 천청석 예복을 소모해 의지의 천청석 예복으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000296": {
        "book": "무용수의 의지의 천청석 다이어뎀 되돌리기",
        "desc": "무용수의 의지의 천청석 다이어뎀을 소모해 의지의 천청석 다이어뎀으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000297": {
        "book": "사제의 의지의 천청석 다이어뎀 되돌리기",
        "desc": "사제의 의지의 천청석 다이어뎀을 소모해 의지의 천청석 다이어뎀으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000298": {
        "book": "여사제의 의지의 천청석 다이어뎀 되돌리기",
        "desc": "여사제의 의지의 천청석 다이어뎀을 소모해 의지의 천청석 다이어뎀으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000299": {
        "book": "예언자의 의지의 천청석 다이어뎀 되돌리기",
        "desc": "예언자의 의지의 천청석 다이어뎀을 소모해 의지의 천청석 다이어뎀으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000300": {
        "book": "성기사의 의지의 천청석 다이어뎀 되돌리기",
        "desc": "성기사의 의지의 천청석 다이어뎀을 소모해 의지의 천청석 다이어뎀으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000313": {
        "book": "권위자의 의지의 천청석 인장 되돌리기",
        "desc": "권위자의 의지의 천청석 인장을 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000314": {
        "book": "황제의 의지의 천청석 인장 되돌리기",
        "desc": "황제의 의지의 천청석 인장을 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000315": {
        "book": "탐험가의 의지의 천청석 인장 되돌리기",
        "desc": "탐험가의 의지의 천청석 인장을 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000316": {
        "book": "방랑자의 의지의 천청석 인장 되돌리기",
        "desc": "방랑자의 의지의 천청석 인장을 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000317": {
        "book": "의사의 의지의 천청석 인장 되돌리기",
        "desc": "의사의 의지의 천청석 인장을 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000331": {
        "book": "집정관의 의지의 천청석 인장 되돌리기",
        "desc": "집정관의 의지의 천청석 인장을 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000332": {
        "book": "기수의 의지의 천청석 인장 되돌리기",
        "desc": "기수의 의지의 천청석 인장을 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000333": {
        "book": "은둔자의 의지의 천청석 인장 되돌리기",
        "desc": "은둔자의 의지의 천청석 인장을 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000334": {
        "book": "장인의 의지의 천청석 인장 되돌리기",
        "desc": "장인의 의지의 천청석 인장을 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000335": {
        "book": "영매의 의지의 천청석 인장 되돌리기",
        "desc": "영매의 의지의 천청석 인장을 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000364": {
        "book": "지휘자의 의지의 천청석 사슬갑옷 되돌리기",
        "desc": "지휘자의 의지의 천청석 사슬갑옷을 소모해 의지의 천청석 사슬갑옷으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000365": {
        "book": "닌자의 의지의 천청석 사슬갑옷 되돌리기",
        "desc": "닌자의 의지의 천청석 사슬갑옷을 소모해 의지의 천청석 사슬갑옷으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000366": {
        "book": "통치자의 의지의 천청석 사슬갑옷 되돌리기",
        "desc": "통치자의 의지의 천청석 사슬갑옷을 소모해 의지의 천청석 사슬갑옷으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000367": {
        "book": "가디언의 의지의 천청석 사슬갑옷 되돌리기",
        "desc": "가디언의 의지의 천청석 사슬갑옷을 소모해 의지의 천청석 사슬갑옷으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000368": {
        "book": "화신의 의지의 천청석 사슬갑옷 되돌리기",
        "desc": "화신의 의지의 천청석 사슬갑옷을 소모해 의지의 천청석 사슬갑옷으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000391": {
        "book": "소환사의 의지의 천청석 예복+ 되돌리기",
        "desc": "소환사의 의지의 천청석 예복+를 소모해 의지의 천청석 예복으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000392": {
        "book": "질주자의 의지의 천청석 예복+ 되돌리기",
        "desc": "질주자의 의지의 천청석 예복+를 소모해 의지의 천청석 예복으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000393": {
        "book": "사냥꾼의 의지의 천청석 예복+ 되돌리기",
        "desc": "사냥꾼의 의지의 천청석 예복+를 소모해 의지의 천청석 예복으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000394": {
        "book": "권위자의 의지의 천청석 예복+ 되돌리기",
        "desc": "권위자의 의지의 천청석 예복+를 소모해 의지의 천청석 예복으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000395": {
        "book": "통치자의 의지의 천청석 예복+ 되돌리기",
        "desc": "통치자의 의지의 천청석 예복+를 소모해 의지의 천청석 예복으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000401": {
        "book": "성기사의 의지의 천청석 다이어뎀+ 되돌리기",
        "desc": "성기사의 의지의 천청석 다이어뎀+를 소모해 의지의 천청석 다이어뎀으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000402": {
        "book": "무용수의 의지의 천청석 다이어뎀+ 되돌리기",
        "desc": "무용수의 의지의 천청석 다이어뎀+를 소모해 의지의 천청석 다이어뎀으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000403": {
        "book": "예언자의 의지의 천청석 다이어뎀+ 되돌리기",
        "desc": "예언자의 의지의 천청석 다이어뎀+를 소모해 의지의 천청석 다이어뎀으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000404": {
        "book": "사제의 의지의 천청석 다이어뎀+ 되돌리기",
        "desc": "사제의 의지의 천청석 다이어뎀+를 소모해 의지의 천청석 다이어뎀으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000405": {
        "book": "여사제의 의지의 천청석 다이어뎀+ 되돌리기",
        "desc": "여사제의 의지의 천청석 다이어뎀+를 소모해 의지의 천청석 다이어뎀으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000413": {
        "book": "지배자의 의지의 천청석 왕관+ 되돌리기",
        "desc": "지배자의 의지의 천청석 왕관+를 소모해 의지의 천청석 왕관으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000414": {
        "book": "투사의 의지의 천청석 왕관+ 되돌리기",
        "desc": "투사의 의지의 천청석 왕관+를 소모해 의지의 천청석 왕관으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000415": {
        "book": "무덤지기의 의지의 천청석 왕관+ 되돌리기",
        "desc": "무덤지기의 의지의 천청석 왕관+를 소모해 의지의 천청석 왕관으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000416": {
        "book": "권위자의 의지의 천청석 왕관+ 되돌리기",
        "desc": "권위자의 의지의 천청석 왕관+를 소모해 의지의 천청석 왕관으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000417": {
        "book": "통치자의 의지의 천청석 왕관+ 되돌리기",
        "desc": "통치자의 의지의 천청석 왕관+를 소모해 의지의 천청석 왕관으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000426": {
        "book": "권위자의 의지의 천청석 인장+ 되돌리기",
        "desc": "권위자의 의지의 천청석 인장+를 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000427": {
        "book": "황제의 의지의 천청석 인장+ 되돌리기",
        "desc": "황제의 의지의 천청석 인장+를 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000428": {
        "book": "탐험가의 의지의 천청석 인장+ 되돌리기",
        "desc": "탐험가의 의지의 천청석 인장+를 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000429": {
        "book": "방랑자의 의지의 천청석 인장+ 되돌리기",
        "desc": "방랑자의 의지의 천청석 인장+를 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000430": {
        "book": "의사의 의지의 천청석 인장+ 되돌리기",
        "desc": "의사의 의지의 천청석 인장+를 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000436": {
        "book": "집정관의 의지의 천청석 인장+ 되돌리기",
        "desc": "집정관의 의지의 천청석 인장+를 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000437": {
        "book": "기수의 의지의 천청석 인장+ 되돌리기",
        "desc": "기수의 의지의 천청석 인장+를 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000438": {
        "book": "은둔자의 의지의 천청석 인장+ 되돌리기",
        "desc": "은둔자의 의지의 천청석 인장+를 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000439": {
        "book": "장인의 의지의 천청석 인장+ 되돌리기",
        "desc": "장인의 의지의 천청석 인장+를 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000440": {
        "book": "영매의 의지의 천청석 인장+ 되돌리기",
        "desc": "영매의 의지의 천청석 인장+를 소모해 의지의 천청석 인장으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000449": {
        "book": "지휘자의 의지의 천청석 사슬갑옷+ 되돌리기",
        "desc": "지휘자의 의지의 천청석 사슬갑옷+를 소모해 의지의 천청석 사슬갑옷으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000450": {
        "book": "닌자의 의지의 천청석 사슬갑옷+ 되돌리기",
        "desc": "닌자의 의지의 천청석 사슬갑옷+를 소모해 의지의 천청석 사슬갑옷으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000451": {
        "book": "통치자의 의지의 천청석 사슬갑옷+ 되돌리기",
        "desc": "통치자의 의지의 천청석 사슬갑옷+를 소모해 의지의 천청석 사슬갑옷으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000452": {
        "book": "가디언의 의지의 천청석 사슬갑옷+ 되돌리기",
        "desc": "가디언의 의지의 천청석 사슬갑옷+를 소모해 의지의 천청석 사슬갑옷으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000453": {
        "book": "화신의 의지의 천청석 사슬갑옷+ 되돌리기",
        "desc": "화신의 의지의 천청석 사슬갑옷+를 소모해 의지의 천청석 사슬갑옷으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000461": {
        "book": "디펜더의 의지의 천청석 흉갑 되돌리기",
        "desc": "디펜더의 의지의 천청석 흉갑을 소모해 의지의 천청석 흉갑으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000462": {
        "book": "비술사의 의지의 천청석 흉갑 되돌리기",
        "desc": "비술사의 의지의 천청석 흉갑을 소모해 의지의 천청석 흉갑으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000463": {
        "book": "구원자의 의지의 천청석 흉갑 되돌리기",
        "desc": "구원자의 의지의 천청석 흉갑을 소모해 의지의 천청석 흉갑으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000464": {
        "book": "검사의 의지의 천청석 흉갑 되돌리기",
        "desc": "검사의 의지의 천청석 흉갑을 소모해 의지의 천청석 흉갑으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000465": {
        "book": "여검사의 의지의 천청석 흉갑 되돌리기",
        "desc": "여검사의 의지의 천청석 흉갑을 소모해 의지의 천청석 흉갑으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000483": {
        "book": "디펜더의 의지의 천청석 흉갑+ 되돌리기",
        "desc": "디펜더의 의지의 천청석 흉갑+를 소모해 디펜더의 의지의 천청석 흉갑으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000484": {
        "book": "비술사의 의지의 천청석 흉갑+ 되돌리기",
        "desc": "비술사의 의지의 천청석 흉갑+를 소모해 비술사의 의지의 천청석 흉갑으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000485": {
        "book": "구원자의 의지의 천청석 흉갑+ 되돌리기",
        "desc": "구원자의 의지의 천청석 흉갑+를 소모해 구원자의 의지의 천청석 흉갑으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000486": {
        "book": "검사의 의지의 천청석 흉갑+ 되돌리기",
        "desc": "검사의 의지의 천청석 흉갑+를 소모해 검사의 의지의 천청석 흉갑으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000487": {
        "book": "여검사의 의지의 천청석 흉갑+ 되돌리기",
        "desc": "여검사의 의지의 천청석 흉갑+를 소모해 여검사의 의지의 천청석 흉갑으로 되돌리는 제작법 (재료 장비 소모·강화 초기화)",
    },
    "1000000497": {
        "book": "아스트라이우스 암+",
        "desc": "아스트라이우스 암+의 레시피",
    },
    "1000000498": {
        "book": "옵스큐라 블레이드+",
        "desc": "옵스큐라 블레이드+의 레시피",
    },
}

# v0.2.2: 8 active GL event areas with recoverable original cutscene CPKs (900010*..900017*):
# - 970 (->9802, 5), 1033 (5), 1048 (3): native gQR24kST='5' story missions
# - 1007 (->9809, 17), 1066 (17), 1095 (19), 1104 (->9810, 17), 9929 (17): gQR='3'->'5'
#   (40 empty *00 Rm-only dummy nodes with 0 resources & 0 F_STORY_EVENT_MST rows are excluded;
#    GL-9935 Orphan Arc is excluded as a 1:1 duplicate of JP 5250 which already ships 900018* + 1,700 Lapis)
GL_STORY_RESTORE_AREAS = frozenset({
    "970", "1033", "1048", "1007", "1066", "1095", "1104", "9929",
})
JP_EXTRA_STORY_RMAP_PREFIXES = ("43008", "43020")
GL_STORY_EXTRA_BGM_ID = "490002"
GL_STORY_EXTRA_BGM_FILE = "bgm_FFBE_FF_202_FINALMIX_KS_WIP2.acb"
GL_STORY_MAPEFFECT_RES_ID = "9000522"
GL_STORY_MAPEFFECT_FILE = "mapEffect_sg_common.cpk"
GL_STORY_CPK_AREA_BASES = (
    "900010", "900011", "900012", "900013",
    "900014", "900015", "900016", "900017",
)
JP_STORY_CPK_PREFIXES = ("3008", "3020", "700")
# Exact set of master tables updated between v0.2.1 and v0.2.2 (plus any dynamically detected diff)
V022_STORY_DELTA_TABLES = frozenset({
    "F_CAPTURE_MST",
    "F_DUNGEON_MST",
    "F_MISSION_MST",
    "F_RESOURCE_MAP_MST",
    "F_RESOURCE_MST",
    "F_STORY_EVENT_MST",
    "F_SWITCH_MST",
})
JP_MISSION_RESOURCE_TYPO_FIXES: dict[str, tuple[str, str]] = {
    "6019003": ("540209.654020902", "540209,654020902"),
    "50200505": ("400323.400069", "400323,400069"),
    "51200501": ("400053.400402", "400053,400402"),
}

# Clean Korean titles for the 95 newly restored GL story missions (970's 5 already exist in translated_ko.json)
GL_STORY_MISSION_KO: dict[str, str] = {
    # Area 1033: Curse of the Tree Demon (목귀의 저주)
    "10330101": "복수를 향한 기도",
    "10330103": "저주받은 남자",
    "10330105": "불청객",
    "10330107": "악의 진정한 모습",
    "10330108": "수상한 제물",
    # Area 1048: WOTV Collab 2021 (FFBE 환영전쟁: 탐식의 싹)
    "10480101": "빛을 짊어진 전사들",
    "10480103": "섬뜩한 돌연변이",
    "10480105": "끝과 시작",
    # Area 1007 (-> 9809): Fundamental Forces: Shinobi Arc (펀더멘털 포스: 시노비 편)
    "10070101": "새 이슈",
    "10070107": "진정한 시노비",
    "10070201": "도난당한 유물",
    "10070207": "일시 정지된 게임",
    "10070301": "푸른 빛",
    "10070305": "첫 만남",
    "10070307": "실수",
    "10070401": "적의 영역",
    "10070407": "복수에 눈이 멀어",
    "10070501": "귀향",
    "10070507": "흑수정에 물든 자",
    "10070601": "더 강력한 적",
    "10070607": "자만",
    "10070701": "월광석의 진정한 힘",
    "10070707": "힘을 합쳐",
    "10070801": "발매일",
    "10070807": "새로운 주인공",
    # Area 1066: Fundamental Forces: Researcher Arc (펀더멘털 포스: 연구자 편)
    "10660101": "화면 속의 영웅",
    "10660105": "꿈을 향해",
    "10660201": "저명한 닐 박사",
    "10660205": "조수의 조언",
    "10660301": "박사의 기대",
    "10660305": "피험체 종료",
    "10660401": "박사의 제안",
    "10660405": "슈트 회수",
    "10660501": "조수의 습격",
    "10660503": "영웅의 각성",
    "10660506": "영웅과 범인",
    "10660601": "박사의 진정한 욕망",
    "10660605": "내면의 어둠",
    "10660701": "그가 꾼 꿈",
    "10660705": "너의 안에도 영웅이",
    "10660801": "특별한 날",
    "10660805": "허구 그 이상?",
    # Area 1095: A Tough Egg to Crack (깨기 힘든 알)
    "10950101": "영웅담",
    "10950102": "전해질 서사시",
    "10950106": "달걀에 빈 소원",
    "10950201": "축제를 향한 경주",
    "10950205": "큰 꿈을 품은 작은 소녀",
    "10950301": "꿈인가, 악몽인가?",
    "10950305": "착각",
    "10950401": "나를 믿어줘",
    "10950405": "해답을 찾아서",
    "10950501": "시치미 떼기",
    "10950503": "또 하나의 구조 요청",
    "10950506": "밝혀진 진실",
    "10950601": "에그스터미네이터의 음모",
    "10950605": "묵은 원한의 청산",
    "10950701": "재회한 숙적들",
    "10950705": "비열한 수법은 끝이다",
    "10950801": "최강자의 그림자",
    "10950805": "사냥은 계속된다",
    "10950806": "번개처럼 빠른 전설",
    # Area 1104 (-> 9810): Fundamental Forces: Dragon Arc (펀더멘털 포스: 드래곤 편)
    "11040101": "슬럼프",
    "11040105": "온기의 가치",
    "11040201": "와룡은토",
    "11040205": "그건 드래곤의 알이야!",
    "11040301": "일족의 충돌",
    "11040305": "억지 친구",
    "11040401": "매복",
    "11040405": "선조룡의 부활",
    "11040501": "강력한 아기 드래곤",
    "11040505": "전투 뒤의 유대",
    "11040601": "악의 귀환",
    "11040605": "뜻밖의 지원",
    "11040701": "의지의 계승",
    "11040705": "전사의 탄생",
    "11040801": "붉은 눈의 암흑룡",
    "11040805": "윌크가 동료가 되었다!",
    "11040806": "한때의 꿈?",
    # Area 9929: Sworn to Slay a Demon (악마 토벌의 맹세)
    "99290101": "귀향",
    "99290105": "싸워야 할 의무",
    "99290201": "살아남기만 한다면",
    "99290205": "힘을 빌려줘!",
    "99290301": "압도적인 수",
    "99290305": "최후의 순간",
    "99290401": "꿈인가, 망상인가",
    "99290405": "너무 늦어버린",
    "99290501": "서로를 이해하며",
    "99290505": "신벌",
    "99290601": "기적",
    "99290605": "보고를 핑계로",
    "99290701": "악마의 호의",
    "99290705": "부모의 원수를 갚다",
    "99290801": "초인적인 힘",
    "99290805": "행복을 비는 마음",
    "99290806": "끝이 좋으면 다 좋다",
}

NUM_RE = re.compile(r"\d+")
VALID_REWARD_KINDS = frozenset({"10", "20", "21", "22", "23", "27", "60"})
DROP_COLS = (
    "9BetM2Ds", "MZn8LC6H", "g4voc2Aw", "3frn4ILX",
    "IRf10dwx", "ATM35pjf", "e5xoiC84", "Vf5DGw07",
)
EQUIP_ABILITY_COLS = ("GiBvPK84", "t42Xb3jV", "5Sx0haBw", "82PrpZU6")
MATERIA_ABILITY_COLS = ("GiBvPK84", "t42Xb3jV", "uR70J6Lr", "g5bs7Y4j")


def log(msg: str) -> None:
    print(msg, flush=True)


def load_ndjson(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def dump_ndjson(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
            fh.write("\n")


def parse_reward_tokens(text: object, out: dict[str, set[str]]) -> None:
    if not isinstance(text, str) or ":" not in text:
        return
    for part in text.split(","):
        segs = part.strip().split(":")
        if len(segs) >= 2 and segs[0] in VALID_REWARD_KINDS and segs[1].isdigit():
            out[segs[0]].add(segs[1])


DEAD_NV_EX_ITEM_IDS = frozenset({"1209001443", "1209001713", "1209001714"})


def _normalize_fixed_reward_rate(raw: str) -> str:
    if not raw:
        return ""
    out: list[str] = []
    for part in str(raw).split(","):
        part = part.strip()
        if not part:
            continue
        segs = [s.strip() for s in part.split(":")]
        if len(segs) > 3 and segs[3] != "100":
            segs[3] = "100"
        out.append(":".join(segs))
    return ",".join(out)


def normalize_nv_ex_class_up_rewards(
    nv_ex_rows: list[dict],
) -> tuple[list[dict], dict[str, int]]:
    rows = copy.deepcopy(nv_ex_rows)
    by_grp_lv: dict[tuple[str, str], dict] = {
        (str(r.get("JPW8Vs40", "")), str(r.get("f8vk4JrD", ""))): r for r in rows
    }
    ex1_reordered = 0
    ex1_dead_tokens_removed = 0
    ex2_cactuar_folded = 0
    cactuar_count_folded = 0

    for r in rows:
        raw = str(r.get("dX6cor8j") or "").strip()
        if not raw:
            continue
        toks = [t.strip() for t in raw.split(",") if t.strip()]
        if len(toks) < 2:
            continue
        kinds = [t.split(":")[0] for t in toks]
        if "27" not in kinds:
            continue

        if kinds[0] != "27" and "10" not in kinds and "26" not in kinds:
            grp = str(r.get("JPW8Vs40", ""))
            ex3 = by_grp_lv.get((grp, "3"))
            assert ex3 is not None, f"missing EX+3 row for {grp}"
            ex3_toks = [t.strip() for t in str(ex3.get("dX6cor8j") or "").split(",") if t.strip()]
            sig_vc_tok = next(
                (
                    et
                    for et in ex3_toks
                    if et.split(":")[0] == "27"
                    and len(et.split(":")) >= 2
                    and et.split(":")[1] != "900020101"
                ),
                None,
            )
            assert sig_vc_tok is not None, f"missing signature VC in {grp} EX+3: {ex3.get('dX6cor8j')}"
            kept_ex1: list[str] = []
            for t in toks:
                segs = t.split(":")
                if segs[0] == "20" and len(segs) >= 2 and segs[1] in DEAD_NV_EX_ITEM_IDS:
                    ex1_dead_tokens_removed += 1
                    continue
                kept_ex1.append(t)
            assert sig_vc_tok not in kept_ex1, f"duplicate signature VC {sig_vc_tok} in {grp} EX+1"
            r["dX6cor8j"] = ",".join([sig_vc_tok] + kept_ex1)
            ex1_reordered += 1
            continue

        if ("10" in kinds or "26" in kinds) and "27" in kinds:
            kept: list[str] = []
            removed_cactuar = 0
            for t in toks:
                segs = t.split(":")
                if segs[0] == "27":
                    assert segs[1] == "900020101", (
                        f"unexpected non-cactuar VC {t} alongside kind 10/26 in "
                        f"{r.get('JPW8Vs40')} EX+{r.get('f8vk4JrD')}"
                    )
                    removed_cactuar += int(segs[2])
                else:
                    kept.append(t)
            r["dX6cor8j"] = ",".join(kept)
            ex2_cactuar_folded += 1
            cactuar_count_folded += removed_cactuar

            ex3 = by_grp_lv.get((str(r.get("JPW8Vs40", "")), "3"))
            assert ex3 is not None, f"missing EX+3 row for {r.get('JPW8Vs40')}"
            ex3_toks = [t.strip() for t in str(ex3.get("dX6cor8j") or "").split(",") if t.strip()]
            folded = False
            for idx, et in enumerate(ex3_toks):
                esegs = et.split(":")
                if len(esegs) >= 3 and esegs[0] == "27" and esegs[1] == "900020101":
                    esegs[2] = str(int(esegs[2]) + removed_cactuar)
                    ex3_toks[idx] = ":".join(esegs)
                    folded = True
                    break
            assert folded, (
                f"cannot fold {removed_cactuar}x 27:900020101 into {r.get('JPW8Vs40')} EX+3: "
                f"{ex3.get('dX6cor8j')}"
            )
            ex3["dX6cor8j"] = ",".join(ex3_toks)

    return rows, {
        "nv_ex1_vc_reordered": ex1_reordered,
        "nv_ex1_dead_tokens_removed": ex1_dead_tokens_removed,
        "nv_ex2_cactuar_folded_to_ex3": ex2_cactuar_folded,
        "nv_ex2_cactuar_count_folded": cactuar_count_folded,
    }


def walk_json_rewards(obj: object, out: dict[str, set[str]]) -> None:
    if isinstance(obj, str):
        parse_reward_tokens(obj, out)
    elif isinstance(obj, list):
        for item in obj:
            walk_json_rewards(item, out)
    elif isinstance(obj, dict):
        cur = obj.get("currency")
        if isinstance(cur, list) and len(cur) >= 2:
            ck, cid = str(cur[0]), str(cur[1])
            if ck in VALID_REWARD_KINDS and cid.isdigit():
                out[ck].add(cid)
        for k_field, id_field in (
            ("kind", "id"),
            ("reward_type", "reward_id"),
            ("currency_kind", "currency_id"),
            ("cost_kind", "cost_id"),
        ):
            if k_field in obj and id_field in obj:
                rk, rid = str(obj[k_field]), str(obj[id_field])
                if rk in VALID_REWARD_KINDS and rid.isdigit():
                    out[rk].add(rid)
        for v in obj.values():
            walk_json_rewards(v, out)


def parse_switch_list(val: object) -> list[str]:
    return [t.strip() for t in str(val or "").split(",") if t.strip() and t.strip() != "0"]


def format_switch_list(switches: list[str], orig_val: object) -> str:
    if switches:
        return ",".join(switches)
    return "0" if str(orig_val or "").strip() == "0" else ""


def ai_group_signature(rows: list[dict]) -> list[tuple]:
    cols = (
        "w7VR6ypY", "B2FW5Qjq", "ry3J4UNG", "9Fe2mBtK", "0wEykBj5",
        "J38o4DRA", "8vTj4XRb", "piK07TV4", "VuUTL8v6", "z5hB3P01", "ixDq7yJ8",
    )
    return sorted(tuple(str(r.get(c, "")) for c in cols) for r in rows)


def append_reward_csv(existing: str, additions: tuple[str, ...]) -> str:
    parts = [p.strip() for p in str(existing or "").split(",") if p.strip()]
    have = set(parts)
    for add in additions:
        if add not in have:
            parts.append(add)
            have.add(add)
    return ",".join(parts)


def load_ftext_map(text_dir: Path, filename: str) -> dict[str, str]:
    p = text_dir / filename
    if not p.is_file():
        return {}
    out: dict[str, str] = {}
    for row in load_ndjson(p):
        vals = row.get("v") or []
        val = P.clean_text_whitespace(vals[0] if vals else "")
        if val and val not in P.BLANK_TOKENS:
            out[str(row["key"])] = val
    return out


class BaseMasterLoader:

    def __init__(
        self,
        v020_mst_dir: Path,
        jp_mst_dir: Path,
        ko_mst_dir: Path,
        patch_path: Path,
        tokens: dict[str, tuple[str, str]],
        dev_mst_dir: Path | None = None,
    ) -> None:
        self.v020_mst_dir = v020_mst_dir
        self.jp_mst_dir = jp_mst_dir
        self.ko_mst_dir = ko_mst_dir
        self.dev_mst_dir = dev_mst_dir
        self.tokens = tokens
        self.sources: dict[str, str] = {}
        self._base_cache: dict[str, list[dict]] = {}
        self._gl_cache: dict[str, list[dict]] = {}

        self.dev_dats_by_name: dict[str, Path] = {}
        self.dev_dats_by_tok: dict[str, Path] = {}
        if dev_mst_dir and dev_mst_dir.is_dir():
            for p in sorted(dev_mst_dir.glob("Ver*_*.dat")):
                self.dev_dats_by_name[p.name] = p
                ver_part, tok = p.stem.split("_", 1)
                ver_num = int(ver_part[3:]) if ver_part.startswith("Ver") and ver_part[3:].isdigit() else -1
                prev = self.dev_dats_by_tok.get(tok)
                if prev is None:
                    self.dev_dats_by_tok[tok] = p
                else:
                    prev_ver = prev.stem.split("_", 1)[0]
                    prev_num = int(prev_ver[3:]) if prev_ver.startswith("Ver") and prev_ver[3:].isdigit() else -1
                    if ver_num > prev_num:
                        self.dev_dats_by_tok[tok] = p

        self.ko_dats: dict[str, Path] = {}
        if ko_mst_dir and ko_mst_dir.is_dir():
            for p in ko_mst_dir.glob("Ver*_*.dat"):
                tok = p.stem.split("_", 1)[1]
                self.ko_dats.setdefault(tok, p)

        self.patch_files: dict[str, dict] = {}
        if patch_path and patch_path.is_file():
            doc = json.loads(patch_path.read_text(encoding="utf-8"))
            self.patch_files = doc.get("files") or {}

    def base(self, table: str) -> list[dict]:
        if table in self._base_cache:
            return copy.deepcopy(self._base_cache[table])

        v20_path = self.v020_mst_dir / f"{table}.ndjson"
        if v20_path.is_file():
            rows = load_ndjson(v20_path)
            self._base_cache[table] = rows
            self.sources[table] = "v020_gl_port"
            return copy.deepcopy(rows)

        tk = self.tokens.get(table)
        if tk is not None:
            tok, key = tk
            dev_path = None
            if table in VERSION_BUMP:
                bumped_name = f"Ver{VERSION_BUMP[table]}_{tok}.dat"
                dev_path = self.dev_dats_by_name.get(bumped_name)
                if dev_path is None:
                    raise RuntimeError(
                        f"VERSION_BUMP base .dat missing in dev_overlay/mst_ko: {bumped_name} ({table})"
                    )
            elif tok in self.dev_dats_by_tok:
                dev_path = self.dev_dats_by_tok[tok]
            if dev_path is not None:
                rows, _ = P.decode_dat(dev_path.read_bytes(), key)
                self._base_cache[table] = rows
                self.sources[table] = f"dev_overlay({dev_path.name})"
                return copy.deepcopy(rows)

        ko_path = self.ko_dats.get(tk[0]) if tk else None
        if ko_path is not None:
            _, key = tk
            raw = ko_path.read_bytes()
            src_tag = "mst_ko"
            spec = self.patch_files.get(ko_path.name)
            if spec:
                if P.sha256_bytes(raw) == spec["sha256"]:
                    src_tag = "mst_ko(patch_ok)"
                else:
                    lines = raw.decode("ascii").splitlines()
                    if len(lines) != spec["total_lines"]:
                        raise RuntimeError(
                            f"jp_mst_ko_patch line mismatch for {ko_path.name}: "
                            f"{len(lines)} != {spec['total_lines']}"
                        )
                    for idx_str, new_line in spec["lines"].items():
                        lines[int(idx_str)] = new_line
                    eol = spec["eol"]
                    patched_raw = (eol.join(lines) + eol).encode("ascii")
                    if P.sha256_bytes(patched_raw) != spec["sha256"]:
                        raise RuntimeError(
                            f"jp_mst_ko_patch sha256 mismatch for {ko_path.name}"
                        )
                    raw = patched_raw
                    src_tag = f"mst_ko+patch({len(spec['lines'])}L)"
            rows, _ = P.decode_dat(raw, key)
            self._base_cache[table] = rows
            self.sources[table] = src_tag
            return copy.deepcopy(rows)

        jp_path = self.jp_mst_dir / f"{table}.ndjson"
        rows = load_ndjson(jp_path)
        self._base_cache[table] = rows
        self.sources[table] = "jp_mst_decoded"
        return copy.deepcopy(rows)

    def gl(self, table: str) -> list[dict]:
        if table not in self._gl_cache:
            p = self.jp_mst_dir / f"{table}.ndjson.global"
            if not p.is_file():
                p = self.jp_mst_dir / f"{table}.ndjson"
            self._gl_cache[table] = load_ndjson(p)
        return self._gl_cache[table]


def select_recoverable_gl_story_missions(
    gl_mis_by_id: dict[str, dict],
    gl_story_events: list[dict],
    target_areas: frozenset[str] = GL_STORY_RESTORE_AREAS,
) -> set[str]:
    """Select original-recoverable GL story-only missions with F_STORY_EVENT_MST + q4f9IdMs.

    Excludes empty *00 Rm-only placeholder nodes (no resources, no F_STORY_EVENT_MST rows).
    """
    se_mids = {
        str(r.get("6uIYE15X", ""))
        for r in gl_story_events
        if str(r.get("Lxj5u3WB", "")) == "1" and str(r.get("6uIYE15X", ""))
    }
    return {
        mid
        for mid, row in gl_mis_by_id.items()
        if str(row.get("uv60hgDW", "")) in target_areas
        and str(row.get("Y4VoF8yu", "")) == "1"
        and str(row.get("gQR24kST", "")) in ("3", "5")
        and bool(str(row.get("q4f9IdMs") or "").strip())
        and mid in se_mids
    }


def fix_jp_mission_resource_typos(base_missions: list[dict]) -> int:
    """Fix the 3 JP F_MISSION_MST.q4f9IdMs period-to-comma typos in place."""
    fixed = 0
    for row in base_missions:
        mid = str(row.get("qo3PECw6", ""))
        spec = JP_MISSION_RESOURCE_TYPO_FIXES.get(mid)
        if spec is None:
            continue
        old_tok, new_tok = spec
        cur = str(row.get("q4f9IdMs") or "")
        if old_tok in cur:
            row["q4f9IdMs"] = cur.replace(old_tok, new_tok)
            fixed += 1
    return fixed


def collect_story_resource_map_rows(
    gl_rmap_by_id: dict[str, dict],
    existing_rmap_pks: set[str],
    existing_res_pks: set[str],
    story_missions: list[dict],
    jp_extra_prefixes: tuple[str, ...] = JP_EXTRA_STORY_RMAP_PREFIXES,
) -> list[dict]:
    """Collect missing F_RESOURCE_MAP_MST rows for GL story missions + JP 3008/3020 scenes."""
    wanted: set[str] = set()
    for m in story_missions:
        for raw in str(m.get("q4f9IdMs") or "").split(","):
            rid = raw.strip()
            if rid and rid not in existing_rmap_pks and rid not in existing_res_pks and rid in gl_rmap_by_id:
                wanted.add(rid)
    for rid in gl_rmap_by_id:
        if rid.startswith(jp_extra_prefixes) and rid not in existing_rmap_pks and rid not in existing_res_pks:
            wanted.add(rid)
    return [dict(gl_rmap_by_id[rid]) for rid in sorted(wanted, key=int)]


def collect_v022_story_resource_mst_rows(
    gl_res_by_id: dict[str, dict],
    existing_res_pks: set[str],
    existing_res_files: set[str],
) -> list[dict]:
    """Build v0.2.2 F_RESOURCE_MST additions: Area 1048 BGM (490002) + mapEffect_sg_common.cpk (9000522)."""
    rows: list[dict] = []
    # 1) Area 1048 BGM 490002: exact same F_RESOURCE_MST schema as the 6 v0.2.1 GL BGMs (490001, 490003, ...)
    if GL_STORY_EXTRA_BGM_ID not in existing_res_pks and GL_STORY_EXTRA_BGM_FILE not in existing_res_files:
        rows.append({
            "9ZCEWn0z": GL_STORY_EXTRA_BGM_ID,
            "dX0SkK3j": "400",
            "81fTkEDP": "sound/bgm",
            "3LHdc6Qa": "sound/bgm",
            "drE35YcF": "sound",
            "pJ56sAEo": GL_STORY_EXTRA_BGM_FILE,
            "WPToDg03": "",
            "2RcsIh0V": "0",
            "vW8aJK2t": "0",
            "6uvHX2JG": "",
        })
    # 2) mapEffect_sg_common.cpk (9000522 from F_RESOURCE_MST.ndjson.global): lets txt_heart.bmb / txt_rawr.bmb
    #    resolve 20tex_heart_retro.png & txt_Rawr1..5.png via JP client's mapEffect CPK mount category.
    if GL_STORY_MAPEFFECT_RES_ID not in existing_res_pks and GL_STORY_MAPEFFECT_FILE not in existing_res_files:
        src = gl_res_by_id.get(GL_STORY_MAPEFFECT_RES_ID)
        assert src is not None and str(src.get("pJ56sAEo")) == GL_STORY_MAPEFFECT_FILE, (
            f"missing {GL_STORY_MAPEFFECT_RES_ID} ({GL_STORY_MAPEFFECT_FILE}) in F_RESOURCE_MST.ndjson.global"
        )
        rows.append(dict(src))
    return rows


def collect_v022_story_assets(
    v022_story_dir: Path,
    story_rmap_rows: list[dict],
) -> dict[str, list[Path]]:
    """Collect and validate v0.2.2 restored story CPKs & extras (47 JP + 108 GL + 1 BGM + 1 mapEffect)."""
    jp_dir = v022_story_dir / "jp_cpk"
    gl_dir = v022_story_dir / "gl_cpk"
    extra_dir = v022_story_dir / "gl_extra"
    assert jp_dir.is_dir(), f"v0.2.2 jp_cpk dir not found: {jp_dir}"
    assert gl_dir.is_dir(), f"v0.2.2 gl_cpk dir not found: {gl_dir}"
    assert extra_dir.is_dir(), f"v0.2.2 gl_extra dir not found: {extra_dir}"

    jp_cpks = sorted(
        p for p in jp_dir.glob("*.cpk") if p.name.startswith(JP_STORY_CPK_PREFIXES)
    )
    jp_3008 = [p for p in jp_cpks if p.name.startswith("3008")]
    jp_3020 = [p for p in jp_cpks if p.name.startswith("3020")]
    jp_700 = [p for p in jp_cpks if p.name.startswith("700")]
    assert len(jp_3008) == 17, f"expected 17 JP 3008* CPKs, got {len(jp_3008)}"
    assert len(jp_3020) == 18, f"expected 18 JP 3020* CPKs, got {len(jp_3020)}"
    assert len(jp_700) == 12, f"expected 12 JP 700* CPKs, got {len(jp_700)}"
    assert len(jp_cpks) == 47, f"expected 47 JP restored CPKs, got {len(jp_cpks)}"

    # Strictly 8 restored GL areas (900010*..900017*): never overwrite JP 5250's 900018*
    gl_cpks = sorted(
        p for p in gl_dir.glob("*.cpk") if p.name.startswith(GL_STORY_CPK_AREA_BASES)
    )
    assert not any(p.name.startswith("900018") for p in gl_cpks), "900018* must not overwrite JP 5250!"
    assert len(gl_cpks) == 108, f"expected 108 GL restored CPKs (900010*..900017*), got {len(gl_cpks)}"

    extra_bgm = extra_dir / GL_STORY_EXTRA_BGM_FILE
    extra_mapeffect = extra_dir / GL_STORY_MAPEFFECT_FILE
    assert extra_bgm.is_file(), f"missing Area 1048 BGM: {extra_bgm}"
    assert extra_mapeffect.is_file(), f"missing GL mapEffect CPK: {extra_mapeffect}"

    bundled_names = {p.name for p in jp_cpks} | {p.name for p in gl_cpks} | {
        extra_bgm.name,
        extra_mapeffect.name,
    }
    missing_refs = sorted(
        {str(r["pJ56sAEo"]) for r in story_rmap_rows if str(r.get("pJ56sAEo", "")) not in bundled_names}
    )
    assert not missing_refs, f"story_rmap_rows reference unbundled asset(s): {missing_refs[:10]}"

    return {
        "jp_cpks": jp_cpks,
        "gl_cpks": gl_cpks,
        "extra_bgms": [extra_bgm],
        "extra_cpks": [extra_mapeffect],
    }


def build_ported_story_events(
    gl_story_events: list[dict],
    base_story_events: list[dict],
    story_mids: set[str],
    mission_remap: dict[str, str],
    ko_title_fn=None,
) -> list[dict]:
    """Build F_STORY_EVENT_MST rows for ported GL story missions, remapping 6uIYE15X."""
    base_pks = {str(r["4SWuwc0M"]) for r in base_story_events}
    se_cols = list(base_story_events[0].keys()) if base_story_events else [
        "4SWuwc0M", "G4L0YIB2", "Lxj5u3WB", "6uIYE15X", "25oxcKwN", "8aVAUgN5",
    ]
    out: list[dict] = []
    emitted_pks: set[str] = set()
    covered_mids: set[str] = set()
    for src in gl_story_events:
        if str(src.get("Lxj5u3WB", "")) != "1":
            continue
        orig_mid = str(src.get("6uIYE15X", ""))
        if orig_mid not in story_mids:
            continue
        pk = str(src["4SWuwc0M"])
        assert pk not in base_pks and pk not in emitted_pks, (
            f"F_STORY_EVENT_MST PK collision: {pk} (mission {orig_mid})"
        )
        row = {c: ("" if src.get(c) is None else str(src.get(c))) for c in se_cols}
        row["6uIYE15X"] = mission_remap.get(orig_mid, orig_mid)
        raw_title = ko_title_fn(orig_mid, row.get("G4L0YIB2", "")) if callable(ko_title_fn) else row.get("G4L0YIB2", "")
        row["G4L0YIB2"] = P.safe_master_text(str(raw_title or ""))
        out.append(row)
        emitted_pks.add(pk)
        covered_mids.add(orig_mid)
    missing = sorted(story_mids - covered_mids, key=int)
    assert not missing, f"GL story missions missing F_STORY_EVENT_MST rows: {missing[:10]}"
    return out


def verify_and_sever_switches(
    ported_areas: list[dict],
    ported_dungeons: list[dict],
    ported_missions: list[dict],
    jp_sw_by_id: dict[str, dict],
    gl_sw_by_id: dict[str, dict],
    jp_missions_base: list[dict],
    pinned: dict | None = None,
) -> tuple[list[dict], dict[str, str]]:
    jp_granted = {
        s for r in jp_missions_base for s in parse_switch_list(r.get("dIPkNn61"))
    }
    target_granted = {
        s for r in ported_missions for s in parse_switch_list(r.get("dIPkNn61"))
    }

    def is_identical_jp_switch(sid: str) -> bool:
        return (
            sid in jp_sw_by_id
            and sid in gl_sw_by_id
            and jp_sw_by_id[sid] == gl_sw_by_id[sid]
            and str(jp_sw_by_id[sid].get("5opcUT9t", "")).isdigit()
            and int(jp_sw_by_id[sid]["5opcUT9t"]) < 9000
        )

    allowed_prereqs = target_granted | {
        s for s in jp_granted if is_identical_jp_switch(s)
    }
    for row in ported_areas:
        kept = [s for s in parse_switch_list(row.get("juA0Z4m7")) if s in allowed_prereqs]
        row["juA0Z4m7"] = format_switch_list(kept, row.get("juA0Z4m7"))
    for row in ported_dungeons:
        kept = [s for s in parse_switch_list(row.get("juA0Z4m7")) if s in allowed_prereqs]
        row["juA0Z4m7"] = format_switch_list(kept, row.get("juA0Z4m7"))
    for row in ported_missions:
        kept = [s for s in parse_switch_list(row.get("juA0Z4m7")) if s in allowed_prereqs]
        row["juA0Z4m7"] = format_switch_list(kept, row.get("juA0Z4m7"))

    area_by_id = {str(r["uv60hgDW"]): r for r in ported_areas}
    dun_by_id = {str(r["U9iHsau3"]): r for r in ported_dungeons}
    jp_free_switches = {s for s in jp_granted if is_identical_jp_switch(s)}

    def compute_reachable() -> tuple[set[str], set[str], set[str]]:
        unlocked_sw = set(jp_free_switches)
        reach_d: set[str] = set()
        reach_m: set[str] = set()
        changed = True
        while changed:
            changed = False
            for d in ported_dungeons:
                did = str(d["U9iHsau3"])
                if did in reach_d:
                    continue
                ar = area_by_id.get(str(d["uv60hgDW"]))
                a_req = parse_switch_list(ar.get("juA0Z4m7")) if ar else []
                d_req = parse_switch_list(d.get("juA0Z4m7"))
                if all(s in unlocked_sw for s in a_req) and all(s in unlocked_sw for s in d_req):
                    reach_d.add(did)
                    changed = True
            for m in ported_missions:
                mid = str(m["qo3PECw6"])
                if mid in reach_m:
                    continue
                did = str(m["U9iHsau3"])
                if did in dun_by_id and did not in reach_d:
                    continue
                m_req = parse_switch_list(m.get("juA0Z4m7"))
                if all(s in unlocked_sw for s in m_req):
                    reach_m.add(mid)
                    for g in parse_switch_list(m.get("dIPkNn61")):
                        unlocked_sw.add(g)
                    changed = True
        return unlocked_sw, reach_d, reach_m

    for _ in range(8):
        unlocked_sw, reach_d, reach_m = compute_reachable()
        if len(reach_d) == len(ported_dungeons) and len(reach_m) == len(ported_missions):
            break
        for d in ported_dungeons:
            if str(d["U9iHsau3"]) not in reach_d:
                kept = [s for s in parse_switch_list(d.get("juA0Z4m7")) if s in unlocked_sw]
                d["juA0Z4m7"] = format_switch_list(kept, d.get("juA0Z4m7"))
        for m in ported_missions:
            if str(m["qo3PECw6"]) not in reach_m:
                kept = [s for s in parse_switch_list(m.get("juA0Z4m7")) if s in unlocked_sw]
                m["juA0Z4m7"] = format_switch_list(kept, m.get("juA0Z4m7"))

    referenced_sw: set[str] = set()
    for row in ported_areas:
        referenced_sw.update(parse_switch_list(row.get("juA0Z4m7")))
    for row in ported_dungeons:
        referenced_sw.update(parse_switch_list(row.get("juA0Z4m7")))
    for row in ported_missions:
        referenced_sw.update(parse_switch_list(row.get("juA0Z4m7")))
        referenced_sw.update(parse_switch_list(row.get("dIPkNn61")))

    pinned_switches: dict[str, str] = {
        str(k): str(v) for k, v in ((pinned or {}).get("switches") or {}).items()
    }
    pinned_sw_pos: dict[str, tuple[str, str]] = {
        str(k): (str(v[0]), str(v[1]))
        for k, v in ((pinned or {}).get("switch_positions") or {}).items()
    }
    pinned_mission_clear: dict[str, str] = {
        str(k): str(v) for k, v in ((pinned or {}).get("mission_clear_switches") or {}).items()
    }

    used_sw_ids = set(jp_sw_by_id) | set(gl_sw_by_id) | set(pinned_sw_pos) | set(pinned_switches.values())
    jp_used_pairs = {
        (str(r.get("5opcUT9t")), str(r.get("QLfe23bu"))) for r in jp_sw_by_id.values()
    } | set(pinned_sw_pos.values())
    next_sw_id = max([980000001] + [int(s) + 1 for s in (set(pinned_sw_pos) | set(pinned_switches.values()))])
    next_bit = max([15000] + [int(b) + 1 for t, b in pinned_sw_pos.values() if t == "101"])

    switch_orig_to_new: dict[str, str] = {}
    new_switch_rows_by_id: dict[str, dict] = {}

    for orig_sid in sorted(referenced_sw, key=int):
        if is_identical_jp_switch(orig_sid):
            continue
        if orig_sid in pinned_switches:
            new_sid = pinned_switches[orig_sid]
            assert new_sid in pinned_sw_pos, f"pinned switch {orig_sid}->{new_sid} missing from switch_positions"
            sw_type, new_bit = pinned_sw_pos[new_sid]
        else:
            while str(next_sw_id) in used_sw_ids:
                next_sw_id += 1
            while ("101", str(next_bit)) in jp_used_pairs:
                next_bit += 1
            new_sid = str(next_sw_id)
            sw_type = "101"
            new_bit = str(next_bit)
            used_sw_ids.add(new_sid)
            jp_used_pairs.add((sw_type, new_bit))
            next_sw_id += 1
            next_bit += 1
        switch_orig_to_new[orig_sid] = new_sid
        new_switch_rows_by_id[new_sid] = {
            "8vAYn3IX": new_sid,
            "5opcUT9t": sw_type,
            "QLfe23bu": new_bit,
        }

    def rewrite_sw(val: object) -> str:
        sws = [switch_orig_to_new.get(s, s) for s in parse_switch_list(val)]
        return format_switch_list(sws, val)

    orig_clear_by_mid = {
        str(r["qo3PECw6"]): parse_switch_list(r.get("dIPkNn61"))
        for r in ported_missions
    }
    for row in ported_areas:
        row["juA0Z4m7"] = rewrite_sw(row.get("juA0Z4m7"))
    for row in ported_dungeons:
        row["juA0Z4m7"] = rewrite_sw(row.get("juA0Z4m7"))
    for row in ported_missions:
        row["juA0Z4m7"] = rewrite_sw(row.get("juA0Z4m7"))
        row["dIPkNn61"] = rewrite_sw(row.get("dIPkNn61"))

    for row in sorted(ported_missions, key=lambda r: int(r["qo3PECw6"])):
        if parse_switch_list(row.get("dIPkNn61")):
            continue
        mid = str(row["qo3PECw6"])
        if mid in pinned_mission_clear:
            new_sid = pinned_mission_clear[mid]
            assert new_sid in pinned_sw_pos, f"pinned mission clear switch {mid}->{new_sid} missing from switch_positions"
            sw_type, new_bit = pinned_sw_pos[new_sid]
        else:
            while str(next_sw_id) in used_sw_ids:
                next_sw_id += 1
            while ("101", str(next_bit)) in jp_used_pairs:
                next_bit += 1
            new_sid = str(next_sw_id)
            sw_type = "101"
            new_bit = str(next_bit)
            used_sw_ids.add(new_sid)
            jp_used_pairs.add((sw_type, new_bit))
            next_sw_id += 1
            next_bit += 1
        row["dIPkNn61"] = new_sid
        new_switch_rows_by_id[new_sid] = {
            "8vAYn3IX": new_sid,
            "5opcUT9t": sw_type,
            "QLfe23bu": new_bit,
        }

    for orig_sid, new_sid in pinned_switches.items():
        switch_orig_to_new.setdefault(orig_sid, new_sid)
    for new_sid, (sw_type, bit_idx) in pinned_sw_pos.items():
        if new_sid not in new_switch_rows_by_id:
            new_switch_rows_by_id[new_sid] = {
                "8vAYn3IX": new_sid,
                "5opcUT9t": sw_type,
                "QLfe23bu": bit_idx,
            }

    new_switch_rows = [
        new_switch_rows_by_id[k] for k in sorted(new_switch_rows_by_id, key=int)
    ]

    empty_clear_mids = [
        str(r["qo3PECw6"])
        for r in ported_missions
        if not parse_switch_list(r.get("dIPkNn61"))
    ]
    assert not empty_clear_mids, (
        f"ported GL missions missing dIPkNn61 clear switch ({len(empty_clear_mids)}): {empty_clear_mids[:10]}"
    )
    final_sw_by_id = dict(jp_sw_by_id)
    base_pairs = {
        (str(r.get("5opcUT9t")), str(r.get("QLfe23bu"))) for r in jp_sw_by_id.values()
    }
    seen_new_pairs: set[tuple[str, str]] = set()
    for r in new_switch_rows:
        pair = (str(r["5opcUT9t"]), str(r["QLfe23bu"]))
        assert pair not in base_pairs, f"switch bit collision with JP: {r}"
        assert pair not in seen_new_pairs, f"duplicate new switch bit pair: {r}"
        seen_new_pairs.add(pair)
        assert int(r["5opcUT9t"]) < 9000, f"GL-only switch type leaked: {r}"
        final_sw_by_id[str(r["8vAYn3IX"])] = r

    if pinned_sw_pos:
        pinned_pair_set = set(pinned_sw_pos.values())
        max_pinned_sw_id = max((int(k) for k in pinned_sw_pos if k.isdigit()), default=980000000)
        max_pinned_bit = max(
            (int(b) for st, b in pinned_sw_pos.values() if st == "101" and b.isdigit()),
            default=14999,
        )
        reassigned_to_new_mission = []
        for m in ported_missions:
            mid = str(m["qo3PECw6"])
            if mid in pinned_mission_clear:
                continue
            allowed_pinned_sids = {
                pinned_switches[o]
                for o in orig_clear_by_mid.get(mid, ())
                if o in pinned_switches
            }
            for sid in parse_switch_list(m.get("dIPkNn61")):
                if sid in allowed_pinned_sids:
                    continue
                sw_row = final_sw_by_id.get(sid)
                pair = (str(sw_row["5opcUT9t"]), str(sw_row["QLfe23bu"])) if sw_row else None
                if sid in pinned_sw_pos or pair in pinned_pair_set:
                    reassigned_to_new_mission.append((mid, sid, pair))
        assert not reassigned_to_new_mission, (
            f"v0.2.1 switch/bit reassigned to new v0.2.2 mission ({len(reassigned_to_new_mission)}): "
            f"{reassigned_to_new_mission[:10]}"
        )
        bad_new_allocs = [
            r
            for r in new_switch_rows
            if str(r["8vAYn3IX"]) not in pinned_sw_pos
            and (int(r["8vAYn3IX"]) <= max_pinned_sw_id or int(r["QLfe23bu"]) <= max_pinned_bit)
        ]
        assert not bad_new_allocs, (
            f"new v0.2.2 switch allocated at or below v0.2.1 max ({max_pinned_sw_id}/{max_pinned_bit}): "
            f"{bad_new_allocs[:10]}"
        )

    for kind_label, rows_chk, cols_chk in (
        ("area", ported_areas, ("juA0Z4m7",)),
        ("dungeon", ported_dungeons, ("juA0Z4m7",)),
        ("mission", ported_missions, ("juA0Z4m7", "dIPkNn61")),
    ):
        for r in rows_chk:
            for col in cols_chk:
                for sid in parse_switch_list(r.get(col)):
                    assert sid in final_sw_by_id, f"dangling {kind_label} switch {sid}"
                    st = int(final_sw_by_id[sid]["5opcUT9t"])
                    assert st < 9000, f"GL-only switch type {st} on {kind_label}: {sid}"

    unlocked_final = set(jp_free_switches)
    reach_d_f: set[str] = set()
    reach_m_f: set[str] = set()
    changed = True
    while changed:
        changed = False
        for d in ported_dungeons:
            did = str(d["U9iHsau3"])
            if did in reach_d_f:
                continue
            ar = area_by_id.get(str(d["uv60hgDW"]))
            a_req = parse_switch_list(ar.get("juA0Z4m7")) if ar else []
            d_req = parse_switch_list(d.get("juA0Z4m7"))
            if all(s in unlocked_final for s in a_req) and all(s in unlocked_final for s in d_req):
                reach_d_f.add(did)
                changed = True
        for m in ported_missions:
            mid = str(m["qo3PECw6"])
            if mid in reach_m_f:
                continue
            did = str(m["U9iHsau3"])
            if did in dun_by_id and did not in reach_d_f:
                continue
            m_req = parse_switch_list(m.get("juA0Z4m7"))
            if all(s in unlocked_final for s in m_req):
                reach_m_f.add(mid)
                for g in parse_switch_list(m.get("dIPkNn61")):
                    unlocked_final.add(g)
                changed = True

    assert len(reach_d_f) == len(ported_dungeons), (
        f"unreachable dungeons: {len(ported_dungeons) - len(reach_d_f)}"
    )
    assert len(reach_m_f) == len(ported_missions), (
        f"unreachable missions: {len(ported_missions) - len(reach_m_f)}"
    )
    return new_switch_rows, switch_orig_to_new


def build_v021(args: argparse.Namespace) -> dict:
    main_root: Path = args.main_root
    out_dir: Path = args.out_dir
    v020_dir: Path = args.v020_dir
    if not (v020_dir / "static" / "mst_decoded").is_dir():
        for cand_v020 in (
            main_root / "build" / "out" / "v020_gl_port",
            DEFAULT_V020_WORKTREE_FALLBACK / "v020_gl_port",
        ):
            if (cand_v020 / "static" / "mst_decoded").is_dir():
                v020_dir = cand_v020
                break
    v021_inputs_dir: Path = args.v021_inputs_dir if args.v021_inputs_dir is not None else out_dir
    if not (v021_inputs_dir / "vortex_5x5_manifest.json").is_file():
        for cand_v021 in (
            main_root / "build" / "out" / "v021_gl_events",
            DEFAULT_V020_WORKTREE_FALLBACK / "v021_gl_events",
        ):
            if (cand_v021 / "vortex_5x5_manifest.json").is_file():
                v021_inputs_dir = cand_v021
                break
    v022_story_dir: Path = args.v022_story_dir
    ko_dir: Path = args.ko_dir
    overlay_dir: Path = args.overlay_dir
    upstream_dir: Path = args.upstream_dir

    v020_mst_dir = v020_dir / "static" / "mst_decoded"
    assert v020_mst_dir.is_dir(), f"v0.2.0 mst_decoded dir not found: {v020_mst_dir}"
    v020_summary_path = v020_dir / "summary.json"
    assert v020_summary_path.is_file(), f"v0.2.0 summary.json not found: {v020_summary_path}"

    jp_mst_dir = ROOT / "build" / "out" / "jp_offline" / "engine" / "static" / "mst_decoded"
    if not jp_mst_dir.is_dir():
        jp_mst_dir = main_root / "build" / "out" / "jp_offline" / "engine" / "static" / "mst_decoded"
    assert jp_mst_dir.is_dir(), f"jp_offline mst_decoded dir not found: {jp_mst_dir}"

    ko_mst_dir = args.ko_mst_dir
    if ko_mst_dir is None:
        cand = ROOT / "build" / "out" / "ko_names" / "mst_ko"
        ko_mst_dir = cand if cand.is_dir() else (main_root / "build" / "out" / "ko_names" / "mst_ko")
    assert ko_mst_dir.is_dir(), f"JP Korean mst_ko dir not found: {ko_mst_dir}"

    dev_mst_dir = args.dev_mst_dir
    if dev_mst_dir is None:
        cand_dev = ROOT / "build" / "out" / "release" / "dev_overlay" / "mst_ko"
        dev_mst_dir = (
            cand_dev
            if cand_dev.is_dir()
            else (main_root / "build" / "out" / "release" / "dev_overlay" / "mst_ko")
        )
    assert dev_mst_dir.is_dir(), f"dev_overlay mst_ko dir not found: {dev_mst_dir}"

    text_dir = main_root / "build" / "out" / "jp_offline" / "engine" / "static" / "text_decoded"
    patch_path = overlay_dir / "jp_mst_ko_patch.json"
    if not patch_path.is_file():
        patch_path = main_root / "build" / "engine_overlay" / "jp_mst_ko_patch.json"

    manifest_path = v021_inputs_dir / "vortex_5x5_manifest.json"
    res_entries_path = v021_inputs_dir / "assets_pack" / "resource_entries.json"
    sp_challenge_path = v021_inputs_dir / "quests_ko" / "sp_challenge_v021.json"
    tr_path = ko_dir / "translated_ko.json"
    if not tr_path.is_file():
        tr_path = v021_inputs_dir / "translations_ko" / "translated_ko.json"

    for p in (manifest_path, res_entries_path, sp_challenge_path, tr_path):
        assert p.is_file(), f"required v0.2.1 input not found: {p}"

    log("[1/10] loading manifests, v0.2.0 summary, translations, and master tokens")
    v020_summary = json.loads(v020_summary_path.read_text(encoding="utf-8"))
    v020_ability_remap: dict[str, str] = {
        str(k): str(v) for k, v in (v020_summary.get("ability_remap") or {}).items()
    }
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    res_entries = json.loads(res_entries_path.read_text(encoding="utf-8"))
    sp_challenge_doc = json.loads(sp_challenge_path.read_text(encoding="utf-8"))
    translated_ko = json.loads(tr_path.read_text(encoding="utf-8"))
    tr_tables: dict[str, dict[str, dict[str, str]]] = translated_ko.get("tables") or {}
    tr_by_en: dict[str, str] = translated_ko.get("by_en") or {}
    tr_by_cat: dict[str, dict[str, str]] = translated_ko.get("by_category") or {}

    gl_units_ko_path = ROOT / "translations" / "gl-units-ko" / "translated_ko.json"
    v020_by_en: dict[str, str] = {}
    if gl_units_ko_path.is_file():
        v020_by_en = (json.loads(gl_units_ko_path.read_text(encoding="utf-8")).get("by_en") or {})

    tokens = P.token_manifest()
    dat_files = P.jp_dat_files()
    loader = BaseMasterLoader(
        v020_mst_dir, jp_mst_dir, ko_mst_dir, patch_path, tokens, dev_mst_dir=dev_mst_dir
    )

    ev_arch = json.loads((upstream_dir / "event_archive.json").read_text(encoding="utf-8"))
    ev_enc = json.loads((upstream_dir / "event_encounters.json").read_text(encoding="utf-8"))
    ev_bat = json.loads((upstream_dir / "event_battles.json").read_text(encoding="utf-8"))
    resp = json.loads((upstream_dir / "responses.json").read_text(encoding="utf-8"))
    clash_rewards = json.loads((upstream_dir / "content" / "clash_level_rewards.json").read_text(encoding="utf-8"))
    perm_shops = json.loads((upstream_dir / "content" / "permanent_shops.json").read_text(encoding="utf-8"))

    ft_ab_name = load_ftext_map(text_dir, "F_TEXT_ABILITY_NAME.ndjson")
    ft_ab_desc = load_ftext_map(text_dir, "F_TEXT_ABILITY_EXPLAIN_SHORT.ndjson")
    ft_param_msg = load_ftext_map(text_dir, "F_TEXT_ABILITY_PARAM_MSG.ndjson")
    ft_item_name = load_ftext_map(text_dir, "F_TEXT_ITEM_NAME.ndjson")
    ft_item_short = load_ftext_map(text_dir, "F_TEXT_ITEM_EXPLAIN_SHORT.ndjson")
    ft_item_long = load_ftext_map(text_dir, "F_TEXT_ITEM_EXPLAIN_LONG.ndjson")
    ft_morale_before = load_ftext_map(text_dir, "F_TEXT_MORALE_BEFORE_BATTLE_RULE_EXPLAIN.ndjson")
    ft_morale_in = load_ftext_map(text_dir, "F_TEXT_MORALE_IN_BATTLE_RULE_EXPLAIN.ndjson")

    log("[2/10] computing exact 182 standalone + 7 shared JP areas scope")
    base_areas = loader.base("F_AREA_MST")
    base_dungeons = loader.base("F_DUNGEON_MST")
    base_missions = loader.base("F_MISSION_MST")
    base_challenges = loader.base("F_CHALLENGE_MST")

    jp_area_ids = {str(r["uv60hgDW"]) for r in base_areas}
    jp_dun_ids = {str(r["U9iHsau3"]) for r in base_dungeons}
    jp_mis_ids = {str(r["qo3PECw6"]) for r in base_missions}
    jp_chal_ids = {str(r["V36ygRYs"]) for r in base_challenges}

    gl_area_by_id = {str(r["uv60hgDW"]): r for r in loader.gl("F_AREA_MST")}
    gl_dun_by_id = {str(r["U9iHsau3"]): r for r in loader.gl("F_DUNGEON_MST")}
    gl_mis_by_id = {str(r["qo3PECw6"]): r for r in loader.gl("F_MISSION_MST")}
    gl_chal_rows = loader.gl("F_CHALLENGE_MST")
    gl_story_events = loader.gl("F_STORY_EVENT_MST")

    resp_mids = {k.split("@", 1)[1] for k in resp if k.startswith("jnw49dUq@")}
    playable_mids = (
        set(ev_enc["missions"])
        | set(ev_bat["missions"])
        | set(ev_bat.get("resource_missions", {}))
        | resp_mids
    )
    arch_areas = {str(e["area"]): e for e in ev_arch["events"]}
    vortex_gl = {aid: r for aid, r in gl_area_by_id.items() if str(r.get("9Pb24aSy")) == "2"}

    standalone_areas = {
        aid
        for aid in (set(vortex_gl) - jp_area_ids) | SPEC_COLLIDING_AREAS
        if aid in arch_areas
        and any(
            m in playable_mids and str(gl_mis_by_id[m].get("Y4VoF8yu")) == "1"
            for m, r in gl_mis_by_id.items()
            if str(r["uv60hgDW"]) == aid
        )
    }
    assert len(standalone_areas) == 182, f"expected 182 standalone areas, got {len(standalone_areas)}"

    base_playable_target_mids = {
        m
        for m, r in gl_mis_by_id.items()
        if m in playable_mids
        and str(r.get("Y4VoF8yu")) == "1"
        and (
            str(r["uv60hgDW"]) in standalone_areas
            or str(r["U9iHsau3"]) in SPLIT_GL_DUNGEON_TO_AREA
            or (str(r["uv60hgDW"]) in SPEC_SHARED_AREAS and str(r["U9iHsau3"]) not in jp_dun_ids)
        )
    }
    recoverable_story_mids = select_recoverable_gl_story_missions(
        gl_mis_by_id, gl_story_events, GL_STORY_RESTORE_AREAS
    )
    newly_restored_story_mids = recoverable_story_mids - base_playable_target_mids
    target_mids = base_playable_target_mids | recoverable_story_mids

    target_duns = {str(gl_mis_by_id[m]["U9iHsau3"]) for m in target_mids}
    shared_gl_duns = {
        d for d in target_duns if str(gl_dun_by_id[d]["uv60hgDW"]) in SPEC_SHARED_AREAS
    }
    assert len(shared_gl_duns) == 6, f"expected 6 shared GL dungeons, got {len(shared_gl_duns)}"
    assert len(target_duns) == 335, f"expected 335 dungeons, got {len(target_duns)}"
    assert len(recoverable_story_mids) == 100, (
        f"expected 100 recoverable GL story missions, got {len(recoverable_story_mids)}"
    )
    assert len(newly_restored_story_mids) == 95, (
        f"expected 95 newly restored GL story missions, got {len(newly_restored_story_mids)}"
    )
    assert len(target_mids) == 1448, f"expected 1448 missions (1353 + 95 story), got {len(target_mids)}"

    active_gl_items = [
        it for st in manifest["subtabs"] for it in st["items"] if it["source"] == "GL"
    ]
    active_jp_items = [
        it for st in manifest["subtabs"] for it in st["items"] if it["source"] == "JP"
    ]
    active_gl_raw_areas = {str(it["raw_area_id"]) for it in active_gl_items}
    assert len(active_gl_raw_areas) == 112, f"expected 112 active GL areas, got {len(active_gl_raw_areas)}"
    assert (active_gl_raw_areas - set(SPLIT_GL_AREA_SPEC)) <= standalone_areas, (
        "active non-split GL areas must be subset of 182 pool"
    )
    log(
        f"      scope verified: 182 standalone + 4 split ({len(active_gl_raw_areas)} active) "
        f"+ 2 shared ({len(shared_gl_duns)} GL dungeons) = {len(target_duns)} dungeons, "
        f"{len(target_mids)} missions ({len(recoverable_story_mids)} GL story cutscenes, "
        f"+{len(newly_restored_story_mids)} restored in v0.2.2)"
    )

    pinned_path = overlay_dir / "gl_remap_v021_pinned.json"
    pinned_remap: dict = (
        json.loads(pinned_path.read_text(encoding="utf-8"))
        if pinned_path.is_file()
        else {}
    )
    pinned_areas: dict[str, str] = {
        str(k): str(v) for k, v in (pinned_remap.get("areas") or {}).items()
    }
    pinned_dungeons: dict[str, str] = {
        str(k): str(v) for k, v in (pinned_remap.get("dungeons") or {}).items()
    }
    pinned_missions: dict[str, str] = {
        str(k): str(v) for k, v in (pinned_remap.get("missions") or {}).items()
    }
    pinned_challenges: dict[str, str] = {
        str(k): str(v) for k, v in (pinned_remap.get("challenges") or {}).items()
    }
    pinned_abilities: dict[str, str] = {
        str(k): str(v) for k, v in (pinned_remap.get("abilities") or {}).items()
    }
    pinned_ai: dict[str, str] = {
        str(k): str(v) for k, v in (pinned_remap.get("ai") or {}).items()
    }
    log(
        f"[3/10] building deterministic collision remap tables "
        f"(pinned baseline: {pinned_path.name if pinned_remap else 'none'}, "
        f"switches={len(pinned_remap.get('switches') or {})}, "
        f"switch_positions={len(pinned_remap.get('switch_positions') or {})})"
    )
    manifest_area_remap: dict[str, str] = {
        str(k): str(v) for k, v in manifest["gl_area_remap"]["raw_to_served"].items()
    }
    all_used_area_ids = jp_area_ids | set(gl_area_by_id) | set(pinned_areas.values())
    area_remap: dict[str, str] = dict(manifest_area_remap)
    for raw_a, served_a in manifest_area_remap.items():
        if raw_a in pinned_areas:
            assert pinned_areas[raw_a] == served_a, (
                f"manifest area remap shifted vs pinned v0.2.1: {raw_a} -> {served_a} != {pinned_areas[raw_a]}"
            )
        else:
            assert served_a not in all_used_area_ids, f"manifest served_area_id collides: {served_a}"
        all_used_area_ids.add(served_a)
    next_extra_area = max(
        [9820] + [int(v) + 1 for v in pinned_areas.values() if 9820 <= int(v) <= 9899]
    )
    for raw_a in sorted(standalone_areas & jp_area_ids, key=int):
        if raw_a in area_remap:
            continue
        if raw_a in pinned_areas:
            served_a = pinned_areas[raw_a]
        else:
            while str(next_extra_area) in all_used_area_ids:
                next_extra_area += 1
            served_a = str(next_extra_area)
            next_extra_area += 1
        area_remap[raw_a] = served_a
        all_used_area_ids.add(served_a)
    area_remap_rev = {v: k for k, v in area_remap.items()}

    all_used_dun_ids = jp_dun_ids | set(gl_dun_by_id) | set(pinned_dungeons.values())
    coll_duns_all = sorted(target_duns & jp_dun_ids, key=int)
    coll_duns_active = [
        d for d in coll_duns_all if str(gl_dun_by_id[d]["uv60hgDW"]) in active_gl_raw_areas
    ]
    coll_duns_extra = [d for d in coll_duns_all if d not in set(coll_duns_active)]
    dungeon_remap: dict[str, str] = {}
    next_dun = max([980000] + [int(v) + 1 for v in pinned_dungeons.values()])
    for orig_d in coll_duns_active + coll_duns_extra:
        if orig_d in pinned_dungeons:
            served_d = pinned_dungeons[orig_d]
        else:
            while str(next_dun) in all_used_dun_ids:
                next_dun += 1
            served_d = str(next_dun)
            next_dun += 1
        dungeon_remap[orig_d] = served_d
        all_used_dun_ids.add(served_d)

    sp_m_remap: dict[str, str] = {
        str(k): str(v)
        for k, v in sp_challenge_doc["_meta"]["deterministic_remap_rules"][
            "colliding_active_gl_missions_raw_to_served"
        ].items()
    }
    all_used_mis_ids = jp_mis_ids | set(gl_mis_by_id) | set(pinned_missions.values())
    mission_remap: dict[str, str] = dict(sp_m_remap)
    for raw_m, served_m in sp_m_remap.items():
        assert raw_m in target_mids and raw_m in jp_mis_ids, f"unexpected sp_m_remap key: {raw_m}"
        if raw_m in pinned_missions:
            assert pinned_missions[raw_m] == served_m, (
                f"sp_m_remap shifted vs pinned v0.2.1: {raw_m} -> {served_m} != {pinned_missions[raw_m]}"
            )
        else:
            assert served_m not in all_used_mis_ids, f"sp_m_remap target collides: {served_m}"
        all_used_mis_ids.add(served_m)
    next_mis = max(
        [int(v) + 1 for v in mission_remap.values()]
        + [int(v) + 1 for v in pinned_missions.values()]
    )
    for raw_m in sorted(target_mids & jp_mis_ids, key=int):
        if raw_m in mission_remap:
            continue
        if raw_m in pinned_missions:
            served_m = pinned_missions[raw_m]
        else:
            while str(next_mis) in all_used_mis_ids:
                next_mis += 1
            served_m = str(next_mis)
            next_mis += 1
        mission_remap[raw_m] = served_m
        all_used_mis_ids.add(served_m)
    mission_remap_rev = {v: k for k, v in mission_remap.items()}

    base_icons = loader.base("F_ICON_MST")
    base_icon_by_id = {str(r["0HUPxDf1"]): r for r in base_icons}
    gl_icon_by_id = {str(r["0HUPxDf1"]): r for r in loader.gl("F_ICON_MST")}
    all_used_icon_ids = set(base_icon_by_id) | set(gl_icon_by_id)
    icon_remap: dict[str, str] = {}
    next_icon = 1600000001
    event_icon_refs: set[str] = set()
    for aid in standalone_areas:
        ic = str(gl_area_by_id[aid].get("0HUPxDf1", "")).strip()
        if ic and ic != "0":
            event_icon_refs.add(ic)
    for did in target_duns:
        for col in ("0HUPxDf1", "amG29ZFs"):
            ic = str(gl_dun_by_id[did].get(col, "")).strip()
            if ic and ic != "0":
                event_icon_refs.add(ic)
    for ic in sorted(event_icon_refs, key=int):
        if (
            ic in base_icon_by_id
            and ic in gl_icon_by_id
            and base_icon_by_id[ic].get("qtkvrS60") != gl_icon_by_id[ic].get("qtkvrS60")
        ):
            while str(next_icon) in all_used_icon_ids:
                next_icon += 1
            icon_remap[ic] = str(next_icon)
            all_used_icon_ids.add(str(next_icon))
            next_icon += 1

    log(
        f"      remaps: areas={len(area_remap)} (14 active + {len(area_remap)-14} extra), "
        f"dungeons={len(dungeon_remap)}, missions={len(mission_remap)} "
        f"(22 active + {len(mission_remap)-22} extra), icons={len(icon_remap)}"
    )

    log("[4/10] collecting full reward, recipe, ability, monster, AI, and emblem closures")
    base_items = loader.base("F_ITEM_MST")
    base_item_ex = loader.base("F_ITEM_EXPLAIN_MST")
    base_equips = loader.base("F_EQUIP_ITEM_MST")
    base_equip_ex = loader.base("F_EQUIP_ITEM_EXPLAIN_MST")
    base_materias = loader.base("F_MATERIA_MST")
    base_imps = loader.base("F_IMPORTANT_ITEM_MST")
    base_imp_ex = loader.base("F_IMPORTANT_ITEM_EXPLAIN_MST")
    base_recipes = loader.base("F_RECIPE_MST")
    base_recbooks = loader.base("F_RECIPE_BOOK_MST")
    base_abilities = loader.base("F_ABILITY_MST")
    base_ability_ex = loader.base("F_ABILITY_EXPLAIN_MST")
    base_effects = loader.base("F_EFFECT_MST")
    base_field_effects = loader.base("F_FIELD_EFFECT_MST")
    base_emblems = loader.base("F_EMBLEM_ITEM_MST")

    ex_item_ids = {str(r["tL6G9egd"]) for r in base_items}
    ex_item_ex_ids = {str(r["tL6G9egd"]) for r in base_item_ex}
    ex_equip_ids = {str(r["J1YX9kmM"]) for r in base_equips}
    ex_equip_ex_ids = {str(r["J1YX9kmM"]) for r in base_equip_ex}
    ex_mat_ids = {str(r["H5jBL0Vf"]) for r in base_materias}
    ex_imp_ids = {str(r["2dfixko3"]) for r in base_imps}
    ex_imp_ex_ids = {str(r["2dfixko3"]) for r in base_imp_ex}
    ex_rec_ids = {str(r["MpNE6gB5"]) for r in base_recipes}
    ex_recbook_ids = {str(r["staFu8U1"]) for r in base_recbooks}
    base_ab_by_id = {str(r["Ga5V42LZ"]): r for r in base_abilities}
    ex_ab_ex_ids = {str(r["Ga5V42LZ"]) for r in base_ability_ex}
    ex_eff_ids = {str(r["h5t4yBm2"]) for r in base_effects}
    ex_fe_ids = {str(r["Kj4V1iGe"]) for r in base_field_effects}
    ex_emblem_ids = {str(r["0w6XzofV"]) for r in base_emblems}

    gl_item_by_id = {str(r["tL6G9egd"]): r for r in loader.gl("F_ITEM_MST")}
    gl_item_ex_by_id = {str(r["tL6G9egd"]): r for r in loader.gl("F_ITEM_EXPLAIN_MST")}
    gl_equip_by_id = {str(r["J1YX9kmM"]): r for r in loader.gl("F_EQUIP_ITEM_MST")}
    gl_equip_ex_by_id = {str(r["J1YX9kmM"]): r for r in loader.gl("F_EQUIP_ITEM_EXPLAIN_MST")}
    gl_mat_by_id = {str(r["H5jBL0Vf"]): r for r in loader.gl("F_MATERIA_MST")}
    gl_imp_by_id = {str(r["2dfixko3"]): r for r in loader.gl("F_IMPORTANT_ITEM_MST")}
    gl_imp_ex_by_id = {str(r["2dfixko3"]): r for r in loader.gl("F_IMPORTANT_ITEM_EXPLAIN_MST")}
    gl_rec_by_id = {str(r["MpNE6gB5"]): r for r in loader.gl("F_RECIPE_MST")}
    gl_recbook_by_id = {str(r["staFu8U1"]): r for r in loader.gl("F_RECIPE_BOOK_MST")}
    gl_ab_by_id = {str(r["Ga5V42LZ"]): r for r in loader.gl("F_ABILITY_MST")}
    gl_ab_ex_by_id = {str(r["Ga5V42LZ"]): r for r in loader.gl("F_ABILITY_EXPLAIN_MST")}
    gl_eff_by_id = {str(r["h5t4yBm2"]): r for r in loader.gl("F_EFFECT_MST")}
    gl_fe_by_id = {str(r["Kj4V1iGe"]): r for r in loader.gl("F_FIELD_EFFECT_MST")}
    gl_emblem_by_id = {str(r["0w6XzofV"]): r for r in loader.gl("F_EMBLEM_ITEM_MST")}

    gl_usc_rows = loader.base("F_UNIT_SERIES_CHALLENGE_MST")
    gl_morale_mis = loader.base("F_MORALE_MISSION_MST")
    gl_morale_before = loader.base("F_MORALE_BEFORE_BATTLE_RULE_MST")
    gl_morale_in = loader.base("F_MORALE_IN_BATTLE_RULE_MST")
    gl_gambit = loader.base("F_TFA_GAMBIT_MST")
    gl_gambit_evt = loader.base("F_TFA_GAMBIT_EVENT_MST")

    ref_rewards: dict[str, set[str]] = defaultdict(set)

    for mid in target_mids:
        mr = gl_mis_by_id[mid]
        for v in mr.values():
            parse_reward_tokens(v, ref_rewards)
        b = resp.get(f"jnw49dUq@{mid}") or (ev_enc["missions"].get(mid) or {}).get("bundle")
        if isinstance(b, dict):
            for r in b.get("y35YvQjZ") or []:
                for col in DROP_COLS:
                    parse_reward_tokens(r.get(col), ref_rewards)
    for ch in gl_chal_rows:
        if str(ch.get("qo3PECw6")) in target_mids and str(ch.get("V36ygRYs")) not in STALE_COW_S1_CHALLENGES:
            parse_reward_tokens(ch.get("dX6cor8j"), ref_rewards)

    parse_reward_tokens(MISSION_9000405_FALLBACK_REWARD, ref_rewards)
    for rw in MISSION_10660804_FALLBACK_REWARDS:
        parse_reward_tokens(rw, ref_rewards)

    walk_json_rewards(clash_rewards, ref_rewards)
    walk_json_rewards(perm_shops, ref_rewards)

    for row in gl_usc_rows:
        parse_reward_tokens(row.get("dX6cor8j"), ref_rewards)

    for row in loader.gl("F_SEASON_EVENT_REWARD_MST"):
        pv = str(row.get("pvS5A4kE", ""))
        if pv.isdigit() and not (7000000 <= int(pv) < 8000000):
            parse_reward_tokens(row.get("dX6cor8j"), ref_rewards)
    for fn in ("raid_archive.json", "raid_rewards.json"):
        rp = upstream_dir / fn
        if rp.is_file():
            walk_json_rewards(json.loads(rp.read_text(encoding="utf-8")), ref_rewards)

    for row in sp_challenge_doc["rows"]:
        parse_reward_tokens(row.get("dX6cor8j"), ref_rewards)
    for gm in sp_challenge_doc["groups"]:
        parse_reward_tokens(gm.get("full_clear_reward"), ref_rewards)
        for lr in gm.get("panel_line_rewards") or ():
            parse_reward_tokens(lr, ref_rewards)

    ref_rewards["20"].update(tr_tables.get("F_ITEM_MST", {}).keys())
    ref_rewards["21"].update(tr_tables.get("F_EQUIP_ITEM_MST", {}).keys())
    ref_rewards["22"].update(tr_tables.get("F_MATERIA_MST", {}).keys())
    ref_rewards["23"].update(tr_tables.get("F_IMPORTANT_ITEM_MST", {}).keys())
    ref_rewards["60"].update(tr_tables.get("F_RECIPE_MST", {}).keys())
    ref_rewards["60"].update(tr_tables.get("F_RECIPE_BOOK_MST", {}).keys())

    v20_nv_ex_rows = loader.base("F_NV_EX_CLASS_UP_MST")
    v20_unit_cu_rows = loader.base("F_UNIT_CLASS_UP_MST")
    for row in v20_nv_ex_rows:
        parse_reward_tokens(row.get("KCk8u0am"), ref_rewards)
        parse_reward_tokens(row.get("dX6cor8j"), ref_rewards)
    for row in v20_unit_cu_rows:
        parse_reward_tokens(row.get("KCk8u0am"), ref_rewards)
        parse_reward_tokens(row.get("dX6cor8j"), ref_rewards)

    expanded_recipes: set[str] = set(ref_rewards["60"])
    changed = True
    while changed:
        changed = False
        for rid_rec in list(expanded_recipes):
            rec = gl_rec_by_id.get(rid_rec)
            if not rec:
                continue
            ok = str(rec.get("gak9Gb3N", "")).strip()
            oi = str(rec.get("6uIYE15X", "")).strip()
            if ok in VALID_REWARD_KINDS and oi.isdigit():
                if oi not in ref_rewards[ok]:
                    ref_rewards[ok].add(oi)
                    changed = True
                if ok == "60" and oi not in expanded_recipes:
                    expanded_recipes.add(oi)
                    changed = True
            for col in ("HS7V6Ww1", "SKz5q4NQ"):
                before = sum(len(v) for v in ref_rewards.values())
                parse_reward_tokens(rec.get(col), ref_rewards)
                if sum(len(v) for v in ref_rewards.values()) > before:
                    changed = True
        new_items_now = ref_rewards["20"] - ex_item_ids
        for rid_rec, rec in gl_rec_by_id.items():
            if rid_rec in ex_rec_ids or rid_rec in expanded_recipes:
                continue
            mats = str(rec.get("HS7V6Ww1", ""))
            for part in mats.split(","):
                segs = part.strip().split(":")
                if len(segs) >= 2 and segs[0] == "20" and segs[1] in new_items_now:
                    expanded_recipes.add(rid_rec)
                    ref_rewards["60"].add(rid_rec)
                    changed = True
                    break

    new_item_ids = sorted((ref_rewards["20"] - ex_item_ids) & set(gl_item_by_id), key=int)
    new_equip_ids = sorted((ref_rewards["21"] - ex_equip_ids) & set(gl_equip_by_id), key=int)
    new_mat_ids = sorted((ref_rewards["22"] - ex_mat_ids) & set(gl_mat_by_id), key=int)
    new_imp_ids = sorted((ref_rewards["23"] - ex_imp_ids) & set(gl_imp_by_id), key=int)
    new_rec_ids = sorted((expanded_recipes - ex_rec_ids) & set(gl_rec_by_id), key=int)
    new_recbook_ids = sorted((expanded_recipes - ex_recbook_ids) & set(gl_recbook_by_id), key=int)
    new_emblem_ids = sorted(set(gl_emblem_by_id) - ex_emblem_ids, key=int)
    new_fe_ids = sorted((SPEC_FIELD_EFFECT_IDS - ex_fe_ids) & set(gl_fe_by_id), key=int)

    log(
        f"      new rewards: items={len(new_item_ids)}, equips={len(new_equip_ids)}, "
        f"materias={len(new_mat_ids)}, important={len(new_imp_ids)}, "
        f"recipes={len(new_rec_ids)}, recbooks={len(new_recbook_ids)}, "
        f"emblems={len(new_emblem_ids)}, field_effects={len(new_fe_ids)}"
    )

    needed_ab_ids: set[str] = set(OP1027_ABILITY_IDS) | set(tr_tables.get("F_ABILITY_MST", {}).keys())
    for eid in new_equip_ids:
        row = gl_equip_by_id[eid]
        for col in EQUIP_ABILITY_COLS:
            for tok in NUM_RE.findall(str(row.get(col, ""))):
                if tok in gl_ab_by_id and tok != "0":
                    needed_ab_ids.add(tok)
    for mid_m in new_mat_ids:
        row = gl_mat_by_id[mid_m]
        for col in MATERIA_ABILITY_COLS:
            for tok in NUM_RE.findall(str(row.get(col, ""))):
                if tok in gl_ab_by_id and tok != "0":
                    needed_ab_ids.add(tok)
    for row in gl_morale_mis:
        for col in ("545813a0", "57f09e93"):
            for part in str(row.get(col, "")).split(","):
                aid = part.split(":")[0].strip()
                if aid and aid in gl_ab_by_id:
                    needed_ab_ids.add(aid)

    ab_queue = list(needed_ab_ids)
    while ab_queue:
        aid = ab_queue.pop()
        row = gl_ab_by_id.get(aid)
        if not row:
            continue
        for tok in NUM_RE.findall(str(row.get("Ha9G5sCS", ""))):
            if len(tok) >= 5 and tok in gl_ab_by_id and tok not in needed_ab_ids:
                needed_ab_ids.add(tok)
                ab_queue.append(tok)

    jp_ab_cols = list(base_abilities[0].keys())
    used_ab_ids = set(base_ab_by_id) | set(gl_ab_by_id) | set(v020_ability_remap.values()) | set(pinned_abilities.values())
    next_v021_ab = max(
        [9901001] + [int(v) + 1 for v in pinned_abilities.values() if int(v) >= 9901001]
    )
    v021_ability_remap: dict[str, str] = {}
    new_ability_rows: list[dict] = []
    ported_ab_orig_by_final: dict[str, str] = {}
    ab_reused_v20 = 0
    ab_reused_same = 0

    for aid in sorted(needed_ab_ids, key=lambda x: (len(x), x)):
        if aid not in gl_ab_by_id:
            continue
        if aid in v020_ability_remap:
            ab_reused_v20 += 1
            continue
        gl_row = gl_ab_by_id[aid]
        if aid not in base_ab_by_id:
            aligned = P.align_ability_row(gl_row, jp_ab_cols)
            new_ability_rows.append(aligned)
            ported_ab_orig_by_final[aid] = aid
            continue
        base_row = base_ab_by_id[aid]
        if P.ability_identity(gl_row, jp_ab_cols) == P.ability_identity(base_row, jp_ab_cols):
            ab_reused_same += 1
            continue
        if aid in pinned_abilities:
            new_id = pinned_abilities[aid]
        else:
            while str(next_v021_ab) in used_ab_ids:
                next_v021_ab += 1
            new_id = str(next_v021_ab)
            next_v021_ab += 1
        used_ab_ids.add(new_id)
        v021_ability_remap[aid] = new_id
        aligned = P.align_ability_row(gl_row, jp_ab_cols, new_id=new_id)
        new_ability_rows.append(aligned)
        ported_ab_orig_by_final[new_id] = aid

    ability_remap_all: dict[str, str] = {**v020_ability_remap, **v021_ability_remap}
    ab_replacer = P.make_token_replacer(ability_remap_all)

    for row in new_ability_rows:
        for col, val in list(row.items()):
            if isinstance(val, str) and col not in ("0HUPxDf1", "Ga5V42LZ", "G4L0YIB2"):
                row[col] = ab_replacer(val)

    log(
        f"      abilities: needed={len(needed_ab_ids)}, new_rows={len(new_ability_rows)}, "
        f"v020_remap_reused={ab_reused_v20}, same_reused={ab_reused_same}, "
        f"v021_new_remaps={len(v021_ability_remap)} ({v021_ability_remap})"
    )

    log("[5/10] constructing ported Area, Dungeon, Mission, Challenge, Switch, Capture, AI, Monster rows")
    orphan_bg_fb: dict[str, str] = {
        str(k): str(v) for k, v in (res_entries.get("orphan_battle_bg_fallback") or {}).items()
    }

    manifest_jp_titles = {
        str(it["served_area_id"]): P.safe_master_text(str(it["title_ko"]))
        for it in active_jp_items
        if it.get("title_ko")
    }
    manifest_gl_titles = {
        str(it["raw_area_id"]): P.safe_master_text(str(it["title_ko"]))
        for it in active_gl_items
        if it.get("title_ko")
    }

    jp_area_titles_updated = 0
    for row in base_areas:
        aid = str(row["uv60hgDW"])
        if aid in manifest_jp_titles:
            row["G4L0YIB2"] = manifest_jp_titles[aid]
            jp_area_titles_updated += 1

    def lookup_ko(table: str, orig_id: str, col: str, fallback: str = "") -> str:
        t_row = tr_tables.get(table, {}).get(orig_id)
        if t_row and isinstance(t_row.get(col), str) and t_row[col].strip():
            return P.safe_master_text(t_row[col])
        return P.safe_master_text(fallback)

    cow_season_banners: list[dict] = list(res_entries.get("cow_season_banners") or [])
    cow_icon_by_raw_area: dict[str, str] = {
        str(e["raw_area_id"]): str(e["icon_id"]) for e in cow_season_banners
    }
    ported_areas: list[dict] = []
    for orig_aid in sorted(standalone_areas, key=int):
        row = dict(gl_area_by_id[orig_aid])
        row["uv60hgDW"] = area_remap.get(orig_aid, orig_aid)
        ic = str(row.get("0HUPxDf1", "")).strip()
        if orig_aid in cow_icon_by_raw_area:
            row["0HUPxDf1"] = cow_icon_by_raw_area[orig_aid]
        elif ic in icon_remap:
            row["0HUPxDf1"] = icon_remap[ic]
        if orig_aid in manifest_gl_titles:
            row["G4L0YIB2"] = manifest_gl_titles[orig_aid]
        else:
            row["G4L0YIB2"] = lookup_ko("F_AREA_MST", orig_aid, "G4L0YIB2", row.get("G4L0YIB2", ""))
        ported_areas.append(row)

    tmpl_902 = {k: ("" if v is None else v) for k, v in gl_area_by_id["902"].items()}
    for split_aid in sorted(SPLIT_GL_AREA_SPEC, key=int):
        _, default_ko, icon_id = SPLIT_GL_AREA_SPEC[split_aid]
        assert split_aid not in jp_area_ids and split_aid not in gl_area_by_id, (
            f"split area ID collision: {split_aid}"
        )
        row = dict(tmpl_902)
        row["uv60hgDW"] = split_aid
        row["0HUPxDf1"] = icon_id
        row["G4L0YIB2"] = manifest_gl_titles.get(split_aid, P.safe_master_text(default_ko))
        row["juA0Z4m7"] = "0"
        ported_areas.append(row)

    cow_blue_pearl_dungeons = frozenset({"952701", "952801", "952901"})
    ported_dungeons: list[dict] = []
    for orig_did in sorted(target_duns, key=int):
        row = dict(gl_dun_by_id[orig_did])
        orig_aid = str(row["uv60hgDW"])
        row["U9iHsau3"] = dungeon_remap.get(orig_did, orig_did)
        row["uv60hgDW"] = SPLIT_GL_DUNGEON_TO_AREA.get(orig_did, area_remap.get(orig_aid, orig_aid))
        for col in ("0HUPxDf1", "amG29ZFs"):
            ic = str(row.get(col, "")).strip()
            if orig_aid in cow_icon_by_raw_area:
                row[col] = cow_icon_by_raw_area[orig_aid]
            elif ic in icon_remap:
                row[col] = icon_remap[ic]
        bg = str(row.get("DYTx1Is3", "")).strip()
        if bg in orphan_bg_fb:
            row["DYTx1Is3"] = orphan_bg_fb[bg]
        if orig_did in cow_blue_pearl_dungeons:
            existing_obtain = [x.strip() for x in str(row.get("4TMf2Kjy", "")).split(",") if x.strip()]
            if "20:1209002041" not in existing_obtain:
                existing_obtain.append("20:1209002041")
            row["4TMf2Kjy"] = ",".join(existing_obtain)
        row["G4L0YIB2"] = lookup_ko("F_DUNGEON_MST", orig_did, "G4L0YIB2", row.get("G4L0YIB2", ""))
        ported_dungeons.append(row)

    jp_res_typos_fixed = fix_jp_mission_resource_typos(base_missions)
    assert jp_res_typos_fixed == 3, f"expected 3 JP q4f9IdMs typos fixed, got {jp_res_typos_fixed}"
    ported_missions: list[dict] = []
    ported_story_missions: list[dict] = []
    cow_normalized_cnt = 0
    story_gqr3_normalized_cnt = 0
    orphan_bg_replaced = 0
    for orig_mid in sorted(target_mids, key=int):
        row = dict(gl_mis_by_id[orig_mid])
        orig_aid = str(row["uv60hgDW"])
        orig_did = str(row["U9iHsau3"])
        row["qo3PECw6"] = mission_remap.get(orig_mid, orig_mid)
        row["uv60hgDW"] = SPLIT_GL_DUNGEON_TO_AREA.get(orig_did, area_remap.get(orig_aid, orig_aid))
        row["U9iHsau3"] = dungeon_remap.get(orig_did, orig_did)
        is_cow_mission = str(row.get("gQR24kST")) == "50" or str(row.get("CQN15Hgr")) == "50"
        if is_cow_mission:
            row["gQR24kST"] = "0"
            row["CQN15Hgr"] = "0"
            cow_normalized_cnt += 1
            cow_tier = int(row.get("Z0EN6jSh") or 1)
            row["DYTx1Is3"] = cow_progressive_bg_id(orig_aid, cow_tier)
        else:
            bg = str(row.get("DYTx1Is3", "")).strip()
            if bg in orphan_bg_fb:
                row["DYTx1Is3"] = orphan_bg_fb[bg]
                orphan_bg_replaced += 1
        if orig_mid in recoverable_story_mids:
            if str(row.get("gQR24kST")) == "3":
                row["gQR24kST"] = "5"
                story_gqr3_normalized_cnt += 1
            row["8xi6Xvyk"] = "0"
        if orig_mid == "9000405":
            row["1x4bG2J8"] = append_reward_csv(
                str(row.get("1x4bG2J8", "")), (MISSION_9000405_FALLBACK_REWARD,)
            )
        elif orig_mid == "10660804":
            row["1x4bG2J8"] = append_reward_csv(
                str(row.get("1x4bG2J8", "")), MISSION_10660804_FALLBACK_REWARDS
            )
        default_title = GL_STORY_MISSION_KO.get(orig_mid, row.get("G4L0YIB2", ""))
        row["G4L0YIB2"] = lookup_ko("F_MISSION_MST", orig_mid, "G4L0YIB2", default_title)
        ported_missions.append(row)
        if orig_mid in recoverable_story_mids:
            ported_story_missions.append(row)

    # 5c2. Ported F_STORY_EVENT_MST (100 rows for the 8 GL story areas, remapping 6uIYE15X)
    base_story_events = loader.base("F_STORY_EVENT_MST")
    ported_story_events = build_ported_story_events(
        gl_story_events,
        base_story_events,
        recoverable_story_mids,
        mission_remap,
        ko_title_fn=lambda orig_mid, raw_t: lookup_ko(
            "F_MISSION_MST", orig_mid, "G4L0YIB2", GL_STORY_MISSION_KO.get(orig_mid, raw_t)
        ),
    )

    # 5d. Ported F_SWITCH_MST synthesis & reachability gate (pinning v0.2.1 IDs/bits)

    base_switches = loader.base("F_SWITCH_MST")
    jp_sw_by_id = {str(r["8vAYn3IX"]): r for r in base_switches}
    gl_sw_by_id = {str(r["8vAYn3IX"]): r for r in loader.gl("F_SWITCH_MST")}
    new_switch_rows, switch_remap = verify_and_sever_switches(
        ported_areas,
        ported_dungeons,
        ported_missions,
        jp_sw_by_id,
        gl_sw_by_id,
        base_missions,
        pinned=pinned_remap,
    )

    all_used_chal_ids = (
        set(jp_chal_ids)
        | {str(r["V36ygRYs"]) for r in gl_chal_rows}
        | set(pinned_challenges.values())
    )
    emitted_chal_pks = set(jp_chal_ids)
    next_chal = max([1200000001] + [int(v) + 1 for v in pinned_challenges.values()])
    challenge_remap: dict[str, str] = {}
    ported_challenges: list[dict] = []
    skipped_stale_cow_s1 = 0
    for ch in gl_chal_rows:
        orig_mid = str(ch.get("qo3PECw6", ""))
        if orig_mid not in target_mids:
            continue
        orig_cid = str(ch.get("V36ygRYs", ""))
        if orig_cid in STALE_COW_S1_CHALLENGES or orig_mid in COW_S1_RAW_MISSIONS:
            skipped_stale_cow_s1 += 1
            continue
        row = dict(ch)
        row["qo3PECw6"] = mission_remap.get(orig_mid, orig_mid)
        if orig_cid in emitted_chal_pks:
            if orig_cid in pinned_challenges and pinned_challenges[orig_cid] not in emitted_chal_pks:
                new_cid = pinned_challenges[orig_cid]
            else:
                while str(next_chal) in all_used_chal_ids:
                    next_chal += 1
                new_cid = str(next_chal)
                next_chal += 1
            all_used_chal_ids.add(new_cid)
            challenge_remap.setdefault(orig_cid, new_cid)
            row["V36ygRYs"] = new_cid
            emitted_chal_pks.add(new_cid)
        else:
            emitted_chal_pks.add(orig_cid)
        row["G4L0YIB2"] = lookup_ko("F_CHALLENGE_MST", orig_cid, "G4L0YIB2", row.get("G4L0YIB2", ""))
        if row.get("dX6cor8j"):
            row["dX6cor8j"] = _normalize_fixed_reward_rate(row["dX6cor8j"])
        ported_challenges.append(row)
    assert skipped_stale_cow_s1 == 20, f"expected 20 stale CoW S1 Behemoth challenges skipped, got {skipped_stale_cow_s1}"

    base_mon_dic = loader.base("F_MONSTER_DICTIONARY_MST")
    base_mon_ex = loader.base("F_MONSTER_DICTIONARY_EXPLAIN_MST")
    base_mon_ss = loader.base("F_MONSTER_SKILL_SET_MST")
    jp_mon_ids = {str(r["V9j8wJcC"]) for r in base_mon_dic}
    jp_mon_ex_ids = {str(r["V9j8wJcC"]) for r in base_mon_ex}
    jp_mon_ss_ids = {str(r["A5x02C6a"]) for r in base_mon_ss}

    gl_mon_dic_by_id = {str(r["V9j8wJcC"]): r for r in loader.gl("F_MONSTER_DICTIONARY_MST")}
    gl_mon_ex_by_id = {str(r["V9j8wJcC"]): r for r in loader.gl("F_MONSTER_DICTIONARY_EXPLAIN_MST")}
    gl_mon_ss_by_id = {str(r["A5x02C6a"]): r for r in loader.gl("F_MONSTER_SKILL_SET_MST")}

    new_mon_dic: list[dict] = []
    for mid_d in sorted(set(gl_mon_dic_by_id) - jp_mon_ids, key=int):
        row = dict(gl_mon_dic_by_id[mid_d])
        row["G4L0YIB2"] = lookup_ko("F_MONSTER_DICTIONARY_MST", mid_d, "G4L0YIB2", row.get("G4L0YIB2", ""))
        new_mon_dic.append(row)
    new_mon_ex: list[dict] = []
    for mid_d in sorted(set(gl_mon_ex_by_id) - jp_mon_ex_ids, key=int):
        row = dict(gl_mon_ex_by_id[mid_d])
        row["T7aEx3Mj"] = lookup_ko("F_MONSTER_DICTIONARY_EXPLAIN_MST", mid_d, "T7aEx3Mj", row.get("T7aEx3Mj", ""))
        row["VC9F3eJn"] = lookup_ko("F_MONSTER_DICTIONARY_EXPLAIN_MST", mid_d, "VC9F3eJn", row.get("VC9F3eJn", ""))
        new_mon_ex.append(row)
    new_mon_ss = [
        dict(gl_mon_ss_by_id[sid]) for sid in sorted(set(gl_mon_ss_by_id) - jp_mon_ss_ids, key=int)
    ]
    merged_mon_ids = jp_mon_ids | {str(r["V9j8wJcC"]) for r in new_mon_dic}

    base_captures = loader.base("F_CAPTURE_MST")
    jp_cap_pks = {str(r["1tA8EWxe"]) for r in base_captures}
    gl_cap_rows = loader.gl("F_CAPTURE_MST")
    all_used_cap_pks = set(jp_cap_pks) | {str(r["1tA8EWxe"]) for r in gl_cap_rows}
    emitted_cap_pks = set(jp_cap_pks)
    next_cap_pk = 2010000001
    capture_remap: dict[str, str] = {}
    ported_captures: list[dict] = []
    skipped_cap_bad_mon = 0
    for cap in gl_cap_rows:
        orig_mid = str(cap.get("qo3PECw6", ""))
        if orig_mid not in target_mids:
            continue
        mon_ref = str(cap.get("v7aU2jer", "")).split(":")[0].strip()
        if mon_ref and mon_ref != "0" and mon_ref not in merged_mon_ids:
            skipped_cap_bad_mon += 1
            continue
        row = dict(cap)
        orig_pk = str(row["1tA8EWxe"])
        row["qo3PECw6"] = mission_remap.get(orig_mid, orig_mid)
        if orig_pk in emitted_cap_pks or orig_mid in mission_remap:
            while str(next_cap_pk) in all_used_cap_pks:
                next_cap_pk += 1
            new_pk = str(next_cap_pk)
            all_used_cap_pks.add(new_pk)
            next_cap_pk += 1
            capture_remap.setdefault(orig_pk, new_pk)
            row["1tA8EWxe"] = new_pk
            emitted_cap_pks.add(new_pk)
        else:
            emitted_cap_pks.add(orig_pk)
        row["ABv20RFN"] = P.safe_master_text(str(row.get("ABv20RFN", "")))
        ported_captures.append(row)

    base_ai_rows = loader.base("F_AI_MST")
    jp_ai_by_id: dict[str, list[dict]] = defaultdict(list)
    for r in base_ai_rows:
        jp_ai_by_id[str(r["8a6gAwN9"])].append(r)
    gl_ai_by_id: dict[str, list[dict]] = defaultdict(list)
    for r in loader.gl("F_AI_MST"):
        gl_ai_by_id[str(r["8a6gAwN9"])].append(r)

    ref_ai_ids: set[str] = set()
    for mid in target_mids:
        b = resp.get(f"jnw49dUq@{mid}") or (ev_enc["missions"].get(mid) or {}).get("bundle")
        if isinstance(b, dict):
            for part in b.get("bV34YIJQ") or []:
                aid = str(part.get("8a6gAwN9", "")).strip()
                if aid and aid != "0":
                    ref_ai_ids.add(aid)
    # CoW Type 7 gambit rows replace the boss AI/skill-set with their xHZj7Va5 IDs, so the
    # merged F_AI_MST must carry those AI rows even though no baseline bundle references them.
    for gam_row in list(gl_gambit) + list(loader.gl("F_TFA_GAMBIT_MST")):
        if not isinstance(gam_row, dict):
            continue
        if str(gam_row.get("sx4kyW0i") or "") != "7":
            continue
        if str(gam_row.get("a4hXTIm0") or "") != "1":
            continue
        for tok in str(gam_row.get("xHZj7Va5") or "").split(","):
            aid = tok.strip()
            if aid.isdigit() and aid != "0":
                ref_ai_ids.add(aid)

    used_ai_ids = set(jp_ai_by_id) | set(gl_ai_by_id) | set(pinned_ai.values())
    next_ai = max([2070000001] + [int(v) + 1 for v in pinned_ai.values()])
    ai_remap: dict[str, str] = {}
    new_ai_rows: list[dict] = []
    ai_new_groups = 0
    for aid in sorted(ref_ai_ids, key=int):
        if aid not in gl_ai_by_id:
            continue
        if aid not in jp_ai_by_id:
            for r in gl_ai_by_id[aid]:
                new_ai_rows.append(dict(r))
            ai_new_groups += 1
        elif ai_group_signature(gl_ai_by_id[aid]) != ai_group_signature(jp_ai_by_id[aid]):
            if aid in pinned_ai:
                new_aid = pinned_ai[aid]
            else:
                while str(next_ai) in used_ai_ids:
                    next_ai += 1
                new_aid = str(next_ai)
                next_ai += 1
            used_ai_ids.add(new_aid)
            ai_remap[aid] = new_aid
            for r in gl_ai_by_id[aid]:
                cloned = dict(r)
                cloned["8a6gAwN9"] = new_aid
                new_ai_rows.append(cloned)

    log(
        f"      ported: areas={len(ported_areas)} (JP titles updated={jp_area_titles_updated}), "
        f"dungeons={len(ported_dungeons)}, missions={len(ported_missions)} (CoW norm={cow_normalized_cnt}, "
        f"orphan BG fixed={orphan_bg_replaced}), challenges={len(ported_challenges)} (stale S1 skipped={skipped_stale_cow_s1}), "
        f"switches_synth={len(new_switch_rows)}, captures={len(ported_captures)}, "
        f"ai_groups={ai_new_groups}+{len(ai_remap)} remapped"
    )

    log("[6/10] merging rewards, recipes, abilities, emblems, USC, morale, gambit, SP_CHALLENGE, resources")

    def resolve_ability_text(final_aid: str, orig_aid: str, raw_name: str, raw_desc: str) -> tuple[str, str]:
        ko_nm = tr_tables.get("F_ABILITY_MST", {}).get(orig_aid, {}).get("G4L0YIB2")
        ko_ds = tr_tables.get("F_ABILITY_EXPLAIN_MST", {}).get(orig_aid, {}).get("T7aEx3Mj")
        if not ko_nm and orig_aid in base_ab_by_id:
            ko_nm = str(base_ab_by_id[orig_aid].get("G4L0YIB2", "")).strip()
        if not ko_ds and orig_aid in ex_ab_ex_ids:
            base_ex_map = {str(r["Ga5V42LZ"]): str(r.get("T7aEx3Mj", "")) for r in base_ability_ex}
            ko_ds = base_ex_map.get(orig_aid, "").strip()
        en_nm = ft_ab_name.get(f"MST_ABILITY_NAME_{orig_aid}") or P.clean_text_whitespace(raw_name)
        en_ds = ft_ab_desc.get(f"MST_ABILITY_SHORTDESCRIPTION_{orig_aid}") or P.clean_text_whitespace(raw_desc)
        if not ko_nm and en_nm:
            ko_nm = (
                tr_by_cat.get("abilities", {}).get(en_nm)
                or tr_by_en.get(en_nm)
                or v020_by_en.get(en_nm)
                or en_nm
            )
        if not ko_ds and en_ds:
            ko_ds = (
                tr_by_cat.get("abilities_desc", {}).get(en_ds)
                or tr_by_en.get(en_ds)
                or v020_by_en.get(en_ds)
                or en_ds
            )
        return P.safe_master_text(ko_nm or ""), P.safe_master_text(ko_ds or "")

    item_ex_cols = list(base_item_ex[0].keys())
    new_items: list[dict] = []
    new_item_ex: list[dict] = []
    for iid in new_item_ids:
        row = dict(gl_item_by_id[iid])
        if iid in EXTRA_ITEM_KO:
            row["G4L0YIB2"] = P.safe_master_text(EXTRA_ITEM_KO[iid]["name"])
        else:
            en_nm = ft_item_name.get(f"MST_ITEM_NAME_{iid}") or str(row.get("G4L0YIB2", ""))
            row["G4L0YIB2"] = lookup_ko("F_ITEM_MST", iid, "G4L0YIB2", tr_by_en.get(en_nm, en_nm))
        new_items.append(row)
        if iid not in ex_item_ex_ids:
            ex_src = gl_item_ex_by_id.get(iid) or {c: "" for c in item_ex_cols}
            ex_row = {c: str(ex_src.get(c, "")) for c in item_ex_cols}
            ex_row["tL6G9egd"] = iid
            if iid in EXTRA_ITEM_KO:
                ex_row["T7aEx3Mj"] = P.safe_master_text(EXTRA_ITEM_KO[iid]["short"])
                ex_row["VC9F3eJn"] = P.safe_master_text(EXTRA_ITEM_KO[iid]["long"])
            else:
                en_s = ft_item_short.get(f"MST_ITEM_SHORTDESCRIPTION_{iid}") or ex_row.get("T7aEx3Mj", "")
                en_l = ft_item_long.get(f"MST_ITEM_LONGDESCRIPTION_{iid}") or ex_row.get("VC9F3eJn", "")
                ex_row["T7aEx3Mj"] = lookup_ko("F_ITEM_EXPLAIN_MST", iid, "T7aEx3Mj", tr_by_en.get(en_s, en_s))
                ex_row["VC9F3eJn"] = lookup_ko("F_ITEM_EXPLAIN_MST", iid, "VC9F3eJn", tr_by_en.get(en_l, en_l))
            new_item_ex.append(ex_row)

    equip_ex_cols = list(base_equip_ex[0].keys())
    new_equips: list[dict] = []
    new_equip_ex: list[dict] = []
    for eid in new_equip_ids:
        row = dict(gl_equip_by_id[eid])
        for col in EQUIP_ABILITY_COLS:
            if col in row and isinstance(row[col], str):
                row[col] = ab_replacer(row[col])
        ko_nm = lookup_ko("F_EQUIP_ITEM_MST", eid, "G4L0YIB2", row.get("G4L0YIB2", ""))
        row["G4L0YIB2"] = ko_nm
        if "cnLF6Cz1" in row:
            row["cnLF6Cz1"] = ko_nm
        new_equips.append(row)
        if eid not in ex_equip_ex_ids:
            ex_src = gl_equip_ex_by_id.get(eid) or {c: "" for c in equip_ex_cols}
            ex_row = {c: str(ex_src.get(c, "")) for c in equip_ex_cols}
            ex_row["J1YX9kmM"] = eid
            ex_row["T7aEx3Mj"] = lookup_ko("F_EQUIP_ITEM_EXPLAIN_MST", eid, "T7aEx3Mj", ex_row.get("T7aEx3Mj", ""))
            ex_row["VC9F3eJn"] = lookup_ko("F_EQUIP_ITEM_EXPLAIN_MST", eid, "VC9F3eJn", ex_row.get("VC9F3eJn", ""))
            new_equip_ex.append(ex_row)

    new_materias: list[dict] = []
    for mid_m in new_mat_ids:
        row = dict(gl_mat_by_id[mid_m])
        for col in MATERIA_ABILITY_COLS:
            if col in row and isinstance(row[col], str):
                row[col] = ab_replacer(row[col])
        ko_nm = lookup_ko("F_MATERIA_MST", mid_m, "G4L0YIB2", row.get("G4L0YIB2", ""))
        row["G4L0YIB2"] = ko_nm
        if "cnLF6Cz1" in row:
            row["cnLF6Cz1"] = ko_nm
        new_materias.append(row)

    imp_ex_cols = list(base_imp_ex[0].keys())
    new_imps: list[dict] = []
    new_imp_ex: list[dict] = []
    for iid in new_imp_ids:
        row = dict(gl_imp_by_id[iid])
        row["G4L0YIB2"] = lookup_ko("F_IMPORTANT_ITEM_MST", iid, "G4L0YIB2", row.get("G4L0YIB2", ""))
        new_imps.append(row)
        if iid not in ex_imp_ex_ids:
            ex_src = gl_imp_ex_by_id.get(iid) or {c: "" for c in imp_ex_cols}
            ex_row = {c: str(ex_src.get(c, "")) for c in imp_ex_cols}
            ex_row["2dfixko3"] = iid
            for col in ("T7aEx3Mj", "VC9F3eJn", "ShTbN3q9"):
                if col in ex_row:
                    ex_row[col] = lookup_ko("F_IMPORTANT_ITEM_EXPLAIN_MST", iid, col, ex_row.get(col, ""))
            new_imp_ex.append(ex_row)

    new_recipes: list[dict] = []
    for rid_rec in new_rec_ids:
        row = dict(gl_rec_by_id[rid_rec])
        if rid_rec in EXTRA_RECIPE_KO:
            row["VC9F3eJn"] = P.safe_master_text(EXTRA_RECIPE_KO[rid_rec]["desc"])
        else:
            row["VC9F3eJn"] = lookup_ko("F_RECIPE_MST", rid_rec, "VC9F3eJn", row.get("VC9F3eJn", ""))
        new_recipes.append(row)
    new_recbooks: list[dict] = []
    for rbid in new_recbook_ids:
        row = dict(gl_recbook_by_id[rbid])
        if rbid in EXTRA_RECIPE_KO:
            row["G4L0YIB2"] = P.safe_master_text(EXTRA_RECIPE_KO[rbid]["book"])
        else:
            row["G4L0YIB2"] = lookup_ko("F_RECIPE_BOOK_MST", rbid, "G4L0YIB2", row.get("G4L0YIB2", ""))
        new_recbooks.append(row)

    ab_ex_cols = list(base_ability_ex[0].keys())
    new_ability_ex: list[dict] = []
    for row in new_ability_rows:
        final_aid = str(row["Ga5V42LZ"])
        orig_aid = ported_ab_orig_by_final[final_aid]
        ex_src = gl_ab_ex_by_id.get(orig_aid) or {"Ga5V42LZ": orig_aid, "T7aEx3Mj": ""}
        ko_nm, ko_ds = resolve_ability_text(
            final_aid, orig_aid, str(row.get("G4L0YIB2", "")), str(ex_src.get("T7aEx3Mj", ""))
        )
        row["G4L0YIB2"] = ko_nm
        if "Ha9G5sCS" in row and "MST_ABILITY_PARAM_MSG_" in str(row["Ha9G5sCS"]):
            row["Ha9G5sCS"] = P.PARAM_MSG_RE.sub(
                lambda m: P.safe_master_text(
                    tr_by_en.get(ft_param_msg.get(m.group(0), ""), ft_param_msg.get(m.group(0), "")),
                    is_param_msg=True,
                ),
                str(row["Ha9G5sCS"]),
            )
        if final_aid not in ex_ab_ex_ids:
            ex_row = {c: "" for c in ab_ex_cols}
            ex_row["Ga5V42LZ"] = final_aid
            ex_row["T7aEx3Mj"] = ko_ds
            new_ability_ex.append(ex_row)
            ex_ab_ex_ids.add(final_aid)

    new_field_effects: list[dict] = []
    for fid in new_fe_ids:
        row = dict(gl_fe_by_id[fid])
        row["T7aEx3Mj"] = lookup_ko("F_FIELD_EFFECT_MST", fid, "T7aEx3Mj", row.get("T7aEx3Mj", ""))
        row["VC9F3eJn"] = lookup_ko("F_FIELD_EFFECT_MST", fid, "VC9F3eJn", row.get("VC9F3eJn", ""))
        new_field_effects.append(row)

    new_emblems: list[dict] = []
    for emid in new_emblem_ids:
        row = dict(gl_emblem_by_id[emid])
        row["G4L0YIB2"] = lookup_ko("F_EMBLEM_ITEM_MST", emid, "G4L0YIB2", row.get("G4L0YIB2", ""))
        row["T7aEx3Mj"] = lookup_ko("F_EMBLEM_ITEM_MST", emid, "T7aEx3Mj", row.get("T7aEx3Mj", ""))
        new_emblems.append(row)

    base_season_rew = loader.base("F_SEASON_EVENT_REWARD_MST")
    jp_ser_pks = {str(r["rYGk3Q7t"]) for r in base_season_rew}
    new_season_rew: list[dict] = []
    for row in loader.gl("F_SEASON_EVENT_REWARD_MST"):
        pv = str(row.get("pvS5A4kE", ""))
        pk = str(row.get("rYGk3Q7t", ""))
        if pv.isdigit() and not (7000000 <= int(pv) < 8000000) and pk not in jp_ser_pks:
            out_row = dict(row)
            if out_row.get("dX6cor8j"):
                out_row["dX6cor8j"] = _normalize_fixed_reward_rate(out_row["dX6cor8j"])
            new_season_rew.append(out_row)
            jp_ser_pks.add(pk)

    base_sp_chal = loader.base("F_SP_CHALLENGE_MST")
    jp_sp_cols = list(base_sp_chal[0].keys())
    jp_sp_pks = {str(r["V36ygRYs"]) for r in base_sp_chal}
    new_sp_chal: list[dict] = []
    for r in sp_challenge_doc["rows"]:
        qid = str(r["V36ygRYs"])
        assert qid not in jp_sp_pks, f"F_SP_CHALLENGE_MST PK collision: {qid}"
        assert list(r.keys()) == jp_sp_cols or set(r.keys()) == set(jp_sp_cols), (
            f"F_SP_CHALLENGE_MST column mismatch on {qid}"
        )
        out_r = {c: str(r[c]) for c in jp_sp_cols}
        if out_r.get("dX6cor8j"):
            out_r["dX6cor8j"] = _normalize_fixed_reward_rate(out_r["dX6cor8j"])
        new_sp_chal.append(out_r)
        jp_sp_pks.add(qid)
    assert len(new_sp_chal) == 553, f"expected 553 sp_challenge rows, got {len(new_sp_chal)}"

    merged_usc: list[dict] = []
    for row in gl_usc_rows:
        out_r = dict(row)
        orig_mid = str(out_r.get("qo3PECw6", ""))
        if orig_mid in mission_remap:
            out_r["qo3PECw6"] = mission_remap[orig_mid]
        merged_usc.append(out_r)

    merged_morale_mis: list[dict] = []
    for row in gl_morale_mis:
        out_r = dict(row)
        orig_mid = str(out_r.get("qo3PECw6", ""))
        if orig_mid in mission_remap:
            out_r["qo3PECw6"] = mission_remap[orig_mid]
        for col in ("545813a0", "57f09e93"):
            val = str(out_r.get(col) or "")
            if val:
                new_parts = []
                for part in val.split(","):
                    segs = part.split(":")
                    if segs and segs[0].strip() in ability_remap_all:
                        segs[0] = ability_remap_all[segs[0].strip()]
                    new_parts.append(":".join(segs))
                out_r[col] = ",".join(new_parts)
        merged_morale_mis.append(out_r)

    merged_morale_before: list[dict] = []
    for row in gl_morale_before:
        out_r = dict(row)
        rid = str(out_r.get("fdbe5c9b", ""))
        raw_key = str(out_r.get("6uvHX2JG", ""))
        if rid in tr_tables.get("F_MORALE_BEFORE_BATTLE_RULE_MST", {}):
            out_r["6uvHX2JG"] = lookup_ko("F_MORALE_BEFORE_BATTLE_RULE_MST", rid, "6uvHX2JG", raw_key)
        elif raw_key in ft_morale_before:
            en = ft_morale_before[raw_key]
            out_r["6uvHX2JG"] = P.safe_master_text(tr_by_en.get(en, en))
        merged_morale_before.append(out_r)

    merged_morale_in: list[dict] = []
    for row in gl_morale_in:
        out_r = dict(row)
        rid = str(out_r.get("bab41cb1", ""))
        raw_key = str(out_r.get("6uvHX2JG", ""))
        if rid in tr_tables.get("F_MORALE_IN_BATTLE_RULE_MST", {}):
            out_r["6uvHX2JG"] = lookup_ko("F_MORALE_IN_BATTLE_RULE_MST", rid, "6uvHX2JG", raw_key)
        elif raw_key in ft_morale_in:
            en = ft_morale_in[raw_key]
            out_r["6uvHX2JG"] = P.safe_master_text(tr_by_en.get(en, en))
        merged_morale_in.append(out_r)

    merged_gambit = [dict(r) for r in gl_gambit]
    merged_gambit_evt = [dict(r) for r in gl_gambit_evt]

    base_res = loader.base("F_RESOURCE_MST")
    res_pks = {str(r["9ZCEWn0z"]) for r in base_res}
    res_files = {str(r["pJ56sAEo"]) for r in base_res}
    new_res: list[dict] = []
    for r in res_entries["F_RESOURCE_MST"]:
        pk = str(r["9ZCEWn0z"])
        fn = str(r["pJ56sAEo"])
        if pk in res_pks or fn in res_files:
            continue
        new_res.append(dict(r))
        res_pks.add(pk)
        res_files.add(fn)

    unshipped_sp4_stubs = {
        **{str(rid): ("300", "999000101.cpk") for rid in (*range(127034, 127040), *range(127041, 127046))},
        "127040": ("200", "151010100.cpk"),
    }
    base_rmap: list[dict] = []
    repointed_sp4 = 0
    for r in loader.base("F_RESOURCE_MAP_MST"):
        row = dict(r)
        pk = str(row.get("Nnb20keZ") or "")
        if pk in unshipped_sp4_stubs:
            exp_kind, stub_cpk = unshipped_sp4_stubs[pk]
            assert str(row.get("dX0SkK3j")) == exp_kind, (
                f"F_RESOURCE_MAP_MST {pk} unexpected kind {row.get('dX0SkK3j')} != {exp_kind}"
            )
            row["pJ56sAEo"] = stub_cpk
            repointed_sp4 += 1
        base_rmap.append(row)
    assert repointed_sp4 == 12, f"expected 12 SP4 repointed rows, got {repointed_sp4}"
    rmap_pks = {str(r["Nnb20keZ"]) for r in base_rmap}
    new_rmap: list[dict] = []
    for r in res_entries["F_RESOURCE_MAP_MST"]:
        pk = str(r["Nnb20keZ"])
        if pk in rmap_pks:
            continue
        new_rmap.append(dict(r))
        rmap_pks.add(pk)

    # v0.2.2: add GL story CPK entries (900010*..900017*, 8800011*, 8900011*) + Area 1048 BGM 490002 + JP 3008/3020 35 entries
    gl_rmap_by_id = {str(r["Nnb20keZ"]): r for r in loader.gl("F_RESOURCE_MAP_MST")}
    story_rmap_rows = collect_story_resource_map_rows(
        gl_rmap_by_id,
        rmap_pks,
        res_pks,
        ported_story_missions,
        JP_EXTRA_STORY_RMAP_PREFIXES,
    )
    for r in story_rmap_rows:
        pk = str(r["Nnb20keZ"])
        assert pk not in rmap_pks, f"duplicate story F_RESOURCE_MAP_MST PK: {pk}"
        new_rmap.append(r)
        rmap_pks.add(pk)

    # v0.2.2: register Area 1048 BGM (490002, matching other 6 GL BGMs) + mapEffect_sg_common.cpk (9000522) in F_RESOURCE_MST
    gl_res_by_id = {str(r["9ZCEWn0z"]): r for r in loader.gl("F_RESOURCE_MST")}
    v022_res_rows = collect_v022_story_resource_mst_rows(gl_res_by_id, res_pks, res_files)
    for r in v022_res_rows:
        pk = str(r["9ZCEWn0z"])
        fn = str(r["pJ56sAEo"])
        assert pk not in res_pks and fn not in res_files, f"duplicate v0.2.2 F_RESOURCE_MST row: {pk} ({fn})"
        new_res.append(r)
        res_pks.add(pk)
        res_files.add(fn)

    base_bg = loader.base("F_BATTLE_BG_MST")
    bg_pks = {str(r["DYTx1Is3"]) for r in base_bg}
    new_bg: list[dict] = []
    for r in res_entries["F_BATTLE_BG_MST"]:
        pk = str(r["DYTx1Is3"])
        if pk in bg_pks:
            continue
        new_bg.append(dict(r))
        bg_pks.add(pk)
    for fb_bg in sorted(set(orphan_bg_fb.values())):
        if fb_bg not in bg_pks:
            tmpl = next((r for r in base_bg if str(r["DYTx1Is3"]) == "100021"), base_bg[0])
            alias = dict(tmpl)
            alias["DYTx1Is3"] = fb_bg
            new_bg.append(alias)
            bg_pks.add(fb_bg)

    icon_cols = list(base_icons[0].keys())
    have_icon_pks = set(base_icon_by_id)
    new_icons: list[dict] = []

    def add_icon_row(pk: str, name: str, filename: str) -> None:
        if pk in have_icon_pks:
            return
        row = {c: "" for c in icon_cols}
        row["0HUPxDf1"] = pk
        row["G4L0YIB2"] = P.safe_master_text(name)
        row["qtkvrS60"] = filename
        new_icons.append(row)
        have_icon_pks.add(pk)

    for orig_ic, new_ic in sorted(icon_remap.items(), key=lambda kv: int(kv[1])):
        src = gl_icon_by_id[orig_ic]
        add_icon_row(new_ic, str(src.get("G4L0YIB2", "")), str(src.get("qtkvrS60", "")))

    all_needed_icon_ids: set[str] = set(event_icon_refs)
    for rows_src in (new_items, new_equips, new_materias, new_imps, new_emblems, new_ability_rows):
        for r in rows_src:
            ic = str(r.get("0HUPxDf1", "")).strip()
            if ic and ic != "0":
                all_needed_icon_ids.add(ic)
    ICON_FILENAME_OVERRIDES: dict[str, str] = {
        "9000112": "event_992.png",
    }

    for ic in sorted(all_needed_icon_ids, key=int):
        if ic in icon_remap or ic in have_icon_pks:
            continue
        if ic in gl_icon_by_id:
            src = gl_icon_by_id[ic]
            fn = ICON_FILENAME_OVERRIDES.get(ic, str(src.get("qtkvrS60", "")))
            add_icon_row(ic, str(src.get("G4L0YIB2", "")), fn)

    for srow in res_entries.get("synthetic_F_ICON_MST") or []:
        ic = str(srow["0HUPxDf1"])
        add_icon_row(ic, str(srow.get("G4L0YIB2", "")), str(srow.get("qtkvrS60", "")))

    for crow in cow_season_banners:
        ic = str(crow["icon_id"])
        assert ic not in have_icon_pks, f"CoW season icon ID collision: {ic}"
        add_icon_row(ic, str(crow.get("title_ko", "")), str(crow["filename"]))

    base_rules = loader.base("F_RULE_MST")
    rule_cols = list(base_rules[0].keys())
    base_rule_ids = {str(r["Nd1B6ioG"]) for r in base_rules}
    gl_rule_by_id = {str(r["Nd1B6ioG"]): r for r in loader.gl("F_RULE_MST")}

    _ITEM_REQ_EXPLAIN_KO = (
        "이 퀘스트를 진행하려면 체력과는 별개로 <color=255:255:0>전용 아이템</color>이 필요합니다."
        "<br><br>　<br><color=255:165:0>【필요 아이템】</color><br><param=item1>　<param=require_num1>개"
    )
    _ITEM_REQ_SHORT_KO = "<param=item1>ｘ<param=require_num1>"
    GL_MISSION_RULE_KO_TEXT: dict[str, tuple[str, str, str]] = {
        "9001": ("다이아몬드 각성의 열쇠", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
        "9002": ("황금 각성 열쇠", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
        "9003": ("은빛 각성의 열쇠", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
        "9004": ("브론즈 각성의 열쇠", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
        "9056": ("럭키 세븐 기념 열쇠", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
        "10410101": ("월간 보상 던전 필요 아이템", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
        "10450101": ("월간 보상 던전 필요 아이템 (2021년 1월)", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
        "10520101": ("월간 보상 던전 필요 아이템 (2021년 2월)", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
        "10540101": ("월간 보상 던전 필요 아이템 (2021년 3월)", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
    }

    base_vc_conds = loader.base("F_VISION_CARD_ABILITY_ACT_COND_MST")
    vc_cond_cow_fixed = 0
    needed_rule_ids: set[str] = set()
    for r in base_vc_conds:
        txt = r.get("6uvHX2JG")
        if isinstance(txt, str) and "의지의 격돌" in txt:
            r["6uvHX2JG"] = txt.replace("의지의 격돌", "이계의 결전")
            vc_cond_cow_fixed += 1
        for rid in (t.strip() for t in str(r.get("9qQg2zjH", "")).split(",")):
            if rid and rid != "0" and rid not in base_rule_ids:
                needed_rule_ids.add(rid)
    for m in ported_missions:
        for rid in (t.strip() for t in str(m.get("Kn03YQLk", "")).split(",")):
            if rid and rid != "0" and rid not in base_rule_ids and rid in gl_rule_by_id:
                needed_rule_ids.add(rid)

    new_rules: list[dict] = []
    for rid in sorted(needed_rule_ids, key=int):
        assert rid in gl_rule_by_id, f"missing GL F_RULE_MST row for rule {rid}"
        src = gl_rule_by_id[rid]
        row = {c: ("" if src.get(c) is None else str(src.get(c))) for c in rule_cols}
        row["Pzn5h0Ga"] = P.remap_rule_condition(row.get("Pzn5h0Ga", ""))
        ko_override = P.GL_RULE_KO_TEXT.get(rid) or GL_MISSION_RULE_KO_TEXT.get(rid)
        if ko_override is not None:
            n_ko, e_ko, s_ko = ko_override
            row["G4L0YIB2"] = P.safe_master_text(n_ko)
            row["6uvHX2JG"] = P.safe_master_text(e_ko)
            row["rmhN3X5F"] = P.safe_master_text(s_ko)
        else:
            for col in ("G4L0YIB2", "6uvHX2JG", "rmhN3X5F"):
                row[col] = P.safe_master_text(row.get(col, ""))
        new_rules.append(row)

    normalized_nv_ex_rows, nv_ex_fix_stats = normalize_nv_ex_class_up_rewards(v20_nv_ex_rows)

    blue_pearl_updated = False
    for it_row in base_items + new_items:
        if str(it_row.get("tL6G9egd")) == "1209002041":
            it_row["9J6uRe8f"] = "99999"
            blue_pearl_updated = True
    assert blue_pearl_updated, "1209002041 (푸른 구슬) not found in F_ITEM_MST!"

    merged: dict[str, list[dict]] = {
        "F_AREA_MST": base_areas + ported_areas,
        "F_DUNGEON_MST": base_dungeons + ported_dungeons,
        "F_MISSION_MST": base_missions + ported_missions,
        "F_STORY_EVENT_MST": base_story_events + ported_story_events,
        "F_CHALLENGE_MST": base_challenges + ported_challenges,
        "F_SWITCH_MST": base_switches + new_switch_rows,
        "F_CAPTURE_MST": base_captures + ported_captures,
        "F_AI_MST": base_ai_rows + new_ai_rows,
        "F_ICON_MST": base_icons + new_icons,
        "F_MONSTER_DICTIONARY_MST": base_mon_dic + new_mon_dic,
        "F_MONSTER_DICTIONARY_EXPLAIN_MST": base_mon_ex + new_mon_ex,
        "F_MONSTER_SKILL_SET_MST": base_mon_ss + new_mon_ss,
        "F_FIELD_EFFECT_MST": base_field_effects + new_field_effects,
        "F_BATTLE_BG_MST": base_bg + new_bg,
        "F_RESOURCE_MST": base_res + new_res,
        "F_RESOURCE_MAP_MST": base_rmap + new_rmap,
        "F_ITEM_MST": base_items + new_items,
        "F_ITEM_EXPLAIN_MST": base_item_ex + new_item_ex,
        "F_EQUIP_ITEM_MST": base_equips + new_equips,
        "F_EQUIP_ITEM_EXPLAIN_MST": base_equip_ex + new_equip_ex,
        "F_MATERIA_MST": base_materias + new_materias,
        "F_IMPORTANT_ITEM_MST": base_imps + new_imps,
        "F_IMPORTANT_ITEM_EXPLAIN_MST": base_imp_ex + new_imp_ex,
        "F_RECIPE_MST": base_recipes + new_recipes,
        "F_RECIPE_BOOK_MST": base_recbooks + new_recbooks,
        "F_ABILITY_MST": base_abilities + new_ability_rows,
        "F_ABILITY_EXPLAIN_MST": base_ability_ex + new_ability_ex,
        "F_EMBLEM_ITEM_MST": base_emblems + new_emblems,
        "F_SEASON_EVENT_REWARD_MST": base_season_rew + new_season_rew,
        "F_SP_CHALLENGE_MST": base_sp_chal + new_sp_chal,
        "F_RULE_MST": base_rules + new_rules,
        "F_VISION_CARD_ABILITY_ACT_COND_MST": base_vc_conds,
        "F_NV_EX_CLASS_UP_MST": normalized_nv_ex_rows,
        "F_UNIT_SERIES_CHALLENGE_MST": merged_usc,
        "F_MORALE_MISSION_MST": merged_morale_mis,
        "F_MORALE_BEFORE_BATTLE_RULE_MST": merged_morale_before,
        "F_MORALE_IN_BATTLE_RULE_MST": merged_morale_in,
        "F_TFA_GAMBIT_MST": merged_gambit,
        "F_TFA_GAMBIT_EVENT_MST": merged_gambit_evt,
    }

    log("[7/10] running strict integrity, PK uniqueness, unsafe-char, and ZERO Null-Item gates")
    single_pks = {
        "F_AREA_MST": "uv60hgDW",
        "F_DUNGEON_MST": "U9iHsau3",
        "F_MISSION_MST": "qo3PECw6",
        "F_STORY_EVENT_MST": "4SWuwc0M",
        "F_CHALLENGE_MST": "V36ygRYs",
        "F_SWITCH_MST": "8vAYn3IX",
        "F_CAPTURE_MST": "1tA8EWxe",
        "F_ICON_MST": "0HUPxDf1",
        "F_MONSTER_DICTIONARY_MST": "V9j8wJcC",
        "F_MONSTER_DICTIONARY_EXPLAIN_MST": "V9j8wJcC",
        "F_MONSTER_SKILL_SET_MST": "A5x02C6a",
        "F_FIELD_EFFECT_MST": "Kj4V1iGe",
        "F_BATTLE_BG_MST": "DYTx1Is3",
        "F_RESOURCE_MST": "9ZCEWn0z",
        "F_RESOURCE_MAP_MST": "Nnb20keZ",
        "F_ITEM_MST": "tL6G9egd",
        "F_ITEM_EXPLAIN_MST": "tL6G9egd",
        "F_EQUIP_ITEM_MST": "J1YX9kmM",
        "F_EQUIP_ITEM_EXPLAIN_MST": "J1YX9kmM",
        "F_MATERIA_MST": "H5jBL0Vf",
        "F_IMPORTANT_ITEM_MST": "2dfixko3",
        "F_IMPORTANT_ITEM_EXPLAIN_MST": "2dfixko3",
        "F_RECIPE_MST": "MpNE6gB5",
        "F_RECIPE_BOOK_MST": "staFu8U1",
        "F_ABILITY_MST": "Ga5V42LZ",
        "F_ABILITY_EXPLAIN_MST": "Ga5V42LZ",
        "F_EMBLEM_ITEM_MST": "0w6XzofV",
        "F_SEASON_EVENT_REWARD_MST": "rYGk3Q7t",
        "F_SP_CHALLENGE_MST": "V36ygRYs",
        "F_RULE_MST": "Nd1B6ioG",
    }
    for tbl, pk_col in single_pks.items():
        pks = [str(r[pk_col]) for r in merged[tbl]]
        assert len(pks) == len(set(pks)), f"duplicate PK in {tbl} ({pk_col}): {len(pks)} vs {len(set(pks))}"

    v20_units = loader.base("F_UNIT_MST")
    v20_vcs = loader.base("F_VISION_CARD_MST")
    final_ab_ids = {str(r["Ga5V42LZ"]) for r in merged["F_ABILITY_MST"]}
    for old_a, new_a in v020_ability_remap.items():
        assert new_a in final_ab_ids, f"v0.2.0 remapped ability {old_a}->{new_a} lost!"
    assert "1500000005" in {str(r["H5jBL0Vf"]) for r in merged["F_MATERIA_MST"]}, "materia 1500000005 missing"

    unsafe_hits = []
    for tbl, new_list in (
        ("F_AREA_MST", ported_areas),
        ("F_DUNGEON_MST", ported_dungeons),
        ("F_MISSION_MST", ported_missions),
        ("F_STORY_EVENT_MST", ported_story_events),
        ("F_CHALLENGE_MST", ported_challenges),
        ("F_ITEM_MST", new_items),
        ("F_ITEM_EXPLAIN_MST", new_item_ex),
        ("F_EQUIP_ITEM_MST", new_equips),
        ("F_EQUIP_ITEM_EXPLAIN_MST", new_equip_ex),
        ("F_MATERIA_MST", new_materias),
        ("F_IMPORTANT_ITEM_MST", new_imps),
        ("F_IMPORTANT_ITEM_EXPLAIN_MST", new_imp_ex),
        ("F_RECIPE_MST", new_recipes),
        ("F_RECIPE_BOOK_MST", new_recbooks),
        ("F_ABILITY_MST", new_ability_rows),
        ("F_ABILITY_EXPLAIN_MST", new_ability_ex),
        ("F_EMBLEM_ITEM_MST", new_emblems),
        ("F_FIELD_EFFECT_MST", new_field_effects),
        ("F_SP_CHALLENGE_MST", new_sp_chal),
        ("F_ICON_MST", new_icons),
        ("F_RULE_MST", new_rules),
        ("F_VISION_CARD_ABILITY_ACT_COND_MST", base_vc_conds),
    ):
        for r in new_list:
            for col, val in r.items():
                if isinstance(val, str) and any(c in val for c in ('"', "\\", "\n", "\r")):
                    unsafe_hits.append((tbl, col, val[:50]))
    assert not unsafe_hits, f"unsafe wire characters found: {unsafe_hits[:5]}"

    merged_bg_ids = {str(r["DYTx1Is3"]) for r in merged["F_BATTLE_BG_MST"]}
    bad_bgs = [
        (r["qo3PECw6"], r["DYTx1Is3"])
        for r in ported_missions
        if str(r.get("DYTx1Is3", "")).strip() not in ("", "0")
        and str(r.get("DYTx1Is3", "")).strip() not in merged_bg_ids
    ]
    assert not bad_bgs, f"dangling battle BG refs on ported missions: {bad_bgs[:10]}"

    bad_cow = [
        r["qo3PECw6"]
        for r in ported_missions
        if str(r.get("gQR24kST")) == "50" or str(r.get("CQN15Hgr")) == "50"
    ]
    assert not bad_cow, f"unnormalized CoW missions: {bad_cow[:5]}"

    cow_s1_served_mids = {mission_remap[m] for m in COW_S1_RAW_MISSIONS}
    leaked_behemoth = [
        r["V36ygRYs"]
        for r in merged["F_CHALLENGE_MST"]
        if str(r.get("qo3PECw6")) in cow_s1_served_mids
    ]
    assert not leaked_behemoth, f"stale CoW S1 challenges leaked: {leaked_behemoth}"

    valid_by_kind = {
        "10": sorted({str(r["3HriTp6B"]) for r in v20_units}),
        "20": sorted({str(r["tL6G9egd"]) for r in merged["F_ITEM_MST"]}),
        "21": sorted({str(r["J1YX9kmM"]) for r in merged["F_EQUIP_ITEM_MST"]}),
        "22": sorted({str(r["H5jBL0Vf"]) for r in merged["F_MATERIA_MST"]}),
        "23": sorted({str(r["2dfixko3"]) for r in merged["F_IMPORTANT_ITEM_MST"]}),
        "27": sorted({str(r["5giCMUd2"]) for r in v20_vcs}),
        "60": sorted({str(r["staFu8U1"]) for r in merged["F_RECIPE_BOOK_MST"]}),
    }
    valid_sets = {k: set(v) for k, v in valid_by_kind.items()}
    merged_rec_ids = {str(r["MpNE6gB5"]) for r in merged["F_RECIPE_MST"]}

    null_items: list[tuple[str, str, str]] = []
    for k, ids in sorted(ref_rewards.items()):
        if k not in valid_sets:
            continue
        for iid in sorted(ids):
            if iid not in valid_sets[k]:
                null_items.append((k, iid, "missing_from_valid_ids"))
            if k == "60" and iid not in merged_rec_ids:
                null_items.append((k, iid, "missing_from_F_RECIPE_MST"))
    assert not null_items, f"Null-Item gate FAILED ({len(null_items)}): {null_items[:15]}"

    # 7g2. Hard EX/Unit awakening closure gate: 100% of ALL KCk8u0am and dX6cor8j entries
    # across ALL rows of F_NV_EX_CLASS_UP_MST and F_UNIT_CLASS_UP_MST must exist
    # in merged v0.2.1 masters AND jp_valid_ids.json (and F_RECIPE_MST for kind 60).
    assert len(normalized_nv_ex_rows) == len(v20_nv_ex_rows), f"unexpected F_NV_EX_CLASS_UP_MST rows: {len(normalized_nv_ex_rows)} != base {len(v20_nv_ex_rows)}"
    assert len(v20_unit_cu_rows) == 1924, f"unexpected F_UNIT_CLASS_UP_MST rows: {len(v20_unit_cu_rows)}"
    awakening_refs: dict[str, set[str]] = defaultdict(set)
    for tbl_rows in (normalized_nv_ex_rows, v20_unit_cu_rows):
        for r in tbl_rows:
            parse_reward_tokens(r.get("KCk8u0am"), awakening_refs)
            parse_reward_tokens(r.get("dX6cor8j"), awakening_refs)
    awakening_missing: list[tuple[str, str, str]] = []
    for k, ids in sorted(awakening_refs.items()):
        if k not in valid_sets:
            continue
        for iid in sorted(ids):
            if iid not in valid_sets[k]:
                awakening_missing.append((k, iid, "missing_from_valid_ids"))
            if k == "60" and iid not in merged_rec_ids:
                awakening_missing.append((k, iid, "missing_from_F_RECIPE_MST"))
    assert not awakening_missing, (
        f"EX/Unit awakening master closure gate FAILED ({len(awakening_missing)}): {awakening_missing[:15]}"
    )

    v20_vc_ids = {str(r["5giCMUd2"]) for r in v20_vcs}
    ex_display_broken: list[tuple[str, str, str, str]] = []
    for r in normalized_nv_ex_rows:
        raw = str(r.get("dX6cor8j") or "").strip()
        if not raw:
            continue
        toks = [t.strip() for t in raw.split(",") if t.strip()]
        f_segs = toks[0].split(":")
        fk, fid = f_segs[0], f_segs[1]
        kinds = [t.split(":")[0] for t in toks]
        if "27" in kinds:
            if fk != "27" or fid not in v20_vc_ids:
                ex_display_broken.append((str(r["JPW8Vs40"]), str(r["f8vk4JrD"]), raw, "vc_first_mismatch"))
            if "10" in kinds or "26" in kinds:
                ex_display_broken.append((str(r["JPW8Vs40"]), str(r["f8vk4JrD"]), raw, "state12_vc_conflict"))
        if ("10" in kinds or "26" in kinds) and fk not in ("10", "26"):
            ex_display_broken.append((str(r["JPW8Vs40"]), str(r["f8vk4JrD"]), raw, "reward_first_mismatch"))
        for t in toks:
            segs = t.split(":")
            if segs[0] == "20" and len(segs) >= 2 and segs[1] in DEAD_NV_EX_ITEM_IDS:
                ex_display_broken.append((str(r["JPW8Vs40"]), str(r["f8vk4JrD"]), raw, f"dead_item_{segs[1]}"))
    assert not ex_display_broken, (
        f"UnitExClassUpStatusScene display gate FAILED ({len(ex_display_broken)}): {ex_display_broken[:10]}"
    )

    dangling_abs: list[tuple[str, str, str]] = []
    for r in new_equips:
        for col in EQUIP_ABILITY_COLS:
            for tok in NUM_RE.findall(str(r.get(col, ""))):
                if tok in gl_ab_by_id and tok != "0" and tok not in final_ab_ids:
                    dangling_abs.append(("F_EQUIP_ITEM_MST", r["J1YX9kmM"], tok))
    for r in new_materias:
        for col in MATERIA_ABILITY_COLS:
            for tok in NUM_RE.findall(str(r.get(col, ""))):
                if tok in gl_ab_by_id and tok != "0" and tok not in final_ab_ids:
                    dangling_abs.append(("F_MATERIA_MST", r["H5jBL0Vf"], tok))
    for r in merged_morale_mis:
        for col in ("545813a0", "57f09e93"):
            for part in str(r.get(col) or "").split(","):
                a = part.split(":")[0].strip()
                if a and a not in final_ab_ids:
                    dangling_abs.append(("F_MORALE_MISSION_MST", r["qo3PECw6"], a))
    for a in OP1027_ABILITY_IDS:
        if a not in final_ab_ids:
            dangling_abs.append(("OP1027", a, a))
    assert not dangling_abs, f"dangling ability refs: {dangling_abs[:10]}"

    merged_emblem_ids = {str(r["0w6XzofV"]) for r in merged["F_EMBLEM_ITEM_MST"]}
    for s_obj in clash_rewards.get("seasons", {}).values():
        for lv_obj in s_obj.get("levels", {}).values():
            for em in lv_obj.get("emblems", []):
                assert str(em) in merged_emblem_ids, f"missing CoW emblem {em}"

    merged_rules_by_id = {str(r["Nd1B6ioG"]): r for r in merged["F_RULE_MST"]}
    missing_vc_rules = [
        (str(r["5giCMUd2"]), rid)
        for r in merged["F_VISION_CARD_ABILITY_ACT_COND_MST"]
        for rid in (t.strip() for t in str(r.get("9qQg2zjH", "")).split(","))
        if rid and rid != "0" and rid not in merged_rules_by_id
    ]
    assert not missing_vc_rules, f"missing F_RULE_MST IDs referenced by VCs: {missing_vc_rules[:10]}"
    missing_mission_rules = [
        (str(r["qo3PECw6"]), rid)
        for r in merged["F_MISSION_MST"]
        for rid in (t.strip() for t in str(r.get("Kn03YQLk", "")).split(","))
        if rid and rid != "0" and rid not in merged_rules_by_id
    ]
    assert not missing_mission_rules, (
        f"missing F_RULE_MST IDs referenced by missions: {missing_mission_rules[:10]}"
    )
    assert merged_rules_by_id["9502"]["Pzn5h0Ga"] == "1003:0:20023", (
        f"rule 9502 series remap failed: {merged_rules_by_id['9502']['Pzn5h0Ga']}"
    )
    unit_ids_set = {str(u["3HriTp6B"]) for u in v20_units}
    unit_series_set = {str(u.get("taQ69cIx", "")) for u in v20_units}
    unit_cat_set = {
        t.strip()
        for u in v20_units
        for t in str(u.get("GPUkhv72", "")).split(",")
        if t.strip()
    }
    for r in new_rules:
        rid = str(r["Nd1B6ioG"])
        clauses = [c for c in str(r.get("Pzn5h0Ga", "")).split("@") if c]
        assert clauses, f"ported GL rule {rid} has empty Pzn5h0Ga"
        for cl in clauses:
            parts = cl.split(":")
            ctype, vals = parts[0], parts[2:]
            if ctype == "1001":
                assert all(v in unit_ids_set for v in vals), f"rule {rid} unmatched unit(s): {cl}"
            elif ctype == "1003":
                assert all(v in unit_series_set for v in vals), f"rule {rid} unmatched series: {cl}"
            elif ctype == "1021":
                assert all(v in unit_cat_set for v in vals), f"rule {rid} unmatched category: {cl}"
    assert not any(
        "의지의 격돌" in str(r.get("6uvHX2JG", ""))
        for r in merged["F_VISION_CARD_ABILITY_ACT_COND_MST"]
    ), "legacy term '의지의 격돌' leaked in F_VISION_CARD_ABILITY_ACT_COND_MST"
    assert not any(
        "의지의 격돌" in str(r.get(col, ""))
        for r in merged["F_RULE_MST"]
        for col in ("G4L0YIB2", "6uvHX2JG", "rmhN3X5F")
    ), "legacy term '의지의 격돌' leaked in F_RULE_MST"

    if pinned_remap:
        cur_maps = {
            "areas": area_remap,
            "dungeons": dungeon_remap,
            "missions": mission_remap,
            "challenges": challenge_remap,
            "abilities": ability_remap_all,
            "ai": ai_remap,
            "switches": switch_remap,
        }
        shifted_ids: list[tuple[str, str, str, str]] = []
        for cat, cur_m in cur_maps.items():
            pin_m = pinned_remap.get(cat) or {}
            for k, old_v in pin_m.items():
                if k in cur_m and cur_m[k] != str(old_v):
                    shifted_ids.append((cat, k, str(old_v), cur_m[k]))
        assert not shifted_ids, f"v0.2.1 remap ID shift detected ({len(shifted_ids)}): {shifted_ids[:10]}"

        merged_sw_pos = {
            str(r["8vAYn3IX"]): (str(r["5opcUT9t"]), str(r["QLfe23bu"]))
            for r in merged["F_SWITCH_MST"]
        }
        shifted_bits: list[tuple[str, tuple[str, str], tuple[str, str] | None]] = []
        for sid, old_pair in (pinned_remap.get("switch_positions") or {}).items():
            want = (str(old_pair[0]), str(old_pair[1]))
            got = merged_sw_pos.get(str(sid))
            if got != want:
                shifted_bits.append((str(sid), want, got))
        assert not shifted_bits, (
            f"v0.2.1 F_SWITCH_MST bit-position shift detected ({len(shifted_bits)}): {shifted_bits[:10]}"
        )

        merged_mis_by_id = {str(r["qo3PECw6"]): r for r in merged["F_MISSION_MST"]}
        shifted_4b: list[tuple[str, str, str]] = []
        for mid, old_sid in (pinned_remap.get("mission_clear_switches") or {}).items():
            if mid not in merged_mis_by_id:
                shifted_4b.append((mid, str(old_sid), "<missing>"))
                continue
            got_sid = str(merged_mis_by_id[mid].get("dIPkNn61") or "")
            if got_sid != str(old_sid):
                shifted_4b.append((mid, str(old_sid), got_sid))
        assert not shifted_4b, (
            f"v0.2.1 mission clear switch shift detected ({len(shifted_4b)}): {shifted_4b[:10]}"
        )


    # 7i. v0.2.2 Story restoration integrity gate:
    # - ZERO period typos remaining in F_MISSION_MST.q4f9IdMs across ALL JP+GL missions
    # - 100% of restored GL story missions have gQR24kST='5', 8xi6Xvyk='0', valid F_STORY_EVENT_MST row(s),
    #   and every q4f9IdMs resource token resolves in merged F_RESOURCE_MST | F_RESOURCE_MAP_MST
    # - 100% of JP 3008/3020 story mission q4f9IdMs tokens resolve in merged F_RESOURCE_MST | F_RESOURCE_MAP_MST
    dot_q4_mids = [
        str(r["qo3PECw6"])
        for r in merged["F_MISSION_MST"]
        if "." in str(r.get("q4f9IdMs") or "")
    ]
    assert not dot_q4_mids, f"unfixed period typo in F_MISSION_MST.q4f9IdMs: {dot_q4_mids[:10]}"

    all_merged_res_ids = {str(r["9ZCEWn0z"]) for r in merged["F_RESOURCE_MST"]} | {
        str(r["Nnb20keZ"]) for r in merged["F_RESOURCE_MAP_MST"]
    }
    merged_se_by_mid: dict[str, list[dict]] = defaultdict(list)
    for r in merged["F_STORY_EVENT_MST"]:
        if str(r.get("Lxj5u3WB")) == "1":
            merged_se_by_mid[str(r.get("6uIYE15X", ""))].append(r)

    bad_story_missions: list[tuple[str, str]] = []
    for m in ported_story_missions:
        smid = str(m["qo3PECw6"])
        if str(m.get("gQR24kST")) != "5" or str(m.get("8xi6Xvyk")) != "0":
            bad_story_missions.append((smid, f"bad_gqr_or_waves:{m.get('gQR24kST')}/{m.get('8xi6Xvyk')}"))
        if smid not in merged_se_by_mid:
            bad_story_missions.append((smid, "missing_F_STORY_EVENT_MST"))
        for raw in str(m.get("q4f9IdMs") or "").split(","):
            rid = raw.strip()
            if rid and rid not in all_merged_res_ids:
                bad_story_missions.append((smid, f"missing_res:{rid}"))
    assert not bad_story_missions, f"v0.2.2 GL story integrity gate FAILED: {bad_story_missions[:10]}"

    missing_jp_3008_3020_res: list[tuple[str, str]] = []
    for m in base_missions:
        if str(m.get("uv60hgDW")) in ("3008", "3020") and str(m.get("gQR24kST")) == "3":
            for raw in str(m.get("q4f9IdMs") or "").split(","):
                rid = raw.strip()
                if rid and rid not in all_merged_res_ids:
                    missing_jp_3008_3020_res.append((str(m["qo3PECw6"]), rid))
    assert not missing_jp_3008_3020_res, (
        f"JP 3008/3020 missing F_RESOURCE_MAP_MST entries: {missing_jp_3008_3020_res[:10]}"
    )

    log(
        "      gates PASSED: PK unique, v0.2.0 preserved, 0 unsafe chars, 0 dangling BGs, "
        "0 stale CoW S1 challenges, 0 Null-Items across all reward/shop/quest/recipe sources, "
        "0 v0.2.1 ID/switch-bit shifts, 100 GL story cutscenes + JP 3008/3020 + 3 typos verified"
    )

    log("[8/10] writing gl_remap.json, jp_valid_ids.json, and static/mst_decoded/*.ndjson")
    gl_remap_doc = {
        "areas": dict(sorted(area_remap.items(), key=lambda kv: int(kv[0]))),
        "areas_rev": dict(sorted(area_remap_rev.items(), key=lambda kv: int(kv[0]))),
        "dungeons": dict(sorted(dungeon_remap.items(), key=lambda kv: int(kv[0]))),
        "missions": dict(sorted(mission_remap.items(), key=lambda kv: int(kv[0]))),
        "missions_rev": dict(sorted(mission_remap_rev.items(), key=lambda kv: int(kv[0]))),
        "challenges": dict(sorted(challenge_remap.items(), key=lambda kv: int(kv[0]))),
        "abilities": dict(sorted(ability_remap_all.items(), key=lambda kv: int(kv[0]))),
        "ai": dict(sorted(ai_remap.items(), key=lambda kv: int(kv[0]))),
        "switches": dict(sorted(switch_remap.items(), key=lambda kv: int(kv[0]))),
    }
    overlay_dir.mkdir(parents=True, exist_ok=True)
    gl_remap_path = overlay_dir / "gl_remap.json"
    gl_remap_path.write_text(
        json.dumps(gl_remap_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    valid_ids_path = overlay_dir / "jp_valid_ids.json"
    existing_valid = json.loads(valid_ids_path.read_text(encoding="utf-8"))
    new_valid_doc = {
        "kinds": valid_by_kind,
        "conflict_units": list(existing_valid.get("conflict_units") or []),
        "source": dict(existing_valid.get("source") or {}),
    }
    valid_ids_path.write_text(
        json.dumps(new_valid_doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )

    event_art_path = overlay_dir / "jp_event_art.json"
    if cow_season_banners and event_art_path.is_file():
        art_doc = json.loads(event_art_path.read_text(encoding="utf-8"))
        by_area = art_doc.setdefault("by_area", {})
        by_dungeon = art_doc.setdefault("by_dungeon", {})
        cow_fn_by_served_area = {
            str(e["served_area_id"]): str(e["filename"]) for e in cow_season_banners
        }
        cow_fn_by_raw_area = {
            str(e["raw_area_id"]): str(e["filename"]) for e in cow_season_banners
        }
        for sa, fn in cow_fn_by_served_area.items():
            by_area[sa] = fn
        by_area["992"] = "event_992.png"
        by_dungeon["99201"] = "event_992.png"
        for orig_did in sorted(target_duns, key=int):
            orig_aid = str(gl_dun_by_id[orig_did].get("uv60hgDW", ""))
            fn = cow_fn_by_raw_area.get(orig_aid)
            if fn:
                by_dungeon[orig_did] = fn
                served_did = dungeon_remap.get(orig_did, orig_did)
                by_dungeon[served_did] = fn
        event_art_path.write_text(
            json.dumps(art_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    cow_rewards_path = overlay_dir / "gl_cow_rewards.json"
    if cow_rewards_path.is_file():
        cow_doc = json.loads(cow_rewards_path.read_text(encoding="utf-8"))
        cap_by_raw_mid: dict[str, list[str]] = defaultdict(list)
        for cap_r in gl_cap_rows:
            c_mid = str(cap_r.get("qo3PECw6", ""))
            c_mon = str(cap_r.get("v7aU2jer", "")).split(":")[0].strip()
            if c_mid and c_mon and c_mon != "0":
                cap_by_raw_mid[c_mid].append(c_mon)

        m2c = cow_doc.get("mission_to_cow") or {}
        form_pairs_recorded = 0
        for sa, s_obj in (cow_doc.get("seasons") or {}).items():
            raw_aid = str(s_obj["raw_area_id"])
            tiers_sorted = sorted(s_obj.get("tiers") or [], key=lambda t: int(t["tier"]))
            assert len(tiers_sorted) == 5, f"CoW season {sa} expected 5 tiers, got {len(tiers_sorted)}"
            t1_rm = str(tiers_sorted[0]["raw_mission_id"])
            t5_rm = str(tiers_sorted[-1]["raw_mission_id"])
            t1_wbet = (ev_enc["missions"].get(t1_rm) or {}).get("bundle", {}).get("wbet57nF") or []
            t5_wbet = (ev_enc["missions"].get(t5_rm) or {}).get("bundle", {}).get("wbet57nF") or []

            f1_sp = f2_sp = None
            if len(t1_wbet) == 1 and len(t5_wbet) == 1:
                enc_sp = str(t1_wbet[0].get("V9j8wJcC") or "").strip()
                cap_f1 = (cap_by_raw_mid.get(t1_rm) or [""])[0]
                cap_f2 = (cap_by_raw_mid.get(t5_rm) or [""])[0]
                if enc_sp and enc_sp != cap_f1 and enc_sp != cap_f2:
                    f1_sp = enc_sp
                    f2_sp = str(int(enc_sp) + 1)
                else:
                    f1_sp, f2_sp = cap_f1, cap_f2
                assert f1_sp and f2_sp and f1_sp != f2_sp, (
                    f"invalid CoW form pair for season {sa} ({raw_aid}): {(f1_sp, f2_sp)}"
                )
                assert f1_sp in merged_mon_ids and f2_sp in merged_mon_ids, (
                    f"CoW sprite missing from F_MONSTER_DICTIONARY_MST for {sa}: {(f1_sp, f2_sp)}"
                )
                s_obj["form1_sprite"] = f1_sp
                s_obj["form2_sprite"] = f2_sp
                form_pairs_recorded += 1
            else:
                s_obj.pop("form1_sprite", None)
                s_obj.pop("form2_sprite", None)

            for t_obj in tiers_sorted:
                t_num = int(t_obj["tier"])
                bg_id = cow_progressive_bg_id(raw_aid, t_num)
                assert bg_id in merged_bg_ids, f"CoW progressive BG {bg_id} missing from F_BATTLE_BG_MST"
                t_obj["battle_bg_id"] = bg_id
                sm = str(t_obj["served_mission_id"])
                if sm in m2c:
                    m2c[sm]["battle_bg_id"] = bg_id
                    if f1_sp and f2_sp:
                        m2c[sm]["form1_sprite"] = f1_sp
                        m2c[sm]["form2_sprite"] = f2_sp
                    else:
                        m2c[sm].pop("form1_sprite", None)
                        m2c[sm].pop("form2_sprite", None)

        assert form_pairs_recorded == 34, f"expected 34 single-boss CoW form pairs, got {form_pairs_recorded}"
        cow_rewards_path.write_text(
            json.dumps(cow_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    static_out = out_dir / "static" / "mst_decoded"
    static_out.mkdir(parents=True, exist_ok=True)
    written_tables = sorted(merged.keys())
    for table in written_tables:
        dump_ndjson(static_out / f"{table}.ndjson", merged[table])

    log("[9/10] re-encoding modified Ver*_*.dat masters (round-trip exact verify)")
    mst_out = out_dir / "res" / "mst"
    mst_out.mkdir(parents=True, exist_ok=True)
    for stale_dat in mst_out.glob("Ver*_*.dat"):
        stale_dat.unlink()
    encoded_dats: list[str] = []
    bumped_dat_names: set[str] = set()
    encode_report: dict[str, object] = {}

    for table in written_tables:
        tk = tokens.get(table)
        if not tk:
            encode_report[table] = "server_ndjson_only (no JP token)"
            continue
        tok, key = tk
        bumped_ver = VERSION_BUMP.get(table)
        out_name = f"Ver{bumped_ver}_{tok}.dat" if bumped_ver is not None else None
        src = (loader.dev_dats_by_name.get(out_name) if out_name else None) or dat_files.get(tok)
        if src is None:
            encode_report[table] = "server_ndjson_only (no JP .dat)"
            continue
        if out_name is None:
            out_name = src.name
        else:
            bumped_dat_names.add(out_name)
        _, double = P.decode_dat(src.read_bytes(), key)
        rows = merged[table]
        data = P.encode_dat(rows, key, double)
        dst = mst_out / out_name
        dst.write_bytes(data)
        check_rows, _ = P.decode_dat(dst.read_bytes(), key)
        assert len(check_rows) == len(rows), f"{table} round-trip len mismatch"
        assert check_rows == rows, f"{table} round-trip content mismatch"
        encoded_dats.append(dst.name)
        encode_report[table] = {
            "file": dst.name,
            "rows": len(rows),
            "bytes": len(data),
            "sha256": P.sha256_bytes(data),
        }
    expected_mission_dat = f"Ver{VERSION_BUMP.get('F_MISSION_MST', 2029)}_24Eka6wL.dat"
    expected_rmap_dat = f"Ver{VERSION_BUMP.get('F_RESOURCE_MAP_MST', 766)}_B7LnP2TH.dat"
    expected_story_dat = f"Ver{VERSION_BUMP.get('F_STORY_EVENT_MST', 316)}_YW9MUm2H.dat"
    assert "Ver603_4b6NcpLo.dat" in encoded_dats, "F_SP_CHALLENGE_MST .dat missing!"
    assert expected_mission_dat in encoded_dats, f"F_MISSION_MST {expected_mission_dat} missing!"
    assert expected_rmap_dat in encoded_dats, f"F_RESOURCE_MAP_MST {expected_rmap_dat} missing!"
    assert expected_story_dat in encoded_dats, f"F_STORY_EVENT_MST {expected_story_dat} missing!"
    assert "Ver269_7s4egUBN.dat" in encoded_dats, "F_RULE_MST Ver269_7s4egUBN.dat missing!"
    assert "Ver199_jTGeKc87.dat" in encoded_dats, "F_VISION_CARD_ABILITY_ACT_COND_MST Ver199_jTGeKc87.dat missing!"
    assert "Ver431_0vf1STU2.dat" in encoded_dats, "F_NV_EX_CLASS_UP_MST Ver431_0vf1STU2.dat missing!"
    assert len(merged["F_RESOURCE_MAP_MST"]) == 5883, (
        f"expected 5883 F_RESOURCE_MAP_MST rows (5420 base + 313 stubs + 6 GL BGMs + 109 GL story [108 CPKs + 490002 BGM] + 35 JP 3008/3020), "
        f"got {len(merged['F_RESOURCE_MAP_MST'])}"
    )
    assert len(merged["F_MISSION_MST"]) == 19372, (
        f"expected 19372 F_MISSION_MST rows (17924 base + 1448 GL), got {len(merged['F_MISSION_MST'])}"
    )
    log(f"      re-encoded {len(encoded_dats)} .dat masters (all round-trip exact)")

    # ----------------------------------------------------------------------- #
    # [10/10] Package complete jpkr-gl-events-r1.zip + jpkr-v022-story-r1.zip & write summary.json
    # ----------------------------------------------------------------------- #
    log("[10/10] packaging jpkr-gl-events-r1.zip, jpkr-v022-story-r1.zip, and writing summary.json")
    flat_dir = v021_inputs_dir / "assets_pack" / "flat"
    required_cpks = (
        "monster_gl.cpk",
        "battleBg_gl.cpk",
        "item_gl_events.cpk",
        "spdungeon_gl.cpk",
    )
    for cpk_name in required_cpks:
        assert (flat_dir / cpk_name).is_file(), f"missing CPK in assets_pack/flat: {cpk_name}"
    bgm_files = sorted(p.name for p in flat_dir.glob("bgm_*.acb"))
    assert len(bgm_files) == 6, f"expected 6 v0.2.1 BGM .acb files, got {bgm_files}"

    story_assets = collect_v022_story_assets(v022_story_dir, story_rmap_rows)
    jp_story_cpks = story_assets["jp_cpks"]
    gl_story_cpks = story_assets["gl_cpks"]
    v022_extra_bgms = story_assets["extra_bgms"]
    v022_extra_cpks = story_assets["extra_cpks"]
    all_bgm_names = sorted(bgm_files + [p.name for p in v022_extra_bgms])
    assert len(all_bgm_names) == 7, f"expected 7 total GL BGMs (6 v0.2.1 + 1 Area 1048), got {all_bgm_names}"

    mst_ko_dats = sorted(
        d for d in encoded_dats if d in loader.dev_dats_by_name or d in bumped_dat_names
    )
    assert {"Ver1339_1Bj4oy5Q.dat", "Ver2029_24Eka6wL.dat", "Ver766_B7LnP2TH.dat"} <= set(mst_ko_dats), (
        f"missing expected ffbe/mst_ko overlap .dat(s): {mst_ko_dats}"
    )

    zip_path = out_dir / "jpkr-gl-events-r1.zip"
    story_zip_path = out_dir / "jpkr-v022-story-r1.zip"
    text_ext = (".json", ".ndjson", ".xml", ".csv", ".txt", ".py", ".fnt")

    def build_zip_archive(dest_zip: Path, items: list[tuple[Path, str]]) -> list[dict]:
        seen_targets: dict[str, str] = {}
        entries: list[dict] = []
        dest_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dest_zip, "w", allowZip64=True) as zout:
            for src, arcname in items:
                if not P._check_updater_destination(arcname):
                    raise RuntimeError(f"ZIP entry rejected by updater allowlist: {arcname}")
                target = P._updater_target_path(arcname)
                if target in seen_targets:
                    raise RuntimeError(
                        f"duplicate updater target {target}: {seen_targets[target]} vs {arcname}"
                    )
                seen_targets[target] = arcname
                info = zipfile.ZipInfo(arcname, date_time=(2000, 1, 1, 0, 0, 0))
                info.compress_type = (
                    zipfile.ZIP_DEFLATED if arcname.lower().endswith(text_ext) else zipfile.ZIP_STORED
                )
                info.external_attr = 0o100644 << 16
                with zout.open(info, "w", force_zip64=True) as dst, src.open("rb") as fh:
                    for block in iter(lambda: fh.read(4 * 1024 * 1024), b""):
                        dst.write(block)
                entries.append({
                    "arcname": arcname,
                    "target": target,
                    "bytes": src.stat().st_size,
                    "sha256": P.sha256_file(src),
                })
        with zipfile.ZipFile(dest_zip) as zchk:
            bad = zchk.testzip()
            assert bad is None, f"ZIP CRC failure in {dest_zip.name} on: {bad}"
        return entries

    v022_flat_items: list[tuple[Path, str]] = (
        [(p, "res/flat/" + p.name) for p in v022_extra_cpks]
        + [(p, "res/flat/" + p.name) for p in v022_extra_bgms]
        + [(p, "res/flat/" + p.name) for p in jp_story_cpks]
        + [(p, "res/flat/" + p.name) for p in gl_story_cpks]
    )
    master_and_static_items: list[tuple[Path, str]] = (
        [(mst_out / d, "res/mst/" + d) for d in sorted(encoded_dats)]
        + [(mst_out / d, "ffbe/mst_ko/" + d) for d in mst_ko_dats]
        + [(static_out / f"{t}.ndjson", f"static/mst_decoded/{t}.ndjson") for t in written_tables]
    )
    # Compact incremental delta pack (jpkr-v022-story-r1.zip) for existing v0.2.1 installs:
    # 157 story assets + only tables changed since v0.2.1 (V022_STORY_DELTA_TABLES union any actual hash diff).
    delta_tables: set[str] = set(V022_STORY_DELTA_TABLES) & set(written_tables)
    v021_static_dir = v021_inputs_dir / "static" / "mst_decoded"
    if v021_static_dir.is_dir() and v021_static_dir.resolve() != static_out.resolve():
        for tbl in written_tables:
            prev_nd = v021_static_dir / f"{tbl}.ndjson"
            cur_nd = static_out / f"{tbl}.ndjson"
            if not prev_nd.is_file() or P.sha256_file(prev_nd) != P.sha256_file(cur_nd):
                delta_tables.add(tbl)
    delta_tables_sorted = sorted(delta_tables)
    delta_dats_sorted = sorted(
        encode_report[t]["file"]
        for t in delta_tables_sorted
        if isinstance(encode_report.get(t), dict) and encode_report[t].get("file")
    )
    delta_mst_ko_dats = sorted(d for d in delta_dats_sorted if d in set(mst_ko_dats))

    full_zip_items: list[tuple[Path, str]] = (
        [(flat_dir / c, "res/flat/" + c) for c in required_cpks]
        + [(flat_dir / b, "res/flat/" + b) for b in bgm_files]
        + v022_flat_items
        + master_and_static_items
    )
    story_delta_items: list[tuple[Path, str]] = (
        v022_flat_items
        + [(mst_out / d, "res/mst/" + d) for d in delta_dats_sorted]
        + [(mst_out / d, "ffbe/mst_ko/" + d) for d in delta_mst_ko_dats]
        + [(static_out / f"{t}.ndjson", f"static/mst_decoded/{t}.ndjson") for t in delta_tables_sorted]
    )

    zip_entries: list[dict] = []
    story_zip_entries: list[dict] = []
    if not args.no_zip:
        zip_entries = build_zip_archive(zip_path, full_zip_items)
        story_zip_entries = build_zip_archive(story_zip_path, story_delta_items)

    summary = {
        "version": "v0.2.2",
        "base_sources": loader.sources,
        "scope": {
            "standalone_areas": len(standalone_areas),
            "active_vortex_gl_areas": len(active_gl_raw_areas),
            "shared_jp_areas": len(SPEC_SHARED_AREAS),
            "shared_gl_dungeons": len(shared_gl_duns),
            "total_dungeons": len(target_duns),
            "total_missions": len(target_mids),
            "gl_story_missions_total": len(recoverable_story_mids),
            "gl_story_missions_newly_restored": len(newly_restored_story_mids),
            "gl_story_events_ported": len(ported_story_events),
            "story_rmap_entries_added": len(story_rmap_rows),
            "v022_res_mst_entries_added": len(v022_res_rows),
            "jp_story_cpks_bundled": len(jp_story_cpks),
            "gl_story_cpks_bundled": len(gl_story_cpks),
            "jp_area_titles_synced": jp_area_titles_updated,
        },
        "remaps": {
            "areas": len(area_remap),
            "dungeons": len(dungeon_remap),
            "missions": len(mission_remap),
            "challenges": len(challenge_remap),
            "switches": len(switch_remap),
            "captures": len(capture_remap),
            "icons": icon_remap,
            "ai": ai_remap,
            "v020_abilities_loaded": len(v020_ability_remap),
            "v021_abilities_new_remaps": v021_ability_remap,
        },
        "special_fixes": {
            "cow_missions_normalized": cow_normalized_cnt,
            "story_gqr3_to_gqr5_normalized": story_gqr3_normalized_cnt,
            "jp_mission_resource_typos_fixed": jp_res_typos_fixed,
            "orphan_bgs_replaced": orphan_bg_replaced,
            "stale_cow_s1_behemoth_challenges_filtered": skipped_stale_cow_s1,
            "mission_9000405_fallback_added": MISSION_9000405_FALLBACK_REWARD,
            "mission_10660804_fallback_added": list(MISSION_10660804_FALLBACK_REWARDS),
            "captures_skipped_bad_mon": skipped_cap_bad_mon,
            "gl_vc_rules_ported": len(new_rules),
            "vc_act_cond_cow_term_fixed": vc_cond_cow_fixed,
            **nv_ex_fix_stats,
        },
        "table_counts": {t: len(merged[t]) for t in written_tables},
        "valid_ids_counts": {k: len(v) for k, v in valid_by_kind.items()},
        "encoded_dats_count": len(encoded_dats),
        "encoded_dats": sorted(encoded_dats),
        "mst_ko_dats": mst_ko_dats,
        "encode_report": encode_report,
        "pack": (
            {
                "file": zip_path.name,
                "bytes": zip_path.stat().st_size,
                "unpacked_bytes": sum(e["bytes"] for e in zip_entries),
                "sha256": P.sha256_file(zip_path),
                "entry_count": len(zip_entries),
                "cpks": list(required_cpks) + [p.name for p in v022_extra_cpks],
                "jp_story_cpks_count": len(jp_story_cpks),
                "gl_story_cpks_count": len(gl_story_cpks),
                "bgms": all_bgm_names,
                "mst_ko_dats": mst_ko_dats,
            }
            if not args.no_zip
            else None
        ),
        "story_delta_pack": (
            {
                "file": story_zip_path.name,
                "bytes": story_zip_path.stat().st_size,
                "unpacked_bytes": sum(e["bytes"] for e in story_zip_entries),
                "sha256": P.sha256_file(story_zip_path),
                "entry_count": len(story_zip_entries),
                "extra_cpks": [p.name for p in v022_extra_cpks],
                "extra_bgms": [p.name for p in v022_extra_bgms],
                "jp_story_cpks_count": len(jp_story_cpks),
                "gl_story_cpks_count": len(gl_story_cpks),
                "delta_tables": delta_tables_sorted,
                "delta_dats": delta_dats_sorted,
                "mst_ko_dats": delta_mst_ko_dats,
            }
            if not args.no_zip
            else None
        ),
    }
    summary_path = out_dir / "summary.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if not args.no_zip:
        log(
            f"DONE: {zip_path.name} ({zip_path.stat().st_size / 1e6:.2f} MB, "
            f"{len(zip_entries)} entries, sha256={summary['pack']['sha256'][:16]}...)"
        )
        log(
            f"DONE: {story_zip_path.name} ({story_zip_path.stat().st_size / 1e6:.2f} MB, "
            f"{len(story_zip_entries)} entries, sha256={summary['story_delta_pack']['sha256'][:16]}...)"
        )
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Exvius KR v0.2.2 GL Events & Story Restoration master data & packs")
    ap.add_argument("--main-root", type=Path, default=DEFAULT_MAIN_ROOT)
    ap.add_argument("--upstream-dir", type=Path, default=DEFAULT_UPSTREAM)
    ap.add_argument("--v020-dir", type=Path, default=DEFAULT_V020_DIR)
    ap.add_argument("--v021-inputs-dir", type=Path, default=None)
    ap.add_argument("--v022-story-dir", type=Path, default=DEFAULT_V022_STORY_DIR)
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--ko-dir", type=Path, default=DEFAULT_KO_DIR)
    ap.add_argument("--ko-mst-dir", type=Path, default=None)
    ap.add_argument("--dev-mst-dir", type=Path, default=None)
    ap.add_argument("--overlay-dir", type=Path, default=DEFAULT_OVERLAY_DIR)
    ap.add_argument("--no-zip", action="store_true")
    args = ap.parse_args()
    build_v021(args)


if __name__ == "__main__":
    main()
