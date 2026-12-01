"""전북청년혜택톡 — 전북 청년 정착·혜택 비서 (Streamlit)."""
from __future__ import annotations

from contextlib import nullcontext
from dataclasses import replace
from html import escape
from pathlib import Path

import streamlit as st

from src import centers as centerlib
from src import movein
from src.amounts import label as amount_label
from src.amounts import top_amount
from src import regionmap, ui
from src.config import get_settings
from src.eligibility import ELIGIBLE, INELIGIBLE, MAYBE, evaluate, rank
from src.llm import answer_question
from src.models import (
    CATEGORIES,
    INCOME_BANDS,
    REGION_CHOICES,
    REGIONS,
    STATUSES,
    Policy,
    Profile,
)
from src.rag import PolicyIndex, split_text_chunks, tfidf_rank

from src.store import data_signature, load_policies
from src.upload import UploadError, analyze_notice, extract_text

# page_icon 은 ui 모듈에 기대지 않는다: 배포(코드 갱신) 직후 옛 모듈이 잠깐 남아도 첫 줄에서 죽지 않게
_ICON = Path(__file__).resolve().parent / "assets" / "jeonbuk_ci.png"

st.set_page_config(
    page_title="전북청년혜택톡 — 전북 청년 정착·혜택 비서",
    page_icon=_ICON if _ICON.exists() else "🌾",
    layout="centered",
    initial_sidebar_state="collapsed",
)

settings = get_settings()
ss = st.session_state
ss.setdefault("profile", Profile())
ss.setdefault("messages", [])
ss.setdefault("uploads", {})
ss.setdefault("last_upload", None)
ss.setdefault("large", False)
ss.setdefault("map_sel", None)
ss.setdefault("map_n", 5)
ss.setdefault("map_filter", None)  # None=전체, "청년센터", 또는 분야명

ui.inject_css(large=bool(ss.large))


# --- 캐시 --------------------------------------------------------------
@st.cache_data(show_spinner=False)
def _load(sig: str):
    return load_policies()


@st.cache_data(show_spinner=False)
def _centers(sig: str):
    return centerlib.load_centers()


@st.cache_resource(show_spinner="공고 자료를 색인하는 중이에요…")
def _index(sig: str, llm_enabled: bool, use_embeddings: bool) -> PolicyIndex:
    policies, _ = load_policies()
    # 청년센터는 AI 상담 검색에만 함께 색인한다 (판정·지도 집계에는 넣지 않음)
    return PolicyIndex(policies + centerlib.as_policies(centerlib.load_centers()))


sig = data_signature()
policies, meta = _load(sig)
centers_by_region = centerlib.by_region(_centers(sig))
index = _index(sig, settings.llm_enabled, settings.use_embeddings)

# --- 상단 ---------------------------------------------------------------
ui.hero(is_sample=(meta.mode == "sample"))
_, right = st.columns([5, 2])
with right:
    st.toggle("큰 글씨", key="large", help="글자를 크게 보여드려요")

tab_find, tab_move, tab_chat, tab_upload, tab_info = st.tabs(
    ["🔎 맞춤 혜택", "🚚 전북에서 살아보기", "💬 AI 상담", "📄 공고문 분석", "ℹ️ 안내"]
)

CHECK_ICON = {True: "✅", False: "❌", None: "❔"}


def render_policy(policy: Policy, verdict=None, key: str = "") -> None:
    st.markdown(ui.policy_card(policy, verdict), unsafe_allow_html=True)
    with st.expander("자격 판정 근거 · 신청 방법 보기"):
        if verdict is not None:
            for c in verdict.checks:
                st.markdown(f"{CHECK_ICON[c.ok]} **{c.label}** — {c.detail}")
            st.divider()
        if policy.eligibility_text:
            st.markdown(f"**지원 대상**  \n{policy.eligibility_text}")
        if policy.how_to_apply:
            st.markdown(f"**신청 방법**  \n{policy.how_to_apply}")
        if policy.documents:
            st.markdown("**제출 서류**  \n" + "  \n".join(f"- {d}" for d in policy.documents))
        if policy.source_label:
            st.caption(f"출처: {policy.source_label}")
        if policy.is_sample:
            st.caption("※ 샘플 데이터예요. 연도별로 조건이 바뀌니 원문 공고를 꼭 확인하세요.")
        url = policy.apply_url or policy.source_url
        if url.startswith("http"):
            st.link_button("공고·신청 페이지 열기 ↗", url, key=f"lnk-{key}-{policy.id}")


