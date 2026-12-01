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


def test_other_sido_filter_helper():
    from src.regionfilter import is_other_region

    assert is_other_region("청년창업 지원", "경상북도 의성군")
    assert is_other_region("강원특별자치도 관광콘텐츠 스타트업", "강원특별자치도")
    assert not is_other_region("전북 청년 지원", "전북특별자치도")
    assert not is_other_region("청년 월세 지원", "국토교통부")
    assert not is_other_region("전주 청년 일자리", "전북특별자치도 전주시")


def test_amount_parsing():
    from src import amounts

    assert amounts.parse_amounts("월 30만원 지급") == [(300_000, True)]
    assert amounts.parse_amounts("최대 1,200만원 지원") == [(12_000_000, False)]
    assert amounts.parse_amounts("연소득 7천만원 이하 청년") == []  # 자격 기준은 금액이 아님
    assert amounts.parse_amounts("1천만원 지급") == [(10_000_000, False)]
    assert amounts.parse_amounts("보증금 5억원") == []  # 1억 이상은 지원금으로 보지 않는다
    assert amounts.parse_amounts("전세보증금 7,500만원 이내") == []  # 한도·보증금 문구는 제외
    p = pol("청년 월세", summary="월 20만원, 이사비 40만원 지원")
    assert amounts.top_amount(p) == (400_000, False)
    assert amounts.label((300_000, True)) == "월 30만원"
    assert amounts.label((12_000_000, False)) == "최대 1,200만원"


def test_compare_and_simulate():
    from src.models import Profile

    items = [
        pol("익산 전입 청년 웰컴박스", "익산시", summary="웰컴박스 20만원 상당 지원"),
        pol("정읍시 전입 청년 이사비용 지원", "정읍시", summary="이사비용 50만원 지원"),
        pol("전북청년 지역정착 지원사업", ALL_JEONBUK, org="전북특별자치도"),
    ]
    g = movein.group(items)
    a = movein.compare_region(g, "익산시", 2)
    assert a["total"] == 1 and a["centers"] == 2 and a["best"][0][0] == 200_000 and a["samples"] == ["익산 전입 청년 웰컴박스"]
    sim = movein.simulate(items, Profile(age=27, status="미취업·구직 중"), ["정읍시", "익산시"])
    assert [p.name for p, _ in sim["정읍시"]] == ["전북청년 지역정착 지원사업", "정읍시 전입 청년 이사비용 지원"] or len(sim["정읍시"]) == 2
    assert all(p.name != "익산 전입 청년 웰컴박스" for p, _ in sim["정읍시"])  # 다른 지역 전용 사업은 제외


def test_recommend_scores_regions_by_priorities():
    from src.models import Profile

    items = [
        pol("익산 전입 청년 웰컴박스", "익산시"),
        pol("익산시 전입 청년 이사비 지원", "익산시"),
        pol("정읍시 청년 월세 지원", "정읍시"),
        pol("전북청년 지역정착 지원사업", ALL_JEONBUK, org="전북특별자치도"),  # 전 지역 공통은 점수에 영향 없음
    ]
    prof = Profile(age=27, status="미취업·구직 중")
    rows = movein.recommend(items, prof, [movein.CORE], {})
    assert rows[0]["region"] == "익산시" and rows[0]["score"] == 100 and rows[0]["rank"] == 1
    assert {r["region"]: r["score"] for r in rows}["정읍시"] == 0
    both = movein.recommend(items, prof, [movein.CORE, "주거"], {"정읍시": [1, 2]})
    assert len(both) == 14 and both[0]["rank"] == 1
    centers = movein.recommend(items, prof, [movein.CENTER_PRIORITY], {"군산시": [1, 2], "전주시": [1]})
    assert centers[0]["region"] == "군산시" and centers[0]["score"] == 100 and centers[0]["detail"][movein.CENTER_PRIORITY] == 2
