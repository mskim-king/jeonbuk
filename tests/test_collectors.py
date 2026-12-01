import json

import pytest

from src.collectors import welfare, youth, youth_center
from src.config import get_settings
from src.utils import find_records, normalize_date, parse_period

YOUTH_PAYLOAD = {
    "resultCode": 200,
    "result": {
        "pagging": {"totCount": 3},
        "youthPolicyList": [
            {
                "plcyNo": "P1", "plcyNm": "전북 청년 월세 지원", "plcyExplnCn": "월세를 지원합니다",
                "plcySprtCn": "월 20만원", "lclsfNm": "주거", "mclsfNm": "월세",
                "sprtTrgtMinAge": "19", "sprtTrgtMaxAge": "39", "aplyYmd": "20250113 ~ 20250205",
                "aplyUrlAddr": "https://example.go.kr/apply", "zipCd": "52111,52113",
                "earnEtcCn": "기준 중위소득 60% 이하", "sprvsnInstCdNm": "전주시",
            },
            {  # 타 지역 → 제외
                "plcyNo": "P2", "plcyNm": "서울 청년 정책", "zipCd": "11110",
            },
            {  # 나이 제한 없음(0) → None
                "plcyNo": "P3", "plcyNm": "군산 청년 일자리", "sprtTrgtMinAge": "0", "sprtTrgtMaxAge": "0",
                "zipCd": "45130", "lclsfNm": "일자리",
            },
        ],
    },
}


def test_util_functions():
    assert normalize_date("20250113") == "2025-01-13"
    assert normalize_date("2025.1.3") == "2025-01-03"
    assert normalize_date("2025년 3월 16일") == "2025-03-16"
    assert normalize_date("abc") == ""
    assert parse_period("20250113 ~ 20250205") == ("2025-01-13", "2025-02-05")
    assert parse_period("상시") == ("", "")
    assert len(find_records(YOUTH_PAYLOAD)) == 3


def test_youth_parse_filters_and_maps():
    records = find_records(YOUTH_PAYLOAD)
    items = youth.parse_records(records, get_settings())
    ids = {p.id for p in items}
    assert ids == {"youth-P1", "youth-P3"}  # 서울 제외
    p1 = next(p for p in items if p.id == "youth-P1")
    assert p1.category == "주거"
    assert (p1.age_min, p1.age_max) == (19, 39)
    assert p1.income_max_pct == 60
    assert (p1.apply_start, p1.apply_end) == ("2025-01-13", "2025-02-05")
    assert p1.regions == ["전주시"]
    p3 = next(p for p in items if p.id == "youth-P3")
    assert p3.age_min is None and p3.age_max is None
    assert p3.category == "일자리"


WELFARE_LIST = """<?xml version="1.0" encoding="UTF-8"?>
<wantedList><totalCount>2</totalCount><resultCode>0</resultCode>
<servList><servId>WLF1</servId><servNm>전주시 어르신 돌봄</servNm><jurMnofNm>전북특별자치도 전주시</jurMnofNm>
<ctpvNm>전북특별자치도</ctpvNm><sggNm>전주시</sggNm><servDgst>돌봄 서비스</servDgst>
<servDtlLink>https://www.bokjiro.go.kr/ssis-tbu/WLF1</servDtlLink></servList>
<servList><servId>WLF2</servId><servNm>서울 복지</servNm><ctpvNm>서울특별시</ctpvNm><sggNm>강남구</sggNm></servList>
</wantedList>"""

WELFARE_DETAIL = """<wantedDtl><servId>WLF1</servId><servNm>전주시 어르신 돌봄</servNm>
<tgtrDtlCn>만 65세 이상 독거노인</tgtrDtlCn><slctCritCn>기준 중위소득 100% 이하</slctCritCn>
<alwServCn>월 1회 방문 돌봄</alwServCn><lifeNmArray>노년</lifeNmArray></wantedDtl>"""


