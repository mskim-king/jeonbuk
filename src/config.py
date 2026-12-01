"""환경 설정.

우선순위: 실제 환경변수 > .env 파일 > Streamlit secrets(배포 환경) > 기본값.
키 값은 절대 화면·로그에 출력하지 않습니다 (UI에는 설정 여부만 표시).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("JEONBUK_DATA_DIR") or ROOT / "data")  # 테스트에서 샘플 폴더로 바꿀 수 있게

# .env 는 로컬 개발용입니다. 이미 설정된 실제 환경변수는 덮어쓰지 않습니다.
load_dotenv(ROOT / ".env", override=False)


def _get(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value and value.strip():
        return value.strip()
    # Streamlit Community Cloud 의 Secrets 설정 지원 (없으면 조용히 무시)
    try:
        import streamlit as st

        if name in st.secrets:
            return str(st.secrets[name]).strip()
    except Exception:  # noqa: BLE001 - secrets 파일이 없을 때 등
        pass
    return default


def _get_int(name: str, default: int) -> int:
    try:
        return int(_get(name, str(default)))
    except ValueError:
        return default


def _get_bool(name: str, default: bool) -> bool:
    raw = _get(name, "")
    if not raw:
        return default
    return raw.lower() in {"1", "true", "yes", "y", "on"}


@dataclass(frozen=True)
class Settings:
    # --- AI ---
    google_api_key: str
    gemini_model: str
    embedding_model: str
    use_embeddings: bool
    # --- 공공데이터 ---
    data_go_kr_api_key: str  # 공공데이터포털 인증키 (지자체복지서비스 등)
    youth_api_key: str  # 온통청년 청년정책 API 키
    youth_api_url: str
    youth_api_key_param: str
    youth_page_param: str
    youth_size_param: str
    youth_extra_params: str
    youth_region_prefixes: tuple[str, ...]
    youth_include_national: bool
    youth_center_api_key: str  # 청년센터 API 전용 키(없으면 청년정책 키 사용)
    youth_center_api_url: str  # 온통청년 청년센터 API (청년정책 API 와 같은 인증키)
    welfare_api_url: str
    welfare_search_words: tuple[str, ...]
    collect_max_pages: int
    welfare_detail_limit: int
    # --- 앱 ---
    max_upload_mb: int

    @property
    def llm_enabled(self) -> bool:
        return bool(self.google_api_key)


def get_settings() -> Settings:
    """호출 시점의 환경을 읽습니다 (테스트에서 환경변수 변경이 반영되도록 캐시하지 않음)."""
    return Settings(
        google_api_key=_get("GOOGLE_API_KEY"),
        gemini_model=_get("GEMINI_MODEL", "gemini-2.5-flash"),
        embedding_model=_get("GEMINI_EMBEDDING_MODEL", "models/gemini-embedding-001"),
        use_embeddings=_get_bool("USE_EMBEDDINGS", True),
        data_go_kr_api_key=_get("DATA_GO_KR_API_KEY"),
        youth_api_key=_get("YOUTH_POLICY_API_KEY"),
        youth_api_url=_get("YOUTH_POLICY_API_URL", "https://www.youthcenter.go.kr/go/ythip/getPlcy"),
        youth_api_key_param=_get("YOUTH_POLICY_KEY_PARAM", "apiKeyNm"),
        youth_page_param=_get("YOUTH_POLICY_PAGE_PARAM", "pageNum"),
        youth_size_param=_get("YOUTH_POLICY_SIZE_PARAM", "pageSize"),
        youth_extra_params=_get("YOUTH_POLICY_EXTRA_PARAMS", "rtnType=json"),
        # 전북 법정동 코드 앞자리. 행정구역 개편으로 52(신) / 45(구) 둘 다 허용. 명세 확인 후 조정하세요.
        youth_region_prefixes=tuple(
            p.strip() for p in _get("YOUTH_REGION_PREFIXES", "52,45").split(",") if p.strip()
        ),
        youth_include_national=_get_bool("YOUTH_INCLUDE_NATIONAL", False),
        youth_center_api_key=_get("YOUTH_CENTER_API_KEY") or _get("YOUTH_POLICY_API_KEY"),
        youth_center_api_url=_get(
            "YOUTH_CENTER_API_URL", "https://www.youthcenter.go.kr/go/ythip/getSpace"
        ),
        welfare_api_url=_get(
            "WELFARE_API_URL", "https://apis.data.go.kr/B554287/LocalGovernmentWelfareInformations"
        ),
        welfare_search_words=tuple(
            w.strip()
            for w in _get(
                "WELFARE_SEARCH_WORDS",
                "전북,전주,군산,익산,정읍,남원,김제,완주,진안,무주,장수,임실,순창,고창,부안",
            ).split(",")
            if w.strip()
        ),
        collect_max_pages=_get_int("COLLECT_MAX_PAGES", 5),
        welfare_detail_limit=_get_int("WELFARE_DETAIL_LIMIT", 150),
        max_upload_mb=_get_int("MAX_UPLOAD_MB", 10),
    )
