"""화면 공통 조건 비교와 백엔드 발급 검사 대조 (item 301 Codex 2차).

같은 두 행을 화면 도우미(renderer lib/certificate.ts)와 발급 API 에 넣는다.
화면이 막는 목록은 백엔드도 공통 조건 불일치로 거부해야 한다(백엔드가 받는 목록을 화면이 막지 않음).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.engine.repository import JsonSeedRepository
from tests.certificate_fixtures import FAKE_INFO, FAKE_TOKEN, FIXTURES, ROOT, SETTINGS_ENV, TOKEN_ENV, TOKEN_HEADERS, base_check_payload, write_fake_settings
from tests.test_certificate_renderer import OUT

CASES = json.loads((FIXTURES / "common_condition_cases.json").read_text(encoding="utf-8"))["cases"]
CLIENT = TestClient(create_app(JsonSeedRepository(ROOT / "data/seed")), headers=TOKEN_HEADERS)


@pytest.fixture(autouse=True)
def _settings_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
  monkeypatch.setenv(SETTINGS_ENV, str(write_fake_settings(tmp_path / "certificate_settings.json")))
  monkeypatch.setenv(TOKEN_ENV, FAKE_TOKEN)


def _row(spec: dict[str, Any]) -> dict[str, Any]:
  check = base_check_payload()
  seismic = copy.deepcopy(check["seismic"])
  seismic.update(spec["patch"])
  for key in spec["omit"]:
    seismic.pop(key, None)
  check["seismic"] = seismic
  return {"check": check, "calculation_mode": "anchorHeight", "runner": "77x40x0.8"}


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_screen_never_blocks_what_backend_accepts(case: dict[str, Any]) -> None:
  response = CLIENT.post("/api/certificate/hwpx", json={"info": FAKE_INFO, "rows": [_row(case["first"]), _row(case["second"])]})
  backend_rejects = response.status_code == 422 and response.json()["error"]["code"] == "COMMON_CONDITION_MISMATCH"
  if not backend_rejects:
    assert response.status_code == 200, response.text
  assert backend_rejects is case["backendRejects"]
  screen = OUT["commonCases"][case["name"]]
  screen_blocks = "common" in screen["blockerKeys"]
  assert screen_blocks == bool(screen["mismatch"])
  # 화면이 막으면 백엔드도 거부한다. 백엔드만 거부하는 경우(자동 Fa 결과 차이)는 발급 때 백엔드가 알린다
  if screen_blocks:
    assert backend_rejects
  if not backend_rejects:
    assert screen["blockerKeys"] == []


def test_reproduced_codex_case_is_not_blocked() -> None:
  # Codex 2차 재현 사례: 첫 행 s5_bedrock_depth_unknown 생략, 둘째 행 false → 화면 통과, 백엔드 200
  assert OUT["commonCases"]["s5_omitted_vs_false"] == {"mismatch": [], "blockerKeys": []}
  assert OUT["commonCases"]["s5_true_vs_false"]["mismatch"] == [{"rowNumber": 2, "labels": ["S5 110% 적용"]}]
  assert OUT["commonCases"]["fa_explicit_differ"]["mismatch"] == [{"rowNumber": 2, "labels": ["단주기 지반증폭계수 Fa 직접 입력"]}]
