import re

HANGUL = re.compile('[가-힣]')
WIDTH = 26
MAX_LINES = 2
BREAK_AFTER = '.!?…‚,~」』)'
PUNCT = set('.,!?…‥~～・、。，．！？：；:;\'"“”‘’「」『』()（）[]［］-－—–')
TAG = re.compile(r'<[^>]*>')


def units(line):
    return sum(1 for ch in TAG.sub('', line) if ch not in PUNCT)


def rendered_lines(lines, width=WIDTH):
    return sum(max(1, -(-units(l) // width)) for l in lines)


def fits(lines, width=WIDTH, max_lines=MAX_LINES):
    return all(units(l) <= width for l in lines) and len(lines) <= max_lines


def fit(text, sep='\n', width=WIDTH, max_lines=MAX_LINES):
    lines = text.split(sep)
    if fits(lines, width, max_lines):
        return text
    words = ' '.join(l.strip() for l in lines).split(' ')
    joined = ' '.join(words)
    if units(joined) <= width:
        return joined
    if max_lines != 2:
        raise ValueError('max_lines 2 only')
    orig, n = set(), 0
    for l in lines[:-1]:
        n += len(l.strip().split(' '))
        orig.add(n)
    best = None
    for i in range(1, len(words)):
        a, b = ' '.join(words[:i]), ' '.join(words[i:])
        if units(a) > width or units(b) > width:
            continue
        score = (0 if i in orig else 1, 0 if a[-1] in BREAK_AFTER else 1, abs(units(a) - units(b)))
        if best is None or score < best[0]:
            best = (score, a + sep + b)
    return best[1] if best else None
