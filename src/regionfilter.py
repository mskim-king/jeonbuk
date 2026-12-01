"""다른 시·도가 주관하는 사업 판별.

온통청년 데이터에는 전국에서 공모를 받는 타 지역 사업(강원 관광 스타트업, 경북 청년창업 등)이
'전북 대상'으로 섞여 들어옵니다. 주관기관·사업명 앞부분에 타 시·도가 보이고 전북 표시가 없으면 제외합니다.
"""
from __future__ import annotations

import re

from .models import REGIONS

OTHER_SIDO = re.compile(
    r"서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충청|충북|충남|전라남도|전남|경상|경북|경남|제주|"
    r"의성|의령|광양|예천|행복도시"
)
MINE = re.compile(r"전북|전라북도|" + "|".join(r.removesuffix("시").removesuffix("군") for r in REGIONS))


def is_other_region(name: str, org: str) -> bool:
    who = f"{org} {name[:12]}"
    return bool(OTHER_SIDO.search(who)) and not MINE.search(f"{org} {name}")
