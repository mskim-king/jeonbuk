"""청년센터 데이터 로딩 (data/youth_centers.json — 온통청년 청년센터 API 수집본)."""
from __future__ import annotations

import json
from dataclasses import dataclass

from .config import DATA_DIR
from .models import Policy

CENTER_FILE = "youth_centers.json"


@dataclass(frozen=True)
class Center:
    id: str
    name: str
    region: str = ""
    phone: str = ""
    address: str = ""
    url: str = ""


def load_centers(data_dir=None) -> list[Center]:
    """수집본이 없거나 깨졌으면 빈 목록(화면에서는 청년센터 영역을 숨긴다)."""
    path = (data_dir or DATA_DIR) / CENTER_FILE
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    known = Center.__dataclass_fields__
    return [
        Center(**{k: v for k, v in c.items() if k in known})
        for c in raw.get("centers", [])
        if isinstance(c, dict) and c.get("id") and c.get("name")
    ]


def by_region(centers: list[Center]) -> dict[str, list[Center]]:
    out: dict[str, list[Center]] = {}
    for c in centers:
        out.setdefault(c.region, []).append(c)
    return out


def as_policies(centers: list[Center]) -> list[Policy]:
    """AI 상담(RAG) 색인에만 쓰는 문서. 혜택 판정·지도 집계 목록에는 넣지 않는다."""
    docs = []
    for c in centers:
        where = f" ({c.region})" if c.region else ""
        parts = [f"{c.name}{where}은 온통청년에 등록된 지역 청년센터예요."]
        if c.address:
            parts.append(f"주소: {c.address}")
        if c.phone:
            parts.append(f"전화: {c.phone}")
        if c.url:
            parts.append(f"홈페이지: {c.url}")
        docs.append(
            Policy(
                id=c.id,
                name=f"{c.name} (청년센터)",
                category="복지·생활",
                regions=[c.region] if c.region else ["전북 전체"],
                summary=" ".join(parts),
                source_url=c.url,
                source_label="온통청년 청년센터 API",
            )
        )
    return docs
