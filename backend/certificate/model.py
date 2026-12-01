"""구조안전확인서 행 재계산·발급 조건 검사 (item 295, Task 2).

행마다 저장된 입력으로 다시 계산한다(화면 결과 사본을 믿지 않는다). 판정 로직은 엔진 그대로이며,
종합 판정 규칙은 렌더러 heightReview(renderer/src/lib/height-review.ts)와 같다.
"""

from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass, replace
from typing import Literal, Sequence

from backend.certificate.config import (
  CERTIFICATE_MAX_ROWS,
  CERTIFICATE_ROUND_NO_MAX,
  CERTIFICATE_SEISMIC_ZONE_FACTOR_MAX,
  CERTIFICATE_SEISMIC_ZONE_FACTOR_MIN,
  CERTIFICATE_TEXT_MAX_LENGTH,
  MIN_ANCHOR_EMBEDMENT_MM,
)
from backend.certificate.format import zone_factor_printable
from backend.engine.anchor import resolve_request_anchor
from backend.engine.calculator import calculate_wall_check
from backend.engine.models import WallCheckRequest, WallCheckResult
from backend.engine.repository import MaterialRepository

CalculationMode = Literal["heightCheck", "maxHeight", "anchorHeight"]
ImportanceClass = Literal["특", "1", "2", "3"]

# 3절에 값 하나로 인쇄되므로 모든 행이 같아야 하는 입력(소유자 결정 Q7 A). z/h 는 행마다 달라도 된다
COMMON_CONDITION_FIELDS = ("S", "site_class", "s5_bedrock_depth_unknown", "Ip", "live_load_kN_m2", "design_case")


@dataclass(frozen=True)
class CertificateRow:
  request: WallCheckRequest
  calculation_mode: CalculationMode
  runner: str


@dataclass(frozen=True)
class CertificateInfo:
  round_no: int
  project_name: str
  project_location: str
  structure_type: str
  importance_class: ImportanceClass
  seismic_zone_factor: float


@dataclass(frozen=True)
class SignatureSettings:
  office_address_1: str
  office_address_2: str
  office_phone: str
  engineer_title: str
  engineer_name: str
  logo_png: bytes | None


@dataclass(frozen=True)
class EvaluatedRow:
  row: CertificateRow
  # 앵커 허용내력을 채우고 산정 모드면 지배 높이로 바꾼 최종 계산 요청
  request: WallCheckRequest
  result: WallCheckResult
  height_mm: float
  overall_ok: bool
  # 허용내력 조회에 쓴 앵커 표 행의 매입깊이. 사용자 정의 제품이면 None
  anchor_embedment_mm: float | None


class CertificateRejected(ValueError):
  """발급 조건을 만족하지 않음. code 는 화면 메시지 분기용."""

  def __init__(self, code: str, message: str, row_index: int | None = None, fields: tuple[str, ...] = ()) -> None:
    super().__init__(message)
    self.code = code
    self.row_index = row_index
    self.fields = fields


def check_row_count(count: int) -> None:
  if count == 0:
    raise CertificateRejected("NO_ROWS", "확인서에 넣을 검토 결과 행이 없습니다.")
  if count > CERTIFICATE_MAX_ROWS:
    raise CertificateRejected(
      "TOO_MANY_ROWS",
      f"확인서 1장에는 {CERTIFICATE_MAX_ROWS}행까지 넣을 수 있습니다(현재 {count}행). 확인서를 나누어 발급하십시오.",
    )


def _governing_height(result: WallCheckResult) -> float:
  return result.max_height_mm if result.design_case == "non_seismic" else result.anchor_max_height_mm


def _overall_ok(result: WallCheckResult, span_mm: float) -> bool:
  maximum = _governing_height(result)
  within_height = math.isfinite(span_mm) and span_mm > 0 and maximum > 0 and span_mm <= maximum
  utilization = result.intermediate.get("anchor_utilization", math.nan)
  anchor_ok = math.isfinite(utilization) and 0 <= utilization <= 1
  return (
    within_height
    and (result.design_case == "non_seismic" or anchor_ok)
    and result.stress_verdict == "O.K"
    and result.deflection_verdict == "O.K"
    and result.screw_tension_verdict == "O.K"
  )


