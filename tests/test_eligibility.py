from datetime import date

from src.eligibility import ELIGIBLE, INELIGIBLE, MAYBE, evaluate, rank
from src.models import OUTSIDE, Policy, Profile, period_state
from src.store import load_policies


def pol(**kw) -> Policy:
    base = dict(id="t", name="테스트", regions=["전북 전체"])
    base.update(kw)
    return Policy(**base)


def prof(**kw) -> Profile:
    base = dict(age=28, region="전주시", status="미취업·구직 중", income_band="중위소득 100% 이하")
    base.update(kw)
    return Profile(**base)


def test_all_conditions_met_is_eligible():
    p = pol(age_min=18, age_max=39, income_max_pct=150, statuses=["미취업·구직 중"])
    assert evaluate(p, prof()).level == ELIGIBLE


def test_age_out_of_range_is_ineligible():
    p = pol(age_min=18, age_max=39)
    v = evaluate(p, prof(age=45))
    assert v.level == INELIGIBLE
    assert any(c.label == "연령" and c.ok is False for c in v.checks)


def test_age_boundaries_inclusive():
    p = pol(age_min=18, age_max=39)
    assert evaluate(p, prof(age=18)).level == ELIGIBLE
    assert evaluate(p, prof(age=39)).level == ELIGIBLE
    assert evaluate(p, prof(age=40)).level == INELIGIBLE


def test_specific_region_mismatch():
    p = pol(regions=["군산시"], age_min=18, age_max=39)
    assert evaluate(p, prof(region="전주시")).level == INELIGIBLE
    assert evaluate(p, prof(region="군산시")).level == ELIGIBLE


def test_outside_jeonbuk_is_maybe_not_ineligible():
    """전입 예정자는 '확인 필요' — 정착 비서의 핵심 시나리오."""
    v = evaluate(pol(age_min=18, age_max=39), prof(region=OUTSIDE))
    assert v.level == MAYBE
    assert any("전입" in c.detail for c in v.checks)


def test_unknown_income_is_maybe():
    p = pol(income_max_pct=140)
    assert evaluate(p, prof(income_band="잘 모르겠어요")).level == MAYBE


def test_income_over_cap_is_ineligible():
    p = pol(income_max_pct=140)
    assert evaluate(p, prof(income_band="150% 초과")).level == INELIGIBLE


def test_income_band_straddling_cap_is_maybe():
    p = pol(income_max_pct=120)  # 100~140% 구간에 걸침
    assert evaluate(p, prof(income_band="100% 초과 ~ 140% 이하")).level == MAYBE


def test_status_mismatch_and_other():
    p = pol(statuses=["재직 중(근로자)"])
    assert evaluate(p, prof(status="학생")).level == INELIGIBLE
    assert evaluate(p, prof(status="기타")).level == MAYBE
    assert evaluate(p, prof(status="재직 중(근로자)")).level == ELIGIBLE


def test_no_structured_conditions_is_maybe():
    v = evaluate(pol(), prof(age=None))
    assert v.level == MAYBE


def test_region_only_match_is_not_eligible():
    """수집 데이터에 연령·소득 조건이 없으면 거주지만으로 '해당 가능'이라 하지 않는다."""
    v = evaluate(pol(), prof())
    assert v.level == MAYBE
    assert any(c.label == "세부 자격" for c in v.checks)
    # 거주지가 안 맞으면 여전히 '어려움'
    assert evaluate(pol(regions=["군산시"]), prof(region="전주시")).level == INELIGIBLE


def test_rank_orders_eligible_first():
    policies = [
        pol(id="a", name="a", age_min=50),  # 어려움
        pol(id="b", name="b", age_min=18, age_max=39),  # 가능
        pol(id="c", name="c", income_max_pct=100, statuses=[]),  # 가능(100 구간)
    ]
    ranked = rank(policies, prof())
    assert [p.id for p, _ in ranked][-1] == "a"
    assert ranked[0][1].level == ELIGIBLE


def test_sample_data_end_to_end():
    policies, meta = load_policies()
    assert meta.mode == "sample" and len(policies) == 5
    ranked = rank(policies, prof(age=28, region="군산시", status="재직 중(근로자)", income_band="중위소득 100% 이하"))
    levels = {p.id: v.level for p, v in ranked}
    assert levels["sample-gunsan-double-2026"] == ELIGIBLE
    assert levels["sample-jb-vitality-2024"] == INELIGIBLE  # 미취업 대상인데 재직 중


def test_period_state():
    p = pol(apply_start="2026-03-03", apply_end="2026-03-16")
    assert period_state(p, date(2026, 3, 10))[0] == "접수 중"
    assert period_state(p, date(2026, 3, 1))[0] == "접수 예정"
    assert period_state(p, date(2026, 4, 1))[0] == "마감"
    assert period_state(pol(), date(2026, 4, 1))[0] == "상시·일정 확인"
