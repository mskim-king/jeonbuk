"""Streamlit AppTest 로 화면 흐름을 키 없이 검증."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.models import Profile

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def run_app() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    return at


def test_app_starts_without_keys():
    at = run_app()
    assert not at.exception, at.exception
    assert len(at.tabs) == 5
    joined = " ".join(m.value for m in at.markdown)
    assert "전북청년혜택톡" in joined
    assert "샘플 데이터로 동작 중" in joined


def test_form_requires_core_fields():
    at = run_app()
    next(b for b in at.button if b.label == "내게 맞는 혜택 찾기").click().run()  # 폼 제출(아무것도 입력 안 함)
    assert not at.exception
    assert any("꼭 선택" in w.value for w in at.warning)


def test_results_render_with_profile():
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["profile"] = Profile(
        age=28, region="군산시", status="재직 중(근로자)", income_band="중위소득 100% 이하"
    )
    at.run()
    assert not at.exception, at.exception
    joined = " ".join(m.value for m in at.markdown)
    assert "해당 가능" in joined
    assert "2026 전북청년 함께 두배적금" in joined
    assert len(at.expander) >= 5


def test_chat_question_answers_without_key():
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["messages"] = []
    at.run()
    at.chat_input[0].set_value("영농정착지원금이 뭐예요?").run()
    assert not at.exception, at.exception
    roles = [m["role"] for m in at.session_state["messages"]]
    assert roles == ["user", "assistant"]
    assert "청년창업농" in at.session_state["messages"][1]["content"]


def test_upload_paste_flow():
    at = run_app()
    at.text_area[0].set_value(
        "「2026년 청년 지원사업」 모집공고\n지원대상: 전북 거주 청년(18~39세, 중위소득 150% 이하)\n지원내용: 월 30만원"
    )
    at.button(key="analyze").click().run()
    assert not at.exception, at.exception
    assert at.session_state["last_upload"]
    joined = " ".join(m.value for m in at.markdown)
    assert "2026년 청년 지원사업" in joined


def test_region_map_panel_renders_selected_region():
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["map_sel"] = "군산시"
    at.run()
    assert not at.exception, at.exception
    joined = " ".join(m.value for m in at.markdown)
    assert "군산시 조회 결과" in joined and "지역별 혜택 TOP 5" in joined
    assert "2026 전북청년 함께 두배적금" in joined  # 샘플 데이터의 군산시 사업이 목록에 나온다


def test_region_panel_shows_youth_centers_when_collected():
    import json
    import os
    from pathlib import Path

    path = Path(os.environ["JEONBUK_DATA_DIR"]) / "youth_centers.json"
    path.write_text(json.dumps({"centers": [
        {"id": "center-1", "name": "군산 청년센터", "region": "군산시", "phone": "063-000-0000",
         "address": "전북 군산시 테스트로 1", "url": "https://example.go.kr"},
    ]}, ensure_ascii=False), encoding="utf-8")
    try:
        at = AppTest.from_file(APP, default_timeout=60)
        at.session_state["map_sel"] = "군산시"
        at.run()
        assert not at.exception, at.exception
        joined = " ".join(m.value for m in at.markdown)
        assert "군산시 청년센터 1곳" in joined and "군산 청년센터" in joined and "청년센터 1곳" in joined
    finally:
        path.unlink(missing_ok=True)


def test_top5_click_selects_region_and_resets_filter():
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["map_sel"] = "군산시"
    at.session_state["map_filter"] = "청년센터"
    at.run()
    rank_btns = [b for b in at.button if b.key and b.key.startswith("rank-")]
    target = next(b for b in rank_btns if b.key != "rank-군산시")
    target.click().run()
    assert not at.exception, at.exception
    assert at.session_state["map_sel"] == target.key.removeprefix("rank-")
    assert at.session_state["map_filter"] is None
    assert at.session_state["profile"].region == at.session_state["map_sel"]


def test_category_chip_filters_policy_list():
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["map_sel"] = "군산시"
    at.run()
    chips = [b for b in at.button if b.key and b.key.startswith("flt-") and b.key != "flt-all"]
    assert chips, "분야 칩이 있어야 해요"
    chips[0].click().run()
    assert not at.exception, at.exception
    cat = chips[0].key.removeprefix("flt-")
    assert at.session_state["map_filter"] == cat
    joined = " ".join(m.value for m in at.markdown)
    assert f"군산시 {cat}" in joined
    next(b for b in at.button if b.key == "flt-all").click().run()
    assert at.session_state["map_filter"] is None


def test_move_in_tab_renders_and_filters():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    joined = " ".join(m.value for m in at.markdown)
    assert "전북에 오면" in joined or "전북으로 오거나" in joined or "다른 지역에 살고 있다면" in joined
    at.selectbox(key="mv_region").select("군산시").run()
    assert not at.exception, at.exception


def test_move_in_simulation_and_compare_views():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.radio(key="mv_view").set_value("이사 시뮬레이션").run()
    assert not at.exception, at.exception
    at.multiselect(key="sim_regions").set_value(["군산시"]).run()
    assert not at.exception, at.exception
    joined = " ".join(m.value for m in at.markdown)
    assert "해당 가능" in joined and "전용 사업" in joined
    at.radio(key="mv_view").set_value("지역 비교").run()
    assert not at.exception, at.exception
    assert "jb-cmp" in " ".join(m.value for m in at.markdown)


def test_move_in_recommendation_map_and_add_button():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.radio(key="mv_view").set_value("이사 시뮬레이션").run()
    assert not at.exception, at.exception
    joined = " ".join(m.value for m in at.markdown)
    assert "추천 지역 TOP 3" in joined
    assert at.session_state["rec_sel"]
    at.multiselect(key="rec_priorities").set_value([movein_core(), "주거", "청년센터"]).run()
    assert not at.exception, at.exception
    at.button(key="rec_add").click().run()
    assert not at.exception, at.exception
    assert at.session_state["rec_sel"] in at.session_state["sim_regions"]


def movein_core():
    from src import movein

    return movein.CORE