def evaluate_row(row: CertificateRow, repository: MaterialRepository) -> EvaluatedRow:
  request, anchor = resolve_request_anchor(row.request, repository)
  result = calculate_wall_check(request, repository)
  if row.calculation_mode != "heightCheck":
    # 화면 계산(page.tsx handleCheck)과 같이 지배 높이로 한 번 더 계산한다
    target = _governing_height(result)
    if target > 0 and target != request.span_mm:
      request = replace(request, span_mm=target)
      result = calculate_wall_check(request, repository)
  return EvaluatedRow(
    row=row,
    request=request,
    result=result,
    height_mm=request.span_mm,
    overall_ok=_overall_ok(result, request.span_mm),
    # 확인서 조건(25mm 이상 매입)은 입력 매입깊이로 본다. 표 조회(입력 이하 최대 행)가 성공해야 값이 있다
    anchor_embedment_mm=None if anchor is None else row.request.anchor_embedment_mm,
  )


def evaluate_rows(rows: Sequence[CertificateRow], repository: MaterialRepository) -> list[EvaluatedRow]:
  check_row_count(len(rows))
  return [evaluate_row(row, repository) for row in rows]


# XML 1.0 에 넣을 수 없는 글자
_XML_FORBIDDEN = frozenset({"\ufffe", "\uffff"})
# 행마다 같아야 하는 엔진 계산값(직접 입력 Fa 등으로 달라질 수 있음). 3절·4절에 1행 값만 인쇄된다
COMMON_RESULT_FIELDS = ("Fa", "Sds")
COMMON_RESULT_TOLERANCE = 1e-9


# 글자 범주(L·N)지만 빈칸으로 보이는 채움 글자(한글 채움·반각 한글 채움·점자 빈칸)
_FILLER_CHARACTERS = frozenset({"\u115f", "\u1160", "\u3164", "\uffa0", "\u2800"})


def _blank(value: str) -> bool:
  """식별 가능한 글자(문자·숫자 범주, 채움 글자 제외)가 하나도 없으면 빈칸으로 본다.

  필수 입력(개요·러너·서명)은 기호·점자 빈칸·폭 없는 글자만으로 채울 수 없다.
  """
  return not any(unicodedata.category(char)[0] in ("L", "N") and char not in _FILLER_CHARACTERS for char in value)


def _invalid_character(value: str) -> bool:
  return any(unicodedata.category(char) in ("Cc", "Cs") or char in _XML_FORBIDDEN for char in value)


def _check_characters(info: "CertificateInfo", rows: Sequence["EvaluatedRow"], settings: "SignatureSettings") -> None:
  message = "줄바꿈·제어 문자 등 확인서에 넣을 수 없는 글자가 있습니다."
  for name in ("project_name", "project_location", "structure_type"):
    if _invalid_character(getattr(info, name)):
      raise CertificateRejected("INVALID_CHARACTER", f"건축물 개요: {message}", fields=(name,))
  for name in ("office_address_1", "office_address_2", "office_phone", "engineer_title", "engineer_name"):
    if _invalid_character(getattr(settings, name)):
      raise CertificateRejected("INVALID_CHARACTER", f"서명 설정: {message}", fields=(name,))
  for index, evaluated in enumerate(rows):
    if _invalid_character(evaluated.row.runner):
      raise CertificateRejected("INVALID_CHARACTER", f"{index + 1}행 러너 규격: {message}", index, ("runner",))


_FIELD_LABELS = {
  "project_name": "공사명",
  "project_location": "위치",
  "structure_type": "구조형식",
  "office_address_1": "사무소 주소 1줄",
  "office_address_2": "사무소 주소 2줄",
  "office_phone": "전화",
  "engineer_title": "직함",
  "engineer_name": "성명",
}


def _too_long(name: str, value: str) -> bool:
  return len(value.strip()) > CERTIFICATE_TEXT_MAX_LENGTH[name]


