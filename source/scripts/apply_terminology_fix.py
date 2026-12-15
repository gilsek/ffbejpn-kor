import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ROOT = ROOT / "translations"
DEFAULT_GLOSSARY = ROOT / "translations" / "canonical_glossary.json"
REGISTERED_FOLDERS = [
    "banners-ko", "battle-ko", "chapter1-ko", "events-ko", "gl-events-ko",
    "gl-units-ko", "items-ko", "jp_gacha", "map-ko", "masters-ko",
    "monster-skills-ko", "names-ko", "pilot-ko", "quests-ko", "reports",
    "server", "skills-ko", "story-gap-ko", "translation-gap", "tutorial-ko",
    "ui-ko", "unit-ko",
]
JP_FIELDS = {"source", "jp", "japanese", "speaker_jp", "english", "en", "src_name"}
KO_FIELDS = {"message", "ko", "korean", "translation", "dst", "dst_name", "name"}
PAIR_VARIANTS = [
    ("source", "message"),
    ("speaker_jp", "name"),
    ("jp", "ko"),
    ("japanese", "translation"),
    ("source", "translation"),
    ("japanese", "korean"),
    ("english", "korean"),
    ("en", "ko"),
    ("src_name", "dst_name"),
]
JP_RE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
HANGUL_RE = re.compile(r"[\uac00-\ud7a3]")
PARTICLE_STARTS = set("은는이가을를의와과도만로에에게한였뿐까다일인야님씨께서들")
MID_NEXT_BLOCKERS = {"리", "시"}
PARTICLE_SWAP = {"은": "는", "이": "가", "을": "를", "과": "와"}


def nfkc(text):
    return unicodedata.normalize("NFKC", text or "")


def has_jp(text):
    return bool(JP_RE.search(text or ""))


def has_hangul(text):
    return bool(HANGUL_RE.search(text or ""))


def is_hangul_char(ch):
    return bool(ch) and "\uac00" <= ch <= "\ud7a3"


def has_batchim(ch):
    if not is_hangul_char(ch):
        return False
    return (ord(ch) - 0xAC00) % 28 != 0


class Rule:
    def __init__(self, frm, to, mode, jp_key, jp_blockers):
        self.frm = frm
        self.to = to
        self.mode = mode
        self.jp_key = jp_key
        self.jp_blockers = jp_blockers


