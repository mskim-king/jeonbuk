"""시·군 히트맵 집계·색·지도 데이터 검증."""
from src import regionmap as rm
from src import ui
from src.models import ALL_JEONBUK, REGIONS, Policy


def pol(i, regions, category="복지·생활"):
    return Policy(id=f"p{i}", name=f"사업{i}", category=category, regions=regions)


def test_counts_common_and_multi_region():
    ps = [
        pol(1, [ALL_JEONBUK]),
        pol(2, ["전주시"]),
        pol(3, ["전주시", "군산시"], "일자리"),
        pol(4, ["익산시"]),
        pol(5, ["익산시"]),
        pol(6, ["익산시"]),
    ]
    st = rm.compute_stats(ps)
    assert st.common == 1 and st.total == 6
    assert st.regions["익산시"].count == 3 and st.regions["익산시"].rank == 1
    assert st.regions["전주시"].count == 2 and st.regions["전주시"].rank == 2
    assert st.regions["군산시"].count == 1 and st.regions["군산시"].rank == 3
    assert st.regions["전주시"].categories == {"복지·생활": 1, "일자리": 1}
    assert st.ranking()[0].name == "익산시"


def test_ties_share_rank_and_zero_regions_are_last():
    st = rm.compute_stats([pol(1, ["전주시"]), pol(2, ["군산시"])])
    assert st.regions["전주시"].rank == st.regions["군산시"].rank == 1
    assert st.regions["남원시"].count == 0 and st.regions["남원시"].rank == 3


def test_heat_color_ramp_and_text_contrast():
    assert rm.heat_color(0) == "#EAF1FB" and rm.heat_color(1) == "#1B3A8C"
    assert rm.heat_color(-5) == rm.heat_color(0) and rm.heat_color(9) == rm.heat_color(1)

    def contrast(a, b):
        hi, lo = sorted((rm._lum(a), rm._lum(b)), reverse=True)
        return (hi + 0.05) / (lo + 0.05)

    for i in range(101):
        bg = rm.heat_color(i / 100)
        # 중간 톤은 연속 램프 특성상 4:1 안팎이 한계라 지도 글자에는 반대색 외곽선(halo)을 함께 쓴다
        assert contrast(bg, rm.text_on(bg)) >= 4.0, bg


def test_map_payload_covers_all_14_regions():
    st = rm.compute_stats([pol(1, ["전주시"]), pol(2, ["전주시"]), pol(3, ["군산시"])])
    payload = rm.map_payload(st, "전주시")
    names = [r["name"] for r in payload["regions"]]
    assert sorted(names) == sorted(REGIONS) and len(names) == 14
    assert all(r["d"].startswith("M") for r in payload["regions"])
    assert payload["selected"] == "전주시" and payload["max"] == 2 and payload["min"] == 0
    jj = next(r for r in payload["regions"] if r["name"] == "전주시")
    assert jj["fill"] == rm.heat_color(1.0) and jj["rank"] == 1


def test_all_equal_counts_do_not_divide_by_zero():
    st = rm.compute_stats([])
    payload = rm.map_payload(st, None)
    assert all(r["fill"] == rm.heat_color(0.5) for r in payload["regions"])


def test_html_helpers_escape_and_show_ci():
    st = rm.compute_stats([pol(1, ["전주시"]), pol(2, ["익산시"]), pol(3, ["익산시"])])
    res = ui.region_result_html(st.regions["익산시"], st)
    assert "익산시 조회 결과" in res and "도내 혜택 순위" in res
    load = ui.loading_html("<b>찾는 중</b>")
    assert "도민과 함께 체감성장" in load and "세계와 함께 더 큰 성장" in load
    assert "&lt;b&gt;" in load and "data:image/png;base64," in load


def test_fresh_click_only_returns_new_clicks(monkeypatch):
    import streamlit as stl

    monkeypatch.setattr(stl, "session_state", {})
    v = {"name": "순창군", "t": 1}
    assert rm._fresh_click(v, "k") == "순창군"
    assert rm._fresh_click(v, "k") is None  # 같은 클릭이 다시 들어와도 무시(다른 경로로 바뀐 선택을 되돌리지 않음)
    assert rm._fresh_click({"name": "순창군", "t": 2}, "k") == "순창군"  # 같은 지역을 다시 눌러도 새 클릭
    assert rm._fresh_click(None, "k") is None and rm._fresh_click("정읍시", "k") == "정읍시"
