"""규칙 기반 자격 판정.

LLM 은 '설명'만 담당하고, 해당 여부 자체는 구조화된 조건을 규칙으로 비교합니다.
(환각으로 자격을 잘못 안내하는 일을 막기 위함)
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import ALL_JEONBUK, OUTSIDE, Policy, Profile, period_state

ELIGIBLE = "eligible"
MAYBE = "maybe"
INELIGIBLE = "ineligible"

LEVEL_LABEL = {
    ELIGIBLE: "해당 가능",
    MAYBE: "확인 필요",
    INELIGIBLE: "해당 어려움",
}


@dataclass
class Check:
    label: str
    ok: bool | None  # True 충족 / False 미충족 / None 확인 불가
    detail: str


@dataclass
class Verdict:
    level: str
    checks: list[Check] = field(default_factory=list)

    @property
    def label(self) -> str:
        return LEVEL_LABEL[self.level]


def _check_age(policy: Policy, profile: Profile) -> Check | None:
    lo, hi = policy.age_min, policy.age_max
    if lo is None and hi is None:
        return None
    rng = f"{lo if lo is not None else ''}~{hi if hi is not None else ''}세"
    if profile.age is None:
        return Check("연령", None, f"기준 {rng} — 나이를 입력하면 판정해요")
    if (lo is not None and profile.age < lo) or (hi is not None and profile.age > hi):
        return Check("연령", False, f"만 {profile.age}세 · 기준 {rng}")
    return Check("연령", True, f"만 {profile.age}세 · 기준 {rng}")


def _check_region(policy: Policy, profile: Profile) -> Check | None:
    regions = policy.regions or [ALL_JEONBUK]
    nationwide_jb = ALL_JEONBUK in regions
    if not profile.region:
        return Check("거주지", None, "거주 지역을 입력하면 판정해요")
    if profile.region == OUTSIDE:
        return Check(
            "거주지", None,
            "공고일 기준 전북 주소지가 필요해요 — 전입 시점과 공고 일정을 함께 확인하세요",
        )
    if nationwide_jb:
        return Check("거주지", True, f"{profile.region} (전북 도내 거주)")
    if profile.region in regions:
        return Check("거주지", True, f"{profile.region} 거주자 대상")
    return Check("거주지", False, f"대상 지역: {', '.join(regions)} · 내 지역: {profile.region}")


def _check_status(policy: Policy, profile: Profile) -> Check | None:
    if not policy.statuses:
        return None
    allowed = ", ".join(policy.statuses)
    if not profile.status:
        return Check("활동 상태", None, f"대상: {allowed}")
    if profile.status in policy.statuses:
        return Check("활동 상태", True, f"{profile.status} · 대상: {allowed}")
    if profile.status == "기타":
        return Check("활동 상태", None, f"대상: {allowed} — '기타'는 세부 요건 확인이 필요해요")
    return Check("활동 상태", False, f"대상: {allowed} · 내 상태: {profile.status}")


def _check_income(policy: Policy, profile: Profile) -> Check | None:
    cap = policy.income_max_pct
    if cap is None:
        return None
    band = profile.income_range
    if band is None:
        return Check("소득", None, f"기준 중위소득 {cap}% 이하 — 소득 구간을 알면 판정해요")
    lo, hi = band
    if hi <= cap:
        return Check("소득", True, f"{profile.income_band} · 기준 {cap}% 이하")
    if lo >= cap:
        return Check("소득", False, f"{profile.income_band} · 기준 {cap}% 이하")
    return Check("소득", None, f"{profile.income_band} 구간에 기준({cap}%)이 걸쳐 있어요 — 정확한 소득 확인 필요")


def evaluate(policy: Policy, profile: Profile) -> Verdict:
    checks = [
        c
        for c in (
            _check_age(policy, profile),
            _check_region(policy, profile),
            _check_status(policy, profile),
            _check_income(policy, profile),
        )
        if c is not None
    ]
    if any(c.ok is False for c in checks):
        return Verdict(INELIGIBLE, checks)
    # 거주지만 맞는다고 '해당 가능'이라 단정하지 않습니다.
    # 연령·소득·활동 상태 중 하나 이상이 실제로 확인되어야 '해당 가능'.
    substantive = [c for c in checks if c.label != "거주지"]
    if not substantive:
        checks.append(Check("세부 자격", None, "연령·소득 등 세부 조건이 구조화되어 있지 않아요 — 공고 원문을 확인하세요"))
        return Verdict(MAYBE, checks)
    if any(c.ok is None for c in checks):
        return Verdict(MAYBE, checks)
    return Verdict(ELIGIBLE, checks)


_LEVEL_ORDER = {ELIGIBLE: 0, MAYBE: 1, INELIGIBLE: 2}


def rank(policies: list[Policy], profile: Profile) -> list[tuple[Policy, Verdict]]:
    """해당 가능 → 확인 필요 → 어려움, 같은 등급에서는 관심분야 일치·접수 중 순."""
    scored = []
    for p in policies:
        v = evaluate(p, profile)
        interest = 0 if (not profile.interests or p.category in profile.interests) else 1
        scored.append((p, v, interest))
    scored.sort(key=lambda t: (_LEVEL_ORDER[t[1].level], t[2], period_state(t[0])[1], t[0].name))
    return [(p, v) for p, v, _ in scored]