CENTER_FILTER = "청년센터"


def pick_region(name: str) -> None:
    """지도 클릭·TOP5 클릭 공통: 그 지역의 전체 결과를 보여준다."""
    ss.map_sel = name
    ss.map_n = 5
    ss.map_filter = None
    ss.map_pending = True
    if ss.profile.region != name:
        ss.profile = replace(ss.profile, region=name)


def pick_filter(value) -> None:
    ss.map_filter = value
    ss.map_n = 5


# --- 탭 1: 맞춤 혜택 ------------------------------------------------------
with tab_find:
    p: Profile = ss.profile
    stats = regionmap.compute_stats(policies)

    step = 3 if p.is_filled() else 2 if ss.map_sel else 1
    st.markdown(ui.steps_html(step), unsafe_allow_html=True)
    st.markdown("##### 지도에서 우리 지역을 눌러 보세요")
    col_map, col_res = st.columns([11, 10], gap="medium")
    with col_map:
        clicked = regionmap.render_map(stats, ss.map_sel)
    if clicked and clicked != ss.map_sel:
        pick_region(clicked)
        st.rerun()  # 선택 표시(노란 테두리)·결과를 새 선택 기준으로 다시 그린다
    with col_res:
        sel = ss.map_sel
        centers_here = centers_by_region.get(sel, []) if sel else []
        if ss.pop("map_pending", False) and sel:
            with ui.loading(f"{sel} 혜택을 찾는 중이에요…", 1.0):
                pass
        if sel:
            st.markdown(ui.region_result_html(stats.regions[sel], stats), unsafe_allow_html=True)
            # 눌러서 해당 건만 보는 필터 (예: 청년센터 1곳, 일자리 22건)
            chips = [(None, f"전체 {stats.regions[sel].count}건")]
            if centers_here:
                chips.append((CENTER_FILTER, f"청년센터 {len(centers_here)}곳"))
            chips += [(k, f"{k} {v}건") for k, v in list(stats.regions[sel].categories.items())[:6]]
            if ss.map_filter not in [c[0] for c in chips]:
                ss.map_filter = None
            for row in range(0, len(chips), 3):
                cols = st.columns(3)
                for col, (value, label) in zip(cols, chips[row : row + 3]):
                    col.button(
                        label,
                        key=f"flt-{value or 'all'}",
                        type="primary" if ss.map_filter == value else "secondary",
                        use_container_width=True,
                        on_click=pick_filter,
                        args=(value,),
                    )
            if not ss.profile.is_filled():
                st.markdown(ui.info_cta_html(sel), unsafe_allow_html=True)
        else:
            ui.empty_state("시·군을 눌러 보세요", "마우스를 올리면 혜택 건수와 순위가 보여요. 진한 색일수록 혜택이 많은 지역이에요.")
        st.markdown("<h5 style='margin:10px 0 2px;padding:0'>지역별 혜택 TOP 5 <small style='font-weight:400'>· 지역을 누르면 전체를 보여줘요</small></h5>", unsafe_allow_html=True)
        board = stats.ranking()[:5]
        if sel and all(r.name != sel for r in board):
            board = board + [stats.regions[sel]]
        for r in board:
            st.button(
                f"{r.rank}위 · {r.name} · {r.count}건",
                key=f"rank-{r.name}",
                type="primary" if r.name == sel else "secondary",
                use_container_width=True,
                on_click=pick_region,
                args=(r.name,),
            )
    st.caption(
        "※ 수집된 공공데이터 정책 건수 기준이에요(예산·혜택 크기와는 달라요). "
        f"전북 전체 대상 {stats.common}건은 모든 지역에 해당해 지도 집계에서 뺐어요."
    )

    if ss.map_sel:
        flt = ss.map_filter
        regional = stats.regions[ss.map_sel].policies
        shown = [x for x in regional if flt in (None, CENTER_FILTER) or x.category == flt]
        if flt in (None, CENTER_FILTER) and centers_by_region.get(ss.map_sel):
            st.markdown(ui.centers_html(ss.map_sel, centers_by_region[ss.map_sel]), unsafe_allow_html=True)
        if flt != CENTER_FILTER:
            st.markdown(f"##### {ss.map_sel} {flt or '혜택'} {len(shown)}건")
            for policy in shown[: ss.map_n]:
                render_policy(policy, None, key="map")
            if len(shown) > ss.map_n and st.button(f"{min(5, len(shown) - ss.map_n)}건 더 보기", key="map_more"):
                ss.map_n += 5
                st.rerun()
        st.divider()

    st.markdown('<div id="profile-form"></div>', unsafe_allow_html=True)
    with st.form("profile_form"):
        st.markdown("##### 내 정보를 알려주세요")
        c1, c2 = st.columns(2)
        age = c1.number_input(
            "만 나이", min_value=15, max_value=90, value=p.age, step=1, placeholder="예: 28"
        )
        region = c2.selectbox(
            "사는 곳",
            REGION_CHOICES,
            index=REGION_CHOICES.index(p.region) if p.region in REGION_CHOICES else None,
            placeholder="시·군 선택",
        )
        c3, c4 = st.columns(2)
        status = c3.selectbox(
            "지금 상태",
            STATUSES,
            index=STATUSES.index(p.status) if p.status in STATUSES else None,
            placeholder="하나 선택",
        )
        income_keys = list(INCOME_BANDS)
        income = c4.selectbox(
            "가구 소득 (기준 중위소득)",
            income_keys,
            index=income_keys.index(p.income_band) if p.income_band in income_keys else 0,
            help="모르면 '잘 모르겠어요'를 선택하세요. 소득 조건은 '확인 필요'로 안내해요.",
        )
        interests = st.multiselect(
            "관심 분야 (선택)", CATEGORIES, default=p.interests, placeholder="전체 보기"
        )
        submitted = st.form_submit_button("내게 맞는 혜택 찾기", type="primary")

    if submitted:
        if age is None or region is None or status is None:
            st.warning("나이, 사는 곳, 지금 상태는 꼭 선택해 주세요.")
        else:
            ss.profile = Profile(
                age=int(age), region=region, status=status, income_band=income, interests=interests
            )
            p = ss.profile

    if not p.is_filled():
        ui.empty_state(
            "정보를 입력하면 맞춤 혜택을 알려드려요",
            "나이·사는 곳·상태 3가지면 충분해요. 입력한 정보는 저장되지 않아요.",
        )
    else:
        with ui.loading("내게 맞는 혜택을 찾는 중이에요…", 1.0) if submitted else nullcontext():
            ranked = rank(policies, p)
        counts = {ELIGIBLE: 0, MAYBE: 0, INELIGIBLE: 0}
        for _, v in ranked:
            counts[v.level] += 1
        st.markdown(f"**{p.summary()}** 기준 결과예요.")
        st.markdown(ui.stats_html(counts), unsafe_allow_html=True)

        f1, f2 = st.columns([3, 2])
        view = f1.radio("보기", ["전체", "해당 가능", "확인 필요", "해당 어려움"], horizontal=True)
        show_closed = f2.toggle("마감된 공고도 보기", value=True)
        level_of = {"해당 가능": ELIGIBLE, "확인 필요": MAYBE, "해당 어려움": INELIGIBLE}

        shown = 0
        for policy, verdict in ranked:
            if view != "전체" and verdict.level != level_of[view]:
                continue
            if not show_closed and ui.period_state(policy)[0] == "마감":
                continue
            render_policy(policy, verdict, key="find")
            shown += 1
        if shown == 0:
            ui.empty_state("조건에 맞는 사업이 없어요", "보기 조건을 바꾸거나 '전체'로 확인해 보세요.")
        if meta.mode == "sample":
            st.caption("샘플 사업 5건 기준이에요. 공공데이터 API 키를 설정하면 전북 전체 정책으로 확장돼요.")