def test_welfare_parse_and_policy():
    items = welfare.parse_items(WELFARE_LIST)
    assert len(items) == 2
    jb = [r for r in items if welfare._is_jeonbuk(r)]
    assert [r["servId"] for r in jb] == ["WLF1"]
    merged = {**jb[0], **welfare.flatten(__import__("xml.etree.ElementTree", fromlist=["x"]).fromstring(WELFARE_DETAIL))}
    p = welfare.to_policy(merged)
    assert p.id == "welfare-WLF1" and p.regions == ["전주시"]
    assert "65세" in p.eligibility_text and "노년" in p.eligibility_text
    assert p.statuses == [] and p.age_min is None  # 자유서술에서 추정하지 않음
    assert p.apply_url.startswith("https://")


class FakeResp:
    def __init__(self, *, js=None, text=""):
        self._js, self.text = js, text

    def raise_for_status(self):
        pass

    def json(self):
        return self._js


class FakeSession:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def get(self, url, params=None, timeout=None):
        self.calls.append(params)
        return self.pages[min(len(self.calls) - 1, len(self.pages) - 1)]


def test_youth_fetch_paginates_and_uses_configured_params(monkeypatch):
    monkeypatch.setenv("YOUTH_POLICY_API_KEY", "SECRET")
    s = get_settings()
    sess = FakeSession([FakeResp(js=YOUTH_PAYLOAD)])
    items = youth.fetch(s, session=sess)
    assert len(items) == 2
    assert sess.calls[0]["apiKeyNm"] == "SECRET" and sess.calls[0]["pageNum"] == 1
    assert sess.calls[0]["rtnType"] == "json"


def test_fetch_requires_key():
    with pytest.raises(RuntimeError):
        youth.fetch(get_settings())
    with pytest.raises(RuntimeError):
        welfare.fetch(get_settings())


# --- scripts/collect.py ---------------------------------------------------
def test_collect_no_keys_keeps_sample(tmp_path, monkeypatch, capsys):
    import scripts.collect as collect

    monkeypatch.setattr(collect, "LIVE_PATH", tmp_path / "policies.json")
    assert collect.run() == 0
    assert not (tmp_path / "policies.json").exists()
    assert "샘플" in capsys.readouterr().out


def test_collect_writes_and_skips_when_unchanged(tmp_path, monkeypatch):
    import scripts.collect as collect

    monkeypatch.setenv("YOUTH_POLICY_API_KEY", "SECRET")
    live = tmp_path / "policies.json"
    monkeypatch.setattr(collect, "LIVE_PATH", live)
    monkeypatch.setattr(collect, "CENTER_PATH", tmp_path / "youth_centers.json")
    monkeypatch.setattr(collect.youth_center, "fetch", lambda s: [])  # 청년센터는 별도 테스트에서 검증
    monkeypatch.setattr(collect.youth, "fetch", lambda s: youth.parse_records(find_records(YOUTH_PAYLOAD), s))

    assert collect.run() == 0
    data = json.loads(live.read_text(encoding="utf-8"))
    assert data["counts"]["youth"] == 2 and len(data["policies"]) == 2
    first = live.read_text(encoding="utf-8")
    assert collect.run() == 0
    assert live.read_text(encoding="utf-8") == first  # 변경 없으면 파일 유지(updated_at 도 그대로)


def test_collect_failure_keeps_previous_data_and_redacts_key(tmp_path, monkeypatch, capsys):
    import scripts.collect as collect

    monkeypatch.setenv("YOUTH_POLICY_API_KEY", "SECRET123")
    live = tmp_path / "policies.json"
    monkeypatch.setattr(collect, "LIVE_PATH", live)
    monkeypatch.setattr(collect, "CENTER_PATH", tmp_path / "youth_centers.json")
    monkeypatch.setattr(collect.youth_center, "fetch", lambda s: [])
    monkeypatch.setattr(collect.youth, "fetch", lambda s: youth.parse_records(find_records(YOUTH_PAYLOAD), s))
    collect.run()
    before = live.read_text(encoding="utf-8")

    def boom(s):
        raise RuntimeError("GET https://x/api?apiKeyNm=SECRET123 failed")

    monkeypatch.setattr(collect.youth, "fetch", boom)
    assert collect.run() == 1  # 실패는 종료코드로 알림
    err = capsys.readouterr().err
    assert "SECRET123" not in err and "***" in err
    assert live.read_text(encoding="utf-8") == before  # 이전 수집분 보존


