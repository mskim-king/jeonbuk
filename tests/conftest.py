import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 저장소의 data/policies.json 은 실데이터로 갱신되므로, 테스트는 항상 샘플 폴더만 보도록 고정
_SAMPLE_DIR = Path(tempfile.mkdtemp(prefix="jb-sample-"))
shutil.copy(ROOT / "data" / "policies.sample.json", _SAMPLE_DIR / "policies.sample.json")
os.environ["JEONBUK_DATA_DIR"] = str(_SAMPLE_DIR)

KEY_VARS = [
    "GOOGLE_API_KEY", "DATA_GO_KR_API_KEY", "YOUTH_POLICY_API_KEY", "USE_EMBEDDINGS",
]


@pytest.fixture(autouse=True)
def no_keys(monkeypatch, tmp_path):
    """테스트는 항상 '키 없음' 상태에서 시작 (실제 .env 가 있어도 영향 없도록)."""
    for name in KEY_VARS:
        monkeypatch.delenv(name, raising=False)
    # .env 가 로드되어 있어도 빈 값으로 덮어 키 없음 상태를 보장
    for name in ("GOOGLE_API_KEY", "DATA_GO_KR_API_KEY", "YOUTH_POLICY_API_KEY"):
        monkeypatch.setenv(name, "")
