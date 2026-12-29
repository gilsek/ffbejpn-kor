import argparse
import csv
import json
import re
import sys
import unicodedata
from collections import Counter, deque
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GLOSSARY = ROOT / "translations" / "canonical_glossary.json"
REGISTERED_FOLDERS = [
    "banners-ko", "battle-ko", "chapter1-ko", "events-ko", "gl-events-ko",
    "gl-units-ko", "items-ko", "jp_gacha", "map-ko", "masters-ko",
    "monster-skills-ko", "names-ko", "pilot-ko", "quests-ko", "reports",
    "server", "skills-ko", "story-gap-ko", "translation-gap", "tutorial-ko",
    "ui-ko", "unit-ko",
]
JP_RE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
HANGUL_RE = re.compile(r"[\uac00-\ud7a3]")
DISPLAY_PREFIX_RE = re.compile(r"^\[[^\]]*\]\s*")
MD_HASH = chr(35)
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


def nfkc(text):
    return unicodedata.normalize("NFKC", text or "")


def has_jp(text):
    return bool(JP_RE.search(text or ""))


def has_hangul(text):
    return bool(HANGUL_RE.search(text or ""))


class Automaton:
    def __init__(self, patterns):
        self.patterns = list(patterns)
        self.goto = [{}]
        self.fail = [0]
        self.out = [[]]
        for idx, pattern in enumerate(self.patterns):
            node = 0
            for ch in pattern:
                nxt = self.goto[node].get(ch)
                if nxt is None:
                    nxt = len(self.goto)
                    self.goto[node][ch] = nxt
                    self.goto.append({})
                    self.fail.append(0)
                    self.out.append([])
                node = nxt
            self.out[node] = self.out[node] + [idx]
        queue = deque()
        for ch, node in self.goto[0].items():
            self.fail[node] = 0
            self.out[node] = self.out[node] + self.out[0]
            queue.append(node)
        while queue:
            node = queue.popleft()
            for ch, nxt in self.goto[node].items():
                fallback = self.fail[node]
                while fallback and ch not in self.goto[fallback]:
                    fallback = self.fail[fallback]
                self.fail[nxt] = self.goto[fallback].get(ch, 0)
                self.out[nxt] = self.out[nxt] + self.out[self.fail[nxt]]
                queue.append(nxt)

    def find_all(self, text):
        found = []
        node = 0
        for pos, ch in enumerate(text):
            while node and ch not in self.goto[node]:
                node = self.fail[node]
            node = self.goto[node].get(ch, 0)
            for pidx in self.out[node]:
                pattern = self.patterns[pidx]
                found.append((pos - len(pattern) + 1, pos + 1, pidx))
        return found

    def find_longest(self, text):
        matches = self.find_all(text)
        if not matches:
            return []
        matches.sort(key=lambda m: (-(m[1] - m[0]), m[0]))
        accepted = []
        occupied = []
        for start, end, pidx in matches:
            overlap = False
            for a, b in occupied:
                if start < b and a < end:
                    overlap = True
                    break
            if overlap:
                continue
            occupied.append((start, end))
            accepted.append((start, end, pidx))
        accepted.sort(key=lambda m: m[0])
        return accepted


def mask_compounds(text, compound_kos):
    masked = text
    for ko in compound_kos:
        if ko and ko in masked:
            masked = masked.replace(ko, " " * len(ko))
    return masked


