"""온통청년 청년정책 API 수집기.

※ 응답 필드명은 공개 명세를 기준으로 한 '후보 키 목록'으로 느슨하게 매핑합니다.
   API 키 발급 후 `python scripts/check_api.py youth` 로 실제 응답 키를 확인하고,
   다르면 아래 KEYS 만 고치면 됩니다. (요청 파라미터명·URL 은 .env 로 조정 가능)
"""
from __future__ import annotations

import re
import time
from urllib.parse import parse_qsl

import requests

from ..config import Settings
from ..regionfilter import is_other_region
from ..models import ALL_JEONBUK, REGIONS, Policy
from ..utils import clean, find_records, parse_period, pick, split_list, to_int

KEYS = {
    "id": ["plcyNo", "plcyId", "bizId", "정책번호", "id"],
    "name": ["plcyNm", "정책명", "polyBizSjnm", "name"],
    "summary": ["plcyExplnCn", "정책설명", "polyItcnCn"],
    "benefit": ["plcySprtCn", "지원내용", "sporCn"],
    "cat_l": ["lclsfNm", "정책대분류명"],
    "cat_m": ["mclsfNm", "정책중분류명"],
    "age_min": ["sprtTrgtMinAge", "지원대상최소연령", "ageInfo"],
    "age_max": ["sprtTrgtMaxAge", "지원대상최대연령"],
    "period": ["aplyYmd", "신청기간", "rqutPrdCn"],
    "apply_url": ["aplyUrlAddr", "신청URL", "rqutUrla"],
    "ref_url": ["refUrlAddr1", "refUrlAddr2", "참고URL"],
    "how": ["plcyAplyMthdCn", "신청방법", "rqutProcCn"],
    "docs": ["sbmsnDcmntCn", "제출서류", "pstnPaprCn"],
    "extra": ["addAplyQlfcCndCn", "추가신청자격조건"],
    "target": ["ptcpPrpTrgtCn", "참여제안대상"],
    "earn_etc": ["earnEtcCn", "소득기타내용"],
    "org": ["sprvsnInstCdNm", "operInstCdNm", "주관기관명", "cnsgNmor"],
    "zip": ["zipCd", "법정시군구코드"],
}

_INCOME_RE = re.compile(r"중위\s*소득\s*(\d{2,3})\s*%")


def _category(large: str, mid: str) -> str:
    text = f"{large} {mid}"
    if "일자리" in text or "취업" in text or "창업" in text and "농" not in text:
        return "일자리"
    if "주거" in text:
        return "주거"
    if "금융" in text or "자산" in text:
        return "금융·자산"
    if "농" in text or "창업" in text:
        return "창업·농업"
    if "교육" in text or "문화" in text or "참여" in text:
        return "교육·문화"
    return "복지·생활"


def _in_jeonbuk(zip_value: str, prefixes: tuple[str, ...]) -> bool:
    codes = [c for c in re.split(r"[,\s]+", str(zip_value or "")) if c]
    return any(c.startswith(p) for c in codes for p in prefixes)


