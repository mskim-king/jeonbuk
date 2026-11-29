import io

import pytest
from pypdf import PdfWriter

from src.eligibility import ELIGIBLE, INELIGIBLE, evaluate
from src.models import Profile
from src.upload import (
    UploadError,
    analyze_notice,
    extract_text,
    heuristic_extract,
    mask_pii,
)

NOTICE = """군산시 공고 제2026 - 569호
「2026년 전북청년 함께 두배적금」 모집공고
❍ 모집기간: 2026. 3. 3.(화) 09:00 ~ 3. 16.(월) 18:00
❍ 접수기간: 2026. 3. 3. ~ 2026. 3. 16.
❍ 지원대상: 군산시 거주 근로청년(18~39세, 중위소득 140% 이하)
❍ 지원내용: 월10만원 납입시 지자체 동일금액 적립, 2년 만기
❍ 신청방법: 두배적금 홈페이지 온라인 신청 및 서류 업로드
문의 010-1234-5678, 담당자 주민번호 900101-1234567
"""


def test_mask_pii():
    out = mask_pii("연락처 010-1234-5678 주민번호 900101-1234567 문의 063-280-3953")
    assert "010-1234-5678" not in out and "900101-1234567" not in out
    assert "[휴대전화]" in out and "[주민번호]" in out
    assert "063-280-3953" in out  # 기관 대표번호는 유지


def test_heuristic_extract_fields():
    f = heuristic_extract(NOTICE)
    assert f["name"] == "2026년 전북청년 함께 두배적금"
    assert (f["age_min"], f["age_max"]) == (18, 39)
    assert f["income_max_pct"] == 140
    assert f["apply_start"] == "2026-03-03" and f["apply_end"] == "2026-03-16"
    assert f["regions"] == ["군산시"]
    assert "재직 중(근로자)" in f["statuses"]
    assert "동일금액" in f["benefit"]


def test_age_max_miman_is_exclusive():
    assert heuristic_extract("만 40세 미만 청년")["age_max"] == 39
    assert heuristic_extract("만 19세 이상 청년")["age_min"] == 19


def test_analyze_without_key_masks_and_judges():
    a = analyze_notice(NOTICE, "test.txt")
    assert a.used_llm is False
    assert "010-1234-5678" not in a.text and "900101-1234567" not in a.text
    ok = Profile(age=28, region="군산시", status="재직 중(근로자)", income_band="중위소득 100% 이하")
    assert evaluate(a.policy, ok).level == ELIGIBLE
    too_old = Profile(age=45, region="군산시", status="재직 중(근로자)", income_band="중위소득 100% 이하")
    assert evaluate(a.policy, too_old).level == INELIGIBLE


def test_contradictory_age_dropped():
    from src.upload import fields_to_policy

    p = fields_to_policy({"name": "x", "age_min": 65, "age_max": 17}, "t", "f")
    assert p.age_min is None and p.age_max is None


def test_extract_text_txt_and_cp949():
    assert "공고" in extract_text("a.txt", "공고 내용입니다".encode("utf-8"))
    assert "공고" in extract_text("a.txt", "공고 내용입니다".encode("cp949"))


def test_extract_text_rejects_bad_inputs():
    with pytest.raises(UploadError):
        extract_text("a.exe", b"x")
    with pytest.raises(UploadError):
        extract_text("a.pdf", b"not a pdf")
    with pytest.raises(UploadError):  # 이미지는 AI 키가 필요
        extract_text("a.png", b"\x89PNG")


def test_extract_text_size_limit(monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    with pytest.raises(UploadError):
        extract_text("a.txt", b"x" * (1024 * 1024 + 1))


def test_empty_pdf_gives_scan_hint():
    buf = io.BytesIO()
    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    w.write(buf)
    with pytest.raises(UploadError) as e:
        extract_text("scan.pdf", buf.getvalue())
    assert "스캔" in str(e.value)
