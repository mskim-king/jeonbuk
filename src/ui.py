"""화면 스타일·HTML 조각. 동적 문자열은 모두 html.escape 처리합니다."""
from __future__ import annotations

from html import escape

import streamlit as st

from .eligibility import ELIGIBLE, INELIGIBLE, MAYBE, Verdict
from .models import Policy, period_state

_CSS = """
<style>
@import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.css');
html, body, .stApp, .stMarkdown, p, label, li, h1, h2, h3, h4, h5, h6, input, textarea, button {
  font-family: 'Pretendard', -apple-system, 'Noto Sans KR', 'Malgun Gothic', sans-serif;
}
/* 아이콘 글꼴은 덮어쓰지 않음 (채팅 아바타·expander 화살표가 글자로 깨지는 것 방지) */
[data-testid="stIconMaterial"], .material-symbols-rounded, .material-icons {
  font-family: "Material Symbols Rounded", "Material Icons" !important;
}
#MainMenu, footer {visibility: hidden;}
.block-container {max-width: 860px; padding-top: 3.4rem; padding-bottom: 4rem;}
header[data-testid="stHeader"] {background: rgba(247,250,248,.85); backdrop-filter: blur(6px);}
body, .stApp, p, li, label, h1, h2, h3, h4, h5, h6 {word-break: keep-all; overflow-wrap: break-word;}

/* 히어로 */
.jb-hero {
  background: linear-gradient(135deg, #0F766E 0%, #2E9C7B 58%, #86C98A 100%);
  color: #fff; border-radius: 22px; padding: 26px 28px 24px; margin-bottom: 14px;
  box-shadow: 0 6px 20px rgba(15,118,110,.20);
}
.jb-hero .jb-logo {font-size: .86rem; font-weight: 700; letter-spacing: .02em; opacity: .92;}
.jb-hero h1 {font-size: 2rem; line-height: 1.25; margin: 4px 0 8px; font-weight: 800; color: #fff; padding: 0;}
.jb-hero p {margin: 0; font-size: 1.02rem; opacity: .96; line-height: 1.55;}
.jb-chip {
  display: inline-block; margin-top: 12px; margin-right: 6px; padding: 4px 11px; border-radius: 999px;
  background: rgba(255,255,255,.18); font-size: .8rem; font-weight: 600;
}

/* 카드 */
.jb-card {
  background: #fff; border: 1px solid #E3E9E6; border-radius: 16px; padding: 16px 18px 14px;
  margin: 10px 0 2px; box-shadow: 0 1px 3px rgba(16,24,40,.05);
}
.jb-card h4 {margin: 8px 0 3px; font-size: 1.1rem; font-weight: 700; color: #14281F; padding: 0;}
.jb-meta {color: #667085; font-size: .86rem;}
.jb-benefit {
  margin-top: 10px; padding: 9px 12px; border-radius: 10px; background: #ECF8F3;
  color: #0B5F58; font-weight: 600; font-size: .95rem; line-height: 1.5;
}
.jb-summary {margin-top: 8px; color: #344054; font-size: .93rem; line-height: 1.6;}

.badge {
  display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: .76rem;
  font-weight: 700; margin-right: 5px; margin-bottom: 2px;
}
.badge.ok {background: #DCF5E8; color: #0B6B3A;}
.badge.maybe {background: #FFF1D6; color: #8A5A00;}
.badge.no {background: #ECEFF2; color: #5B6470;}
.badge.cat {background: #E6F0FB; color: #1D4E89;}
.badge.open {background: #DCF5E8; color: #0B6B3A;}
.badge.soon {background: #E6F0FB; color: #1D4E89;}
.badge.closed {background: #ECEFF2; color: #5B6470;}
.badge.always {background: #F3EDFB; color: #5B2E91;}
.badge.sample {background: #FDECEC; color: #A32727;}

/* 요약 통계 */
.jb-stats {display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin: 10px 0 6px;}
.jb-stat {border-radius: 14px; padding: 12px 8px; text-align: center; border: 1px solid #E3E9E6; background: #fff;}
.jb-stat b {display: block; font-size: 1.6rem; line-height: 1.2; color: #14281F;}
.jb-stat span {font-size: .82rem; color: #667085;}
.jb-stat.ok b {color: #0B6B3A;}
.jb-stat.maybe b {color: #8A5A00;}

/* 빈 상태 */
.jb-empty {
  text-align: center; color: #667085; padding: 30px 12px; border: 1.5px dashed #CBD5D0;
  border-radius: 16px; background: #FAFCFB; margin-top: 8px;
}
.jb-empty b {display: block; color: #14281F; font-size: 1.05rem; margin-bottom: 4px;}

/* 폼·버튼 */
div[data-testid="stFormSubmitButton"], div[data-testid="stFormSubmitButton"] > div {width: 100% !important;}
div[data-testid="stFormSubmitButton"] button, div[data-testid="stForm"] button[kind="primary"],
div[data-testid="stForm"] button[kind="primaryFormSubmit"] {width: 100% !important;}
button[kind="primary"] {border-radius: 12px; font-weight: 700; padding: .55rem 1rem;}
button[kind="secondary"] {border-radius: 12px;}
div[data-testid="stForm"] {border: 1px solid #E3E9E6; border-radius: 16px; padding: 18px; background: #FAFCFB;}
button[data-baseweb="tab"] {font-weight: 700; font-size: 1rem;}
.stChatMessage {border-radius: 14px;}
.jb-foot {color: #8A94A0; font-size: .8rem; line-height: 1.6; margin-top: 28px; text-align: center;}

@media (max-width: 640px) {
  .jb-hero {padding: 20px 18px;}
  .jb-hero h1 {font-size: 1.55rem;}
  .jb-stats {gap: 6px;}
}
</style>
"""

