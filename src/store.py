"""정책 데이터 로딩.

data/policies.json (수집 결과)이 있고 비어 있지 않으면 'live', 아니면 샘플로 동작합니다.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .config import DATA_DIR
from .models import Policy
from .regionfilter import is_other_region

LIVE_FILE = "policies.json"
SAMPLE_FILE = "policies.sample.json"


@dataclass
class DataMeta:
    mode: str  # "live" | "sample"
    updated_at: str = ""
    counts: dict[str, int] = field(default_factory=dict)
    total: int = 0


def _read(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def load_policies(data_dir: Path | None = None) -> tuple[list[Policy], DataMeta]:
    data_dir = data_dir or DATA_DIR
    live = data_dir / LIVE_FILE
    if live.exists():
        try:
            raw = _read(live)
            items = raw.get("policies", [])
            if items:
                policies = [Policy.from_dict(p) for p in items]
                policies = [p for p in policies if not is_other_region(p.name, p.org)]
                meta = DataMeta(
                    mode="live",
                    updated_at=raw.get("updated_at", ""),
                    counts=raw.get("counts", {}),
                    total=len(policies),
                )
                return policies, meta
        except (json.JSONDecodeError, OSError):
            pass  # 깨진 수집 파일이면 샘플로 폴백

    raw = _read(data_dir / SAMPLE_FILE)
    policies = [Policy.from_dict(p) for p in raw.get("policies", [])]
    return policies, DataMeta(mode="sample", total=len(policies))


def data_signature(data_dir: Path | None = None) -> str:
    """캐시 무효화용: 데이터 파일 수정시각 조합."""
    data_dir = data_dir or DATA_DIR
    parts = []
    for name in (LIVE_FILE, SAMPLE_FILE, "youth_centers.json"):
        p = data_dir / name
        parts.append(f"{name}:{p.stat().st_mtime_ns if p.exists() else 0}")
    return "|".join(parts)