RULES_ALL = [
    Rule("악스타", "엑스타", "blind", "アクスター", ()),
    Rule("아크스타", "엑스타", "blind", "アクスター", ()),
    Rule("액스타", "엑스타", "blind", "アクスター", ()),
    Rule("아쿠스타", "엑스타", "blind", "アクスター", ()),
    Rule("엑시타", "엑스타", "blind", "アクスター", ()),
    Rule("엑스터", "엑스타", "blind", "アクスター", ()),
    Rule("그란셸트", "그랑셸트", "blind", "グランシェルト", ()),
    Rule("미도", "미드", "mid", "ミド", ("ミドリ", "ミッド", "ピラミッド", "ナイスミドル", "ミドル")),
    Rule("소환수", "환수", "paired", "幻獣", ()),
    Rule("비행선", "비공정", "paired", "飛空艇", ()),
    Rule('6.5주년 카운트다운 점보텐더', '6.5주년 카운트다운 자보텐더', "blind", '6.5周年カウントダウンジャボテンダー', ()),
    Rule('성실해 보이는 수인 여자', '성실해 보이는 수인 여성', "blind", '真面目そうな獣人女性', ()),
    Rule('그랑도르 메인 블록 2', '그란도르 메인 블록 2', "blind", 'グランドール メインブロック2', ()),
    Rule('바하무트&아수라의 환영', '바하무트 & 아수라의 환영', "blind", 'バハムート&阿修羅の幻影', ()),
    Rule('로레스탄 근교의 초원', '로레스탄 근교 초원', "blind", 'ローレスタン近郊の草原', ()),
    Rule('기지로 통하는 지름길', '기지로 가는 지름길', "blind", '基地への近道', ()),
    Rule('의지를 시험하는 산맥', '의지를 가늠하는 산맥', "blind", '意志を量る山脈', ()),
    Rule('바크나무스족(맨손)', '바크남스족(맨손)', "blind", 'バクナムス族(素手)', ()),
    Rule('허무룡 보아 밀레스', '허무룡 보아 미레스', "blind", '虚無竜ヴォア・ミーレス', ()),
    Rule('쾌활한 견습 모그리', '명랑한 견습 모그리', "blind", '陽気な見習いモーグリ', ()),
    Rule('장비 강화 이벤트', '무구 강화 이벤트', "blind", 'Equipment Enhancement Event', ()),
    Rule('에스타빌라의 수도', '에스타빌라 수도', "blind", 'エスタヴィラの都', ()),
    Rule('그랑셸트 성 내부', '그랑셸트 성내', "blind", 'グランシェルト城内', ()),
    Rule('몰라드 왕국 장군', '모라드 왕국 장군', "blind", 'モラード王国将軍', ()),
    Rule('일곱 빛깔의 가도', '일곱 빛깔 가도', "blind", '七色の街道', ()),
    Rule('맑고 투명한 암초', '맑고 깨끗한 암초', "blind", '清澄な岩礁', ()),
    Rule('정교한 머리장식', '우아한 머리장식', "blind", 'Exquisite Hairpiece', ()),
    Rule('버섯 캐는 남자', '버섯 따는 남자', "paired", 'キノコ採りの男', ()),
    Rule('샘플:H0512', '샘플: H0512', "blind", 'サンプル:H0512', ()),
    Rule('다르나키아 평원', '달나키아 평원', "blind", 'ダルナキア平原', ()),
    Rule('다크나이트 파인', '다크 나이트 파인', "blind", 'ダークナイト パイン', ()),
    Rule('모라크 아주머니', '모락 아주머니', "blind", 'モラクおばさん', ()),
    Rule('실력 있는 약사', '솜씨 좋은 약사', "blind", '腕のいい薬師', ()),
    Rule('강적: 엥겔스', '강적 엥겔스', "blind", 'The Formidable Engels', ()),
    Rule('변해가는 물가', '변모하는 물가', "blind", 'うつろう渚', ()),
    Rule('아줌마(파름)', '아주머니(파름)', "blind", 'おばさん(ファルム)', ()),
    Rule('액세서리 상점', '액세서리점', "blind", 'アクセサリ屋', ()),
    Rule('그란슬라 초원', '그란스라 초원', "blind", 'グランスラ草原', ()),
    Rule('콜로보스 암초', '코로보스 암초', "blind", 'コロボス岩礁', ()),
    Rule('콜로보스 습지', '코로보스 습지', "blind", 'コロボス湿地', ()),
    Rule('타이바스&이셰', '타이바스 & 이셰', "blind", 'タイヴァス&イシェ', ()),
    Rule('마를로 은신처', '마를로의 숨겨진 마을', "blind", 'マルロの隠し里', ()),
    Rule('십이무구의 방', '12무구의 방', "blind", '十二武具の間', ()),
    Rule('고화폐 수집가', '고대 주화 수집가', "blind", '古幣収集家', ()),
    Rule('대항 그란포트', '거대 항구 그랑포트', "blind", '大港グランポート', ()),
    Rule('고아원의 아이', '고아원 아이', "blind", '孤児院の子供', ()),
    Rule('허물어진 고성', '무너진 고성', "blind", '朽ちた古城', ()),
    Rule('수도 올데리온', '물의 도시 올데리온', "blind", '水都オルデリオン', ()),
    Rule('진・대마왕 번', '진・대마왕 버언', "blind", '真・大魔王バーン', ()),
    Rule('의용병의 동료', '의용병 동료', "blind", '義勇兵の仲間', ()),
    Rule('고고학자 남자', '고고학자 남성', "paired", '考古学者の男', ()),
    Rule('무지갯빛 청류', '무지개색 청류', "blind", '虹色の清流', ()),
    Rule('복수의 불꽃', '복수의 불길', "blind", 'Flame of Vengeance', ()),
    Rule('행운의 주괴', '행운의 금괴', "blind", 'Lucky Ingot', ()),
    Rule('덧없는 물가', '변모하는 물가', "blind", 'うつろう渚', ()),
    Rule('모라크 중년', '모락 중년', "blind", 'モラク中年', ()),
    Rule('란제트 유적', '란젤트 유적', "blind", 'ランゼルト遺跡', ()),
    Rule('레인&라스웰', '레인 & 라스웰', "blind", 'レイン&ラスウェル', ()),
    Rule('청명한 암초', '맑고 깨끗한 암초', "blind", '清澄な岩礁', ()),
    Rule('A·그리폰', 'A 그리폰', "blind", 'A・グリフォン', ()),
    Rule('A・하운드', 'A 하운드', "blind", 'A・ハウンド', ()),
    Rule('환수의 방', '초마석의 방', "blind", 'Chamber of Supercite', ()),
    Rule('여덟 맹세', '팔맹걸', "blind", 'Sworn Eight', ()),
    Rule('TITAN', '타이탄', "paired", 'TITAN', ()),
    Rule('하구레메탈', '하구레 메탈', "blind", 'はぐれメタル', ()),
    Rule('월른 기지', '워른 기지', "blind", 'ウォルン基地', ()),
    Rule('에리아 2', '에어리어 2', "blind", 'エリア2', ()),
    Rule('뚱보초코보', '뚱보 초코보', "blind", 'デブチョコボ', ()),
    Rule('토레드 강', '토레드강', "blind", 'トーレッド河', ()),
    Rule('상인 남자', '상인 남성', "paired", '商人の男性', ()),
    Rule('방랑 학자', '여행하는 학자', "paired", '旅の学者', ()),
    Rule('비밀 통로', '비밀 샛길', "paired", '秘密の抜け道', ()),
    Rule('광양자핵', '광양자 코어', "blind", 'Photon Core', ()),
    Rule('아줌마2', '아주머니2', "blind", 'おばさん2', ()),
    Rule('팜 왕국', '파름 왕국', "blind", 'ファルム王国', ()),
    Rule('극단원1', '극단원 1', "blind", '劇団員1', ()),
    Rule('극단원2', '극단원 2', "blind", '劇団員2', ()),
    Rule('극단원3', '극단원 3', "blind", '劇団員3', ()),
    Rule('극단원4', '극단원 4', "blind", '劇団員4', ()),
    Rule('흉포함', '비셔스', "paired", 'Vicious', ()),
    Rule('회상1', '회상 1', "blind", '回想1', ()),
    Rule('민가4', '민가 4', "blind", '民家4', ()),
    Rule('민가5', '민가 5', "blind", '民家5', ()),
    Rule('민가7', '민가 7', "blind", '民家7', ()),
    Rule('재료점', '소재점', "paired", '素材屋', ()),
    Rule('카뮤', '카뮈', "paired", 'カミュ', ()),
    Rule('수부', '선원', "paired", '水夫', ()),
]


