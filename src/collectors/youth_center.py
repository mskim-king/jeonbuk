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


def fetch(settings: Settings, session: requests.Session | None = None) -> list[dict]:
    if not settings.youth_api_key:
        raise RuntimeError("YOUTH_POLICY_API_KEY 가 설정되지 않았어요.")
    global last_diag
    last_diag = ""
    sess = session or requests.Session()
    collected: dict[str, dict] = {}
    seen = 0
    sidos: dict[str, int] = {}
    addrs: list[str] = []
    for page in range(1, MAX_PAGES + 1):
        params = {
            settings.youth_api_key_param: settings.youth_api_key,
            settings.youth_page_param: page,
            settings.youth_size_param: PAGE_SIZE,
            "rtnType": "json",
        }
        try:
            data = _get_json(sess, settings.youth_center_api_url, params)
        except requests.RequestException:
            if collected:
                break  # 앞선 페이지는 살린다
            raise
        records = find_records(data)
        if page == 1:
            top = list(data.keys())[:8] if isinstance(data, dict) else type(data).__name__
            msg = ""
            if isinstance(data, dict):
                for k in ("resultMessage", "message", "msg", "errMsg", "resultCode", "code"):
                    if k in data:
                        msg += f" {k}={str(data[k])[:80]}"
            sample = sorted(records[0].keys())[:12] if records and isinstance(records[0], dict) else []
            raw = ""
            if isinstance(data, dict):
                res = data.get("result")
                raw = f" / result타입={type(res).__name__}"
                if isinstance(res, dict):
                    raw += f" result키={list(res.keys())[:8]}"
                raw += f" / 원본첫레코드={str(records[0])[:300] if records else ''}"
            last_diag = f"{raw} 응답 최상위 키={top}{msg} / 레코드 {len(records)}건 / 첫 레코드 키={sample}"
        if not records:
            break
        seen += len(records)
        for r in records:
            if isinstance(r, dict):
                k = f"{pick(r, KEYS['sido_cd'], '')}:{clean(pick(r, KEYS['sido_nm'], ''))}"
                sidos[k] = sidos.get(k, 0) + 1
                if len(addrs) < 4 and any(x in clean(pick(r, KEYS["addr"], "")) for x in ("전주", "익산", "군산", "전북")):
                    addrs.append(clean(pick(r, KEYS["addr"], ""))[:30])
                elif len(addrs) < 2:
                    addrs.append(clean(pick(r, KEYS["addr"], ""))[:30])
        for item in parse_records(records, settings):
            collected[item["id"]] = item
        if len(records) < PAGE_SIZE:
            break
    if not collected and seen:
        # 응답의 시도·주소 필드가 비어 있으면 서버 필터(ctpvCd)로 전북만 받아 본다.
        for prefix in settings.youth_region_prefixes:
            try:
                data = _get_json(sess, settings.youth_center_api_url, {
                    settings.youth_api_key_param: settings.youth_api_key,
                    settings.youth_page_param: 1,
                    settings.youth_size_param: PAGE_SIZE,
                    "rtnType": "json",
                    "ctpvCd": prefix,
                })
            except requests.RequestException:
                continue
            recs = find_records(data)
            last_diag += f" / ctpvCd={prefix}: {len(recs)}건 예시={[clean(pick(r, KEYS['name'], '')) for r in recs[:3]]}"
            if recs and len(recs) < seen:  # 필터가 무시되면(전국과 같은 수) 쓰지 않는다
                for item in parse_records(recs, settings, trusted=True):
                    collected[item["id"]] = item
                break
    last_diag += f" / 주소예시={addrs[:4]} / 전국 {seen}건 중 전북 {len(collected)}건 / 시도 분포={sidos}"
    return sorted(collected.values(), key=lambda c: (c["region"], c["name"]))
