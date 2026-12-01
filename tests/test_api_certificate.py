"""구조안전확인서 HWPX 내보내기 API 시험 (item 295, Task 4)."""

from __future__ import annotations

import base64
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.api.schemas import WallCheckRequestPayload
from backend.certificate.hwpx_fill import extract_text
from backend.certificate.model import CertificateRow, evaluate_rows
from backend.engine.repository import JsonSeedRepository
from tests.certificate_fixtures import (
  FAKE_INFO,
  FAKE_SIGNATURE,
  FAKE_TOKEN,
  ROOT,
  SETTINGS_ENV,
  TOKEN_ENV,
  TOKEN_HEADERS,
  base_check_payload,
  seismic_override,
  write_fake_settings,
)
from tests.test_report_wording import _program_hits

REPO = JsonSeedRepository(ROOT / "data/seed")
CLIENT = TestClient(create_app(REPO), headers=TOKEN_HEADERS)
# 발급 비밀값 헤더 없는 호출자(다른 로컬 프로그램·브라우저)
ANONYMOUS = TestClient(create_app(REPO))


@pytest.fixture(autouse=True)
def _settings_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
  # 서명은 요청 본문이 아니라 앱 서명 설정 파일에서 읽는다. 시험마다 격리된 가짜 설정 파일을 쓴다
  path = write_fake_settings(tmp_path / "certificate_settings.json")
  monkeypatch.setenv(SETTINGS_ENV, str(path))
  monkeypatch.setenv(TOKEN_ENV, FAKE_TOKEN)
  return path


def _row(mode: str = "anchorHeight", runner: str = "77x40x0.8", **overrides: Any) -> dict[str, Any]:
  return {"check": base_check_payload(**overrides), "calculation_mode": mode, "runner": runner}


def _request(rows: list[dict[str, Any]], **info: Any) -> dict[str, Any]:
  return {"info": {**FAKE_INFO, **info}, "rows": rows}


def _export(rows: list[dict[str, Any]], **info: Any) -> Any:
  return CLIENT.post("/api/certificate/hwpx", json=_request(rows, **info))


def _hwpx(response: Any) -> bytes:
  assert response.status_code == 200, response.text
  body = response.json()
  assert body["success"] is True and body["error"] is None
  return base64.b64decode(body["data"]["file_base64"])


def test_export_returns_hwpx() -> None:
  response = _export([_row(), _row(anchor_spacing_mm=300)])
  hwpx = _hwpx(response)
  data = response.json()["data"]
  assert data["row_count"] == 2
  assert data["suggested_file_name"] == "구조안전확인서_시험 공사_1차.hwpx"
  with zipfile.ZipFile(BytesIO(hwpx)) as archive:
    assert archive.namelist()[0] == "mimetype"
  text = extract_text(hwpx)
  assert "시험 공사" in text
  assert text.count("75S-45-08") == 2
  for value in ("0.176", "S2", "1.5", "1.0", "2.5", "2.0", "0.25 kN/㎡", "F_a = 1.4", "S_DS = 0.411"):
    assert value in text


def test_export_recalculates_rows() -> None:
  check = CLIENT.post("/api/check", json=base_check_payload()).json()["data"]
  text = extract_text(_hwpx(_export([_row()])))
  assert f"\n{check['anchor_max_height_mm']:.0f}\n" in text


def test_export_rejects_ng() -> None:
  check = CLIENT.post("/api/check", json=base_check_payload()).json()["data"]
  response = _export([_row(mode="heightCheck", span_mm=check["anchor_max_height_mm"] + 500)])
  assert response.status_code == 422
  body = response.json()
  assert body["success"] is False and body["data"] is None
  assert body["error"]["code"] == "NG_ROW"
  assert "1행" in body["error"]["message"]