class Replacer:
    def __init__(self, rules):
        self.rules = rules
        self.counts = Counter()
        self.holds = Counter()
        self.samples = []

    def jp_status(self, rule, contexts):
        blocked = False
        for ctx in contexts:
            if rule.jp_key in ctx:
                if any(bad in ctx for bad in rule.jp_blockers):
                    blocked = True
                else:
                    return "ok"
        return "blocked" if blocked else "missing"

    def add_sample(self, rel, rule, nxt):
        if len(self.samples) >= 40:
            return
        token = rule.frm + "+" + (nxt if nxt else "END")
        entry = (rel, rule.frm + "->" + rule.to, token)
        if entry not in self.samples:
            self.samples.append(entry)

    def replace_in_string(self, text, contexts, rel):
        if not text:
            return text
        current = text
        for rule in self.rules:
            if rule.frm not in current:
                continue
            out = []
            pos = 0
            idx = 0
            while True:
                found = current.find(rule.frm, idx)
                if found < 0:
                    break
                end = found + len(rule.frm)
                prev_ch = current[found - 1] if found > 0 else ""
                next_ch = current[end] if end < len(current) else ""
                after_next = current[end + 1] if end + 1 < len(current) else ""
                if is_hangul_char(prev_ch):
                    self.holds[(rule.frm, "prev_hangul")] += 1
                    out.append(current[pos:end])
                    pos = end
                    idx = end
                    continue
                status = self.jp_status(rule, contexts) if rule.mode in ("paired", "mid") else "ok"
                if rule.mode == "paired" and status != "ok":
                    reason = "jp_blocked" if status == "blocked" else "jp_unconfirmed"
                    self.holds[(rule.frm, reason)] += 1
                    out.append(current[pos:end])
                    pos = end
                    idx = end
                    continue
                if is_hangul_char(next_ch):
                    if rule.mode == "blind" and next_ch not in PARTICLE_STARTS:
                        self.holds[(rule.frm, "next_hangul")] += 1
                        out.append(current[pos:end])
                        pos = end
                        idx = end
                        continue
                    if rule.mode == "mid":
                        if status == "ok":
                            if next_ch in MID_NEXT_BLOCKERS:
                                self.holds[(rule.frm, "next_hangul")] += 1
                                out.append(current[pos:end])
                                pos = end
                                idx = end
                                continue
                        elif next_ch not in PARTICLE_STARTS:
                            self.holds[(rule.frm, "next_hangul")] += 1
                            out.append(current[pos:end])
                            pos = end
                            idx = end
                            continue
                particle_extra = ""
                skip = 0
                if has_batchim(rule.frm[-1]) != has_batchim(rule.to[-1]) and next_ch:
                    if next_ch in PARTICLE_SWAP and not is_hangul_char(after_next):
                        particle_extra = PARTICLE_SWAP[next_ch]
                        skip = 1
                    elif next_ch == "로" and not is_hangul_char(after_next):
                        particle_extra = "으로"
                        skip = 1
                out.append(current[pos:found])
                out.append(rule.to)
                if skip:
                    out.append(particle_extra)
                pos = end + skip
                idx = end + skip
                self.counts[rule.frm] += 1
                self.add_sample(rel, rule, next_ch)
            out.append(current[pos:])
            current = "".join(out)
        return current


