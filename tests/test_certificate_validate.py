"""구조안전확인서 행 재계산·발급 조건 시험 (item 295, Task 2)."""

from __future__ import annotations

import pytest

from backend.api.schemas import WallCheckRequestPayload
from backend.certificate.config import CERTIFICATE_MAX_ROWS
from backend.certificate.model import (
  CertificateInfo,
  CertificateRejected,
  CertificateRow,
  SignatureSettings,
  evaluate_rows,
  validate_document,
)
from backend.engine.repository import JsonSeedRepository
from tests.certificate_fixtures import FAKE_INFO, FAKE_SIGNATURE, ROOT, base_check_payload, seismic_override

REPO = JsonSeedRepository(ROOT / "data/seed")
INFO = CertificateInfo(**FAKE_INFO)
SIGNATURE = SignatureSettings(**FAKE_SIGNATURE, logo_png=None)


def _row(mode: str = "anchorHeight", runner: str = "77x40x0.8", **overrides: object) -> CertificateRow:
  request = WallCheckRequestPayload(**base_check_payload(**overrides)).to_engine()
  return CertificateRow(request=request, calculation_mode=mode, runner=runner)  # type: ignore[arg-type]


def _rejected(info: CertificateInfo, rows: list[CertificateRow], signature: SignatureSettings = SIGNATURE) -> CertificateRejected:
  with pytest.raises(CertificateRejected) as caught:
    validate_document(info, evaluate_rows(rows, REPO), signature)
  return caught.value


def test_overall_ok_matches_height_review() -> None:
  [row] = evaluate_rows([_row()], REPO)
  assert row.overall_ok
  # 산정 모드는 지배 높이(내진: 런너 고정못 기준 최대높이)로 다시 계산한 결과
  assert row.height_mm == row.result.anchor_max_height_mm
  assert row.request.span_mm == row.height_mm
  validate_document(INFO, [row], SIGNATURE)


def test_height_check_mode_uses_site_height() -> None:
  [row] = evaluate_rows([_row(mode="heightCheck", span_mm=2500)], REPO)
  assert row.height_mm == 2500
  assert row.overall_ok


def test_validate_rejects_ng_row() -> None:
  [probe] = evaluate_rows([_row()], REPO)
  error = _rejected(INFO, [_row(mode="heightCheck", span_mm=probe.height_mm + 500)])
  assert error.code == "NG_ROW"
  assert error.row_index == 0


def test_validate_rejects_non_seismic_row() -> None:
  error = _rejected(INFO, [_row(design_case="non_seismic")])
  assert error.code == "NON_SEISMIC_ROW"


def test_validate_rejects_common_condition_mismatch() -> None:
  error = _rejected(INFO, [_row(), _row(seismic=seismic_override(Ip=1.0))])
  assert error.code == "COMMON_CONDITION_MISMATCH"
  assert error.row_index == 1
  assert error.fields == ("Ip",)
  # z/h 만 다르면 통과
  rows = evaluate_rows([_row(), _row(seismic=seismic_override(z_over_h=0.5))], REPO)
  validate_document(INFO, rows, SIGNATURE)


def test_validate_rejects_custom_anchor_without_embedment() -> None:
  error = _rejected(INFO, [_row(anchor_product_id="custom", anchor_embedment_mm=None)])
  assert error.code == "ANCHOR_EMBEDMENT_BELOW_MIN"
  error = _rejected(INFO, [_row(anchor_embedment_mm=22)])
  assert error.code == "ANCHOR_EMBEDMENT_BELOW_MIN"
  validate_document(INFO, evaluate_rows([_row(anchor_embedment_mm=27)], REPO), SIGNATURE)


def test_validate_row_limits() -> None:
  assert _rejected(INFO, []).code == "NO_ROWS"
  error = _rejected(INFO, [_row()] * (CERTIFICATE_MAX_ROWS + 1))
  assert error.code == "TOO_MANY_ROWS"
  validate_document(INFO, evaluate_rows([_row()] * CERTIFICATE_MAX_ROWS, REPO), SIGNATURE)


def test_validate_requires_fields() -> None:
  blank_project = CertificateInfo(**{**FAKE_INFO, "project_name": "   "})
  error = _rejected(blank_project, [_row()])
  assert error.code == "MISSING_FIELD"
  assert error.fields == ("project_name",)
  blank_name = SignatureSettings(**{**FAKE_SIGNATURE, "engineer_name": ""}, logo_png=None)
  error = _rejected(INFO, [_row()], blank_name)
  assert error.code == "MISSING_SIGNATURE"
  assert error.fields == ("engineer_name",)
  error = _rejected(INFO, [_row(runner=" ")])
  assert error.code == "MISSING_FIELD"
  assert error.fields == ("runner",)
  error = _rejected(CertificateInfo(**{**FAKE_INFO, "round_no": 0}), [_row()])
  assert error.code == "MISSING_FIELD"
  assert error.fields == ("round_no",)


@pytest.mark.parametrize(
  ("field", "value"),
  [("round_no", 1000), ("seismic_zone_factor", 1.0001), ("seismic_zone_factor", 0.0), ("seismic_zone_factor", 0.001)],
  ids=["round-1000", "zone-over-1", "zone-0", "zone-0.001"],
)
def test_validate_info_bounds(field: str, value: float) -> None:
  # 차수·Z 상한은 API 스키마·IPC·화면과 같은 값(config CERTIFICATE_ROUND_NO_MAX·CERTIFICATE_SEISMIC_ZONE_FACTOR_MAX)
  error = _rejected(CertificateInfo(**{**FAKE_INFO, field: value}), [_row()])
  assert error.fields == (field,)


