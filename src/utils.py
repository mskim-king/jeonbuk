"""공용 유틸리티."""
from __future__ import annotations

import re
from typing import Any

_DATE_RE = re.compile(r"(20\d{2})\D{0,2}(\d{1,2})\D{0,2}(\d{1,2})")


def to_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(str(value).replace(",", "").strip()))
    except (ValueError, TypeError):
        return None


def normalize_date(value: Any) -> str:
    """20250113 / 2025-01-13 / 2025.1.13 / 2025년 1월 13일 → 'YYYY-MM-DD'. 실패 시 ''."""
    if not value:
        return ""
    m = _DATE_RE.search(str(value))
    if not m:
        return ""
    y, mo, d = (int(x) for x in m.groups())
    if not (1 <= mo <= 12 and 1 <= d <= 31):
        return ""
    return f"{y:04d}-{mo:02d}-{d:02d}"


def parse_period(value: Any) -> tuple[str, str]:
    """'20250113 ~ 20250205' 같은 기간 문자열 → (시작, 종료) ISO 날짜. 없으면 ''."""
    if not value:
        return "", ""
    dates = [
        f"{int(y):04d}-{int(m):02d}-{int(d):02d}"
        for y, m, d in _DATE_RE.findall(str(value))
        if 1 <= int(m) <= 12 and 1 <= int(d) <= 31
    ]
    if not dates:
        return "", ""
    return dates[0], dates[1] if len(dates) > 1 else ""


def pick(d: dict[str, Any], keys: list[str], default: Any = None) -> Any:
    """후보 키 중 값이 있는 첫 번째를 반환 (API 응답 키 이름이 달라도 흡수)."""
    for k in keys:
        v = d.get(k)
        if v not in (None, "", [], {}):
            return v
    return default


def find_records(obj: Any) -> list[dict[str, Any]]:
    """응답 JSON 안에서 '딕셔너리 목록'을 재귀적으로 찾아 가장 큰 것을 반환."""
    best: list[dict[str, Any]] = []

    def walk(o: Any) -> None:
        nonlocal best
        if isinstance(o, list):
            if o and all(isinstance(x, dict) for x in o) and len(o) > len(best):
                best = o
            for x in o:
                walk(x)
        elif isinstance(o, dict):
            for v in o.values():
                walk(v)

    walk(obj)
    return best


def split_list(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return [s.strip() for s in re.split(r"[,\n;/]", str(value)) if s.strip()]


def clean(text: Any, limit: int | None = None) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    return s[:limit] if limit else s