def scan_value_spans(text):
    spans = []
    i = 0
    n = len(text)
    while i < n:
        if text[i] != '"':
            i += 1
            continue
        j = i + 1
        while j < n:
            if text[j] == "\\":
                j += 2
                continue
            if text[j] == '"':
                break
            j += 1
        end = j + 1
        k = end
        while k < n and text[k] in " \t\r\n":
            k += 1
        is_key = k < n and text[k] == ":"
        if not is_key:
            spans.append((i, end))
        i = end
    return spans


class JsonFixer:
    def __init__(self, replacer, glossary_keys, rel):
        self.replacer = replacer
        self.glossary_keys = glossary_keys
        self.rel = rel
        self.decisions = []

    def is_source_key(self, key, value):
        if has_jp(key):
            return True
        if key in self.glossary_keys:
            return True
        if has_hangul(value) and re.fullmatch(r"[A-Za-z0-9 .,'’\-]+", key or ""):
            if " " in key:
                return True
            if key.lower() in self.glossary_keys:
                return True
        return False

    def record(self, value, contexts, changeable):
        if changeable:
            new = self.replacer.replace_in_string(value, contexts, self.rel)
        else:
            new = value
        self.decisions.append((value, new))

    def walk(self, node, contexts, field_name, key_context):
        if isinstance(node, dict):
            local = list(contexts)
            if key_context and has_jp(key_context):
                local.append(key_context)
            row_jp = [node[f] for f in JP_FIELDS if isinstance(node.get(f), str)]
            ctx = local + row_jp
            paired_dst = set()
            for src_field, dst_field in PAIR_VARIANTS:
                if isinstance(node.get(src_field), str) and isinstance(node.get(dst_field), str):
                    paired_dst.add(dst_field)
            for key, value in node.items():
                if isinstance(value, str):
                    if key in JP_FIELDS:
                        self.record(value, ctx, False)
                    elif paired_dst:
                        self.record(value, ctx, key in paired_dst)
                    else:
                        vctx = ctx + ([str(key)] if self.is_source_key(str(key), value) else [])
                        self.record(value, vctx, True)
                else:
                    self.walk(value, ctx, str(key), str(key))
            return
        if isinstance(node, list):
            for item in node:
                self.walk(item, contexts, field_name, None)
            return
        if isinstance(node, str):
            self.record(node, contexts, field_name not in JP_FIELDS)


def fix_json_text(text, replacer, glossary_keys, rel):
    data = json.loads(text)
    fixer = JsonFixer(replacer, glossary_keys, rel)
    fixer.walk(data, [], None, None)
    spans = scan_value_spans(text)
    if len(spans) != len(fixer.decisions):
        raise ValueError("value span count mismatch: spans=" + str(len(spans)) + " decisions=" + str(len(fixer.decisions)))
    new_text = text
    changed = 0
    for idx in range(len(spans) - 1, -1, -1):
        start, end = spans[idx]
        old, new = fixer.decisions[idx]
        decoded = json.loads(text[start:end])
        if decoded != old:
            raise ValueError("value misalignment at span " + str(idx))
        if new != old:
            changed += 1
            new_text = new_text[:start] + json.dumps(new, ensure_ascii=False) + new_text[end:]
    if changed:
        json.loads(new_text)
    return new_text, changed


def detect_newline(text):
    return "\r\n" if "\r\n" in text else "\n"