def test_youth_fetch_keeps_partial_when_later_page_fails(monkeypatch):
    """뒤쪽 페이지가 서버 500이어도 앞서 받은 데이터는 저장한다."""
    import requests as rq

    monkeypatch.setenv("YOUTH_POLICY_API_KEY", "SECRET")
    monkeypatch.setattr(youth.time, "sleep", lambda *_: None)
    s = get_settings()
    base = YOUTH_PAYLOAD["result"]["youthPolicyList"][0]
    full_page = [{**base, "plcyNo": f"X{i}"} for i in range(100)]  # page_size(100) 꽉 찬 1페이지
    first = {"result": {"youthPolicyList": full_page}}

    class Sess:
        def __init__(self):
            self.n = 0

        def get(self, url, params=None, timeout=None):
            self.n += 1
            if params["pageNum"] == 1:
                return FakeResp(js=first)
            raise rq.ConnectionError("boom")

    items = youth.fetch(s, session=Sess())
    assert len(items) == 100


def test_youth_fetch_skips_failed_middle_page_then_recovers_it(monkeypatch):
    """중간 페이지가 한 번 실패해도 건너뛰고 계속 받고, 마지막에 다시 시도해 메운다."""
    import requests as rq

    monkeypatch.setenv("YOUTH_POLICY_API_KEY", "SECRET")
    monkeypatch.setattr(youth.time, "sleep", lambda *_: None)
    s = get_settings()
    base = YOUTH_PAYLOAD["result"]["youthPolicyList"][0]

    def page_of(n, count):
        return {"result": {"youthPolicyList": [{**base, "plcyNo": f"P{n}-{i}"} for i in range(count)]}}

    class Sess:
        calls2 = 0

        def get(self, url, params=None, timeout=None):
            n = params["pageNum"]
            if n == 2:
                Sess.calls2 += 1
                if Sess.calls2 <= 3:  # 첫 시도(재시도 3회 포함)는 모두 실패
                    raise rq.ConnectionError("boom")
            return FakeResp(js=page_of(n, 100 if n < 3 else 5))

    items = youth.fetch(s, session=Sess())
    assert len(items) == 205  # 1페이지 100 + 2페이지 100(재시도로 복구) + 3페이지 5


# --- 청년센터 API (getSpace) ------------------------------------------------
CENTER_PAYLOAD = {
    "resultCode": 200,
    "result": {
        "pagging": {"totCount": 4},
        "youthPolicyList": [
            {"cntrSn": "101", "cntrNm": "전주시 청년센터", "cntrTelno": "063-111-2222",
             "cntrAddr": "전북특별자치도 전주시 완산구 홍산로 1", "cntrDaddr": "2층",
             "cntrUrlAddr": "https://example.go.kr/jeonju", "stdgCtpvCd": "52", "stdgCtpvCdNm": "전북특별자치도",
             "stdgSggCd": "52111", "stdgSggCdNm": "전주시 완산구"},
            {"cntrSn": "102", "cntrNm": "남원 청년공간", "cntrTelno": "", "cntrAddr": "전라북도 남원시 어딘가 3",
             "cntrUrlAddr": "javascript:alert(1)", "stdgCtpvCd": "45", "stdgCtpvCdNm": "전라북도",
             "stdgSggCdNm": "남원시"},
            {"cntrSn": "201", "cntrNm": "서울 청년센터", "cntrAddr": "서울특별시 종로구", "stdgCtpvCd": "11",
             "stdgCtpvCdNm": "서울특별시", "stdgSggCdNm": "종로구"},
            {"cntrSn": "103", "cntrNm": "", "stdgCtpvCdNm": "전북특별자치도"},  # 이름 없음 → 제외
        ],
    },
}