_LARGE_CSS = """
<style>
.stApp, .stApp p, .stApp label, .stApp li, .stApp span, .stApp textarea, .stApp input,
.stApp button, [data-testid="stMarkdownContainer"] {font-size: 1.14rem !important;}
.jb-card h4 {font-size: 1.32rem !important;}
.jb-hero h1 {font-size: 2.2rem !important;}
.badge {font-size: .95rem !important;}
</style>
"""


def inject_css(large: bool = False) -> None:
    st.markdown(_CSS + (_LARGE_CSS if large else ""), unsafe_allow_html=True)


def hero(is_sample: bool) -> None:
    chip = '<span class="jb-chip">샘플 데이터로 동작 중</span>' if is_sample else '<span class="jb-chip">공공데이터 연동</span>'
    st.markdown(
        '<div class="jb-hero">'
        '<div class="jb-logo">🌾 전북특별자치도 · 정착 &amp; 복지 비서</div>'
        "<h1>전북혜택톡</h1>"
        "<p>나이·사는 곳·상황만 알려주세요.<br>받을 수 있는 전북 혜택을 근거와 함께 찾아드려요.</p>"
        f"{chip}"
        '<span class="jb-chip">개인정보는 저장하지 않아요</span>'
        "</div>",
        unsafe_allow_html=True,
    )


_LEVEL_CLASS = {ELIGIBLE: "ok", MAYBE: "maybe", INELIGIBLE: "no"}
_TIME_CLASS = {"접수 중": "open", "접수 예정": "soon", "마감": "closed"}


def policy_card(policy: Policy, verdict: Verdict | None = None) -> str:
    label, _ = period_state(policy)
    badges = []
    if verdict is not None:
        badges.append(f'<span class="badge {_LEVEL_CLASS[verdict.level]}">{escape(verdict.label)}</span>')
    badges.append(f'<span class="badge cat">{escape(policy.category)}</span>')
    badges.append(f'<span class="badge {_TIME_CLASS.get(label, "always")}">{escape(label)}</span>')
    if policy.is_sample:
        badges.append('<span class="badge sample">샘플</span>')

    meta = " · ".join(x for x in (escape(policy.org), escape(", ".join(policy.regions))) if x)
    if policy.apply_start or policy.apply_end:
        meta += f" · 접수 {escape(policy.apply_start or '미정')} ~ {escape(policy.apply_end or '미정')}"
    benefit = f'<div class="jb-benefit">💰 {escape(policy.benefit)}</div>' if policy.benefit else ""
    summary = f'<div class="jb-summary">{escape(policy.summary)}</div>' if policy.summary else ""
    return (
        '<div class="jb-card">'
        f'<div>{"".join(badges)}</div>'
        f"<h4>{escape(policy.name)}</h4>"
        f'<div class="jb-meta">{meta}</div>'
        f"{benefit}{summary}"
        "</div>"
    )


def stats_html(counts: dict[str, int]) -> str:
    return (
        '<div class="jb-stats">'
        f'<div class="jb-stat ok"><b>{counts.get(ELIGIBLE, 0)}</b><span>해당 가능</span></div>'
        f'<div class="jb-stat maybe"><b>{counts.get(MAYBE, 0)}</b><span>확인 필요</span></div>'
        f'<div class="jb-stat"><b>{counts.get(INELIGIBLE, 0)}</b><span>해당 어려움</span></div>'
        "</div>"
    )


def empty_state(title: str, body: str) -> None:
    st.markdown(
        f'<div class="jb-empty"><b>{escape(title)}</b>{escape(body)}</div>', unsafe_allow_html=True
    )


def footer() -> None:
    st.markdown(
        '<div class="jb-foot">전북혜택톡은 참고용 안내 서비스입니다. 최종 자격·일정·금액은 공고 원문과 담당 기관에서 꼭 확인하세요.<br>'
        "입력한 정보와 업로드한 파일은 서버에 저장하지 않아요.</div>",
        unsafe_allow_html=True,
    )
