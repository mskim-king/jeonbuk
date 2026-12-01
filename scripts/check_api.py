#!/usr/bin/env python3
"""API 키 발급 직후 '실제 응답 구조'를 확인하는 진단 스크립트.

사용:  python scripts/check_api.py youth      # 온통청년 청년정책 API
       python scripts/check_api.py center     # 온통청년 청년센터 API (getSpace)
       python scripts/check_api.py welfare    # 지자체복지서비스 API

출력: HTTP 상태, 응답 형식, 최상위 키, 첫 레코드의 필드명과 값 일부.
→ src/collectors/*.py 의 KEYS 후보와 다르면 거기만 수정하면 됩니다.
API 키는 출력하지 않습니다.
"""
from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import parse_qsl

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import requests  # noqa: E402

from src.collectors import welfare  # noqa: E402
from src.config import get_settings  # noqa: E402
from src.utils import find_records  # noqa: E402


def _redact(msg: str, s) -> str:
    for secret in (s.youth_api_key, s.youth_center_api_key, s.data_go_kr_api_key):
        if secret:
            msg = msg.replace(secret, "***")
    return msg


def _show_record(rec: dict) -> None:
    print(f"  필드 {len(rec)}개:")
    for k, v in rec.items():
        print(f"   - {k}: {str(v)[:70]!r}")


def check_youth() -> int:
    s = get_settings()
    if not s.youth_api_key:
        print("YOUTH_POLICY_API_KEY 가 .env 에 없어요.")
        return 1
    params = {
        s.youth_api_key_param: s.youth_api_key,
        s.youth_page_param: 1,
        s.youth_size_param: 3,
        **dict(parse_qsl(s.youth_extra_params)),
    }
    try:
        r = requests.get(s.youth_api_url, params=params, timeout=30)
    except requests.RequestException as exc:
        print("요청 실패:", _redact(str(exc), s))
        return 1
    print("HTTP", r.status_code, "|", r.headers.get("content-type"))
    try:
        data = r.json()
    except ValueError:
        print("JSON 이 아니에요. 앞부분:", _redact(r.text[:300], s))
        return 1
    print("최상위 키:", list(data) if isinstance(data, dict) else type(data).__name__)
    records = find_records(data)
    print("레코드 수:", len(records))
    if records:
        _show_record(records[0])
    return 0


def check_center() -> int:
    s = get_settings()
    if not s.youth_center_api_key:
        print("YOUTH_CENTER_API_KEY(또는 YOUTH_POLICY_API_KEY)가 .env 에 없어요.")
        return 1
    params = {s.youth_center_api_key_param: s.youth_center_api_key, s.youth_page_param: 1, s.youth_size_param: 100, "rtnType": "json"}
    try:
        r = requests.get(s.youth_center_api_url, params=params, timeout=30)
    except requests.RequestException as exc:
        print("요청 실패:", _redact(str(exc), s))
        return 1
    print("HTTP", r.status_code, "|", r.headers.get("content-type"))
    try:
        data = r.json()
    except ValueError:
        print("JSON 이 아니에요. 앞부분:", _redact(r.text[:300], s))
        return 1
    print("최상위 키:", list(data) if isinstance(data, dict) else type(data).__name__)
    records = find_records(data)
    print("레코드 수:", len(records))
    if records:
        _show_record(records[0])
        from collections import Counter

        print("시도별:", dict(Counter(str(x.get("stdgCtpvCdNm", "?")) for x in records).most_common(20)))
        from src.collectors import youth_center

        print("전북으로 걸러진 센터 수(이 페이지):", len(youth_center.parse_records(records, s)))
    return 0


def check_welfare() -> int:
    s = get_settings()
    if not s.data_go_kr_api_key:
        print("DATA_GO_KR_API_KEY 가 .env 에 없어요.")
        return 1
    url = f"{s.welfare_api_url}/LcgvWelfarelist"
    params = {
        "serviceKey": s.data_go_kr_api_key, "callTp": "L", "pageNo": 1,
        "numOfRows": 3, "srchKeyCode": "003", "searchWrd": "전북",
    }
    try:
        r = requests.get(url, params=params, timeout=30)
    except requests.RequestException as exc:
        print("요청 실패:", _redact(str(exc), s))
        return 1
    print("HTTP", r.status_code, "|", r.headers.get("content-type"))
    try:
        items = welfare.parse_items(r.text)
    except Exception:  # noqa: BLE001
        print("XML 파싱 실패. 앞부분:", _redact(r.text[:400], s))
        return 1
    print("항목 수:", len(items))
    if items:
        _show_record(items[0])
    else:
        print("응답 앞부분:", _redact(r.text[:400], s))
    return 0


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else ""
    if target == "youth":
        raise SystemExit(check_youth())
    if target == "center":
        raise SystemExit(check_center())
    if target == "welfare":
        raise SystemExit(check_welfare())
    print(__doc__)
    raise SystemExit(2)
