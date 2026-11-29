"""도메인 모델과 선택지 상수."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any

# --- 선택지 -------------------------------------------------------------
REGIONS = [
    "전주시", "군산시", "익산시", "정읍시", "남원시", "김제시", "완주군",
    "진안군", "무주군", "장수군", "임실군", "순창군", "고창군", "부안군",
]
OUTSIDE = "전북 외 지역 (전입 예정)"
REGION_CHOICES = REGIONS + [OUTSIDE]
ALL_JEONBUK = "전북 전체"

STATUSES = [
    "미취업·구직 중",
    "재직 중(근로자)",
    "창업·자영업",
    "농업·어업 종사",
    "학생",
    "기타",
]

# 중위소득 구간 → (하한%, 상한%). None 은 "모름"
INCOME_BANDS: dict[str, tuple[int, int] | None] = {
    "잘 모르겠어요": None,
    "중위소득 100% 이하": (0, 100),
    "100% 초과 ~ 140% 이하": (100, 140),
    "140% 초과 ~ 150% 이하": (140, 150),
    "150% 초과": (150, 10_000),
}

CATEGORIES = ["일자리", "주거", "금융·자산", "창업·농업", "교육·문화", "복지·생활"]


# --- 모델 ---------------------------------------------------------------
@dataclass
class Profile:
    age: int | None = None
    region: str = ""
    status: str = ""
    income_band: str = "잘 모르겠어요"
    interests: list[str] = field(default_factory=list)

    @property
    def income_range(self) -> tuple[int, int] | None:
        return INCOME_BANDS.get(self.income_band)

    def summary(self) -> str:
        parts = []
        if self.age:
            parts.append(f"만 {self.age}세")
        if self.region:
            parts.append(self.region)
        if self.status:
            parts.append(self.status)
        if self.income_band and self.income_range:
            parts.append(self.income_band)
        return " · ".join(parts)

    def is_filled(self) -> bool:
        return bool(self.age and self.region and self.status)


@dataclass
class Policy:
    id: str
    name: str
    category: str = "복지·생활"
    org: str = ""
    regions: list[str] = field(default_factory=lambda: [ALL_JEONBUK])
    summary: str = ""
    benefit: str = ""
    eligibility_text: str = ""
    age_min: int | None = None
    age_max: int | None = None
    income_max_pct: int | None = None  # 기준 중위소득 %
    statuses: list[str] = field(default_factory=list)  # 비어 있으면 제한 없음/미상
    apply_start: str = ""  # YYYY-MM-DD
    apply_end: str = ""
    apply_url: str = ""
    how_to_apply: str = ""
    documents: list[str] = field(default_factory=list)
    source_url: str = ""
    source_label: str = ""
    year: int | None = None
    is_sample: bool = False

    def full_text(self) -> str:
        """RAG 인덱싱·상담에 쓰는 본문."""
        lines = [f"정책명: {self.name}"]
        if self.org:
            lines.append(f"주관: {self.org}")
        if self.regions:
            lines.append(f"대상 지역: {', '.join(self.regions)}")
        if self.summary:
            lines.append(f"개요: {self.summary}")
        if self.benefit:
            lines.append(f"지원 내용: {self.benefit}")
        if self.eligibility_text:
            lines.append(f"지원 대상: {self.eligibility_text}")
        if self.how_to_apply:
            lines.append(f"신청 방법: {self.how_to_apply}")
        if self.documents:
            lines.append(f"제출 서류: {', '.join(self.documents)}")
        if self.apply_start or self.apply_end:
            lines.append(f"접수 기간: {self.apply_start or '미정'} ~ {self.apply_end or '미정'}")
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Policy":
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        known.setdefault("id", d.get("id") or d.get("name", "unknown"))
        known.setdefault("name", d.get("name", "이름 없음"))
        return cls(**known)


def period_state(policy: Policy, today: date | None = None) -> tuple[str, int]:
    """(라벨, 정렬순서). 접수 중 < 상시 < 예정 < 마감."""
    today = today or date.today()
    try:
        start = date.fromisoformat(policy.apply_start) if policy.apply_start else None
        end = date.fromisoformat(policy.apply_end) if policy.apply_end else None
    except ValueError:
        start = end = None
    if not start and not end:
        return "상시·일정 확인", 1
    if end and today > end:
        return "마감", 3
    if start and today < start:
        return "접수 예정", 2
    return "접수 중", 0
