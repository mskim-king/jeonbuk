"""전북에서 살아보기 코너 분류 검증."""
from src import movein
from src.models import ALL_JEONBUK, Policy


def pol(name, region="익산시", org="", summary="", age_min=None):
    return Policy(id=name, name=name, org=org, regions=[region], summary=summary, age_min=age_min)


def test_core_by_name_and_noise_and_other_sido_excluded():
    assert movein.theme_of(pol("정읍시 전입 청년 이사비용 지원사업")) == movein.CORE
    assert movein.theme_of(pol("효도수당 전입 지원")) is None  # 노인 대상
    assert movein.theme_of(pol("예천군 청년창업 지역정착 지원사업", ALL_JEONBUK, org="예천군")) is None  # 타 시·도
    assert movein.theme_of(pol("전북청년 지역정착 지원사업", ALL_JEONBUK, org="전북특별자치도")) == movein.CORE


def test_other_themes_need_youth_target():
    assert movein.theme_of(pol("월세 지원사업")) is None  # 청년 대상 표시 없음
    assert movein.theme_of(pol("청년 월세 지원사업")) == "주거"
    assert movein.theme_of(pol("월세 지원", age_min=19)) == "주거"
    assert movein.theme_of(pol("청년 취업 지원")) == "일자리·창업"
    assert movein.theme_of(pol("청년 결혼 축하금")) == "결혼·출산·육아"


def test_group_in_region_and_ranking():
    items = [pol("익산 전입 청년 웰컴박스"), pol("정읍시 전입지원금", "정읍시"), pol("전북청년 정착", ALL_JEONBUK, org="전북특별자치도")]
    g = movein.group(items)
    assert len(g[movein.CORE]) == 3 and g[movein.CORE][0].regions == [ALL_JEONBUK]  # 전북 전체가 먼저
    assert [p.name for p in g[movein.CORE] if movein.in_region(p, "정읍시")] == ["전북청년 정착", "정읍시 전입지원금"]
    assert movein.core_ranking(g[movein.CORE]) == [("익산시", 1), ("정읍시", 1)]