@pytest.mark.parametrize(
  ("rows", "code"),
  [
    ([], "NO_ROWS"),
    ([_row(design_case="non_seismic")], "NON_SEISMIC_ROW"),
    ([_row(), _row(seismic=seismic_override(Ip=1.0))], "COMMON_CONDITION_MISMATCH"),
    ([_row(anchor_product_id="custom")], "ANCHOR_EMBEDMENT_BELOW_MIN"),
    ([_row()] * 8, "TOO_MANY_ROWS"),
  ],
)
def test_export_rejection_codes(rows: list[dict[str, Any]], code: str) -> None:
  response = _export(rows)
  assert response.status_code == 422
  assert response.json()["error"]["code"] == code


def test_export_fp_is_max_of_rows() -> None:
  rows = [_row(seismic=seismic_override(z_over_h=0.5)), _row()]
  evaluated = evaluate_rows(
    [
      CertificateRow(request=WallCheckRequestPayload(**row["check"]).to_engine(), calculation_mode="anchorHeight", runner=row["runner"])
      for row in rows
    ],
    JsonSeedRepository(ROOT / "data/seed"),
  )
  fps = [row.result.intermediate["Fp_kN"] for row in evaluated]
  assert fps[0] != fps[1]
  response = _export(rows)
  text = extract_text(_hwpx(response))
  assert response.json()["data"]["fp_max_kN"] == max(fps)
  assert f"= {max(fps):.3f} kN" in text


def test_export_program_text_has_no_forbidden_wording() -> None:
  info = {**FAKE_INFO}
  text = extract_text(_hwpx(_export([_row(), _row(mode="heightCheck", span_mm=2000)])))
  user_inputs = [str(value) for value in (*info.values(), *FAKE_SIGNATURE.values(), "77x40x0.8")]
  for value in sorted(user_inputs, key=len, reverse=True):
    text = text.replace(value, " ")
  assert _program_hits(text) == []


def test_export_prints_user_input_verbatim() -> None:
  text = extract_text(_hwpx(_export([_row(runner="77x40 확인 필요")], project_name="공사 (초안)")))
  assert "77x40 확인 필요" in text
  assert "공사 (초안)" in text


def test_export_template_missing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
  monkeypatch.setenv("KCC_BOARD_TEMPLATE_DIR", str(tmp_path))
  response = _export([_row()])
  assert response.status_code == 500
  assert response.json()["error"]["code"] == "TEMPLATE_NOT_FOUND"


@pytest.mark.parametrize("logo", [b"GIF89a", b"\x89PNG\r\n\x1a\n", b"\x89PNG\r\n\x1a\n" + b"\x00" * 40], ids=["gif", "header-only", "garbage"])
def test_export_rejects_bad_logo(logo: bytes, _settings_file: Path, tmp_path: Path) -> None:
  logo_path = tmp_path / "logo.png"
  logo_path.write_bytes(logo)
  write_fake_settings(_settings_file, logo_path)
  response = _export([_row()])
  assert response.status_code == 422
  assert response.json()["error"]["code"] == "LOGO_INVALID"


def test_export_uses_logo_from_settings(_settings_file: Path, tmp_path: Path) -> None:
  from tests.test_certificate_png import _png

  logo = _png(3, 2)
  logo_path = tmp_path / "logo.png"
  logo_path.write_bytes(logo)
  write_fake_settings(_settings_file, logo_path)
  with zipfile.ZipFile(BytesIO(_hwpx(_export([_row()])))) as archive:
    assert archive.read("BinData/image1.PNG") == logo


# ---------- Codex 2차 검수: 서명은 앱 서명 설정 파일에서만 ----------

def test_export_rejects_without_settings_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
  monkeypatch.delenv(SETTINGS_ENV)
  response = _export([_row()])
  assert (response.status_code, response.json()["error"]["code"]) == (422, "SIGNATURE_SETTINGS_MISSING")
  monkeypatch.setenv(SETTINGS_ENV, str(tmp_path / "none.json"))
  response = _export([_row()])
  assert (response.status_code, response.json()["error"]["code"]) == (422, "SIGNATURE_SETTINGS_MISSING")