class RowCollector:
    def __init__(self, terms):
        self.terms = terms
        self.paired = []
        self.ko_only = []

    def is_source_key(self, key, value):
        if has_jp(key):
            return True
        if key in self.terms:
            return True
        if has_hangul(value) and re.fullmatch(r"[A-Za-z0-9 .,'’\-]+", key or ""):
            if " " in key:
                return True
            if key.lower() in self.terms:
                return True
        return False

    def walk(self, node, rel_file, folder, key_path, field_name=None):
        if isinstance(node, dict):
            emitted = False
            row_key = str(node.get("ffbe_id") or node.get("id") or node.get("translation_id") or key_path)
            for src_field, dst_field in PAIR_VARIANTS:
                src = node.get(src_field)
                dst = node.get(dst_field)
                if isinstance(src, str) and isinstance(dst, str) and src.strip():
                    if src_field == "en" and dst_field == "name":
                        continue
                    self.paired.append((src, dst, rel_file, row_key, folder))
                    emitted = True
            if emitted:
                for key, value in node.items():
                    if isinstance(value, (dict, list)):
                        self.walk(value, rel_file, folder, key_path + "/" + str(key), key)
                return
            values = list(node.values())
            if values and all(isinstance(v, str) for v in values):
                for key, value in node.items():
                    if self.is_source_key(str(key), value):
                        self.paired.append((str(key), value, rel_file, str(key), folder))
                    elif isinstance(value, str) and value.strip() and has_hangul(value):
                        self.ko_only.append((value, rel_file, key_path + "/" + str(key), folder))
                return
            for key, value in node.items():
                self.walk(value, rel_file, folder, key_path + "/" + str(key), key)
            return
        if isinstance(node, list):
            for idx, item in enumerate(node):
                self.walk(item, rel_file, folder, key_path + "[" + str(idx) + "]", field_name)
            return
        if isinstance(node, str) and node.strip():
            if field_name in JP_FIELDS:
                return
            if has_hangul(node):
                self.ko_only.append((node, rel_file, key_path, folder))

    def read_json(self, path, folder):
        rel = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig", errors="replace"))
        except Exception:
            return False
        self.walk(data, rel, folder, "")
        return True

    def read_csv(self, path, folder):
        rel = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
        try:
            text = path.read_text(encoding="utf-8-sig", errors="replace")
        except Exception:
            return False
        rows = list(csv.reader(text.splitlines()))
        if not rows:
            return True
        header = [c.strip().lstrip("\ufeff").lower() for c in rows[0]]
        jp_idx = None
        ko_idx = None
        for idx, name in enumerate(header):
            if name in ("jp", "japanese", "source", "src_name", "ja") and jp_idx is None:
                jp_idx = idx
            if name in ("ko", "korean", "translation", "dst", "dst_name", "message") and ko_idx is None:
                ko_idx = idx
        start = 0
        if jp_idx is not None or ko_idx is not None:
            start = 1
        elif len(rows[0]) >= 2 and has_jp(rows[0][0]) and has_hangul(rows[0][1]):
            jp_idx, ko_idx = 0, 1
        for ridx, row in enumerate(rows[start:], start=start):
            if jp_idx is not None and ko_idx is not None and len(row) > max(jp_idx, ko_idx):
                jp_text, ko_text = row[jp_idx], row[ko_idx]
                if jp_text.strip() and ko_text.strip():
                    self.paired.append((jp_text, ko_text, rel, "row" + str(ridx + 1), folder))
            elif ko_idx is not None and len(row) > ko_idx and has_hangul(row[ko_idx]):
                self.ko_only.append((row[ko_idx], rel, "row" + str(ridx + 1), folder))
        return True

    def read_text_lines(self, path, folder):
        rel = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
        try:
            text = path.read_text(encoding="utf-8-sig", errors="replace")
        except Exception:
            return False
        for lineno, line in enumerate(text.splitlines(), 1):
            if "\t" in line:
                parts = line.split("\t")
            elif line.count(",") >= 1 and "|" not in line:
                parts = line.split(",", 1)
                if len(parts) == 2 and has_hangul(parts[1]) and not has_hangul(parts[0]):
                    self.paired.append((parts[0], parts[1], rel, "line" + str(lineno), folder))
                    continue
                continue
            else:
                continue
            if len(parts) >= 2 and parts[0].strip() and parts[1].strip():
                if self.is_source_key(parts[0].strip(), parts[1]) and has_hangul(parts[1]):
                    self.paired.append((parts[0], parts[1], rel, "line" + str(lineno), folder))
                elif has_hangul(parts[0]):
                    self.ko_only.append((parts[0], rel, "line" + str(lineno), folder))
        return True


