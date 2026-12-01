"""화면 스타일·HTML 조각. 동적 문자열은 모두 html.escape 처리합니다."""
from __future__ import annotations

import base64
import time
from contextlib import contextmanager
from functools import lru_cache
from html import escape
from pathlib import Path

import streamlit as st

from .eligibility import ELIGIBLE, INELIGIBLE, MAYBE, Verdict
from .models import Policy, period_state

CI_PATH = Path(__file__).resolve().parent.parent / "assets" / "jeonbuk_ci.png"
SLOGAN_1 = "도민과 함께 체감성장"
SLOGAN_2 = "세계와 함께 더 큰 성장"


@lru_cache(maxsize=1)
def ci_src() -> str:
    """전북특별자치도 CI 를 data URI 로 (정적 파일 서빙 설정 없이 어디서나 표시)."""
    try:
        return "data:image/png;base64," + base64.b64encode(CI_PATH.read_bytes()).decode()
    except OSError:
        return ""


def ci_img(size: int, extra_style: str = "") -> str:
    src = ci_src()
    if not src:
        return ""
    return (
        f'<img src="{src}" alt="전북특별자치도 CI" width="{size}" height="{size}" '
        f'style="width:{size}px;height:{size}px;display:block;flex:none;{extra_style}">'
    )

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
  background: linear-gradient(135deg, #214295 0%, #2F62B8 55%, #3BAA78 100%);
  color: #fff; border-radius: 22px; padding: 26px 28px 24px; margin-bottom: 14px;
  box-shadow: 0 6px 20px rgba(33,66,149,.22);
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
  margin-top: 10px; padding: 9px 12px; border-radius: 10px; background: #EAF0FB;
  color: #1A3578; font-weight: 600; font-size: .95rem; line-height: 1.5;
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

/* 히어로 CI */
.jb-hero-row {display: flex; align-items: center; gap: 16px;}
.jb-hero-ci {background: #fff; border-radius: 50%; padding: 5px; flex: none; box-shadow: 0 2px 10px rgba(0,0,0,.18);}
.jb-slogan {margin-top: 12px; font-size: .86rem; font-weight: 700; letter-spacing: .01em; opacity: .95;}

/* 지역 조회 결과 */
.jb-tiles {display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin: 8px 0;}
.jb-tile {background: #EEF2FA; border-radius: 12px; padding: 10px 12px;}
.jb-tile b {display: block; font-size: 1.5rem; line-height: 1.2; color: #214295;}
.jb-tile b small {font-size: .8rem; font-weight: 700;}
.jb-tile span {font-size: .76rem; color: #3A4A75;}
.jb-chips {display: flex; gap: 6px; flex-wrap: wrap; margin: 6px 0 10px;}
.jb-chips span {background: #DCF5E8; color: #14532D; font-size: .78rem; font-weight: 700; padding: 3px 10px; border-radius: 999px;}
.jb-board {margin: 8px 0 4px;}
.jb-board h5 {margin: 0 0 6px; font-size: .95rem; color: #14213D; padding: 0;}
.jb-row {display: flex; align-items: center; gap: 8px; padding: 3px 0; font-size: .9rem; color: #14213D;}
.jb-row .rk {width: 22px; font-weight: 900;}
.jb-row .nm {width: 52px; font-weight: 700;}
.jb-row .tr {flex: 1; height: 12px; border-radius: 99px; background: #E4EAF7; overflow: hidden;}
.jb-row .tr i {display: block; height: 12px; border-radius: 99px; background: linear-gradient(90deg, #4C73CF, #214295);}
.jb-row .ct {width: 44px; text-align: right; font-size: .84rem; color: #3A4A75;}
.jb-steps {display: flex; align-items: center; gap: 8px; padding: 10px 14px; background: #fff; border: 1px solid #DDE5F3; border-radius: 14px; margin: 4px 0 14px;}
.jb-steps .n {width: 24px; height: 24px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; font-size: .8rem; font-weight: 800; background: #E4EAF7; color: #3A4A75; flex: none;}
.jb-steps .s {font-size: .92rem; color: #5B6B8F; white-space: nowrap;}
.jb-steps .bar {flex: 1; height: 2px; background: #DDE5F3; min-width: 10px;}
.jb-steps .cur .n {background: #214295; color: #fff;}
.jb-steps .cur .s {color: #14213D; font-weight: 800;}
.jb-steps .done .n {background: #40BB6A; color: #fff;}
.jb-cta {display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin: 12px 0 4px; padding: 12px 16px; background: #EAF0FB; border: 1px solid #B9CBF0; border-radius: 14px;}
.jb-cta .tx {flex: 1; min-width: 200px; color: #14213D; font-size: .95rem;}
.jb-cta .tx b {display: block; color: #214295;}
.jb-cta a {background: #214295; color: #fff !important; text-decoration: none; font-weight: 800; padding: 8px 16px; border-radius: 10px; white-space: nowrap;}
.jb-cmp {width: 100%; border-collapse: collapse; font-size: .92rem; margin: 6px 0;}
.jb-cmp th, .jb-cmp td {border-bottom: 1px solid #DDE5F3; padding: 8px 8px; text-align: left; vertical-align: top;}
.jb-cmp thead th {color: #214295; font-size: 1rem;}
.jb-cmp tbody th {width: 28%; color: #3A4A75; font-weight: 700;}
.jb-row.sel {background: #FFF6DB; border-radius: 8px; margin: 0 -6px; padding: 3px 6px;}
[class*="st-key-rank-"] button {min-height: 2.1rem; padding: .15rem .8rem; margin: -6px 0;}
[class*="st-key-flt-"] button {min-height: 2.3rem; padding: .2rem .4rem;}
.jb-note {font-size: .78rem; color: #667085; line-height: 1.5; margin-top: 6px;}

/* 로딩 (CI + 슬로건) */
.jb-load {
  border-radius: 20px; padding: 26px 18px; margin: 10px 0; text-align: center;
  background: linear-gradient(160deg, #FFFFFF 0%, #EEF2FA 100%); border: 1px solid #D5DEF2;
  box-shadow: 0 2px 12px rgba(33,66,149,.12);
}
.jb-load .ring {
  position: relative; width: 150px; height: 150px; margin: 0 auto 14px;
  display: flex; align-items: center; justify-content: center;
}
.jb-load .ring::before {
  content: ""; position: absolute; inset: 0; border-radius: 50%;
  border: 6px solid #E4EAF7; border-top-color: #40BB6A; animation: jb-spin 1.4s linear infinite;
}
.jb-load .s1 {font-size: 1.25rem; font-weight: 900; color: #214295; line-height: 1.5; animation: jb-pulse 2.2s ease-in-out infinite;}
.jb-load .s2 {font-size: 1.25rem; font-weight: 900; color: #1E7A44; line-height: 1.5; animation: jb-pulse 2.2s ease-in-out .5s infinite;}
.jb-load .msg {margin-top: 10px; font-size: .92rem; color: #3A4A75;}
.jb-load .bar {width: 220px; max-width: 70%; height: 8px; margin: 12px auto 0; border-radius: 99px; background: #E4EAF7; overflow: hidden;}
.jb-load .bar i {display: block; height: 8px; border-radius: 99px; background: #40BB6A; animation: jb-bar 1.6s ease-in-out infinite;}
@keyframes jb-spin {to {transform: rotate(360deg);}}
@keyframes jb-pulse {0%,100% {opacity: .45;} 50% {opacity: 1;}}
@keyframes jb-bar {0% {width: 6%;} 60% {width: 88%;} 100% {width: 100%;}}
@media (prefers-reduced-motion: reduce) {
  .jb-load .ring::before, .jb-load .s1, .jb-load .s2, .jb-load .bar i {animation: none;}
  .jb-load .bar i {width: 60%;}
}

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
        '<div class="jb-hero-row">'
        f'<div class="jb-hero-ci">{ci_img(76)}</div>'
        "<div>"
        '<div class="jb-logo">전북특별자치도 · 청년 정착 &amp; 혜택 비서</div>'
        "<h1>전북청년혜택톡</h1>"
        "</div></div>"
        "<p>나이·사는 곳·상황만 알려주세요.<br>받을 수 있는 전북 청년 혜택을 근거와 함께 찾아드려요.</p>"
        f"{chip}"
        '<span class="jb-chip">개인정보는 저장하지 않아요</span>'
        f'<div class="jb-slogan">{SLOGAN_1} · {SLOGAN_2}</div>'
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
        '<div class="jb-foot">전북청년혜택톡은 참고용 안내 서비스입니다. 최종 자격·일정·금액은 공고 원문과 담당 기관에서 꼭 확인하세요.<br>'
        "입력한 정보와 업로드한 파일은 서버에 저장하지 않아요.</div>",
        unsafe_allow_html=True,
    )


# --- 로딩 효과 (CI + 슬로건) ----------------------------------------------
def loading_html(message: str) -> str:
    return (
        '<div class="jb-load" role="status" aria-live="polite">'
        f'<div class="ring">{ci_img(110)}</div>'
        f'<div class="s1">{escape(SLOGAN_1)}</div>'
        f'<div class="s2">{escape(SLOGAN_2)}</div>'
        '<div class="bar"><i></i></div>'
        f'<div class="msg">{escape(message)}</div>'
        "</div>"
    )


@contextmanager
def loading(message: str, min_seconds: float = 1.0):
    """처리하는 동안 CI·슬로건 로딩 화면을 보여준다. 너무 빨리 끝나도 최소 시간은 유지."""
    slot = st.empty()
    slot.markdown(loading_html(message), unsafe_allow_html=True)
    start = time.monotonic()
    try:
        yield
    finally:
        wait = min_seconds - (time.monotonic() - start)
        if wait > 0:
            time.sleep(wait)
        slot.empty()


# --- 지역 히트맵 결과 -----------------------------------------------------
def region_result_html(stat, stats) -> str:
    """선택한 시·군의 조회 결과(건수·순위·전북 공통·분야)."""
    return (
        f"<h5 style='margin:2px 0 0;font-size:1.15rem;padding:0'>{escape(stat.name)} 조회 결과</h5>"
        '<div class="jb-tiles">'
        f'<div class="jb-tile"><b>{stat.count}<small>건</small></b><span>{escape(stat.name)} 혜택</span></div>'
        f'<div class="jb-tile"><b>{stat.rank}<small>위 / 14</small></b><span>도내 혜택 순위</span></div>'
        f'<div class="jb-tile"><b>{stats.common}<small>건</small></b><span>전북 공통 혜택</span></div>'
        "</div>"
    )


def centers_html(region: str, centers) -> str:
    """선택한 시·군의 청년센터(온통청년 청년센터 API)."""
    cards = []
    for c in centers:
        lines = []
        if c.address:
            lines.append(f"📍 {escape(c.address)}")
        if c.phone:
            tel = "".join(ch for ch in c.phone if ch.isdigit() or ch == "-")
            lines.append(f'📞 <a href="tel:{escape(tel)}">{escape(c.phone)}</a>')
        if c.url.startswith(("http://", "https://")):
            lines.append(f'🔗 <a href="{escape(c.url)}" target="_blank" rel="noopener noreferrer">홈페이지</a>')
        cards.append(
            '<div class="jb-card">'
            '<span class="badge soon">청년센터</span>'
            f"<h4>{escape(c.name)}</h4>"
            f'<div class="jb-meta">{"<br>".join(lines)}</div>'
            "</div>"
        )
    return f"<h5 style='margin:6px 0 0;font-size:1.05rem;padding:0'>{escape(region)} 청년센터 {len(centers)}곳</h5>" + "".join(cards)


def steps_html(step: int) -> str:
    """상단 3단계 안내. step: 1=지역 고르기, 2=내 정보 입력, 3=맞춤 결과."""
    names = ["지역 고르기", "내 정보 입력", "맞춤 결과"]
    parts = []
    for i, name in enumerate(names, 1):
        cls = "done" if i < step else "cur" if i == step else ""
        mark = "✓" if i < step else str(i)
        parts.append(f'<span class="st {cls}"><span class="n">{mark}</span> <span class="s">{escape(name)}</span></span>')
    return '<div class="jb-steps">' + '<span class="bar"></span>'.join(parts) + "</div>"


def info_cta_html(region: str) -> str:
    """지역을 고른 뒤 아래 '내 정보' 양식으로 안내하는 줄."""
    return (
        '<div class="jb-cta"><div class="tx"><b>나이·상황을 알려주면 나에게 맞는 혜택만 골라드려요</b>'
        f"{escape(region)}은(는) 이미 선택돼 있어요. 1분이면 돼요.</div>"
        '<a href="#profile-form">내 정보 입력하기 ↓</a></div>'
    )