# --- 탭 2: 전북에서 살아보기 (이주·정착) -------------------------------------
with tab_move:
    ss.setdefault("mv_theme", movein.CORE)
    ss.setdefault("mv_region", "전체")
    ss.setdefault("mv_n", 8)
    st.markdown("##### 다른 지역에 살고 있다면, 전북에 오면 이런 지원을 받을 수 있어요")
    st.caption("수집한 공공데이터에서 청년이 전북으로 오거나 자리 잡을 때 받을 수 있는 사업을 주제별로 모았어요. 자격은 공고 원문에서 꼭 확인하세요.")
    grouped = movein.group(policies)
    total_mv = sum(len(v) for v in grouped.values())
    core_items = grouped[movein.CORE]
    ranking = movein.core_ranking(core_items)
    st.markdown(
        '<div class="jb-tiles">'
        f'<div class="jb-tile"><b>{total_mv}<small>건</small></b><span>청년 정착·이주 관련 사업</span></div>'
        f'<div class="jb-tile"><b>{len(core_items)}<small>건</small></b><span>전입·정착 직접 지원</span></div>'
        f'<div class="jb-tile"><b>{len(ranking)}<small>곳</small></b><span>전입·정착 지원 시·군</span></div>'
        "</div>",
        unsafe_allow_html=True,
    )
    if ranking:
        st.caption("전입·정착 지원이 많은 시·군: " + " · ".join(f"{r} {n}건" for r, n in ranking[:5]))

    view = st.radio("보기", ["주제별", "이사 시뮬레이션", "지역 비교"], horizontal=True, key="mv_view")

    if view == "주제별":
        themes = list(grouped)
        ss.mv_theme = ss.mv_theme if ss.mv_theme in themes else movein.CORE
        theme = st.radio(
            "주제",
            themes,
            format_func=lambda t: f"{t} {len(grouped[t])}",
            horizontal=True,
            key="mv_theme",
            on_change=lambda: ss.__setitem__("mv_n", 8),
        )
        region_pick = st.selectbox(
            "보고 싶은 지역",
            ["전체"] + list(REGIONS),
            key="mv_region",
            on_change=lambda: ss.__setitem__("mv_n", 8),
            help="고른 시·군 사업과 전북 전체 대상 사업을 함께 보여드려요.",
        )
        items = [x for x in grouped[theme] if movein.in_region(x, None if region_pick == "전체" else region_pick)]
        st.markdown(f"##### {theme} {len(items)}건" + ("" if region_pick == "전체" else f" · {region_pick}"))
        if not items:
            ui.empty_state("조건에 맞는 사업이 없어요", "다른 주제나 지역을 골라 보세요.")
        for policy in items[: ss.mv_n]:
            render_policy(policy, None, key="mv")
        if len(items) > ss.mv_n and st.button(f"{min(8, len(items) - ss.mv_n)}건 더 보기", key="mv_more"):
            ss.mv_n += 8
            st.rerun()

    elif view == "이사 시뮬레이션":
        st.markdown("##### 전북으로 이사 온다면 받을 수 있는 지원을 골라드려요")
        st.caption("입력한 정보는 저장하지 않아요. 가고 싶은 지역을 최대 3곳까지 고르면 비교해서 보여드려요.")
        sc1, sc2 = st.columns(2)
        sim_age = sc1.number_input("만 나이", min_value=15, max_value=90, value=ss.profile.age or 28, step=1, key="sim_age")
        sim_status = sc2.selectbox(
            "지금 상태", STATUSES,
            index=STATUSES.index(ss.profile.status) if ss.profile.status in STATUSES else 0, key="sim_status",
        )
        sim_income = st.selectbox("가구 소득 (기준 중위소득)", list(INCOME_BANDS), key="sim_income")
        sim_profile = Profile(age=int(sim_age), status=sim_status, income_band=sim_income)

        # --- 조건에 맞는 지역 추천(지도) ---
        st.markdown("##### 내 조건에 맞는 이사 지역 찾기")
        priorities = st.multiselect(
            "이사할 곳에서 중요하게 보는 것",
            movein.PRIORITIES,
            default=[movein.CORE, "주거"],
            key="rec_priorities",
            help="고른 항목의 지원 사업이 많고, 내 조건에 맞는 시·군일수록 점수가 높아요.",
        )
        if not priorities:
            ui.empty_state("중요하게 보는 것을 골라 보세요", "하나 이상 고르면 지도에 추천 점수가 표시돼요.")
        else:
            rec = movein.recommend(policies, sim_profile, priorities, centers_by_region)
            by_name = {x["region"]: x for x in rec}
            ss.setdefault("rec_sel", rec[0]["region"])
            scores = {
                x["region"]: {
                    "score": x["score"],
                    "rank": x["rank"],
                    "tip": f"추천 {x['score']}점 · {x['rank']}위",
                }
                for x in rec
            }
            rc1, rc2 = st.columns([11, 10], gap="medium")
            with rc1:
                payload = regionmap.score_payload(scores, ss.rec_sel, "추천도 낮음", "높음")
                clicked_rec = regionmap.render_score_map(payload, key="rec_map")
            if clicked_rec and clicked_rec != ss.rec_sel:
                ss.rec_sel = clicked_rec
                st.rerun()
            with rc2:
                st.markdown("**추천 지역 TOP 3**")
                for x in rec[:3]:
                    why = " · ".join(f"{t} {x['detail'][t]}{'곳' if t == movein.CENTER_PRIORITY else '건'}" for t in x["best"]) or "해당 사업이 적어요"
                    st.markdown(
                        f"<div class='jb-card' style='padding:8px 12px;margin:4px 0'><b>{x['rank']}위 {escape(x['region'])}</b>"
                        f" <span style='color:#214295;font-weight:800'>{x['score']}점</span>"
                        f"<div class='jb-meta'>{escape(why)}</div></div>",
                        unsafe_allow_html=True,
                    )
                st.caption("※ 그 시·군 전용 사업을 내 조건으로 따진 참고용 점수예요. 지도에서 지역을 누르면 자세히 볼 수 있어요.")
            sel_row = by_name[ss.rec_sel]
            st.markdown(
                f"**{ss.rec_sel}** · 추천 {sel_row['score']}점 ({sel_row['rank']}위)  \n"
                + " · ".join(
                    f"{t} {sel_row['detail'][t]}{'곳' if t == movein.CENTER_PRIORITY else '건'}" for t in priorities
                )
            )

            def _add_to_sim(region: str) -> None:
                cur = list(ss.get("sim_regions", []))
                if region not in cur:
                    ss.sim_regions = (cur + [region])[-3:]

            st.button(
                f"{ss.rec_sel}을(를) 아래 시뮬레이션에 담기",
                key="rec_add",
                on_click=_add_to_sim,
                args=(ss.rec_sel,),
            )

        st.markdown("##### 가고 싶은 지역의 지원 자세히 보기")
        sim_regions = st.multiselect(
            "가고 싶은 시·군 (최대 3곳)", REGIONS,
            default=[ss.map_sel] if ss.map_sel else [], max_selections=3, key="sim_regions",
        )
        if not sim_regions:
            ui.empty_state("가고 싶은 지역을 골라 보세요", "한 곳만 골라도 괜찮아요. 여러 곳을 고르면 지역별로 비교해 드려요.")
        else:
            with ui.loading("이사 지원을 찾는 중이에요…", 0.8):
                sim = movein.simulate(policies, sim_profile, sim_regions)
            for r in sim_regions:
                rows = sim[r]
                ok = [x for x in rows if x[1].level == ELIGIBLE]
                maybe = [x for x in rows if x[1].level == MAYBE]
                own = [x for x in rows if r in x[0].regions]
                big = sorted(
                    ((top_amount(p), p) for p, _ in ok),
                    key=lambda x: -(x[0][0] if x[0] else 0),
                )
                big = [(t, p) for t, p in big if t][:3]
                st.markdown(
                    f"<h5 style='margin:14px 0 0;padding:0'>{r}</h5>"
                    '<div class="jb-tiles">'
                    f'<div class="jb-tile"><b>{len(ok)}<small>건</small></b><span>해당 가능</span></div>'
                    f'<div class="jb-tile"><b>{len(maybe)}<small>건</small></b><span>확인 필요</span></div>'
                    f'<div class="jb-tile"><b>{len(own)}<small>건</small></b><span>{r} 전용 사업</span></div>'
                    "</div>",
                    unsafe_allow_html=True,
                )
                if big:
                    st.markdown(
                        "**금액이 큰 지원**  \n"
                        + "  \n".join(f"- {amount_label(t)} · {p.name}" for t, p in big)
                    )
                    st.caption("※ 금액은 공고 문구에서 읽은 값이에요. 조건·중복 여부에 따라 실제 받는 금액은 달라질 수 있어요.")
                with st.expander(f"{r} 지원 사업 {len(rows)}건 보기"):
                    for policy, verdict in rows[:10]:
                        render_policy(policy, verdict, key=f"sim-{r}")
                    if len(rows) > 10:
                        st.caption(f"외 {len(rows) - 10}건은 ‘주제별’에서 지역을 골라 확인하세요.")

    else:
        st.markdown("##### 두 지역을 나란히 비교해 보세요")
        st.caption("그 시·군 전용 사업만 비교해요. 전북 전체 대상 사업은 두 지역에 똑같이 적용돼요.")
        cc1, cc2 = st.columns(2)
        ra = cc1.selectbox("지역 A", REGIONS, index=2, key="cmp_a")
        rb = cc2.selectbox("지역 B", REGIONS, index=3, key="cmp_b")
        if ra == rb:
            ui.empty_state("서로 다른 지역을 골라 주세요", "A와 B가 같으면 비교할 수 없어요.")
        else:
            ca = movein.compare_region(grouped, ra, len(centers_by_region.get(ra, [])))
            cb = movein.compare_region(grouped, rb, len(centers_by_region.get(rb, [])))
            rows_html = []
            for label_, fa, fb in [
                ("정착 관련 사업 합계", f"{ca['total']}건", f"{cb['total']}건"),
                *[(t, f"{ca['counts'][t]}건", f"{cb['counts'][t]}건") for t in grouped],
                ("청년센터", f"{ca['centers']}곳", f"{cb['centers']}곳"),
                (
                    "가장 큰 지원",
                    f"{amount_label(ca['best'][0])} · {escape(ca['best'][1].name)}" if ca["best"] else "금액 공개 사업 없음",
                    f"{amount_label(cb['best'][0])} · {escape(cb['best'][1].name)}" if cb["best"] else "금액 공개 사업 없음",
                ),
                ("대표 전입·정착 사업", escape(" / ".join(ca["samples"])) or "-", escape(" / ".join(cb["samples"])) or "-"),
            ]:
                rows_html.append(f"<tr><th>{escape(label_)}</th><td>{fa}</td><td>{fb}</td></tr>")
            st.markdown(
                '<table class="jb-cmp"><thead><tr><th></th>'
                f"<th>{escape(ra)}</th><th>{escape(rb)}</th></tr></thead><tbody>{''.join(rows_html)}</tbody></table>",
                unsafe_allow_html=True,
            )

    st.info("지역을 정했다면 ‘맞춤 혜택’ 탭에서 지도의 청년센터와 내 조건에 맞는 사업을 확인해 보세요.")

