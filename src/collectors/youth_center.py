"""온통청년 청년센터 API 수집기 (https://www.youthcenter.go.kr/go/ythip/getSpace).

요청: apiKeyNm(인증키·필수), pageNum, pageSize, rtnType=json(필수), ctpvCd, sggCd, plcSn, plcType
응답: youthPolicyList[] — cntrSn(센터일련번호), cntrNm, cntrTelno, cntrAddr, cntrDaddr, cntrUrlAddr,
      stdgCtpvCd/stdgCtpvCdNm(법정동 시도), stdgSggCd/stdgSggCdNm(법정동 시군구)
인증키는 청년정책 API 와 같은 온통청년 키(YOUTH_POLICY_API_KEY)를 씁니다.
시도코드 표기가 달라질 수 있어(52/45 등) 서버 필터 대신 전국 목록을 받아 전북만 걸러냅니다.
"""
from __future__ import annotations

import requests

from ..config import Settings
from ..models import REGIONS
from ..utils import clean, find_records, pick
from .youth import _get_json

KEYS = {
    "id": ["cntrSn", "센터일련번호"],
    "name": ["cntrNm", "센터명"],
    "phone": ["cntrTelno", "센터전화번호"],
    "addr": ["cntrAddr", "센터주소"],
    "daddr": ["cntrDaddr", "센터상세주소"],
    "url": ["cntrUrlAddr", "센터URL주소"],
    "sido_cd": ["stdgCtpvCd"],
    "sido_nm": ["stdgCtpvCdNm"],
    "sgg_cd": ["stdgSggCd"],
    "sgg_nm": ["stdgSggCdNm"],
}
PAGE_SIZE = 100
MAX_PAGES = 10
# 마지막 fetch 의 진단 정보(0건일 때 원인 파악용). 키 값은 담지 않는다.
last_diag: str = ""


def _region_of(sgg_name: str, address: str, name: str = "") -> str:
    """시·군 이름. '전주시 완산구' 처럼 구가 붙으면 앞의 시로 합친다."""
    for text in (sgg_name, address, name):
        for r in REGIONS:
            if r in text:
                return r
    return ""


def _is_jeonbuk(rec: dict, settings: Settings) -> bool:
    sido_cd = str(pick(rec, KEYS["sido_cd"], "") or "")
    sido_nm = clean(pick(rec, KEYS["sido_nm"], ""))
    addr = clean(pick(rec, KEYS["addr"], ""))
    return (
        any(sido_cd.startswith(p) for p in settings.youth_region_prefixes)
        or "전북" in sido_nm
        or "전라북도" in sido_nm
        or any(t in addr for t in ("전북", "전라북도"))
    )


def parse_records(records: list[dict], settings: Settings, trusted: bool = False) -> list[dict]:
    """trusted=True 는 서버가 이미 전북으로 걸러준 응답(시도 필드가 비어 있을 때)."""
    out: dict[str, dict] = {}
    for rec in records:
        if not trusted and not _is_jeonbuk(rec, settings):
            continue
        name = clean(pick(rec, KEYS["name"], ""))
        if not name:
            continue
        raw_id = str(pick(rec, KEYS["id"], name))
        addr = clean(pick(rec, KEYS["addr"], ""))
        daddr = clean(pick(rec, KEYS["daddr"], ""))
        url = clean(pick(rec, KEYS["url"], ""))
        out[f"center-{raw_id}"] = {
            "id": f"center-{raw_id}",
            "name": name,
            "region": _region_of(clean(pick(rec, KEYS["sgg_nm"], "")), addr, name),
            "phone": clean(pick(rec, KEYS["phone"], "")),
            "address": " ".join(x for x in (addr, daddr) if x),
            "url": url if url.startswith(("http://", "https://")) else "",
        }
    return list(out.values())


# 실제 데이터가 오는 추가 파라미터 조합을 찾는다(문서상 pageType 값에 따라 응답 내용이 달라질 수 있음).
VARIANTS: list[dict] = [{}, {"pageType": "1"}, {"pageType": "2"}, {"pageType": "3"}, {"plcType": "1"}]


def _named(records: list) -> int:
    return sum(1 for r in records if isinstance(r, dict) and clean(pick(r, KEYS["name"], "")))


def fetch(settings: Settings, session: requests.Session | None = None) -> list[dict]:
    if not settings.youth_center_api_key:
        raise RuntimeError("YOUTH_CENTER_API_KEY(또는 YOUTH_POLICY_API_KEY)가 설정되지 않았어요.")
    global last_diag
    last_diag = ""
    sess = session or requests.Session()

    def request(page: int, extra: dict) -> list:
        params = {
            settings.youth_api_key_param: settings.youth_center_api_key,
            settings.youth_page_param: page,
            settings.youth_size_param: PAGE_SIZE,
            "rtnType": "json",
            **extra,
        }
        return find_records(_get_json(sess, settings.youth_center_api_url, params))

    # 1) 이름이 채워진 레코드를 주는 파라미터 조합 찾기
    extra: dict | None = None
    probes = []
    for v in VARIANTS:
        try:
            recs = request(1, v)
        except requests.RequestException as exc:
            probes.append(f"{v}: 오류 {type(exc).__name__}")
            continue
        n = _named(recs)
        probes.append(f"{v}: {len(recs)}건 중 이름있음 {n}")
        if n:
            extra = v
            break
    last_diag = " | ".join(probes)
    if extra is None:
        return []

    # 2) 전국 목록을 모아 전북만 거른다(시도 필드가 비어 있으면 서버 필터 ctpvCd 로 재시도)
    def collect(filter_extra: dict, trusted: bool) -> tuple[dict[str, dict], int]:
        found: dict[str, dict] = {}
        total = 0
        for page in range(1, MAX_PAGES + 1):
            try:
                recs = request(page, {**extra, **filter_extra})
            except requests.RequestException:
                if found or total:
                    break  # 앞선 페이지는 살린다
                raise
            if not recs:
                break
            total += len(recs)
            for item in parse_records(recs, settings, trusted=trusted):
                found[item["id"]] = item
            if len(recs) < PAGE_SIZE:
                break
        return found, total

    collected, total = collect({}, False)
    if not collected and total:
        for prefix in settings.youth_region_prefixes:
            found, n = collect({"ctpvCd": prefix}, True)
            last_diag += f" | ctpvCd={prefix}: {n}건"
            if found and n < total:  # 필터가 무시되면(전국과 같은 수) 쓰지 않는다
                collected = found
                break
    last_diag += f" | 전국 {total}건 중 전북 {len(collected)}건, 파라미터={extra}"
    return sorted(collected.values(), key=lambda c: (c["region"], c["name"]))