def parse_records(records: list[dict], settings: Settings) -> list[Policy]:
    policies: list[Policy] = []
    for rec in records:
        zip_value = pick(rec, KEYS["zip"], "")
        if not _in_jeonbuk(zip_value, settings.youth_region_prefixes):
            if not (settings.youth_include_national and not zip_value):
                continue
        name = clean(pick(rec, KEYS["name"], ""))
        if not name:
            continue
        raw_id = str(pick(rec, KEYS["id"], name))

        age_min = to_int(pick(rec, KEYS["age_min"])) or None  # 0 은 '제한 없음'으로 간주
        age_max = to_int(pick(rec, KEYS["age_max"])) or None
        if age_min and age_max and age_min > age_max:
            age_min = age_max = None

        cond_text = " ".join(clean(pick(rec, KEYS[k], "")) for k in ("extra", "target", "earn_etc"))
        m = _INCOME_RE.search(cond_text)
        income = int(m.group(1)) if m else None

        org = clean(pick(rec, KEYS["org"], ""))
        if is_other_region(name, org):
            continue  # 전국 공모라도 다른 시·도가 주관하는 사업은 뺀다
        haystack = f"{name} {org}"
        regions = [r for r in REGIONS if r in haystack] or [ALL_JEONBUK]

        start, end = parse_period(pick(rec, KEYS["period"], ""))
        apply_url = clean(pick(rec, KEYS["apply_url"], ""))
        ref_url = clean(pick(rec, KEYS["ref_url"], ""))

        policies.append(
            Policy(
                id=f"youth-{raw_id}",
                name=name,
                category=_category(
                    clean(pick(rec, KEYS["cat_l"], "")), clean(pick(rec, KEYS["cat_m"], ""))
                ),
                org=org,
                regions=regions,
                summary=clean(pick(rec, KEYS["summary"], ""), 400),
                benefit=clean(pick(rec, KEYS["benefit"], ""), 400),
                eligibility_text=clean(cond_text, 500),
                age_min=age_min,
                age_max=age_max,
                income_max_pct=income,
                statuses=[],  # 자유서술에서 추정하지 않음 → '확인 필요'로 안전하게 표시
                apply_start=start,
                apply_end=end,
                apply_url=apply_url or ref_url,
                how_to_apply=clean(pick(rec, KEYS["how"], ""), 400),
                documents=split_list(pick(rec, KEYS["docs"], ""))[:10],
                source_url=ref_url or apply_url,
                source_label="온통청년 청년정책 API",
            )
        )
    return policies


def _get_json(sess: requests.Session, url: str, params: dict, tries: int = 3):
    """5xx·네트워크 오류는 짧게 재시도한다. 4xx(키 오류 등)는 즉시 실패."""
    last: Exception | None = None
    for i in range(tries):
        try:
            resp = sess.get(url, params=params, timeout=20)
            if getattr(resp, "status_code", 200) < 500:
                resp.raise_for_status()
                return resp.json()
            last = requests.HTTPError(f"{resp.status_code} Server Error", response=resp)
        except (requests.ConnectionError, requests.Timeout) as exc:
            last = exc
        time.sleep(1.5 * (i + 1))
    assert last is not None
    raise last


def fetch(settings: Settings, session: requests.Session | None = None) -> list[Policy]:
    if not settings.youth_api_key:
        raise RuntimeError("YOUTH_POLICY_API_KEY 가 설정되지 않았어요.")
    sess = session or requests.Session()
    extra = dict(parse_qsl(settings.youth_extra_params))
    page_size = 100
    collected: dict[str, Policy] = {}
    failed: list[int] = []
    last_page = settings.collect_max_pages * 10

    def grab(page: int, tries: int = 3):
        params = {
            settings.youth_api_key_param: settings.youth_api_key,
            settings.youth_page_param: page,
            settings.youth_size_param: page_size,
            **extra,
        }
        return find_records(_get_json(sess, settings.youth_api_url, params, tries=tries))

    for page in range(1, last_page + 1):
        try:
            records = grab(page)
        except requests.RequestException as exc:
            if page == 1:
                raise
            # 한 페이지가 실패해도 건너뛰고 계속 받는다(뒤에서 다시 시도)
            print(f"  ! youth {page}페이지 실패({type(exc).__name__}) → 나중에 재시도")
            failed.append(page)
            continue
        if not records:
            break
        for p in parse_records(records, settings):
            collected[p.id] = p
        if len(records) < page_size:
            break
    # 실패한 페이지를 천천히 다시 시도해 누락을 메운다
    for attempt in range(1, 4):
        if not failed:
            break
        time.sleep(5 * attempt)
        for page in list(failed):
            try:
                records = grab(page, tries=4)
            except requests.RequestException:
                continue
            for p in parse_records(records, settings):
                collected[p.id] = p
            failed.remove(page)
    if failed:
        print(f"  ! youth 끝내 받지 못한 페이지: {failed} (다음 수집 때 다시 시도)")
    return list(collected.values())
