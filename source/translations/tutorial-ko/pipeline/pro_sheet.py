# -*- coding: utf-8 -*-
"""Pro 시험 비교 시트(원본 | v5(2.1) | Pro). 출력 sheets/pilot_pro.png"""
import sys
from pathlib import Path
from PIL import Image
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import v5_sheet as S  # noqa: E402
import v5_common as C  # noqa: E402
S.KO_V4 = C.KO_V5
C.KO_V5 = C.ROOT / 'popup_ko_pro'
_orig = S._cell
def _cell(im, label, font, th=30):
    return _orig(im, {'v4': 'v5 (2.1)', 'v5': 'Pro'}.get(label, label), font, th)
S._cell = _cell
S.render(['tutoLB1', 'tuto6100_1', 'tuto20000_1'], C.SHEETS_D / 'pilot_pro.png')
