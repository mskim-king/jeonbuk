"""'전북에서 살아보기' 코너: 다른 지역 청년이 전북으로 올 때 받을 수 있는 정책 분류.

수집한 정책의 이름·요약·지원내용·대상 문구에서 키워드로 주제를 가려 한 정책을 한 주제로 묶는다.
(주제는 위에서부터 먼저 맞는 것 하나. 정책 건수 안내용이며 자격 판정이 아니다.)
"""
from __future__ import annotations

import re
from collections import Counter

from .models import ALL_JEONBUK, REGIONS, Policy

CORE = "전입·정착 지원"
THEMES: list[tuple[str, re.Pattern]] = [
    (CORE, re.compile(r"전입|정착|이주|귀농|귀촌|귀향|살아보기|전북살이|U턴|유턴|이사비|이사 ?비용")),
    ("주거", re.compile(r"월세|전세|주택|주거|임대|보증금|내집|중개보수|주거비")),
    ("일자리·창업", re.compile(r"일자리|취업|채용|인턴|창업|구직|면접|직무|근로자")),
    ("결혼·출산·육아", re.compile(r"결혼|신혼|출산|임신|육아|난임")),
    ("금융·교통", re.compile(r"적금|저축|통장|이자|교통|통학")),
]
# 청년이 받는 정책으로 보기 어려운 것(노인·다문화·취약계층 등)은 뺀다.
NOISE = re.compile(r"현장실습|공동캠퍼스|학교밖|소식지|퇴소아동|자립준비|고교|농지|영농|특구|효도|효행|노부모|어르신|노인|경로|다문화|이민|북한이탈|국적|장제비|명절|부랑|보훈|기초생활|장애인")
# 다른 시·도가 주관하는 사업(전국 공모라도 '전북에서 살아보기'와는 거리가 멀다)
OTHER_SIDO = re.compile(
    r"서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충청|충북|충남|전라남도|전남|경상|경북|경남|제주|"
    r"의성|의령|광양|예천|행복도시"
)
MINE = re.compile(r"전북|전라북도|" + "|".join(r.removesuffix("시").removesuffix("군") for r in REGIONS))
YOUTH = re.compile(r"청년|신혼|대학|미혼|사회초년|예비")


def _text(p: Policy) -> str:
    return " ".join([p.name, p.summary, p.benefit, p.eligibility_text])


def theme_of(policy: Policy) -> str | None:
    """청년 대상으로 볼 수 있고 주제가 있으면 주제명, 아니면 None."""
    if NOISE.search(policy.name):
        return None
    who = policy.name + " " + policy.org
    if OTHER_SIDO.search(who) and not MINE.search(who):
        return None
    text = _text(policy)
    youth = bool(YOUTH.search(text)) or (policy.age_min is not None and policy.age_min <= 39)
    for name, pat in THEMES:
        if name == CORE:
            # 이름에 직접 나오면 전입·정착, 요약에만 나오면 청년 대상일 때만
            if pat.search(policy.name) or (youth and pat.search(policy.summary)):
                return name
        elif youth and pat.search(text):
            return name
    return None


def group(policies: list[Policy]) -> dict[str, list[Policy]]:
    out: dict[str, list[Policy]] = {name: [] for name, _ in THEMES}
    for p in policies:
        t = theme_of(p)
        if t:
            out[t].append(p)
    for items in out.values():
        items.sort(key=lambda p: (ALL_JEONBUK not in p.regions, p.regions[0] if p.regions else "", p.name))
    return out


def in_region(policy: Policy, region: str | None) -> bool:
    """region 이 없으면 전체. 있으면 그 지역 또는 전북 전체 대상."""
    return not region or region in policy.regions or ALL_JEONBUK in policy.regions


def core_ranking(items: list[Policy]) -> list[tuple[str, int]]:
    """전입·정착 지원 건수가 많은 시·군 순위."""
    c: Counter[str] = Counter()
    for p in items:
        for r in p.regions:
            if r in REGIONS:
                c[r] += 1
    return c.most_common()