# --- 탭 3: AI 상담 --------------------------------------------------------
SUGGESTIONS = [
    "청년이 받을 수 있는 현금성 지원이 뭐가 있어요?",
    "전북으로 이사 오면 신청할 수 있는 사업이 있나요?",
    "신청할 때 어떤 서류가 필요해요?",
]

with tab_chat:
    prof: Profile = ss.profile
    if prof.is_filled():
        st.caption(f"내 정보 반영 중: {prof.summary()}")
    else:
        st.caption("‘맞춤 혜택’ 탭에서 내 정보를 입력하면 더 정확하게 답해드려요.")
    if ss.uploads:
        st.caption(f"업로드한 공고 {len(ss.uploads)}건도 함께 참고해요.")

    pending = ss.pop("pending_q", None)
    if not ss.messages and not pending:
        st.markdown("##### 이런 걸 물어보세요")
        for i, s in enumerate(SUGGESTIONS):
            if st.button(s, key=f"sug{i}"):
                ss.pending_q = s
                st.rerun()

    for m in ss.messages:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if m.get("sources"):
                with st.expander("근거 자료 보기"):
                    for i, src in enumerate(m["sources"], 1):
                        label = f"**[{i}] {src['name']}**" + (f" · {src['label']}" if src["label"] else "")
                        st.markdown(label)
                        st.caption(src["excerpt"])

    question = pending or st.chat_input("궁금한 점을 물어보세요 (예: 청년활력수당 조건이 뭐예요?)")
    if question:
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            with ui.loading("공고에서 근거를 찾는 중이에요…", 0.8):
                chunks = index.search(question, k=4)
                if ss.uploads:
                    extra = []
                    for doc in ss.uploads.values():
                        extra += split_text_chunks(
                            doc["text"],
                            policy_id=doc["policy"].id,
                            name=doc["policy"].name,
                            source_label=doc["policy"].source_label,
                        )
                    chunks = (tfidf_rank(question, extra, k=3) + chunks)[:6]
                result = answer_question(question, chunks, prof, ss.messages)
            st.markdown(result.text)
            if not result.used_llm:
                if settings.llm_enabled and result.error:
                    st.caption("AI 응답에 문제가 있어 공고 본문을 그대로 보여드렸어요. 잠시 후 다시 시도해 주세요.")
                elif not settings.llm_enabled:
                    st.caption("AI 키가 설정되지 않아 공고 본문 검색 결과로 답해드렸어요.")
        sources = [
            {
                "name": c.name,
                "label": c.source_label,
                "excerpt": (c.text.split("\n", 1)[-1] if c.text.startswith("[") else c.text)[:240],
            }
            for c in result.sources
        ]
        ss.messages.append({"role": "user", "content": question})
        ss.messages.append({"role": "assistant", "content": result.text, "sources": sources})
        st.rerun()

    if ss.messages and st.button("대화 지우기", key="clear_chat"):
        ss.messages = []
        st.rerun()

