# -*- coding: utf-8 -*-
"""비교 시트(원본 | v5(2.1) | Pro 3차), 6장씩 a·b. 출력 sheets/pilot_pro3_a.png, _b.png"""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import v5_sheet as S  # noqa: E402
import v5_common as C  # noqa: E402
S.KO_V4 = C.KO_V5
C.KO_V5 = C.ROOT / 'popup_ko_pro3'
_orig = S._cell
S._cell = lambda im, label, font, th=30: _orig(im, {'v4': 'v5 (2.1)', 'v5': 'Pro 3차'}.get(label, label), font, th)
names = [n for n in C.NAMES if (C.KO_V5 / (n + '.png')).exists()]
S.render(names[:6], C.SHEETS_D / 'pilot_pro3_a.png')
if names[6:]:
    S.render(names[6:], C.SHEETS_D / 'pilot_pro3_b.png')