def test_export_rejects_broken_settings(_settings_file: Path) -> None:
  _settings_file.write_text("{", encoding="utf-8")
  assert _export([_row()]).json()["error"]["code"] == "SIGNATURE_SETTINGS_INVALID"
  write_fake_settings(_settings_file, engineerName=3)
  assert _export([_row()]).json()["error"]["code"] == "SIGNATURE_SETTINGS_INVALID"


def test_export_rejects_blank_settings(_settings_file: Path) -> None:
  # 설정 파일이 있어도 필수 칸이 비면 발급하지 않는다(기본값 빈칸)
  write_fake_settings(_settings_file, engineerName="")
  assert _export([_row()]).json()["error"]["code"] == "MISSING_SIGNATURE"


def test_export_rejects_signature_in_request_body() -> None:
  request = _request([_row()])
  request["signature"] = {**FAKE_SIGNATURE, "logo_png_base64": None}
  response = CLIENT.post("/api/certificate/hwpx", json=request)
  assert response.status_code == 422
  assert response.json()["success"] is False


# ---------- Codex 1차 검수: Fp 기본식 값과 상·하한 적용 뒤 최종값을 나눠 적음 ----------

def _fp_base_kN(intermediate: dict[str, Any], ip: float) -> float:
  # KDS 41 17 00:2022 식 (18.2-1): 0.4·ap·SDS·Wp/(Rp/Ip)·(1+2z/h)
  coefficient = 0.4 * intermediate["seismic_ap"] * (1 + 2 * intermediate["seismic_z_over_h"]) / intermediate["seismic_rp"]
  return coefficient * intermediate["Sds"] * ip * intermediate["seismic_weight_kN"]


def test_export_fp_lower_bound_prints_base_and_final() -> None:
  from backend.certificate.format import format_fp_kn

  row = _row(mode="heightCheck", span_mm=2000, seismic=seismic_override(z_over_h=0.0))
  intermediate = CLIENT.post("/api/check", json=row["check"]).json()["data"]["intermediate"]
  assert intermediate["seismic_fp_bound_applied"] == 1.0  # 하한(0.3) 지배
  base = _fp_base_kN(intermediate, 1.5)
  assert base < intermediate["Fp_kN"]
  text = extract_text(_hwpx(_export([row])))
  assert f"right) = {format_fp_kn(base)} kN" in text
  assert f"THEREFORE ~F_p = {format_fp_kn(intermediate['Fp_kN'])} kN" in text
  # 상·하한 줄에 수치를 적는다(VERIFY 주의): 하한 = 최종값이 지면에 보인다
  sds_ip_wp = intermediate["Sds"] * 1.5 * intermediate["seismic_weight_kN"]
  assert f"LE F_p = 1.6S_DS I_P W_p = {format_fp_kn(1.6 * sds_ip_wp)} kN" in text
  assert f"GE F_p = 0.3S_DS I_P W_p = {format_fp_kn(0.3 * sds_ip_wp)} kN" in text
  assert format_fp_kn(0.3 * sds_ip_wp) == format_fp_kn(intermediate["Fp_kN"])
  # 기본식 바로 뒤에 최종값이 오지 않는다
  assert f"right) = {format_fp_kn(intermediate['Fp_kN'])} kN" not in text


def test_export_fp_base_from_governing_row() -> None:
  from backend.certificate.format import format_fp_kn

  low = _row(mode="heightCheck", span_mm=2000, seismic=seismic_override(z_over_h=0.0))
  high = _row()
  rows = evaluate_rows([CertificateRow(WallCheckRequestPayload(**r["check"]).to_engine(), r["calculation_mode"], r["runner"]) for r in (low, high)], REPO)
  governing = max(rows, key=lambda row: row.result.intermediate["Fp_kN"])
  text = extract_text(_hwpx(_export([low, high])))
  assert f"right) = {format_fp_kn(_fp_base_kN(governing.result.intermediate, 1.5))} kN" in text
  assert f"THEREFORE ~F_p = {format_fp_kn(governing.result.intermediate['Fp_kN'])} kN" in text