# --- 탭 3: 공고문 분석 ----------------------------------------------------
with tab_upload:
    st.markdown("##### 공고문을 올리면 나에게 맞는지 바로 알려드려요")
    st.caption(
        "PDF·TXT·PNG·JPG 파일을 올리거나 내용을 붙여 넣으세요. "
        "주민등록번호·휴대전화번호는 자동으로 가려서 처리해요. 파일은 저장하지 않아요."
    )
    up = st.file_uploader(
        f"공고문 파일 (최대 {settings.max_upload_mb}MB)",
        type=["pdf", "txt", "png", "jpg", "jpeg"],
        key="uploader",
    )
    pasted = st.text_area("또는 공고문 내용 붙여넣기", height=130, placeholder="공고문 본문을 여기에 붙여 넣으세요")

    if st.button("공고문 분석하기", type="primary", key="analyze"):
        if not up and not pasted.strip():
            st.warning("파일을 올리거나 내용을 붙여 넣어 주세요.")
        else:
            with ui.loading("공고문을 읽고 있어요…", 0.8):
                try:
                    if up:
                        text, fname = extract_text(up.name, up.getvalue(), settings), up.name
                    else:
                        text, fname = pasted, "붙여넣은 공고문"
                    analysis = analyze_notice(text, fname, settings)
                    ss.uploads[analysis.policy.id] = {
                        "policy": analysis.policy,
                        "text": analysis.text,
                        "used_llm": analysis.used_llm,
                    }
                    ss.last_upload = analysis.policy.id
                except UploadError as exc:
                    st.error(str(exc))

    current = ss.uploads.get(ss.last_upload) if ss.last_upload else None
    if current:
        policy: Policy = current["policy"]
        verdict = evaluate(policy, ss.profile) if ss.profile.is_filled() else None
        st.markdown("##### 분석 결과")
        render_policy(policy, verdict, key="upload")
        if verdict is None:
            st.info("‘맞춤 혜택’ 탭에서 내 정보를 입력하면 이 공고가 나에게 맞는지 판정해 드려요.")
        if not current["used_llm"]:
            st.caption(
                "AI 키가 없거나 AI 읽기에 실패해 규칙 기반으로 읽었어요. 연령·소득·기간은 원문과 꼭 대조하세요."
            )
        else:
            st.caption("AI가 읽은 내용은 틀릴 수 있어요. 금액·기간·조건은 원문과 대조하세요.")
        with st.expander("읽어 들인 원문 확인"):
            st.text(current["text"][:4000] + ("…" if len(current["text"]) > 4000 else ""))
        st.success("이 공고는 ‘AI 상담’ 탭에서 질문할 때도 함께 참고돼요.")

    if ss.uploads:
        with st.expander(f"올린 공고 {len(ss.uploads)}건 관리"):
            for uid, doc in list(ss.uploads.items()):
                cols = st.columns([5, 1])
                cols[0].write(doc["policy"].name)
                if cols[1].button("삭제", key=f"del-{uid}"):
                    ss.uploads.pop(uid, None)
                    if ss.last_upload == uid:
                        ss.last_upload = None
                    st.rerun()

