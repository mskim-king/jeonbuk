#!/usr/bin/env python3
"""공공데이터 API 수집 → data/policies.json 갱신.

* 키가 있는 API만 호출하고, 키가 없으면 건너뜁니다 (일부 키만 있어도 동작).
* 실패한 소스의 이전 수집분은 유지합니다.
* 내용이 바뀐 경우에만 파일을 갱신해 불필요한 커밋을 막습니다.

사용:  python scripts/collect.py [--only youth|welfare|center] [--dry-run]
(center = 온통청년 청년센터 API → data/youth_centers.json. 실패해도 정책 수집 결과·종료코드에는 영향 없음)
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.collectors import welfare, youth, youth_center  # noqa: E402
from src.config import DATA_DIR, Settings, get_settings  # noqa: E402
from src.models import Policy  # noqa: E402

LIVE_PATH = DATA_DIR / "policies.json"
CENTER_PATH = DATA_DIR / "youth_centers.json"
KST = timezone(timedelta(hours=9))
PREFIX = {"youth": "youth-", "welfare": "welfare-"}


def redact(message: str, settings: Settings) -> str:
    """오류 메시지(요청 URL 포함 가능)에서 API 키를 가립니다."""
    for secret in (settings.youth_api_key, settings.youth_center_api_key, settings.data_go_kr_api_key, settings.google_api_key):
        if secret:
            message = message.replace(secret, "***")
    return message


def _load_existing() -> list[dict]:
    if not LIVE_PATH.exists():
        return []
    try:
        return json.loads(LIVE_PATH.read_text(encoding="utf-8")).get("policies", [])
    except (json.JSONDecodeError, OSError):
        return []


def _run_policies(only: str | None, dry_run: bool, s: Settings) -> int:
    plan = []
    if only in (None, "youth"):
        if s.youth_api_key:
            plan.append(("youth", youth.fetch))
        else:
            print("· youth: YOUTH_POLICY_API_KEY 없음 → 건너뜀")
    if only in (None, "welfare"):
        if s.data_go_kr_api_key:
            plan.append(("welfare", welfare.fetch))
        else:
            print("· welfare: DATA_GO_KR_API_KEY 없음 → 건너뜀")
    if not plan:
        print("수집 가능한 API 키가 없어 샘플 데이터를 그대로 사용합니다.")
        return 0

    old = _load_existing()
    results: dict[str, list[Policy]] = {}
    errors = 0
    for name, fn in plan:
        try:
            results[name] = fn(s)
            print(f"· {name}: {len(results[name])}건 수집")
        except Exception as exc:  # noqa: BLE001
            errors += 1
            print(f"· {name}: 실패 — {type(exc).__name__}: {redact(str(exc), s)}", file=sys.stderr)

    merged: dict[str, dict] = {}
    # 실패하거나 이번에 돌리지 않은 소스의 이전 수집분 유지
    for item in old:
        pid = item.get("id", "")
        src = next((k for k, pre in PREFIX.items() if pid.startswith(pre)), None)
        if src and src not in results:
            merged[pid] = item
    for items in results.values():
        for p in items:
            merged[p.id] = p.to_dict()

    if not merged:
        return 1 if errors else 0

    policies = [merged[k] for k in sorted(merged)]
    counts = {k: sum(1 for p in policies if p["id"].startswith(pre)) for k, pre in PREFIX.items()}
    if policies == old:
        print("변경 사항 없음 — 파일을 갱신하지 않습니다.")
        return 1 if errors else 0

    payload = {
        "updated_at": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
        "counts": counts,
        "policies": policies,
    }
    if dry_run:
        print(f"[dry-run] {len(policies)}건 (저장하지 않음) {counts}")
    else:
        tmp = LIVE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(LIVE_PATH)
        print(f"저장 완료: {LIVE_PATH.name} ({len(policies)}건) {counts}")
    return 1 if errors else 0


def run_centers(dry_run: bool, s: Settings) -> None:
    """청년센터 수집. 키 권한이 없거나 API 가 일시 오류여도 전체 수집을 실패로 만들지 않는다."""
    if not s.youth_center_api_key:
        print("· center: YOUTH_CENTER_API_KEY/YOUTH_POLICY_API_KEY 없음 → 건너뜀")
        return
    try:
        centers = youth_center.fetch(s)
    except Exception as exc:  # noqa: BLE001
        print(f"· center: 실패(이전 수집분 유지) — {type(exc).__name__}: {redact(str(exc), s)}", file=sys.stderr)
        return
    print(f"· center: {len(centers)}건 수집")
    if not centers:
        print("  ! 전북 청년센터가 0건이라 이전 수집분을 유지합니다.")
        diag = getattr(youth_center, "last_diag", "")
        if diag:
            print(f"  진단: {redact(diag, s)}")
        return
    try:
        old = json.loads(CENTER_PATH.read_text(encoding="utf-8")).get("centers", [])
    except (OSError, json.JSONDecodeError):
        old = []
    if centers == old:
        print("  청년센터 변경 사항 없음")
        return
    if dry_run:
        print(f"[dry-run] 청년센터 {len(centers)}건 (저장하지 않음)")
        return
    payload = {
        "updated_at": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
        "count": len(centers),
        "centers": centers,
    }
    tmp = CENTER_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(CENTER_PATH)
    print(f"저장 완료: {CENTER_PATH.name} ({len(centers)}건)")


def run(only: str | None = None, dry_run: bool = False, settings: Settings | None = None) -> int:
    s = settings or get_settings()
    code = 0 if only == "center" else _run_policies(only, dry_run, s)
    if only in (None, "center"):
        run_centers(dry_run, s)
    return code


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", choices=["youth", "welfare", "center"])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    return run(args.only, args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
