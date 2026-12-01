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
  screen = OUT["commonCases"][case["name"]]
  if case.get("openRejects"):
    # 백엔드도 받지 못하는 값은 열기 단계(IPC·화면 파서 모두)에서 항목 이름을 밝혀 거부한다(Codex 3차)
    assert response.status_code != 200
    assert "S5 110% 적용" in screen["openError"] and "S5 110% 적용" in screen["screenOpenError"]
    return
  assert "openError" not in screen, screen
  backend_rejects = response.status_code == 422 and response.json()["error"]["code"] == "COMMON_CONDITION_MISMATCH"
  if not backend_rejects:
    assert response.status_code == 200, response.text
  assert backend_rejects is case["backendRejects"]
  screen_blocks = "common" in screen["blockerKeys"]
  assert screen_blocks == bool(screen["mismatch"])
  # 화면이 막으면 백엔드도 거부한다. 백엔드만 거부하는 경우(자동 Fa 결과 차이)는 발급 때 백엔드가 알린다
  if screen_blocks:
    assert backend_rejects
  if not backend_rejects:
    assert screen["blockerKeys"] == []


def test_reproduced_codex_case_is_not_blocked() -> None:
  # Codex 2차 재현 사례: 첫 행 s5_bedrock_depth_unknown 생략, 둘째 행 false → 화면 통과, 백엔드 200
  assert OUT["commonCases"]["s5_omitted_vs_false"]["mismatch"] == []
  assert OUT["commonCases"]["s5_omitted_vs_false"]["blockerKeys"] == []
  assert OUT["commonCases"]["s5_true_vs_false"]["mismatch"] == [{"rowNumber": 2, "labels": ["S5 110% 적용"]}]
  assert OUT["commonCases"]["fa_explicit_differ"]["mismatch"] == [{"rowNumber": 2, "labels": ["단주기 지반증폭계수 Fa 직접 입력"]}]


def test_codex_round3_s5_representations() -> None:
  # Codex 3차 재현 8쌍: 생략·false·0·"false" 끼리, true·1·"true" 끼리는 같은 조건(화면 통과, 백엔드 200)
  for name in ("s5_omit_vs_0", "s5_omit_vs_str_false", "s5_false_vs_0", "s5_false_vs_str_false", "s5_true_vs_1", "s5_true_vs_str_true", "s5_0_vs_str_false", "s5_1_vs_str_true"):
    assert OUT["commonCases"][name]["blockerKeys"] == [], name
  # 그룹 사이(거짓 표현 vs 참 표현)는 화면도 막음
  for name in ("s5_0_vs_1", "s5_str_false_vs_str_true", "s5_no_vs_YES"):
    assert OUT["commonCases"][name]["mismatch"] == [{"rowNumber": 2, "labels": ["S5 110% 적용"]}], name
  # 열기 뒤 값은 boolean 으로 정규화됨(생략은 생략 그대로 = API 기본 false)
  assert OUT["commonCases"]["s5_1_vs_str_true"]["s5"] == [True, True]
  assert OUT["commonCases"]["s5_omit_vs_str_false"]["s5"] == [None, False]


def test_api_boolean_matches_pydantic() -> None:
  # 화면·IPC 참·거짓 변환이 백엔드 pydantic bool 변환과 값마다 같다
  from pydantic import TypeAdapter, ValidationError

  adapter = TypeAdapter(bool)
  for entry in OUT["boolTable"]:
    try:
      expected: object = adapter.validate_python(entry["value"])
    except ValidationError:
      expected = "ERR"
    assert entry["screen"] == expected, entry
    assert entry["ipc"] == expected, entry