# --- 탭 4: 안내 -----------------------------------------------------------
with tab_info:
    st.markdown("##### 서비스 상태")
    if meta.mode == "sample":
        st.info("현재 **샘플 데이터 5건**으로 동작 중이에요. 공공데이터 API 키를 설정하고 수집을 실행하면 자동으로 전환돼요.")
    else:
        st.success(f"공공데이터 수집본 **{meta.total}건** · 마지막 갱신 {meta.updated_at or '알 수 없음'}")
    st.markdown(
        f"- AI 답변: {'✅ Gemini 연결됨' if settings.llm_enabled else '⚪ 키 없음 (공고 본문 검색으로 대체)'}\n"
        f"- 검색 방식: {index.backend_label}\n"
        f"- 청년정책 API 키: {'✅ 설정됨' if settings.youth_api_key else '⚪ 미설정'}\n"
        f"- 복지서비스 API 키: {'✅ 설정됨' if settings.data_go_kr_api_key else '⚪ 미설정'}"
    )
    st.markdown("##### 이렇게 판정해요")
    st.markdown(
        "- **해당 가능 / 확인 필요 / 해당 어려움**은 공고의 연령·거주지·상태·소득 조건을 규칙으로 비교해 정해요. AI의 추측이 아니에요.\n"
        "- 조건을 알 수 없는 항목은 ‘확인 필요’로 표시하고, 항상 근거를 함께 보여드려요.\n"
        "- AI 상담은 공고에 적힌 내용만 근거로 답하고, 없으면 ‘확인되지 않음’이라고 말해요."
    )
    st.markdown("##### 개인정보")
    st.markdown(
        "- 입력한 정보와 업로드한 파일은 서버에 저장하지 않고, 브라우저 세션이 끝나면 사라져요.\n"
        "- 업로드한 문서의 주민등록번호·휴대전화번호는 AI 처리 전에 자동으로 가려요.\n"
        "- 이미지 공고문은 글자 인식을 위해 Gemini에 전송돼요."
    )

ui.footer()
