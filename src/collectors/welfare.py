"""지자체복지서비스(한국사회보장정보원, 복지로 기반) API 수집기.

※ 응답은 XML 이며 태그를 평탄화해 '후보 키 목록'으로 느슨하게 매핑합니다.
   키 발급 후 `python scripts/check_api.py welfare` 로 실제 응답을 확인하세요.
   자유서술에서 연령·소득을 추정하지 않고 '확인 필요'로 표시하는 보수적 방식입니다.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET

import requests

from ..config import Settings
from ..models import ALL_JEONBUK, REGIONS, Policy
from ..utils import clean, pick, split_list

KEYS = {
    "id": ["servId"],
    "name": ["servNm"],
    "org": ["jurMnofNm", "jurOrgNm"],
    "sido": ["ctpvNm"],
    "sigungu": ["sggNm"],
    "summary": ["servDgst"],
    "target": ["tgtrDtlCn", "sprtTrgtCn"],
    "criteria": ["slctCritCn"],
    "benefit": ["alwServCn", "srvPvsnNm"],
    "how": ["aplyMtdNm", "aplyMtdCn", "aplyMtdDc"],
    "life": ["lifeNmArray"],
    "who": ["trgterIndvdlNmArray"],
    "theme": ["intrsThemaNmArray"],
    "link": ["servDtlLink"],
}


def flatten(element: ET.Element) -> dict[str, str]:
    """XML 요소 하위의 말단 태그를 {태그: 텍스트(중복은 ; 로 연결)} 로 평탄화."""
    out: dict[str, str] = {}
    for el in element.iter():
        if len(el) == 0 and el.text and el.text.strip():
            tag = el.tag
            text = el.text.strip()
            out[tag] = f"{out[tag]}; {text}" if tag in out else text
    return out


def parse_items(xml_text: str) -> list[dict[str, str]]:
    """목록 응답에서 서비스 항목들을 찾아 dict 목록으로 변환."""
    root = ET.fromstring(xml_text)
    items = []
    for el in root.iter():
        children = {c.tag for c in el}
        if "servId" in children or ("servNm" in children and el is not root):
            items.append(flatten(el))
    return items


def _is_jeonbuk(rec: dict[str, str]) -> bool:
    text = " ".join(
        [pick(rec, KEYS["sido"], ""), pick(rec, KEYS["org"], ""), pick(rec, KEYS["sigungu"], "")]
    )
    return "전북" in text or "전라북도" in text


def to_policy(rec: dict[str, str]) -> Policy | None:
    name = clean(pick(rec, KEYS["name"], ""))
    sid = pick(rec, KEYS["id"], "")
    if not name or not sid:
        return None
    sigungu = clean(pick(rec, KEYS["sigungu"], ""))
    regions = [r for r in REGIONS if sigungu.startswith(r[:2]) and sigungu] or [ALL_JEONBUK]

    tags = [
        f"생애주기: {pick(rec, KEYS['life'])}" if pick(rec, KEYS["life"]) else "",
        f"대상 특성: {pick(rec, KEYS['who'])}" if pick(rec, KEYS["who"]) else "",
    ]
    eligibility = " / ".join(
        x
        for x in (
            clean(pick(rec, KEYS["target"], ""), 300),
            clean(pick(rec, KEYS["criteria"], ""), 300),
            *tags,
        )
        if x
    )
    link = clean(pick(rec, KEYS["link"], ""))
    theme = pick(rec, KEYS["theme"], "")
    category = "복지·생활"
    if "주거" in theme:
        category = "주거"
    elif "일자리" in theme or "고용" in theme:
        category = "일자리"
    elif "교육" in theme or "문화" in theme:
        category = "교육·문화"

    return Policy(
        id=f"welfare-{sid}",
        name=name,
        category=category,
        org=clean(pick(rec, KEYS["org"], "")),
        regions=regions,
        summary=clean(pick(rec, KEYS["summary"], ""), 400),
        benefit=clean(pick(rec, KEYS["benefit"], ""), 400),
        eligibility_text=eligibility[:600],
        statuses=[],
        apply_url=link,
        how_to_apply=clean(pick(rec, KEYS["how"], ""), 300),
        documents=split_list(pick(rec, ["basfrmList"], ""))[:5],
        source_url=link,
        source_label="복지로 지자체복지서비스 (한국사회보장정보원)",
    )


def _get_xml(sess: requests.Session, url: str, params: dict) -> str:
    resp = sess.get(url, params=params, timeout=30)
    resp.raise_for_status()
    return resp.text


def fetch(settings: Settings, session: requests.Session | None = None) -> list[Policy]:
    if not settings.data_go_kr_api_key:
        raise RuntimeError("DATA_GO_KR_API_KEY 가 설정되지 않았어요.")
    sess = session or requests.Session()
    list_url = f"{settings.welfare_api_url}/LcgvWelfarelist"
    detail_url = f"{settings.welfare_api_url}/LcgvWelfaredetailed"

    found: dict[str, dict[str, str]] = {}
    for word in settings.welfare_search_words:
        for page in range(1, settings.collect_max_pages + 1):
            xml_text = _get_xml(
                sess,
                list_url,
                {
                    "serviceKey": settings.data_go_kr_api_key,
                    "callTp": "L",
                    "pageNo": page,
                    "numOfRows": 100,
                    "srchKeyCode": "003",  # 제목+내용
                    "searchWrd": word,
                },
            )
            items = parse_items(xml_text)
            if not items:
                break
            for rec in items:
                if _is_jeonbuk(rec) and rec.get("servId"):
                    found[rec["servId"]] = rec
            if len(items) < 100:
                break

    policies: list[Policy] = []
    for n, (sid, rec) in enumerate(found.items()):
        merged = dict(rec)
        if n < settings.welfare_detail_limit:
            try:
                detail_xml = _get_xml(
                    sess,
                    detail_url,
                    {"serviceKey": settings.data_go_kr_api_key, "callTp": "D", "servId": sid},
                )
                merged.update(flatten(ET.fromstring(detail_xml)))
            except (requests.RequestException, ET.ParseError):
                pass  # 상세 실패 시 목록 정보만 사용
        p = to_policy(merged)
        if p:
            policies.append(p)
    return policies