# ---------- Codex 3차 검수: 발급 호출자 확인·CORS·차수·Z 상한 ----------

def test_export_rejects_caller_without_token() -> None:
  # 서명 설정이 있어도 비밀값 헤더가 없으면 문서를 주지 않는다
  response = ANONYMOUS.post("/api/certificate/hwpx", json=_request([_row()]))
  assert response.status_code == 403
  body = response.json()
  assert body["success"] is False and body["data"] is None
  assert body["error"]["code"] == "CERTIFICATE_FORBIDDEN"


def test_export_rejects_wrong_token() -> None:
  response = ANONYMOUS.post(
    "/api/certificate/hwpx", json=_request([_row()]), headers={"X-KCC-Certificate-Token": "1" * 64}
  )
  assert response.status_code == 403 and response.json()["error"]["code"] == "CERTIFICATE_FORBIDDEN"


@pytest.mark.parametrize("value", [None, "short"], ids=["unset", "too-short"])
def test_export_rejects_when_token_not_configured(value: str | None, monkeypatch: pytest.MonkeyPatch) -> None:
  if value is None:
    monkeypatch.delenv(TOKEN_ENV, raising=False)
  else:
    monkeypatch.setenv(TOKEN_ENV, value)
  response = CLIENT.post("/api/certificate/hwpx", json=_request([_row()]), headers={"X-KCC-Certificate-Token": value or ""})
  assert response.status_code == 403
  assert response.json()["error"]["code"] == "CERTIFICATE_TOKEN_NOT_CONFIGURED"


def test_check_api_does_not_need_token() -> None:
  # 일반 계산 API 는 발급 비밀값과 분리되어 있다
  assert ANONYMOUS.post("/api/check", json=base_check_payload()).status_code == 200


def test_cors_refuses_null_origin_and_token_header() -> None:
  preflight = {"Access-Control-Request-Method": "POST"}
  null_origin = ANONYMOUS.options("/api/check", headers={**preflight, "Origin": "null", "Access-Control-Request-Headers": "content-type"})
  assert "access-control-allow-origin" not in null_origin.headers
  token_header = ANONYMOUS.options(
    "/api/certificate/hwpx",
    headers={**preflight, "Origin": "kcc-board://kcc-board", "Access-Control-Request-Headers": "x-kcc-certificate-token"},
  )
  assert token_header.status_code == 400
  app_origin = ANONYMOUS.options(
    "/api/check", headers={**preflight, "Origin": "kcc-board://kcc-board", "Access-Control-Request-Headers": "content-type"}
  )
  assert app_origin.headers.get("access-control-allow-origin") == "kcc-board://kcc-board"


@pytest.mark.parametrize(
  ("info", "status"),
  [
    ({"round_no": 999}, 200),
    ({"round_no": 1000}, 422),
    ({"round_no": 0}, 422),
    ({"seismic_zone_factor": 1.0}, 200),
    ({"seismic_zone_factor": 1.01}, 422),
    ({"seismic_zone_factor": 0}, 422),
    ({"seismic_zone_factor": 0.001}, 422),
    ({"seismic_zone_factor": 0.115}, 422),
    ({"seismic_zone_factor": 0.01}, 200),
  ],
  ids=["round-999", "round-1000", "round-0", "zone-1", "zone-1.01", "zone-0", "zone-0.001", "zone-0.115", "zone-0.01"],
)
def test_export_info_bounds(info: dict[str, Any], status: int) -> None:
  assert _export([_row()], **info).status_code == status


