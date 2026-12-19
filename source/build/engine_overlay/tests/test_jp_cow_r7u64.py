"""r7u64: 940007 morale-bar ticks/knob, mirrored passive bonus, Influences
labels + percent deltas + dividers, tier-5 boss banner, disclaimer margin.

Ground truth:
- Official GL 9.0.0 Influences rows show ±0.20% style deltas. At
  max_morale=20000 the raw deltas 20/25/15/10 map to 0.20/0.25/0.15/0.10%,
  i.e. delta * 200.0 / max_morale (half-gauge = the 100% reference).
- Screenshot bug: player 40% / enemy 160% printed "아군 ... +0%" because
  the summary only computed the player bonus. Mirrored: enemy bonus =
  (enemy_pct - 100) / 5 = (100 - player_pct) / 5, clamp 20, same for player.
- morale_mst_data.h rules are {type, side, value, cond_off, cond_cnt} with
  cond ids into kMoraleRuleConds. Type-2 buff groups (anchors in
  jp_morale.c morale_jp_op_to_rule_buff_id): first cond 1 = stat buff
  1..4 + mitigation 11, 5 = stat break 5..8, 12..19 ailment resist,
  23..30 elemental resist, 31..38 elemental imperil, 95..98 break resist.
  Every mission in the table must yield distinct labels under this map.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RFM = ROOT / 'build/static_patch/src/jp_cow_rfm.inc'
COW_C = ROOT / 'build/static_patch/src/jp_cow.c'
MORALE = ROOT / 'build/static_patch/src/jp_morale.c'
LOGIC = ROOT / 'build/static_patch/src/jp_morale_logic.h'
MST = ROOT / 'build/static_patch/src/morale_mst_data.h'
EXVKR = ROOT / 'build/static_patch/src/exvkr.h'
COW_CPK = ROOT / 'build/out/cow_ref/tfa_cow.cpk'

sys.path.insert(0, str(ROOT / 'build'))
sys.path.insert(0, str(ROOT / 'tools'))


def _define(src, name):
    m = re.search(rf'#define {name}\s+(-?\d+(?:\.\d+)?)f', src)
    assert m, name
    return float(m.group(1))


def _fn(src, name):
    for m in re.finditer(rf'static[^\n]*\b{name}\(', src):
        tail = src[m.start():m.start() + 400]
        brace, semi = tail.find('{'), tail.find(';')
        if brace >= 0 and (semi < 0 or brace < semi):
            return src[m.start():].split('\n}\n', 1)[0]
    raise AssertionError(f'definition not found: {name}')


def _passive(cur, mx):
    """Mirror of morale_passive_bonus in jp_morale_logic.h."""
    pct = max(0, min(cur, mx)) * 200 // mx if mx > 0 else 100
    if pct > 100:
        return min((pct - 100) // 5, 20), 1
    if pct < 100:
        return min((100 - pct) // 5, 20), 2
    return 0, 0


def _label(t, s, first, cnt):
    """Mirror of morale_trigger_label in jp_morale_logic.h."""
    pre = '[적] ' if s == 1 else ('[아군] ' if s == 2 else '[양측] ')
    if t == 1:
        noun = 'HP·MP 회복'
    elif t == 3:
        noun = '상태이상 부여'
    elif t == 4:
        noun = '약점 속성 피격'
    elif t == 5:
        noun = '전투 불능(KO)'
    elif t == 2:
        if first == 1:
            noun = '능력치 상승·피해 경감'
        elif first == 5:
            noun = '적 능력치 감소'
        elif 12 <= first <= 19:
            noun = '상태이상 내성 상승' if cnt >= 8 else '특정 상태이상 내성 상승'
        elif 23 <= first <= 30:
            noun = '속성 내성 상승' if cnt >= 8 else '일부 속성 내성 상승'
        elif 31 <= first <= 38:
            noun = '적 속성 내성 감소' if cnt >= 4 else '일부 적 속성 내성 감소'
        elif 95 <= first <= 98:
            noun = '능력치 감소 내성 상승'
        else:
            noun = f'기타 버프({first})'
    else:
        noun = '기타'
    return pre + noun


def _missions():
    text = MST.read_text(encoding='utf-8')

    def arr(name):
        return text.split(f'{name}[', 1)[1].split('= {', 1)[1].split('\n};', 1)[0]

    conds = [int(x) for x in re.findall(r'\d+', arr('kMoraleRuleConds'))]
    rules = [tuple(map(int, m)) for m in re.findall(
        r'\{(\d+), (\d+), (-?\d+), (\d+), (\d+)\}', arr('kMoraleInRules'))]
    idx = [int(x) for x in re.findall(r'\d+', arr('kMoraleMissionRuleIdx'))]
    missions = [tuple(map(int, m)) for m in re.findall(
        r'\{(-?\d+), (\d+), (-?\d+), (\d+), (\d+), (\d+), (\d+),', arr('kMoraleMissions'))]
    return conds, rules, idx, missions


def _mission_rows(mid_wanted):
    conds, rules, idx, missions = _missions()
    for (mid, mx, _init, _ex, ko, roff, rcnt, *_rest) in missions:
        if mid != mid_wanted:
            continue
        rows, seen = [], set()
        for i in range(rcnt):
            t, s, v, o, c = rules[idx[roff + i]]
            first = conds[o] if c else 0
            key = (t, s, v, first, c)
            if key in seen:
                continue
            seen.add(key)
            rows.append((t, s, v, first, c))
        return mx, ko, rows
    raise AssertionError(mid_wanted)


# ------------------------------------------------------------ passive bonus

def test_passive_bonus_mirrored_both_sides():
    logic = LOGIC.read_text(encoding='utf-8')
    assert 'morale_passive_bonus' in logic
    assert '(pct - 100) / 5' in logic and '(100 - pct) / 5' in logic
    assert 'morale_clampi(bonus, 0, 20)' in logic
    # screenshot case: player 40% (cur 4000 / max 20000) -> enemy +12%
    assert _passive(4000, 20000) == (12, 2)
    assert _passive(15000, 20000) == (10, 1)   # player 150% -> +10%
    assert _passive(10000, 20000) == (0, 0)    # neutral
    assert _passive(20000, 20000) == (20, 1)   # clamp cap
    assert _passive(0, 20000) == (20, 2)
    rfm = RFM.read_text(encoding='utf-8')
    init = _fn(rfm, 'cow_rfm_morale_init')
    assert 'morale_passive_bonus(g_mor_cur, g_mor_max, &side)' in init
    assert '적 공격+%d%%·방어+%d%%·마력+%d%%·정신+%d%%' in init
    assert '아군 공격+%d%%·방어+%d%%·마력+%d%%·정신+%d%%' in init
    assert '적용 중인 패시브 효과: 없음' in init
    assert 'pcol = c_orange' in init and 'pcol = c_sky' in init
    cow = COW_C.read_text(encoding='utf-8')
    assert 'c_sky[3] = {135, 206, 235}' in cow
    assert '#include "jp_morale_logic.h"' in cow


# -------------------------------------------------------------- delta pct

def test_delta_percent_formula_and_format():
    logic = LOGIC.read_text(encoding='utf-8')
    assert 'morale_delta_pct' in logic and '* 200.0 / (double)max' in logic
    for raw, want in ((20, '±0.20%'), (25, '±0.25%'), (15, '±0.15%'), (10, '±0.10%')):
        assert f'±{raw * 200.0 / 20000:.2f}%' == want
    assert f'±{500 * 200.0 / 20000:.2f}%' == '±5.00%'  # KO delta at max 20000
    body = _fn(RFM.read_text(encoding='utf-8'), 'cow_rfm_morale_draw_body')
    assert '"±%.2f%%"' in body
    assert 'morale_delta_pct(tr->value, g_mor_max)' in body
    assert 'morale_delta_pct(g_mor_ko_delta, g_mor_max)' in body
    assert '"±%d"' not in body  # raw integer deltas gone


# ---------------------------------------------------------- trigger labels

def test_trigger_labels_unique_for_every_mission():
    conds, rules, idx, missions = _missions()
    assert missions and rules
    for (mid, mx, _i, _e, _ko, roff, rcnt, *_r) in missions:
        labels, seen = [], set()
        for i in range(rcnt):
            t, s, v, o, c = rules[idx[roff + i]]
            first = conds[o] if c else 0
            key = (t, s, v, first, c)
            if key in seen:
                continue
            seen.add(key)
            if t == 5:
                continue  # drawn as the explicit KO row
            labels.append(_label(t, s, first, c))
        assert len(labels) == len(set(labels)), (mid, labels)


def test_cow_s1_labels_are_the_specific_gllike_texts():
    _mx, _ko, rows = _mission_rows(98000022)
    labels = [_label(t, s, f, c) for (t, s, v, f, c) in rows if t != 5]
    assert labels == [
        '[적] 약점 속성 피격',
        '[양측] 상태이상 부여',
        '[양측] 능력치 상승·피해 경감',
        '[양측] 적 능력치 감소',
        '[양측] HP·MP 회복',
        '[양측] 속성 내성 상승',
    ], labels
    rfm = RFM.read_text(encoding='utf-8')
    assert '버프·디버프' not in rfm and 'cow_morale_trigger_type_name' not in rfm
    assert 'morale_trigger_label(tr->type, tr->side, tr->cond_first, tr->cond_cnt' in rfm
    assert 'morale_trigger_label(5, 0, 0, 0' in rfm  # explicit KO row
    # detail API carries the condition group to the scene
    assert 'int cond_first;' in EXVKR.read_text(encoding='utf-8')
    morale = MORALE.read_text(encoding='utf-8')
    assert 'triggers[stored].cond_first = cond_first;' in morale
    assert 'kMoraleRuleConds[r->cond_off]' in morale


def test_influences_body_has_no_duplicate_passive_and_has_dividers():
    body = _fn(RFM.read_text(encoding='utf-8'), 'cow_rfm_morale_draw_body')
    tab1 = body.split('} else {', 1)[1]
    assert '적용 중인 패시브 효과' not in tab1  # summary line lives in init only
    assert '공격·방어·마력·정신·LB·모럴 스킬 배율은' not in tab1
    assert tab1.index('"조건"') < tab1.index('morale_trigger_label(5')  # header first
    assert tab1.count('eg_mission_line.png') >= 2  # under header + above rows
    assert 'COW_MOR_HEAD_Y + 28.0f' in tab1
    assert '570.0f, 4.0f' in tab1
    for tok in ('"조건"', '"사기 변화"', '430.0f', '180.0f', 'i < 12'):
        assert tok in tab1, tok


# ------------------------------------------------------------------- bar

def test_bar_knob_at_boundary_and_safe_end_ticks():
    init = _fn(RFM.read_text(encoding='utf-8'), 'cow_rfm_morale_init')
    assert 'float knob_x = 32.0f + enemy_w - 20.0f;' in init
    assert 'if (knob_x < 32.0f) knob_x = 32.0f;' in init
    assert 'if (knob_x > 568.0f) knob_x = 568.0f;' in init
    # boundary for the screenshot case (enemy 160% of 575 = x 492, knob 472..512)
    assert 32.0 + 575.0 * 0.8 - 20.0 == 472.0
    # r7u89: fixed centre 0 / 100% tick labels were replaced by real enemy/ally percentage
    # labels with dark shadow plus dynamic fill-boundary divider and threshold symbol markers.
    assert 'cow_label_fix(COW_MOR_L_HDR, "0", 280.0f,' not in init
    assert init.count('"100%"') == 0
    assert 'cow_label_fix_z(COW_MOR_L_HDR, lbuf, 36.5f, COW_MOR_BAR_Y - 11.0f, 84.0f, 28.0f, c_white, 1, 16, 6, 1)' in init
    assert 'cow_label_fix_z(COW_MOR_L_HDR, rbuf, 518.5f, COW_MOR_BAR_Y + 18.0f, 84.0f, 28.0f, c_white, 5, 16, 6, 1)' in init
    assert 'snprintf(rbuf, sizeof rbuf, "%d%%", pct);' in init
    assert 'cow_morale_bar_symbol_marker(COW_MOR_L_HDR, 1, g_mor_despairs[i].threshold_pct' in init
    assert 'cow_morale_bar_symbol_marker(COW_MOR_L_HDR, 0, g_mor_wills[i].threshold_pct' in init
    assert 'cow_rfm_spr_at("moralebar_blue.png", COW_MOR_L_HDR, 32.0f, COW_MOR_BAR_Y, 575.0f, 70.0f, 1)' in init
    assert 'cow_rfm_spr_at("moralebar_red.png", COW_MOR_L_HDR, 32.0f, COW_MOR_BAR_Y, enemy_w, 70.0f, 2)' in init
    # current percentages still shown by the big line above the bar
    assert '현재 아군 사기: %d%% · 적 사기: %d%%' in init


# ------------------------------------------------------------- banner/misc

def test_tier5_banner_uses_server_boss_name():
    init = _fn(RFM.read_text(encoding='utf-8'), 'cow_rfm_morale_init')
    assert 'cow_rfm_str("boss_name", "")' in init
    assert 'tier >= 5 && boss && boss[0]' in init
    assert '"%s 단계 %d 레벨 %d", boss, tier, lv' in init
    # tiers 1-4 keep the previous dune-name banner form
    assert '"미지의 %s 단계 %d 레벨 %d"' in init


def test_disclaimer_margin_and_card_fit():
    rfm = RFM.read_text(encoding='utf-8')
    disc = _define(rfm, 'COW_MOR_DISCLAIM_Y')
    y0 = _define(rfm, 'COW_MOR_ROW_Y0')
    pitch = _define(rfm, 'COW_MOR_ROW_H')
    card_h = _define(rfm, 'COW_MOR_CARD_H')
    assert disc == 1044.0
    assert y0 + 4 * pitch + card_h <= disc  # 5th card bottom still fits
    assert disc + 22.0 + 20.0 <= 1136.0      # both disclaimer lines on screen
    assert 1136.0 - (disc + 42.0) >= 40.0    # clear of the screen edge


def test_cpk_unchanged_384_entries():
    import port_gl_units as pgu
    _h, members, _b = pgu.read_cpk(COW_CPK.read_bytes())
    assert len(members) == 384
