"""공고 문구에서 지원 금액을 뽑는다(문구 기준, 참고용)."""
from __future__ import annotations

import re

from .models import Policy

_PAT = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(억|천만|백만|천|만)?\s*원")
_UNIT = {"억": 10**8, "천만": 10**7, "백만": 10**6, "천": 10**3, "만": 10**4, None: 1, "": 1}


def parse_amounts(text: str) -> list[tuple[int, bool]]:
    """(원 단위 금액, 월 지급 여부) 목록. 1만원 미만은 버린다."""
    out = []
    for m in _PAT.finditer(text or ""):
        try:
            krw = int(float(m.group(1).replace(",", "")) * _UNIT[m.group(2)])
        except ValueError:
            continue
        if krw < 10_000 or krw >= 10**8:  # 1억 이상은 보증금·대출한도일 가능성이 커서 지원금으로 보지 않음
            continue
        around = text[max(0, m.start() - 8) : m.end() + 8]
        if re.search(r"보증금|대출|한도|이내|소득|이하|이상|초과|미만|운영비|사업비|예산", around):
            continue  # 지원금이 아니라 한도·자격 기준·사업 예산 문구
        wide = text[max(0, m.start() - 25) : m.end() + 15]
        if not re.search(r"지원|지급|수당|장려|축하|바우처|포인트|상당|적립|월세|이사|비용|보조|혜택", wide):
            continue  # 지원 문맥이 아니면 금액으로 보지 않는다
        monthly = bool(re.search(r"(월|매월)\s*(최대|약|총)?\s*$", text[max(0, m.start() - 6) : m.start()]))
        out.append((krw, monthly))
    return out


def top_amount(policy: Policy) -> tuple[int, bool] | None:
    """사업에서 가장 큰 금액과 월 지급 여부. 없으면 None."""
    found = parse_amounts(" ".join([policy.benefit, policy.summary]))
    return max(found, key=lambda x: x[0]) if found else None


def label(amount: tuple[int, bool]) -> str:
    krw, monthly = amount
    if krw >= 10**4:
        txt = f"{krw // 10**4:,}만원"
    else:
        txt = f"{krw:,}원"
    return ("월 " if monthly else "최대 ") + txt