def fix_csv_text(text, replacer, rel):
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return text, 0
    header_idx = None
    for idx, row in enumerate(rows):
        if row:
            header_idx = idx
            break
    if header_idx is None:
        return text, 0
    header = [c.strip().lstrip("\ufeff").lower() for c in rows[header_idx]]
    jp_cols = [i for i, name in enumerate(header) if name in ("jp", "japanese", "source", "src_name", "ja", "english", "en")]
    ko_cols = [i for i, name in enumerate(header) if name in KO_FIELDS]
    start = header_idx + 1
    if not jp_cols and not ko_cols:
        first = rows[header_idx]
        if len(first) >= 2 and has_jp(first[0]) and has_hangul(first[1]):
            jp_cols = [0]
            ko_cols = [1]
            start = header_idx + 1
        elif len(first) >= 1 and has_hangul(first[0]):
            ko_cols = [0]
            start = header_idx
        else:
            return text, 0
    elif not ko_cols:
        return text, 0
    new_rows = [list(r) for r in rows]
    changed = 0
    for ridx in range(start, len(rows)):
        row = rows[ridx]
        if not row:
            continue
        contexts = [row[c] for c in jp_cols if c < len(row) and isinstance(row[c], str)]
        row_changed = False
        for col in ko_cols:
            if col < len(row) and isinstance(row[col], str) and row[col]:
                new_val = replacer.replace_in_string(row[col], contexts, rel)
                if new_val != row[col]:
                    new_rows[ridx][col] = new_val
                    row_changed = True
        if row_changed:
            changed += 1
    if not changed:
        return text, 0
    lt = "\r\n" if "\r\n" in text else "\n"

    def render(data_rows):
        buf = io.StringIO()
        writer = csv.writer(buf, quoting=csv.QUOTE_MINIMAL, lineterminator=lt)
        writer.writerows(data_rows)
        return buf.getvalue()

    base = render(rows)
    stripped = base[:-len(lt)] if base.endswith(lt) else base
    if base == text:
        final = render(new_rows)
    elif stripped == text:
        final = render(new_rows)[:-len(lt)]
    else:
        raise ValueError("csv roundtrip mismatch")
    if list(csv.reader(io.StringIO(final))) != new_rows:
        raise ValueError("csv structure mismatch after rewrite")
    return final, changed


def fix_lines_text(text, replacer, glossary_keys, rel):
    newline = detect_newline(text)
    lines = text.split(newline)
    changed = 0
    out_lines = []
    for line in lines:
        if "\t" in line:
            parts = line.split("\t")
            new_parts = list(parts)
            row_changed = False
            if has_hangul(parts[0]) and not has_jp(parts[0]):
                new_val = replacer.replace_in_string(parts[0], [], rel)
                if new_val != parts[0]:
                    new_parts[0] = new_val
                    row_changed = True
            else:
                contexts = [parts[0]]
                for ci in range(1, len(parts)):
                    if has_hangul(parts[ci]):
                        new_val = replacer.replace_in_string(parts[ci], contexts, rel)
                        if new_val != parts[ci]:
                            new_parts[ci] = new_val
                            row_changed = True
            out_lines.append("\t".join(new_parts) if row_changed else line)
            if row_changed:
                changed += 1
        elif "," in line:
            src, dst = line.split(",", 1)
            if has_hangul(dst) and not has_hangul(src):
                new_val = replacer.replace_in_string(dst, [src], rel)
                if new_val != dst:
                    out_lines.append(src + "," + new_val)
                    changed += 1
                else:
                    out_lines.append(line)
            else:
                out_lines.append(line)
        else:
            out_lines.append(line)
    return newline.join(out_lines), changed


def collect_files(translations_root, glossary_path):
    present = []
    if translations_root.exists():
        present = sorted(p.name for p in translations_root.iterdir() if p.is_dir())
    scan_folders = [name for name in REGISTERED_FOLDERS if name in present]
    scan_folders += [name for name in present if name not in REGISTERED_FOLDERS]
    glossary_resolved = glossary_path.resolve()
    files = []
    for folder in scan_folders:
        base = translations_root / folder
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            if "__pycache__" in path.parts:
                continue
            try:
                if path.resolve() == glossary_resolved:
                    continue
            except Exception:
                pass
            if "_rejected" in path.name:
                continue
            if path.suffix.lower() in (".json", ".csv", ".tsv", ".txt"):
                files.append(path)
    return files


