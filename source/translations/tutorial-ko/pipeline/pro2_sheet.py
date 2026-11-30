# -*- coding: utf-8 -*-
"""비교 시트(원본 | Pro 1차 | Pro 2차). 출력 sheets/pilot_pro2.png"""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import v5_sheet as S  # noqa: E402
import v5_common as C  # noqa: E402
S.KO_V4 = C.ROOT / 'popup_ko_pro'
C.KO_V5 = C.ROOT / 'popup_ko_pro2'
_orig = S._cell
S._cell = lambda im, label, font, th=30: _orig(im, {'v4': 'Pro 1차', 'v5': 'Pro 2차'}.get(label, label), font, th)
S.render(['tutoLB1', 'tuto6100_1', 'tuto20000_1'], C.SHEETS_D / 'pilot_pro2.png')
