import argparse
import hashlib
import json
import sys
import unicodedata
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GLOSSARY = ROOT / "translations" / "canonical_glossary.json"


def load_glossary(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    terms = data.get("terms") or {}
    normalized = {}
    for key in sorted(terms):
        nkey = unicodedata.normalize("NFKC", key)
        entry = terms[key]
        if not isinstance(entry, dict) or not entry.get("ko"):
            continue
        normalized[nkey] = entry
    return data, normalized


def exportable_terms(terms, include_provisional=True):
    result = {}
    for jp, entry in terms.items():
        if entry.get("needs_decision"):
            continue
        if entry.get("status") == "provisional" and not include_provisional:
            continue
        result[jp] = entry
    return result


def build_galtrans(terms, locked_only=False):
    chosen = exportable_terms(terms, include_provisional=not locked_only)
    lines = []
    for jp in sorted(chosen):
        entry = chosen[jp]
        lines.append(jp + "\t" + entry["ko"] + "\t" + str(entry.get("category") or "system"))
    return "\n".join(lines) + ("\n" if lines else ""), len(lines)


def build_names_pass(terms, locked_only=False):
    chosen = exportable_terms(terms, include_provisional=not locked_only)
    flat = {jp: chosen[jp]["ko"] for jp in sorted(chosen)}
    return json.dumps(flat, ensure_ascii=False, indent=1) + "\n", len(flat)


def build_verify_map(data, terms, locked_only=False):
    chosen = exportable_terms(terms, include_provisional=not locked_only)
    forbidden_to_canonical = {}
    for jp in sorted(chosen):
        entry = chosen[jp]
        for bad in entry.get("forbidden") or []:
            forbidden_to_canonical.setdefault(bad, entry["ko"])
    for item in data.get("forbidden_global") or []:
        if isinstance(item, dict) and item.get("from") and item.get("to"):
            forbidden_to_canonical[item["from"]] = item["to"]
    payload = {
        "meta": {
            "source": "translations/canonical_glossary.json",
            "term_count": len(chosen),
            "forbidden_count": len(forbidden_to_canonical),
        },
        "terms": {
            jp: {
                "ko": chosen[jp]["ko"],
                "aliases": chosen[jp].get("aliases") or [],
                "forbidden": chosen[jp].get("forbidden") or [],
                "status": chosen[jp].get("status"),
                "category": chosen[jp].get("category"),
            }
            for jp in sorted(chosen)
        },
        "forbidden_to_canonical": dict(sorted(forbidden_to_canonical.items())),
    }
    return json.dumps(payload, ensure_ascii=False, indent=1) + "\n", len(chosen)


def main():
    parser = argparse.ArgumentParser(description="정본 용어집 내보내기 도구")
    parser.add_argument("--format", choices=["galtrans", "names_pass", "verify_map"], default="galtrans")
    parser.add_argument("--glossary", default=str(DEFAULT_GLOSSARY))
    parser.add_argument("--out", default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--locked-only", action="store_true")
    args = parser.parse_args()

    data, terms = load_glossary(args.glossary)
    needs = sum(1 for e in terms.values() if e.get("needs_decision"))
    if args.format == "galtrans":
        content, count = build_galtrans(terms, locked_only=args.locked_only)
    elif args.format == "names_pass":
        content, count = build_names_pass(terms, locked_only=args.locked_only)
    else:
        content, count = build_verify_map(data, terms, locked_only=args.locked_only)

    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    summary = "형식=" + args.format + " 항목=" + str(count) + " 판단보류 제외=" + str(needs) + " sha256=" + digest
    if args.dry_run:
        print(summary)
        print("실행 미리보기라 파일을 쓰지 않았다.")
        for line in content.splitlines()[:5]:
            print(line)
        return 0
    if args.out:
        out_path = Path(args.out)
        if out_path.parent and str(out_path.parent) not in ("", "."):
            out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(content, encoding="utf-8")
        print(summary)
        print("출력 완료: " + str(out_path))
        return 0
    sys.stdout.write(content)
    print(summary, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