def test_info_bounds_match_renderer_and_ipc() -> None:
  from backend.certificate.config import CERTIFICATE_ROUND_NO_MAX, CERTIFICATE_SEISMIC_ZONE_FACTOR_MAX

  renderer = (ROOT / "renderer/src/lib/certificate.ts").read_text(encoding="utf-8")
  ipc = (ROOT / "renderer/electron/certificate-ipc.cjs").read_text(encoding="utf-8")
  assert f"export const roundNoMax = {CERTIFICATE_ROUND_NO_MAX};" in renderer
  assert f"export const seismicZoneFactorMax = {CERTIFICATE_SEISMIC_ZONE_FACTOR_MAX:g};" in renderer
  assert f"const ROUND_NO_MAX = {CERTIFICATE_ROUND_NO_MAX};" in ipc
  assert f"const SEISMIC_ZONE_FACTOR_MAX = {CERTIFICATE_SEISMIC_ZONE_FACTOR_MAX:g};" in ipc


# ---------- Codex 검수 반영 (item 295, Task 8) ----------

def test_validate_rejects_different_fa_input() -> None:
  # 같은 S·지반·Ip 라도 Fa 직접 입력이 다르면 지진하중 조건이 다르므로 한 장에 넣지 않는다
  error = _rejected(INFO, [_row(), _row(seismic=seismic_override(Fa=1.2))])
  assert error.code == "COMMON_CONDITION_MISMATCH"
  assert "Fa" in error.fields


def test_validate_accepts_input_embedment_25_on_floor_row() -> None:
  # 입력 매입 25mm 는 표의 22mm 행 허용내력(보수측)을 쓰지만, 확인서 조건(25mm 이상 매입)은 입력값으로 본다
  validate_document(INFO, evaluate_rows([_row(anchor_embedment_mm=25)], REPO), SIGNATURE)


@pytest.mark.parametrize("value", ["\u200b", "\u200b \u200b", "\ufeff", "\u2800", "\u3164", "\u115f\u1160", "\uffa0", "\u2800 \u3164", "·", "-"])
def test_validate_rejects_invisible_signature(value: str) -> None:
  signature = SignatureSettings(**{**FAKE_SIGNATURE, "engineer_name": value}, logo_png=None)
  error = _rejected(INFO, [_row()], signature)
  assert error.code == "MISSING_SIGNATURE"


@pytest.mark.parametrize("value", ["미\x00검증", "공사\ufffe", "공사\x07"])
def test_validate_rejects_control_characters(value: str) -> None:
  info = CertificateInfo(**{**FAKE_INFO, "project_name": value})
  error = _rejected(info, [_row()])
  assert error.code == "INVALID_CHARACTER"
  assert error.fields == ("project_name",)
  error = _rejected(INFO, [_row(runner=f"77x40{value}")])
  assert error.code == "INVALID_CHARACTER"


def test_validate_rejects_text_longer_than_one_line() -> None:
  from backend.certificate.config import CERTIFICATE_TEXT_MAX_LENGTH as limits

  info = CertificateInfo(**{**FAKE_INFO, "project_name": "가" * limits["project_name"]})
  validate_document(info, evaluate_rows([_row(runner="가" * limits["runner"])], REPO), SIGNATURE)
  error = _rejected(CertificateInfo(**{**FAKE_INFO, "project_name": "가" * (limits["project_name"] + 1)}), [_row()])
  assert (error.code, error.fields) == ("TEXT_TOO_LONG", ("project_name",))
  error = _rejected(INFO, [_row(runner="가" * (limits["runner"] + 1))])
  assert (error.code, error.fields) == ("TEXT_TOO_LONG", ("runner",))
  signature = SignatureSettings(**{**FAKE_SIGNATURE, "engineer_name": "가" * (limits["engineer_name"] + 1)}, logo_png=None)
  assert _rejected(INFO, [_row()], signature).code == "TEXT_TOO_LONG"


def test_text_limits_match_renderer_and_ipc() -> None:
  import re

  from backend.certificate.config import CERTIFICATE_TEXT_MAX_LENGTH as limits

  for path in ("renderer/src/lib/certificate.ts", "renderer/electron/certificate-ipc.cjs"):
    source = (ROOT / path).read_text(encoding="utf-8")
    block = re.search(r"TEXT_MAX_LENGTH[^{]*\{([^}]*)\}", source, flags=re.I)
    assert block, path
    pairs = {name: int(value) for name, value in re.findall(r"(\w+): (\d+)", block.group(1))}
    # 파이썬 이름(office_address_1)을 화면·IPC 이름(officeAddress1)으로 바꿔 비교한다
    expected = {re.sub(r"_(\w)", lambda m: m.group(1).upper(), name): value for name, value in limits.items()}
    assert pairs == expected, path


def test_validate_accepts_signature_with_letter_or_digit() -> None:
  for value in ("홍", "A", "1", "\u3164홍"):
    signature = SignatureSettings(**{**FAKE_SIGNATURE, "engineer_name": value}, logo_png=None)
    validate_document(INFO, evaluate_rows([_row()], REPO), signature)


@pytest.mark.parametrize("value", ["\u2800", "\u3164"])
def test_validate_rejects_invisible_info_and_runner(value: str) -> None:
  assert _rejected(CertificateInfo(**{**FAKE_INFO, "project_name": value}), [_row()]).code == "MISSING_FIELD"
  assert _rejected(INFO, [_row(runner=value)]).code == "MISSING_FIELD"
