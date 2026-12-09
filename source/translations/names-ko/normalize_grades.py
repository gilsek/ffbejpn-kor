import json, re
from pathlib import Path
HERE = Path(__file__).resolve().parent
RULES = [
    ('超級', ['초특급', '최상급', '슈퍼급', '초월급', '초급', '상급'], '특급', {'초급': '初級', '상급': '上級', '최상급': '最上級'}),
    ('獄級', ['옥급'], '지옥급', {}),
]
for f in sorted(HERE.glob('names_pass[0-9].json')):
    d = json.loads(f.read_text(encoding='utf-8')); n = 0
    for jp, ko in d.items():
        new = ko
        for grade, variants, want, legit in RULES:
            if grade not in jp.replace('地獄級', ''):
                continue
            for v in variants:
                if v in legit and legit[v] in jp:
                    continue
                new = re.sub(rf'(?<![가-힣]){v}' if v == '옥급' else v, want, new)
        if new != ko:
            d[jp] = new; n += 1
    f.write_text(json.dumps(d, ensure_ascii=False, indent=0), encoding='utf-8')
    print(f.name, 'normalized', n)
