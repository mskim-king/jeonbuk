"""공고문 업로드 분석.

* PDF / TXT / 이미지(PNG·JPG) / 붙여넣은 텍스트 지원
* 업로드 파일은 디스크에 저장하지 않고 메모리에서만 처리
* 주민등록번호·휴대전화번호는 AI 처리 전에 자동 마스킹
* 키가 없으면 규칙(정규식) 기반 추출로 대체
"""
from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass

from .config import Settings, get_settings
from .llm import extract_notice_fields, transcribe_image
from .models import ALL_JEONBUK, REGIONS, STATUSES, Policy
from .utils import clean, normalize_date, to_int

TEXT_EXT = {".txt", ".md"}
IMAGE_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
MAX_PDF_PAGES = 60

_RRN = re.compile(r"\b\d{6}\s*-\s*[1-4]\d{6}\b")
_MOBILE = re.compile(r"\b01[016789]\s*-?\s*\d{3,4}\s*-?\s*\d{4}\b")


class UploadError(Exception):
    """사용자에게 그대로 보여줄 수 있는 업로드 처리 오류."""


def mask_pii(text: str) -> str:
    text = _RRN.sub("[주민번호]", text)
    return _MOBILE.sub("[휴대전화]", text)


def extract_pdf_text(data: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception as exc:  # noqa: BLE001
                raise UploadError("암호가 걸린 PDF는 읽을 수 없어요.") from exc
        pages = reader.pages[:MAX_PDF_PAGES]
        text = "\n".join((p.extract_text() or "") for p in pages)
    except UploadError:
        raise
    except (PdfReadError, ValueError, OSError, KeyError) as exc:
        raise UploadError("PDF 파일을 읽지 못했어요. 파일이 손상되었는지 확인해 주세요.") from exc
    return text.strip()


def extract_text(filename: str, data: bytes, settings: Settings | None = None) -> str:
    s = settings or get_settings()
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise UploadError(f"파일이 너무 커요. {s.max_upload_mb}MB 이하로 올려 주세요.")
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == ".pdf":
        text = extract_pdf_text(data)
        if len(text) < 30:
            raise UploadError(
                "글자를 읽지 못했어요. 스캔한 PDF라면 사진(PNG·JPG)으로 저장해 올리거나, 내용을 붙여 넣어 주세요."
            )
        return text
    if ext in TEXT_EXT:
        for enc in ("utf-8", "cp949"):
            try:
                return data.decode(enc).strip()
            except UnicodeDecodeError:
                continue
        raise UploadError("텍스트 파일 인코딩을 인식하지 못했어요.")
    if ext in IMAGE_MIME:
        if not s.llm_enabled:
            raise UploadError("이미지 인식에는 AI 키(GOOGLE_API_KEY) 설정이 필요해요. PDF나 텍스트로 올려 주세요.")
        text = transcribe_image(data, IMAGE_MIME[ext], s)
        if len(text) < 30:
            raise UploadError("이미지에서 글자를 읽지 못했어요. 더 선명한 사진으로 다시 올려 주세요.")
        return text
    raise UploadError("PDF, TXT, PNG, JPG 파일만 올릴 수 있어요.")


# --- 규칙 기반 추출 (AI 키 없을 때 / AI 실패 시) ------------------------
_AGE_RANGE = re.compile(r"(?:만\s*)?(\d{2})\s*세?\s*(?:이상)?\s*[~∼～\-–]\s*(?:만\s*)?(\d{2})\s*세")
_AGE_MIN = re.compile(r"(?:만\s*)?(\d{2})\s*세\s*이상")
_AGE_MAX = re.compile(r"(?:만\s*)?(\d{2})\s*세\s*(이하|미만)")
_INCOME = re.compile(r"중위\s*소득\s*(\d{2,3})\s*%\s*(?:이하|미만)")
_DATE = re.compile(r"20\d{2}\s*[.\-년/]\s*\d{1,2}\s*[.\-월/]\s*\d{1,2}")
_TITLE = re.compile(r"[「『“\"]([^」』”\"\n]{4,60})[」』”\"]")
_BENEFIT = re.compile(r"(?:지원\s*내용|지원\s*금액|지원\s*규모)\s*[:：]?\s*([^\n]{5,160})")
_TARGET = re.compile(r"(?:지원\s*대상|신청\s*자격|모집\s*대상|지원\s*자격)\s*[:：]?\s*([^\n]{5,200})")
_HOW = re.compile(r"(?:신청\s*방법|접수\s*방법)\s*[:：]?\s*([^\n]{5,200})")


def heuristic_extract(text: str) -> dict:
    fields: dict = {}

    m = _TITLE.search(text[:600])
    if m:
        fields["name"] = m.group(1).strip()
    else:
        first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
        fields["name"] = first[:60] or "업로드한 공고문"

    m = _AGE_RANGE.search(text)
    if m:
        fields["age_min"], fields["age_max"] = int(m.group(1)), int(m.group(2))
    else:
        lo, hi = _AGE_MIN.search(text), _AGE_MAX.search(text)
        if lo:
            fields["age_min"] = int(lo.group(1))
        if hi:
            n = int(hi.group(1))
            fields["age_max"] = n - 1 if hi.group(2) == "미만" else n

    m = _INCOME.search(text)
    if m:
        fields["income_max_pct"] = int(m.group(1))

    # 접수 기간: '접수/신청/모집'이 들어간 줄에서 날짜 2개
    for line in text.splitlines():
        if re.search(r"접수|신청|모집", line):
            dates = _DATE.findall(line)
            if len(dates) >= 2:
                fields["apply_start"], fields["apply_end"] = normalize_date(dates[0]), normalize_date(dates[1])
                break

    head = text[:800]
    found = [r for r in REGIONS if r in head]
    resident = [r for r in found if re.search(rf"{r}.{{0,8}}(거주|주소|소재)", text)]
    if len(resident) == 1:
        fields["regions"] = resident
        fields["org"] = resident[0]
    else:
        fields["regions"] = [ALL_JEONBUK]
        if "전북특별자치도" in head:
            fields["org"] = "전북특별자치도"

    statuses = []
    if re.search(r"미취업|구직", text):
        statuses.append("미취업·구직 중")
    if re.search(r"근로\s*청년|재직|근로자", text):
        statuses.append("재직 중(근로자)")
    if re.search(r"농업|어업|영농", text):
        statuses.append("농업·어업 종사")
    fields["statuses"] = statuses

    for key, rx in (("benefit", _BENEFIT), ("eligibility_text", _TARGET), ("how_to_apply", _HOW)):
        m = rx.search(text)
        if m:
            fields[key] = clean(m.group(1))
    fields["summary"] = clean(text, 160)
    return fields


def fields_to_policy(fields: dict, text: str, filename: str) -> Policy:
    """LLM/규칙 추출 결과(느슨한 dict)를 검증해 Policy 로 변환."""
    regions = [r for r in (fields.get("regions") or []) if r in REGIONS or r == ALL_JEONBUK]
    statuses = [s for s in (fields.get("statuses") or []) if s in STATUSES]
    docs = fields.get("documents") or []
    age_min, age_max = to_int(fields.get("age_min")), to_int(fields.get("age_max"))
    if age_min is not None and age_max is not None and age_min > age_max:
        age_min = age_max = None  # 서로 모순되면 판정에 쓰지 않음(확인 필요로 처리)
    digest = hashlib.sha1(text.encode("utf-8", "ignore")).hexdigest()[:8]
    return Policy(
        id=f"upload-{digest}",
        name=clean(fields.get("name"), 80) or "업로드한 공고문",
        category="복지·생활",
        org=clean(fields.get("org"), 60),
        regions=regions or [ALL_JEONBUK],
        summary=clean(fields.get("summary"), 300),
        benefit=clean(fields.get("benefit"), 300),
        eligibility_text=clean(fields.get("eligibility_text"), 400),
        age_min=age_min,
        age_max=age_max,
        income_max_pct=to_int(fields.get("income_max_pct")),
        statuses=statuses,
        apply_start=normalize_date(fields.get("apply_start")),
        apply_end=normalize_date(fields.get("apply_end")),
        how_to_apply=clean(fields.get("how_to_apply"), 300),
        documents=[clean(d, 80) for d in docs if clean(d)][:10] if isinstance(docs, list) else [],
        source_label=filename,
        is_sample=False,
    )


@dataclass
class NoticeAnalysis:
    policy: Policy
    text: str  # 마스킹된 원문
    used_llm: bool


def analyze_notice(text: str, filename: str, settings: Settings | None = None) -> NoticeAnalysis:
    s = settings or get_settings()
    masked = mask_pii(text)
    fields = extract_notice_fields(masked, s)
    used_llm = fields is not None
    if fields is None:
        fields = heuristic_extract(masked)
    else:
        # LLM 이 놓친 핵심 수치는 규칙 추출로 보완
        backup = heuristic_extract(masked)
        for key in ("age_min", "age_max", "income_max_pct", "apply_start", "apply_end"):
            if fields.get(key) in (None, "") and backup.get(key) not in (None, ""):
                fields[key] = backup[key]
    return NoticeAnalysis(fields_to_policy(fields, masked, filename), masked, used_llm)