def _check_lengths(info: "CertificateInfo", rows: Sequence["EvaluatedRow"], settings: "SignatureSettings") -> None:
  """칸 한 줄을 넘는 글은 1쪽 배치를 깨므로 받지 않는다."""
  for source, names in (
    (info, ("project_name", "project_location", "structure_type")),
    (settings, ("office_address_1", "office_address_2", "office_phone", "engineer_title", "engineer_name")),
  ):
    for name in names:
      if _too_long(name, getattr(source, name)):
        limit = CERTIFICATE_TEXT_MAX_LENGTH[name]
        raise CertificateRejected("TEXT_TOO_LONG", f"{_FIELD_LABELS[name]} 은 {limit}자 이하로 입력합니다(확인서 칸 한 줄).", fields=(name,))
  for index, evaluated in enumerate(rows):
    if _too_long("runner", evaluated.row.runner):
      limit = CERTIFICATE_TEXT_MAX_LENGTH["runner"]
      raise CertificateRejected("TEXT_TOO_LONG", f"{index + 1}행 러너 규격은 {limit}자 이하로 입력합니다.", index, ("runner",))


def validate_document(info: CertificateInfo, rows: Sequence[EvaluatedRow], settings: SignatureSettings) -> None:
  check_row_count(len(rows))
  if not 1 <= info.round_no <= CERTIFICATE_ROUND_NO_MAX:
    raise CertificateRejected("MISSING_FIELD", f"차수는 1~{CERTIFICATE_ROUND_NO_MAX} 이어야 합니다.", fields=("round_no",))
  for name in ("project_name", "project_location", "structure_type"):
    if _blank(getattr(info, name)):
      raise CertificateRejected("MISSING_FIELD", "건축물 개요 입력이 비어 있습니다.", fields=(name,))
  if not zone_factor_printable(info.seismic_zone_factor):
    raise CertificateRejected(
      "MISSING_FIELD",
      f"지진구역계수는 0.01 단위로 {CERTIFICATE_SEISMIC_ZONE_FACTOR_MIN:.2f}~{CERTIFICATE_SEISMIC_ZONE_FACTOR_MAX:.2f} 이어야 합니다.",
      fields=("seismic_zone_factor",),
    )
  for name in ("office_address_1", "office_address_2", "office_phone", "engineer_title", "engineer_name"):
    if _blank(getattr(settings, name)):
      raise CertificateRejected("MISSING_SIGNATURE", "서명 설정이 비어 있습니다.", fields=(name,))
  _check_characters(info, rows, settings)
  _check_lengths(info, rows, settings)

  first = rows[0].request
  for index, evaluated in enumerate(rows):
    number = index + 1
    request = evaluated.request
    if _blank(evaluated.row.runner):
      raise CertificateRejected("MISSING_FIELD", f"{number}행 러너 규격이 비어 있습니다.", index, ("runner",))
    if request.design_case != "seismic":
      raise CertificateRejected("NON_SEISMIC_ROW", f"{number}행은 비내진 검토입니다. 확인서는 내진 검토 결과만 넣습니다.", index)
    if not evaluated.overall_ok:
      raise CertificateRejected("NG_ROW", f"{number}행 검토 결과가 N.G 입니다. N.G 행이 있으면 확인서를 발급하지 않습니다.", index)
    embedment = evaluated.anchor_embedment_mm
    if embedment is None or embedment < MIN_ANCHOR_EMBEDMENT_MM:
      raise CertificateRejected(
        "ANCHOR_EMBEDMENT_BELOW_MIN",
        f"{number}행 런너 고정못 매입깊이가 {MIN_ANCHOR_EMBEDMENT_MM:g}mm 이상이 아닙니다(앵커 제품 표 조회 필요).",
        index,
      )
    different = tuple(
      name for name in COMMON_CONDITION_FIELDS if _common_value(request, name) != _common_value(first, name)
    ) + tuple(
      name
      for name in COMMON_RESULT_FIELDS
      if abs(evaluated.result.intermediate[name] - rows[0].result.intermediate[name]) > COMMON_RESULT_TOLERANCE
    )
    if different:
      raise CertificateRejected(
        "COMMON_CONDITION_MISMATCH",
        f"{number}행의 설계 조건이 1행과 다릅니다: {', '.join(different)}",
        index,
        different,
      )


def _common_value(request: WallCheckRequest, name: str) -> object:
  if name in ("live_load_kN_m2", "design_case"):
    return getattr(request, name)
  return getattr(request.seismic, name)
