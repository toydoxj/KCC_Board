"""구조안전확인서 시험 공용 입력 (item 295). 사무소 정보는 가짜 값만 쓴다."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "certificate"

FAKE_SIGNATURE = {
  "office_address_1": "가상시 가상구 시험로 1",
  "office_address_2": "시험빌딩 101호",
  "office_phone": "000-0000-0000",
  "engineer_title": "건축구조기술사",
  "engineer_name": "홍 길 동",
}
FAKE_INFO = {
  "round_no": 1,
  "project_name": "시험 공사",
  "project_location": "가상시 가상구 1",
  "structure_type": "철근콘크리트 구조",
  "importance_class": "1",
  "seismic_zone_factor": 0.11,
}


def base_check_payload(**overrides: Any) -> dict[str, Any]:
  """API 계산 요청(WallCheckRequestPayload) 사전. 최상위 키를 덮어쓴다."""
  data = json.loads((FIXTURES / "base_check_payload.json").read_text(encoding="utf-8"))
  data.pop("_source")
  for key, value in overrides.items():
    data[key] = copy.deepcopy(value)
  return data


def seismic_override(**values: Any) -> dict[str, Any]:
  seismic = base_check_payload()["seismic"]
  seismic.update(values)
  return seismic

# 발급 호출자 확인(Codex 3차): 시험용 실행별 비밀값(가짜 값)과 헤더
TOKEN_ENV = "KCC_BOARD_CERTIFICATE_TOKEN"
FAKE_TOKEN = "0" * 64
TOKEN_HEADERS = {"X-KCC-Certificate-Token": FAKE_TOKEN}

# 앱 서명 설정 파일 형식(Electron certificate_settings.json, camelCase). 시험은 격리된 임시 파일에 가짜 값만 쓴다
SETTINGS_ENV = "KCC_BOARD_CERTIFICATE_SETTINGS"


def write_fake_settings(path: Path, logo_path: Path | None = None, **overrides: Any) -> Path:
  settings = {
    "officeAddress1": FAKE_SIGNATURE["office_address_1"],
    "officeAddress2": FAKE_SIGNATURE["office_address_2"],
    "officePhone": FAKE_SIGNATURE["office_phone"],
    "engineerTitle": FAKE_SIGNATURE["engineer_title"],
    "engineerName": FAKE_SIGNATURE["engineer_name"],
    "logoPath": None if logo_path is None else str(logo_path),
    **overrides,
  }
  path.write_text(json.dumps(settings, ensure_ascii=False), encoding="utf-8")
  return path