def load_glossary(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    terms = {}
    for raw_key, entry in (data.get("terms") or {}).items():
        if not isinstance(entry, dict) or not entry.get("ko"):
            continue
        key = nfkc(raw_key)
        terms[key] = {
            "ko": nfkc(entry["ko"]),
            "category": entry.get("category"),
            "en": entry.get("en"),
            "aliases": [nfkc(a) for a in (entry.get("aliases") or [])],
            "forbidden": [nfkc(a) for a in (entry.get("forbidden") or [])],
            "status": entry.get("status") or "provisional",
            "needs_decision": bool(entry.get("needs_decision")),
            "candidates": [nfkc(c) for c in (entry.get("candidates") or [])],
            "sources": entry.get("sources") or [],
        }
    compounds = []
    for item in data.get("compound_exceptions") or []:
        if isinstance(item, dict) and item.get("jp") and item.get("ko"):
            compounds.append({"jp": nfkc(item["jp"]), "ko": nfkc(item["ko"]), "blocks": item.get("blocks") or []})
    forbidden_global = []
    for item in data.get("forbidden_global") or []:
        if isinstance(item, dict) and item.get("from") and item.get("to"):
            forbidden_global.append({
                "from": nfkc(item["from"]),
                "to": nfkc(item["to"]),
                "scope": item.get("scope"),
                "jp_key": nfkc(item.get("jp_key") or ""),
            })
    return data, terms, compounds, forbidden_global


def scan_cpk(collector):
    notes = []
    vendor_candidates = [
        ROOT / "tools" / "vendor",
        Path("C:/Users/USER/Documents/Projects/exvius-offline-ko/tools/vendor"),
    ]
    vendor = None
    for candidate in vendor_candidates:
        if candidate.exists():
            vendor = candidate
            break
    if vendor is None:
        notes.append("CPK included 요청했으나 tools/vendor 로더를 찾지 못해 CPK 스캔을 건너뛰었다.")
        return 0, notes
    sys.path.insert(0, str(vendor))
    try:
        from cricodecs import cpk
    except Exception as exc:
        notes.append("CPK 로더를 불러오지 못해 CPK 스캔을 건너뛰었다. 오류=" + exc.__class__.__name__)
        return 0, notes
    total_rows = 0
    failed_files = 0
    for sub, folder in [("build/out/ko_story/flat_ko", "ko_story_cpk"), ("build/out/ko_map/flat_ko", "ko_map_cpk")]:
        base = ROOT / sub
        if not base.exists():
            notes.append("CPK 폴더가 없어 건너뛰었다: " + sub)
            continue
        for cpk_path in sorted(base.glob("*.cpk")):
            rel = cpk_path.relative_to(ROOT).as_posix()
            try:
                pkg = cpk.Cpk.load_bytes(cpk_path.read_bytes(), encoding="cp932")
                entries = list(pkg.files)
            except Exception:
                failed_files += 1
                continue
            for idx, entry in enumerate(entries):
                name = getattr(entry, "filename", "") or ""
                if not name.endswith(".txt"):
                    continue
                try:
                    raw = pkg.file_bytes(idx)
                except Exception:
                    try:
                        raw = pkg.file_bytes(entry.toc_index)
                    except Exception:
                        continue
                try:
                    text = raw.decode("utf-8-sig")
                except UnicodeDecodeError:
                    text = raw.decode("cp932", errors="replace")
                for line in text.splitlines():
                    if "," not in line:
                        continue
                    row_key, body = line.split(",", 1)
                    body = body.strip()
                    if body and has_hangul(body):
                        collector.ko_only.append((body, rel + "!" + name, row_key.strip(), folder))
                        total_rows += 1
    notes.append("CPK 스캔 완료. 실패 파일 수=" + str(failed_files) + ". 원본 JP CPK 대조본은 워크트리에 없어 한국어 금지 변형 스캔으로만 검사했다.")
    return total_rows, notes


def collect_rows(translations_root, glossary_path, terms):
    collector = RowCollector(terms)
    folders = REGISTERED_FOLDERS
    present = []
    if translations_root.exists():
        present = sorted(p.name for p in translations_root.iterdir() if p.is_dir())
    unregistered = [name for name in present if name not in REGISTERED_FOLDERS]
    present_set = set(present)
    scan_folders = [name for name in folders if name in present_set] + unregistered
    glossary_resolved = Path(glossary_path).resolve()
    files_scanned = 0
    skipped_ext = Counter()
    parse_failed = 0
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
                skipped_ext["rejected_list"] += 1
                continue
            ext = path.suffix.lower()
            ok = True
            if ext == ".json":
                ok = collector.read_json(path, folder)
            elif ext == ".csv":
                ok = collector.read_csv(path, folder)
            elif ext in (".tsv", ".txt"):
                ok = collector.read_text_lines(path, folder)
            else:
                skipped_ext[ext or "(noext)"] += 1
                continue
            files_scanned += 1
            if not ok:
                parse_failed += 1
    return collector, {
        "folders_scanned": scan_folders,
        "unregistered_folders": unregistered,
        "files_scanned": files_scanned,
        "skipped_by_extension": dict(skipped_ext),
        "parse_failed_files": parse_failed,
    }


def strip_display(text):
    return DISPLAY_PREFIX_RE.sub("", text).strip()


def audit_paired(paired, terms, automaton, pattern_keys, compound_kos, compound_jps, filter_set):
    violations = []
    warnings = []
    needs_findings = []
    compound_stats = {}
    skipped_copy = 0
    seen = set()

    def push(bucket, row):
        dedupe_key = (row["violation_type"], row["jp_key"], row["file"], row["row_key"], tuple(row["found_forbidden"]))
        if dedupe_key in seen:
            return
        seen.add(dedupe_key)
        bucket.append(row)

    for jp_text, ko_text, rel_file, row_key, folder in paired:
        jp_n = nfkc(jp_text)
        ko_n = nfkc(ko_text)
        if not jp_n or not ko_n:
            continue
        exact_key = jp_n if jp_n in terms and (not filter_set or jp_n in filter_set) else None
        if exact_key is None and "__FFBE_" in ko_n:
            skipped_copy += 1
            continue
        if exact_key is None and ko_n == jp_n:
            skipped_copy += 1
            continue
        matched = []
        exact = False
        if exact_key is not None:
            matched = [exact_key]
            exact = True
        elif automaton is not None:
            for start, end, pidx in automaton.find_longest(jp_n):
                pattern = pattern_keys[pidx]
                if pattern.isascii() and pattern.replace(" ", "").replace("-", "").isalpha():
                    before = jp_n[start - 1] if start > 0 else ""
                    after = jp_n[end] if end < len(jp_n) else ""
                    if before.isalpha() or after.isalpha():
                        continue
                matched.append(pattern)
        masked_ko = mask_compounds(ko_n, compound_kos)
        for jp_key in matched:
            entry = terms[jp_key]
            is_compound = jp_key in compound_jps
            found_forbidden = [bad for bad in entry["forbidden"] if len(bad) >= 2 and bad in masked_ko]
            canonical_present = entry["ko"] in ko_n or any(a in ko_n for a in entry["aliases"])
            if is_compound:
                stat = compound_stats.setdefault(jp_key, {"jp": jp_key, "ko": entry["ko"], "matched_rows": 0, "passed_rows": 0, "missing_rows": 0})
                stat["matched_rows"] += 1
                if canonical_present:
                    stat["passed_rows"] += 1
                else:
                    stat["missing_rows"] += 1
            if entry["needs_decision"]:
                found_candidates = [c for c in entry["candidates"] if c in ko_n]
                needs_findings.append({
                    "violation_type": "needs_decision_match",
                    "jp_key": jp_key,
                    "canonical_ko": entry["ko"],
                    "candidates": entry["candidates"],
                    "found_candidates": found_candidates,
                    "found_forbidden": found_forbidden,
                    "file": rel_file,
                    "row_key": row_key,
                    "folder": folder,
                    "category": entry["category"],
                    "status": entry["status"],
                    "jp_text_present": True,
                })
                continue
            bucket = violations if entry["status"] == "locked" else warnings
            if exact:
                stripped = strip_display(ko_n)
                if stripped == entry["ko"] or stripped in entry["aliases"] or canonical_present:
                    pass
                else:
                    push(bucket, {
                        "violation_type": "exact_name_mismatch",
                        "jp_key": jp_key,
                        "canonical_ko": entry["ko"],
                        "found_forbidden": found_forbidden,
                        "file": rel_file,
                        "row_key": row_key,
                        "folder": folder,
                        "category": entry["category"],
                        "status": entry["status"],
                        "jp_text_present": True,
                    })
            elif not canonical_present:
                push(bucket, {
                    "violation_type": "missing_canonical",
                    "jp_key": jp_key,
                    "canonical_ko": entry["ko"],
                    "found_forbidden": found_forbidden,
                    "file": rel_file,
                    "row_key": row_key,
                    "folder": folder,
                    "category": entry["category"],
                    "status": entry["status"],
                    "jp_text_present": True,
                })
            if found_forbidden:
                push(bucket, {
                    "violation_type": "forbidden_variant",
                    "jp_key": jp_key,
                    "canonical_ko": entry["ko"],
                    "found_forbidden": found_forbidden,
                    "file": rel_file,
                    "row_key": row_key,
                    "folder": folder,
                    "category": entry["category"],
                    "status": entry["status"],
                    "jp_text_present": True,
                })
    return violations, warnings, needs_findings, list(compound_stats.values()), skipped_copy


def audit_ko_only(ko_only, terms, forbidden_automaton, forbidden_patterns, compound_kos):
    violations = []
    seen = set()
    if forbidden_automaton is None:
        return violations
    for ko_text, rel_file, row_key, folder in ko_only:
        ko_n = nfkc(ko_text)
        masked_ko = mask_compounds(ko_n, compound_kos)
        hit_patterns = []
        seen_patterns = set()
        for start, end, pidx in forbidden_automaton.find_all(masked_ko):
            bad = forbidden_patterns[pidx]
            if bad not in seen_patterns:
                seen_patterns.add(bad)
                hit_patterns.append(pidx)
        for pidx in hit_patterns:
            bad = forbidden_patterns[pidx][0]
            jp_key = forbidden_patterns[pidx][1]
            canonical = forbidden_patterns[pidx][2]
            entry = terms.get(jp_key) or {}
            dedupe_key = ("ko_only_forbidden", bad, jp_key, rel_file, row_key)
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            violations.append({
                "violation_type": "forbidden_variant",
                "jp_key": jp_key,
                "canonical_ko": canonical,
                "found_forbidden": [bad],
                "file": rel_file,
                "row_key": row_key,
                "folder": folder,
                "category": entry.get("category"),
                "status": entry.get("status") or "locked",
                "jp_text_present": False,
            })
    return violations


def summarize(rows):
    by_type = Counter(r["violation_type"] for r in rows)
    by_folder = Counter(r["folder"] for r in rows)
    by_term = Counter(r["jp_key"] for r in rows)
    return {
        "by_type": dict(by_type.most_common()),
        "by_folder": dict(by_folder.most_common()),
        "by_term": [{"jp_key": k, "count": v} for k, v in by_term.most_common(30)],
    }


def render_markdown(report):
    lines = []
    lines.append(MD_HASH + " 용어 일관성 감사 리포트")
    lines.append("")
    lines.append(MD_HASH * 2 + " 요약")
    lines.append("")
    summary = report["summary"]
    lines.append("| 항목 | 값 |")
    lines.append("|---|---|")
    lines.append("| 정본 용어 수 | " + str(summary["canonical_count"]) + " |")
    lines.append("| locked 용어 수 | " + str(summary["locked_count"]) + " |")
    lines.append("| 판단보류 용어 수 | " + str(summary["needs_decision_count"]) + " |")
    lines.append("| 스캔 폴더 수 | " + str(summary["folders_scanned_count"]) + " |")
    lines.append("| 스캔 파일 수 | " + str(summary["files_scanned"]) + " |")
    lines.append("| 페어 행 수 | " + str(summary["paired_rows"]) + " |")
    lines.append("| 한국어 단독 행 수 | " + str(summary["ko_only_rows"]) + " |")
    lines.append("| CPK 행 수 | " + str(summary["cpk_rows"]) + " |")
    lines.append("| 원본복사 중간물 건너뜀 | " + str(summary["skipped_source_copy_rows"]) + " |")
    lines.append("| locked 위반 수 | " + str(summary["locked_violation_count"]) + " |")
    lines.append("| provisional 경고 수 | " + str(summary["provisional_warning_count"]) + " |")
    lines.append("| 판단보류 매치 행 수 | " + str(summary["needs_decision_row_count"]) + " |")
    lines.append("")
    lines.append(MD_HASH * 2 + " locked 위반 유형별")
    lines.append("")
    lines.append("| 유형 | 건수 |")
    lines.append("|---|---|")
    for key, value in report["locked_summary"]["by_type"].items():
        lines.append("| " + key + " | " + str(value) + " |")
    lines.append("")
    lines.append(MD_HASH * 2 + " locked 위반 용어별 상위")
    lines.append("")
    lines.append("| JP 원문 키 | 정본 표기 | 위반 행 수 |")
    lines.append("|---|---|---|")
    term_rows = report["locked_summary"]["by_term"]
    for item in term_rows:
        lines.append("| " + item["jp_key"] + " | " + item["canonical_ko"] + " | " + str(item["count"]) + " |")
    lines.append("")
    lines.append(MD_HASH * 2 + " locked 위반 폴더별")
    lines.append("")
    lines.append("| 폴더 | 건수 |")
    lines.append("|---|---|")
    for key, value in report["locked_summary"]["by_folder"].items():
        lines.append("| " + str(key) + " | " + str(value) + " |")
    lines.append("")
    lines.append(MD_HASH * 2 + " 복합어 예외 검사")
    lines.append("")
    lines.append("| JP 복합어 | 정본 표기 | 매치 행 | 통과 행 | 누락 행 |")
    lines.append("|---|---|---|---|---|")
    for item in report["compound_checks"]:
        lines.append("| " + item["jp"] + " | " + item["ko"] + " | " + str(item["matched_rows"]) + " | " + str(item["passed_rows"]) + " | " + str(item["missing_rows"]) + " |")
    lines.append("")
    lines.append(MD_HASH * 2 + " 판단보류 용어")
    lines.append("")
    lines.append("| JP 원문 키 | 후보 표기 | 매치 행 |")
    lines.append("|---|---|---|")
    needs_by_term = Counter(r["jp_key"] for r in report["needs_decision_findings"])
    for item in report["needs_decision_terms"]:
        jp_key = item["jp_key"]
        lines.append("| " + jp_key + " | " + " / ".join(item["candidates"]) + " | " + str(needs_by_term.get(jp_key, 0)) + " |")
    lines.append("")
    lines.append(MD_HASH * 2 + " 비고")
    lines.append("")
    for note in report["notes"]:
        lines.append("- " + note)
    if summary["unregistered_folders"]:
        lines.append("- 등록되지 않은 폴더가 있어 함께 스캔했다: " + ", ".join(summary["unregistered_folders"]))
    lines.append("- provisional 용어는 정확 일치 이름 행에서만 검사하고 문장 행은 locked 용어와 판단보류 용어만 부분 일치로 검사했다.")
    lines.append("- 한 글자 키는 부분 일치 검사에서 제외하고 정확 일치 이름 행에서만 검사했다.")
    lines.append("- 이 리포트는 대사 원문과 줄거리 인용을 포함하지 않는다. 용어와 건수, 파일 통계만 기록한다.")
    lines.append("")
    return "\n".join(lines)


def write_report(report, out_arg, out_json, out_md):
    json_path = Path(out_json) if out_json else None
    md_path = Path(out_md) if out_md else None
    if out_arg:
        out_path = Path(out_arg)
        if out_path.suffix == ".json":
            json_path = out_path
        elif out_path.suffix == ".md":
            md_path = out_path
        else:
            json_path = out_path.with_suffix(".json")
            md_path = out_path.with_suffix(".md")
    if json_path is not None:
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print("JSON 리포트 출력: " + str(json_path))
    if md_path is not None:
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(render_markdown(report), encoding="utf-8")
        print("Markdown 리포트 출력: " + str(md_path))
    if json_path is None and md_path is None:
        print(json.dumps(report["summary"], ensure_ascii=False, indent=1))


def main():
    parser = argparse.ArgumentParser(description="원문 기준 용어 일관성 감사 도구")
    parser.add_argument("--glossary", default=str(DEFAULT_GLOSSARY))
    parser.add_argument("--translations-root", default=str(ROOT / "translations"))
    parser.add_argument("--out", default=None)
    parser.add_argument("--out-json", default=None)
    parser.add_argument("--out-md", default=None)
    parser.add_argument("--terms", default=None, help="쉼표로 구분한 JP 키만 점검")
    parser.add_argument("--include-cpk", action="store_true")
    args = parser.parse_args()

    glossary_path = Path(args.glossary)
    data, terms, compounds, forbidden_global = load_glossary(glossary_path)
    filter_set = set()
    if args.terms:
        filter_set = {nfkc(t.strip()) for t in args.terms.split(",") if t.strip()}
    compound_kos = sorted({c["ko"] for c in compounds}, key=len, reverse=True)
    compound_jps = {c["jp"] for c in compounds}

    translations_root = Path(args.translations_root)
    collector, collect_info = collect_rows(translations_root, glossary_path, terms)
    cpk_rows = 0
    notes = []
    if args.include_cpk:
        cpk_rows, cpk_notes = scan_cpk(collector)
        notes.extend(cpk_notes)

    if filter_set:
        pattern_keys = sorted(k for k in filter_set if k in terms and len(k) >= 2)
    else:
        pattern_keys = sorted(k for k, e in terms.items() if (e["status"] == "locked" or e["needs_decision"]) and len(k) >= 2)
    automaton = Automaton(pattern_keys) if pattern_keys else None

    forbidden_map = {}
    for jp_key, entry in terms.items():
        if entry["status"] != "locked" and not filter_set:
            continue
        if filter_set and jp_key not in filter_set:
            continue
        for bad in entry["forbidden"]:
            if len(bad) >= 2 and bad not in forbidden_map:
                forbidden_map[bad] = (jp_key, entry["ko"])
    for item in forbidden_global:
        jp_key = item["jp_key"]
        if filter_set and jp_key not in filter_set:
            continue
        bad = item["from"]
        if len(bad) >= 2 and bad not in forbidden_map:
            forbidden_map[bad] = (jp_key, item["to"])
    forbidden_patterns = [(bad, jp_key, canonical) for bad, (jp_key, canonical) in sorted(forbidden_map.items())]
    forbidden_automaton = Automaton([p[0] for p in forbidden_patterns]) if forbidden_patterns else None

    paired_violations, warnings, needs_findings, compound_checks, skipped_copy = audit_paired(
        collector.paired, terms, automaton, pattern_keys, compound_kos, compound_jps, filter_set
    )
    ko_only_violations = audit_ko_only(collector.ko_only, terms, forbidden_automaton, forbidden_patterns, compound_kos)
    locked_rows = paired_violations + [r for r in ko_only_violations if (r.get("status") or (terms.get(r.get("jp_key")) or {}).get("status")) == "locked" or not r.get("jp_key")]
    locked_rows = [r for r in locked_rows if r["violation_type"] != "needs_decision_match"]
    by_term_map = {}
    for row in locked_rows:
        by_term_map[row["jp_key"]] = row["canonical_ko"]
    locked_summary = summarize(locked_rows)
    for item in locked_summary["by_term"]:
        item["canonical_ko"] = by_term_map.get(item["jp_key"], "")
    locked_count = sum(1 for e in terms.values() if e["status"] == "locked")
    needs_terms = [
        {"jp_key": jp_key, "ko": entry["ko"], "candidates": entry["candidates"]}
        for jp_key, entry in sorted(terms.items()) if entry["needs_decision"]
    ]
    report = {
        "schema_version": 1,
        "generated_by": "scripts/audit_terminology.py",
        "glossary": str(glossary_path),
        "summary": {
            "canonical_count": len(terms),
            "locked_count": locked_count,
            "needs_decision_count": len(needs_terms),
            "folders_scanned": collect_info["folders_scanned"],
            "folders_scanned_count": len(collect_info["folders_scanned"]),
            "unregistered_folders": collect_info["unregistered_folders"],
            "files_scanned": collect_info["files_scanned"],
            "skipped_by_extension": collect_info["skipped_by_extension"],
            "parse_failed_files": collect_info["parse_failed_files"],
            "paired_rows": len(collector.paired),
            "ko_only_rows": len(collector.ko_only),
            "cpk_rows": cpk_rows,
            "skipped_source_copy_rows": skipped_copy,
            "locked_violation_count": len(locked_rows),
            "provisional_warning_count": len(warnings),
            "needs_decision_row_count": len(needs_findings),
            "terms_filter": sorted(filter_set) if filter_set else None,
        },
        "locked_summary": locked_summary,
        "compound_checks": compound_checks,
        "needs_decision_terms": needs_terms,
        "violations": locked_rows,
        "provisional_warnings": warnings,
        "needs_decision_findings": needs_findings,
        "notes": notes,
    }
    write_report(report, args.out, args.out_json, args.out_md)
    print("감사 완료. locked 위반=" + str(len(locked_rows)) + " provisional 경고=" + str(len(warnings)) + " 판단보류 매치=" + str(len(needs_findings)))
    return 1 if locked_rows else 0


if __name__ == "__main__":
    sys.exit(main())