def test_youth_center_parse_filters_jeonbuk_and_maps():
    items = youth_center.parse_records(find_records(CENTER_PAYLOAD), get_settings())
    assert [c["id"] for c in items] == ["center-101", "center-102"]  # 서울·이름 없는 항목 제외
    jj = items[0]
    assert jj["region"] == "전주시"  # '전주시 완산구' → 시로 합침
    assert jj["address"] == "전북특별자치도 전주시 완산구 홍산로 1 2층"
    assert jj["url"] == "https://example.go.kr/jeonju" and jj["phone"] == "063-111-2222"
    assert items[1]["region"] == "남원시" and items[1]["url"] == ""  # http(s) 아닌 링크는 버림


def test_youth_center_fetch_pages_and_params(monkeypatch):
    monkeypatch.setenv("YOUTH_POLICY_API_KEY", "SECRET")
    calls = []

    class Resp:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return CENTER_PAYLOAD

    class Sess:
        def get(self, url, params=None, timeout=None):
            calls.append((url, params))
            return Resp()

    got = youth_center.fetch(get_settings(), session=Sess())
    assert len(got) == 2 and len(calls) == 2  # 탐색 1회 + 수집 1페이지(100건 미만이면 종료)
    url, params = calls[0]
    assert url.endswith("/go/ythip/getSpace")
    assert params["apiKeyNm"] == "SECRET" and params["rtnType"] == "json" and params["pageSize"] == 100


def test_youth_center_fetch_finds_pagetype_that_returns_data(monkeypatch):
    monkeypatch.setenv("YOUTH_POLICY_API_KEY", "SECRET")
    empty = {"result": {"youthPolicyList": [{"cntrNm": None, "cntrSn": None}]}}

    class Resp:
        status_code = 200

        def __init__(self, body):
            self.body = body

        def raise_for_status(self):
            pass

        def json(self):
            return self.body

    class Sess:
        def get(self, url, params=None, timeout=None):
            return Resp(CENTER_PAYLOAD if params.get("pageType") == "2" else empty)

    got = youth_center.fetch(get_settings(), session=Sess())
    assert {c["name"] for c in got} == {"전주시 청년센터", "남원 청년공간"}
    assert "pageType" in youth_center.last_diag


def test_collect_centers_writes_keeps_old_on_failure_and_never_fails_run(tmp_path, monkeypatch, capsys):
    import scripts.collect as collect

    monkeypatch.setenv("YOUTH_POLICY_API_KEY", "SECRET123")
    path = tmp_path / "youth_centers.json"
    monkeypatch.setattr(collect, "CENTER_PATH", path)
    monkeypatch.setattr(collect, "LIVE_PATH", tmp_path / "policies.json")
    centers = youth_center.parse_records(find_records(CENTER_PAYLOAD), get_settings())
    monkeypatch.setattr(collect.youth_center, "fetch", lambda s: centers)

    assert collect.run(only="center") == 0
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["count"] == 2 and saved["centers"][0]["name"] == "전주시 청년센터"
    before = path.read_text(encoding="utf-8")
    assert collect.run(only="center") == 0 and path.read_text(encoding="utf-8") == before  # 변경 없으면 유지

    def boom(s):
        raise RuntimeError("403 apiKeyNm=SECRET123 not allowed")

    monkeypatch.setattr(collect.youth_center, "fetch", boom)
    assert collect.run(only="center") == 0  # 센터 실패가 수집 전체를 실패시키지 않음
    err = capsys.readouterr().err
    assert "SECRET123" not in err and "***" in err and path.read_text(encoding="utf-8") == before
    monkeypatch.setattr(collect.youth_center, "fetch", lambda s: [])
    assert collect.run(only="center") == 0 and path.read_text(encoding="utf-8") == before  # 0건이면 덮어쓰지 않음


def test_center_key_falls_back_to_policy_key(monkeypatch):
    monkeypatch.setenv("YOUTH_POLICY_API_KEY", "POLICY")
    monkeypatch.setenv("YOUTH_CENTER_API_KEY", "")
    assert get_settings().youth_center_api_key == "POLICY"
    monkeypatch.setenv("YOUTH_CENTER_API_KEY", "CENTER")
    assert get_settings().youth_center_api_key == "CENTER"
