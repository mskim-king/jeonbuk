"""전북 시·군 히트맵 지도: 지역별 혜택 건수 집계 + 클릭 가능한 지도 컴포넌트.

지도 경계는 통계청(KOSTAT) 행정구역 경계를 단순화한 ``assets/jeonbuk_map.json`` 입니다.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import streamlit.components.v1 as components

from .models import ALL_JEONBUK, REGIONS, Policy, period_state

ROOT = Path(__file__).resolve().parent.parent
MAP_JSON = ROOT / "assets" / "jeonbuk_map.json"
_COMPONENT_DIR = Path(__file__).resolve().parent / "map_component"

# CI 남색 계열 히트맵 램프 (옅음 → 진함)
RAMP = [(0.0, "#EAF1FB"), (0.35, "#A9C1EC"), (0.7, "#4C73CF"), (1.0, "#1B3A8C")]
TEXT_DARK = "#14213D"
TEXT_LIGHT = "#FFFFFF"


@dataclass
class RegionStat:
    name: str
    count: int = 0
    rank: int = 0
    categories: dict[str, int] = field(default_factory=dict)
    policies: list[Policy] = field(default_factory=list)


@dataclass
class MapStats:
    regions: dict[str, RegionStat]
    common: int  # '전북 전체' 대상 사업 수
    total: int

    def ranking(self) -> list[RegionStat]:
        return sorted(self.regions.values(), key=lambda s: (s.rank, s.name))

    @property
    def max_count(self) -> int:
        return max((s.count for s in self.regions.values()), default=0)

    @property
    def min_count(self) -> int:
        return min((s.count for s in self.regions.values()), default=0)


def compute_stats(policies: list[Policy]) -> MapStats:
    """시·군별 사업 수. 한 사업이 여러 지역에 걸치면 각 지역에 모두 센다. '전북 전체'는 따로 센다."""
    regions = {r: RegionStat(name=r) for r in REGIONS}
    common = 0
    for p in policies:
        if not p.regions or ALL_JEONBUK in p.regions:
            common += 1
            continue
        for r in p.regions:
            st = regions.get(r)
            if st is None:
                continue
            st.count += 1
            st.categories[p.category] = st.categories.get(p.category, 0) + 1
            st.policies.append(p)
    order = sorted(regions.values(), key=lambda s: (-s.count, REGIONS.index(s.name)))
    prev, prev_rank = None, 0
    for i, s in enumerate(order, 1):  # 동점은 같은 순위
        s.rank = prev_rank if s.count == prev else i
        prev, prev_rank = s.count, s.rank
        s.policies.sort(key=lambda p: (period_state(p)[1], p.name))
        s.categories = dict(sorted(s.categories.items(), key=lambda kv: -kv[1]))
    return MapStats(regions=regions, common=common, total=len(policies))


def _hex(c: str) -> tuple[int, int, int]:
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


def heat_color(t: float) -> str:
    t = min(1.0, max(0.0, t))
    for (a, ca), (b, cb) in zip(RAMP, RAMP[1:]):
        if t <= b:
            f = (t - a) / (b - a) if b > a else 0
            ra, rb = _hex(ca), _hex(cb)
            return "#%02X%02X%02X" % tuple(round(x + (y - x) * f) for x, y in zip(ra, rb))
    return RAMP[-1][1]


def _lum(c: str) -> float:
    def ch(v: int) -> float:
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = (ch(x) for x in _hex(c))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def text_on(bg: str) -> str:
    """배경에 대비가 더 큰 글자색. (중간 톤에서는 어느 쪽도 4.5:1 에 못 미쳐 지도에서는 반대색 외곽선을 함께 둔다)"""

    def contrast(fg: str) -> float:
        a, b = sorted((_lum(bg), _lum(fg)), reverse=True)
        return (a + 0.05) / (b + 0.05)

    return TEXT_LIGHT if contrast(TEXT_LIGHT) >= contrast(TEXT_DARK) else TEXT_DARK


@lru_cache(maxsize=1)
def _geometry() -> list[dict]:
    return json.loads(MAP_JSON.read_text(encoding="utf-8"))["regions"]


@lru_cache(maxsize=1)
def view_box(margin: float = 10.0) -> str:
    """경계 전체를 꼭 맞게 담는 viewBox (여백 낭비 없이 지도를 크게 보이도록)."""
    xs: list[float] = []
    ys: list[float] = []
    for g in _geometry():
        for x, y in re.findall(r"(-?[\d.]+) (-?[\d.]+)", g["d"]):
            xs.append(float(x))
            ys.append(float(y))
    x0, y0 = min(xs) - margin, min(ys) - margin
    return f"{x0:.1f} {y0:.1f} {max(xs) + margin - x0:.1f} {max(ys) + margin - y0:.1f}"


def map_payload(stats: MapStats, selected: str | None) -> dict:
    lo, hi = stats.min_count, stats.max_count
    regions = []
    for g in _geometry():
        s = stats.regions[g["name"]]
        t = (s.count - lo) / (hi - lo) if hi > lo else 0.5
        fill = heat_color(t)
        regions.append(
            {
                "name": g["name"],
                "short": g["name"][:-1],
                "d": g["d"],
                "x": g["x"],
                "y": g["y"],
                "count": s.count,
                "rank": s.rank,
                "fill": fill,
                "text": text_on(fill),
                "halo": TEXT_DARK if text_on(fill) == TEXT_LIGHT else TEXT_LIGHT,
            }
        )
    return {
        "regions": regions,
        "viewBox": view_box(),
        "selected": selected or "",
        "min": lo,
        "max": hi,
        "ramp": [c for _, c in RAMP],
    }


def score_payload(scores: dict[str, dict], selected: str | None, lmin: str, lmax: str) -> dict:
    """점수형 지도(예: 이사 추천). scores[지역] = {"score": 0~100, "rank": 순위, "tip": 말풍선 문구}."""
    vals = [s["score"] for s in scores.values()]
    lo, hi = min(vals), max(vals)
    regions = []
    for g in _geometry():
        s = scores[g["name"]]
        t = (s["score"] - lo) / (hi - lo) if hi > lo else 0.5
        fill = heat_color(t)
        regions.append(
            {
                "name": g["name"],
                "short": g["name"][:-1],
                "d": g["d"],
                "x": g["x"],
                "y": g["y"],
                "count": s["score"],
                "rank": s["rank"],
                "tip": s["tip"],
                "fill": fill,
                "text": text_on(fill),
                "halo": TEXT_DARK if text_on(fill) == TEXT_LIGHT else TEXT_LIGHT,
            }
        )
    return {
        "regions": regions,
        "viewBox": view_box(),
        "selected": selected or "",
        "min": lo,
        "max": hi,
        "lmin": lmin,
        "lmax": lmax,
        "ramp": [c for _, c in RAMP],
    }


def _fresh_click(value, key: str) -> str | None:
    """컴포넌트는 마지막 클릭 값을 계속 돌려준다. 새로 눌린 클릭(토큰이 바뀐 것)만 이름을 돌려준다.

    그렇지 않으면 TOP5 버튼 등 다른 경로로 지역을 바꿔도 옛 지도 클릭이 다시 적용돼 되돌아간다.
    """
    import streamlit as st

    if isinstance(value, dict):
        token = value.get("t")
        if token is not None and st.session_state.get(f"{key}__tok") != token:
            st.session_state[f"{key}__tok"] = token
            return value.get("name")
        return None
    return value if isinstance(value, str) else None


_component = components.declare_component("jeonbuk_heatmap", path=str(_COMPONENT_DIR))


def render_map(stats: MapStats, selected: str | None, key: str = "jb_map") -> str | None:
    """지도를 그리고, 사용자가 누른 시·군 이름(없으면 None)을 돌려준다."""
    value = _component(payload=map_payload(stats, selected), default=None, key=key)
    name = _fresh_click(value, key)
    return name if name in stats.regions else None


def render_score_map(payload: dict, key: str) -> str | None:
    """점수형 지도를 그리고 누른 시·군 이름(없으면 None)을 돌려준다."""
    value = _component(payload=payload, default=None, key=key)
    name = _fresh_click(value, key)
    return name if name in set(REGIONS) else None
