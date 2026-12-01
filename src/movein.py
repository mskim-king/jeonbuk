"""'전북에서 살아보기' 코너: 다른 지역 청년이 전북으로 올 때 받을 수 있는 정책 분류.

수집한 정책의 이름·요약·지원내용·대상 문구에서 키워드로 주제를 가려 한 정책을 한 주제로 묶는다.
(주제는 위에서부터 먼저 맞는 것 하나. 정책 건수 안내용이며 자격 판정이 아니다.)
"""
from __future__ import annotations

import re
from collections import Counter

from .amounts import top_amount
from .models import ALL_JEONBUK, REGIONS, Policy
from .regionfilter import is_other_region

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
YOUTH = re.compile(r"청년|신혼|대학|미혼|사회초년|예비")


def _text(p: Policy) -> str:
    return " ".join([p.name, p.summary, p.benefit, p.eligibility_text])


def theme_of(policy: Policy) -> str | None:
    """청년 대상으로 볼 수 있고 주제가 있으면 주제명, 아니면 None."""
    if NOISE.search(policy.name):
        return None
    if is_other_region(policy.name, policy.org):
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


def compare_region(grouped: dict[str, list[Policy]], region: str, center_count: int = 0) -> dict:
    """한 시·군의 정착 지원 요약(그 시·군 전용 사업만. 전북 전체 대상은 따로 센다)."""
    own = {t: [p for p in items if region in p.regions] for t, items in grouped.items()}
    core = own[CORE]
    amounts = [(top_amount(p), p) for items in own.values() for p in items]
    amounts = [(a, p) for a, p in amounts if a]
    best = max(amounts, key=lambda x: x[0][0]) if amounts else None
    return {
        "region": region,
        "counts": {t: len(v) for t, v in own.items()},
        "total": sum(len(v) for v in own.values()),
        "centers": center_count,
        "samples": [p.name for p in core[:3]],
        "best": best,
    }


def simulate(policies: list[Policy], profile, regions: list[str]) -> dict[str, list[tuple[Policy, object]]]:
    """이사 갈 지역별로 해당 가능·확인 필요 사업을 고른다(정착 관련 사업만)."""
    from .eligibility import ELIGIBLE, INELIGIBLE, MAYBE, evaluate

    grouped = group(policies)
    movers = [p for t in (CORE, "주거", "결혼·출산·육아") for p in grouped[t]]  # 이사와 직접 관련된 주제만
    out: dict[str, list[tuple[Policy, object]]] = {}
    for r in regions:
        prof = type(profile)(
            age=profile.age, region=r, status=profile.status, income_band=profile.income_band
        )
        rows = [(p, evaluate(p, prof)) for p in movers if in_region(p, r)]
        rows = [(p, v) for p, v in rows if v.level != INELIGIBLE]
        rows.sort(key=lambda pv: (pv[1].level != ELIGIBLE, ALL_JEONBUK in pv[0].regions, pv[0].name))
        out[r] = rows
    return out


CENTER_PRIORITY = "청년센터"
PRIORITIES = [CORE, "주거", "일자리·창업", "결혼·출산·육아", "금융·교통", CENTER_PRIORITY]


def recommend(
    policies: list[Policy],
    profile,
    priorities: list[str],
    centers_by_region: dict[str, list] | None = None,
) -> list[dict]:
    """조건(나이·상태·소득)과 중요하게 보는 항목으로 시·군을 점수(0~100) 매긴다.

    그 시·군 전용 사업만 센다(전북 전체 대상은 모든 지역이 같아 점수에 영향이 없다).
    해당 가능 1점, 확인 필요 0.5점을 항목별로 모은 뒤 지역 간 최댓값으로 맞춰 가중 평균한다.
    """
    from .eligibility import ELIGIBLE, MAYBE, evaluate

    centers_by_region = centers_by_region or {}
    grouped = group(policies)
    use = [p for p in priorities if p in PRIORITIES] or [CORE]
    raw: dict[str, dict[str, float]] = {}
    detail: dict[str, dict[str, int]] = {}
    for r in REGIONS:
        prof = type(profile)(
            age=profile.age, region=r, status=profile.status, income_band=profile.income_band
        )
        raw[r], detail[r] = {}, {}
        for t in use:
            if t == CENTER_PRIORITY:
                n = len(centers_by_region.get(r, []))
                raw[r][t], detail[r][t] = float(n), n
                continue
            pts, n = 0.0, 0
            for p in grouped[t]:
                if r not in p.regions:
                    continue
                level = evaluate(p, prof).level
                if level == ELIGIBLE:
                    pts, n = pts + 1.0, n + 1
                elif level == MAYBE:
                    pts, n = pts + 0.5, n + 1
            raw[r][t], detail[r][t] = pts, n
    top = {t: max((raw[r][t] for r in REGIONS), default=0) or 1 for t in use}
    rows = []
    for r in REGIONS:
        score = round(sum(raw[r][t] / top[t] for t in use) / len(use) * 100)
        parts = sorted(use, key=lambda t: -raw[r][t] / top[t])
        rows.append({"region": r, "score": score, "detail": detail[r], "best": [t for t in parts if detail[r][t]][:2]})
    rows.sort(key=lambda x: (-x["score"], REGIONS.index(x["region"])))
    prev, prev_rank = None, 0
    for i, row in enumerate(rows, 1):
        row["rank"] = prev_rank if row["score"] == prev else i
        prev, prev_rank = row["score"], row["rank"]
    return rows
