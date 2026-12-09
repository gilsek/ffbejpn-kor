# -*- coding: utf-8 -*-
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import v4_common as C4  # noqa: E402
import v5_common as C5  # noqa: E402
from v4_trans import max_chars  # noqa: E402
import full_run as F  # noqa: E402

D = C4.WORK / 'ds_trans'
IN, OUT = D / 'in', D / 'out'
WORKERS = 4
TERMS_F = D / 'game_terms.json'
FIXED = {
    '飛翔の珠': '비상의 구슬', '天上の珠': '천상의 구슬', 'ALL輝源': 'ALL 휘원', '固有輝源': '고유 휘원',
    '輝源': '휘원', '欠片': '조각', 'トラストコイン': '트러스트 코인', 'トラストマスター': '트러스트 마스터',
    'トラスト': '트러스트', 'ブレイブシフト': '브레이브 시프트', 'ドライブシフト': '드라이브 시프트',
    'ロールシフト': '롤 시프트', 'ビジョンカード': '비전 카드', 'ボタン': '버튼', 'タップ': '탭',
}


def game_terms():
    t = C4.read_json(TERMS_F, {}) or {}
    return {k: v for k, v in t.items() if len(k) >= 3 and k[0] not in 'をにがはでとのもまや'}


def limit(ja):
    n = len(ja)
    return n + 2 if n <= 6 else n + 1


def prep():
    IN.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    todo, empty = [], 0
    for n in F.all_names():
        if (C4.TRANS_D / (n + '.json')).exists():
            continue
        items = C4.read_json(C4.READ_D / (n + '.json')) or []
        ja = [x for x in items if x.get('is_japanese') and (x.get('ja') or '').strip()]
        if not ja:
            C4.write_json(C4.TRANS_D / (n + '.json'), [])
            empty += 1
            continue
        src = {str(x['id']): {'ja': x['ja'], 'max_chars': limit(x['ja'])} for x in ja}
        texts = [x['ja'] for x in ja]
        gl = C4.load_glossary(texts)
        for k, v in game_terms().items():
            if any(k in t for t in texts):
                gl[k] = {'ko': v, 'note': '게임 본문 번역 표기'}
        for k, v in FIXED.items():
            if any(k in t for t in texts):
                gl[k] = {'ko': v, 'note': '확정 용어(최우선)'}
        C4.write_json(IN / (n + '.json'), {'glossary': gl, 'src': src})
        todo.append((n, len(src)))
    todo.sort(key=lambda t: -t[1])
    parts = [[] for _ in range(WORKERS)]
    loads = [0] * WORKERS
    for n, k in todo:
        i = loads.index(min(loads))
        parts[i].append(n)
        loads[i] += k
    for i, p in enumerate(parts):
        (D / ('list_%d.txt' % i)).write_text('\n'.join(sorted(p)) + '\n', encoding='utf-8')
    print('prep: 번역 대상 %d장 %d줄, 일본어 없음 %d장, 묶음 줄 수 %s'
          % (len(todo), sum(k for _, k in todo), empty, loads))


def merge():
    done, miss, over, jal = 0, [], [], []
    drop = C4.read_json(D / 'dedup_drop.json', {}) or {}
    for p in sorted(IN.glob('*.json')):
        n = p.stem
        src = json.loads(p.read_text(encoding='utf-8'))['src']
        src = {i: s for i, s in src.items() if int(i) not in drop.get(n, [])}
        o = OUT / (n + '.json')
        if not o.exists():
            miss.append(n)
            continue
        res = json.loads(o.read_text(encoding='utf-8'))
        lost = [i for i in src if not str(res.get(i, '')).strip()]
        if lost:
            miss.append('%s%s' % (n, lost))
            continue
        out = [{'id': int(i), 'ja': s['ja'], 'ko': str(res[i]).strip()} for i, s in src.items()]
        for t, (i, s) in zip(out, src.items()):
            if len(t['ko']) > s['max_chars'] + 1:
                over.append((n, i, s['max_chars'], t['ko']))
            if C5.JA_RE.search(t['ko']):
                jal.append((n, i, t['ko']))
        C4.write_json(C4.TRANS_D / (n + '.json'), out)
        C4.write_json(C5.TRANS_D / (n + '.json'), out)
        done += 1
    rep = D / 'merge_report.json'
    C4.write_json(rep, {'missing': miss, 'over': over, 'ja_left': jal})
    print('merge: %d장 반영, 누락 %d, 길이 초과(+2 이상) %d, 일본어 잔존 %d → %s'
          % (done, len(miss), len(over), len(jal), rep))


if __name__ == '__main__':
    {'prep': prep, 'merge': merge}[sys.argv[1]]()
