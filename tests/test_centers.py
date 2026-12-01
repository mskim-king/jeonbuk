"""청년센터 로딩·화면 조각·AI 색인 문서 검증."""
import json

from src import centers as cl
from src import ui


def write(tmp_path, items):
    (tmp_path / cl.CENTER_FILE).write_text(json.dumps({"centers": items}, ensure_ascii=False), encoding="utf-8")


def test_load_missing_or_broken_file_is_empty(tmp_path):
    assert cl.load_centers(tmp_path) == []
    (tmp_path / cl.CENTER_FILE).write_text("{깨진", encoding="utf-8")
    assert cl.load_centers(tmp_path) == []


def test_load_group_and_index_documents(tmp_path):
    write(tmp_path, [
        {"id": "center-1", "name": "전주시 청년센터", "region": "전주시", "phone": "063-1", "address": "전주 어딘가", "url": "https://a.kr", "extra": 1},
        {"id": "center-2", "name": "남원 청년공간", "region": "남원시"},
        {"id": "", "name": "id 없음"},
    ])
    cs = cl.load_centers(tmp_path)
    assert [c.id for c in cs] == ["center-1", "center-2"]
    assert list(cl.by_region(cs)) == ["전주시", "남원시"]
    docs = cl.as_policies(cs)
    assert docs[0].name == "전주시 청년센터 (청년센터)" and "063-1" in docs[0].summary and docs[0].regions == ["전주시"]
    assert docs[0].source_label == "온통청년 청년센터 API"


def test_centers_html_escapes_and_blocks_unsafe_links():
    c = cl.Center(id="1", name="<b>센터</b>", region="전주시", phone="063-123-4567", address="주소 & 동",
                  url="javascript:alert(1)")
    html = ui.centers_html("전주시", [c])
    assert "&lt;b&gt;센터" in html and "<b>센터</b>" not in html and "주소 &amp; 동" in html
    assert 'href="tel:063-123-4567"' in html and "javascript:" not in html
    ok = ui.centers_html("전주시", [cl.Center(id="2", name="n", url="https://a.kr/x")])
    assert 'href="https://a.kr/x"' in ok and 'rel="noopener noreferrer"' in ok