def load_glossary_keys(glossary_path):
    try:
        data = json.loads(Path(glossary_path).read_text(encoding="utf-8-sig"))
    except Exception:
        return set()
    keys = set()
    for raw_key in (data.get("terms") or {}).keys():
        keys.add(nfkc(str(raw_key)))
    return keys


def build_report(mode, files_scanned, per_file, replacer, errors):
    lines = []
    lines.append("용어 안전 치환 보고서")
    lines.append("모드: " + mode)
    lines.append("스캔 파일 수: " + str(files_scanned))
    lines.append("변경 파일 수: " + str(len(per_file)))
    lines.append("전체 치환 건수: " + str(sum(replacer.counts.values())))
    lines.append("")
    lines.append("=== 규칙별 치환 건수 ===")
    for rule in RULES_ALL:
        lines.append(rule.frm + " -> " + rule.to + " : " + str(replacer.counts.get(rule.frm, 0)))
    lines.append("")
    lines.append("=== 파일별 치환 건수 ===")
    for rel in sorted(per_file.keys()):
        lines.append(rel + " : " + str(per_file[rel]))
    lines.append("")
    lines.append("=== 보류 건수 ( 규칙 , 사유 ) ===")
    for key in sorted(replacer.holds.keys()):
        lines.append(key[0] + " , " + key[1] + " : " + str(replacer.holds[key]))
    lines.append("보류 합계: " + str(sum(replacer.holds.values())))
    lines.append("")
    lines.append("=== 샘플 ( 용어와 조사만 기록 ) ===")
    for rel, change, token in replacer.samples[:20]:
        lines.append(rel + " | " + change + " | " + token)
    lines.append("")
    lines.append("=== 오류 ===")
    if errors:
        for item in errors:
            lines.append(item)
    else:
        lines.append("없음")
    lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="확정 금지 변형 안전 치환 도구")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", default=None)
    parser.add_argument("--terms", default=None)
    parser.add_argument("--root", default=str(DEFAULT_ROOT))
    parser.add_argument("--glossary", default=str(DEFAULT_GLOSSARY))
    args = parser.parse_args()
    apply_mode = bool(args.apply)
    mode = "apply" if apply_mode else "dry-run"
    active = list(RULES_ALL)
    if args.terms:
        wanted = [t.strip() for t in args.terms.split(",") if t.strip()]
        known = {r.frm for r in RULES_ALL}
        unknown = [t for t in wanted if t not in known]
        if unknown:
            print("알 수 없는 용어: " + ", ".join(unknown), file=sys.stderr)
            return 2
        wanted_set = set(wanted)
        active = [r for r in RULES_ALL if r.frm in wanted_set]
    translations_root = Path(args.root)
    glossary_path = Path(args.glossary)
    glossary_keys = load_glossary_keys(glossary_path)
    replacer = Replacer(active)
    files = collect_files(translations_root, glossary_path)
    per_file = {}
    errors = []
    for path in files:
        rel = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
        before_counts = Counter(replacer.counts)
        try:
            raw = path.read_bytes()
            has_bom = raw.startswith(b"\xef\xbb\xbf")
            text = raw.decode("utf-8-sig")
            ext = path.suffix.lower()
            if ext == ".json":
                new_text, changed = fix_json_text(text, replacer, glossary_keys, rel)
            elif ext == ".csv":
                new_text, changed = fix_csv_text(text, replacer, rel)
            else:
                new_text, changed = fix_lines_text(text, replacer, glossary_keys, rel)
        except Exception as exc:
            errors.append(rel + " : " + exc.__class__.__name__ + " : " + str(exc)[:120])
            continue
        delta = sum(replacer.counts.values()) - sum(before_counts.values())
        if changed and delta > 0:
            per_file[rel] = delta
            if apply_mode:
                payload = (b"\xef\xbb\xbf" if has_bom else b"") + new_text.encode("utf-8")
                try:
                    path.write_bytes(payload)
                    if ext == ".json":
                        json.loads(path.read_text(encoding="utf-8-sig"))
                    elif ext == ".csv":
                        list(csv.reader(path.read_text(encoding="utf-8-sig").splitlines()))
                except Exception as exc:
                    errors.append(rel + " : 기록 후 검증 실패 : " + exc.__class__.__name__ + " : " + str(exc)[:120])
    report_text = build_report(mode, len(files), per_file, replacer, errors)
    print(report_text)
    if args.report:
        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(report_text, encoding="utf-8")
        print("보고서 출력: " + str(report_path))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