def test_export_prints_minimum_zone_factor() -> None:
  # 0.01 은 인쇄값 그대로 「0.01」 로 찍힌다(0.001 같은 값은 위에서 거부 — 인쇄 0.00 방지, Codex 4차)
  text = extract_text(_hwpx(_export([_row()], seismic_zone_factor=0.01)))
  assert "지진구역계수 : 0.01," in text
  assert "지진구역계수 : 0.00" not in text


# ---------- Codex 5차 검수: 프로젝트 열기 목록 높이 = 발급 높이(Q17) ----------

def _hwpx_heights(response: Any) -> list[str]:
  """발급본 결과표의 높이 칸(행마다 STUD·간격·높이·러너·고정못 간격 순)."""
  text = extract_text(_hwpx(response)).split("\n")
  heights = []
  for index, value in enumerate(text):
    if value == "75S-45-08":
      heights.append(text[index + 2])
  return heights


@pytest.mark.parametrize(
  ("row", "expected"),
  [
    # 산정 모드: 저장 입력 높이 5000 mm 가 아니라 재계산 지배 높이(발급 높이)
    (lambda: _row(mode="anchorHeight", span_mm=5000), None),
    (lambda: _row(mode="maxHeight", span_mm=5000), None),
    # 높이 검토 모드: 입력 높이 그대로
    (lambda: _row(mode="heightCheck", span_mm=2000, seismic=seismic_override(z_over_h=0.0)), 2000),
  ],
  ids=["anchorHeight", "maxHeight", "heightCheck"],
)
def test_rows_endpoint_height_matches_issued_hwpx(row: Any, expected: float | None) -> None:
  from backend.certificate.format import format_mm

  request_row = row()
  # 목록 산정은 서명·문서를 만들지 않으므로 발급 비밀값 없이 부른다
  response = ANONYMOUS.post("/api/certificate/rows", json={"rows": [request_row]})
  assert response.status_code == 200, response.text
  (evaluated,) = response.json()["data"]
  if expected is None:
    assert evaluated["height_mm"] != request_row["check"]["span_mm"]
  else:
    assert evaluated["height_mm"] == expected
  assert evaluated["overall_ok"] is True
  assert _hwpx_heights(_export([request_row])) == [format_mm(evaluated["height_mm"])]


def test_rows_endpoint_anchor_5000_is_2950() -> None:
  # Codex 5차 실기 사례: 기본 시험 입력(span 5000, anchorHeight) → 목록·발급 모두 2950
  request_row = _row(mode="anchorHeight", span_mm=5000)
  (evaluated,) = ANONYMOUS.post("/api/certificate/rows", json={"rows": [request_row]}).json()["data"]
  assert evaluated["height_mm"] == 2950
  assert _hwpx_heights(_export([request_row])) == ["2950"]


def test_rows_endpoint_rejects_too_many_rows() -> None:
  response = ANONYMOUS.post("/api/certificate/rows", json={"rows": [_row()] * 8})
  assert response.status_code == 422 and response.json()["error"]["code"] == "TOO_MANY_ROWS"


# ---------- Codex 7차 검수: 소수 현장 높이 — 목록 글과 발급본 결과표 칸이 같음 ----------

def test_fractional_site_height_list_text_matches_hwpx_cell() -> None:
  from tests.test_certificate_renderer import OUT as RENDERER_OUT

  request_row = _row(mode="heightCheck", span_mm=2000.6, seismic=seismic_override(z_over_h=0.0))
  (evaluated,) = ANONYMOUS.post("/api/certificate/rows", json={"rows": [request_row]}).json()["data"]
  # 목록 API 는 계산 입력 정밀도 그대로 돌려준다
  assert evaluated["height_mm"] == 2000.6 and evaluated["overall_ok"] is True
  hwpx_cells = _hwpx_heights(_export([request_row]))
  # 발급본 결과표 칸 글과 화면 목록 글(renderer certificateRowCells, 같은 2000.6 입력)을 직접 비교한다
  assert hwpx_cells == ["2001"]
  assert RENDERER_OUT["fractionalCells"]["height"] == hwpx_cells[0]
