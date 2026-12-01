"""구조안전확인서 문서 값 만들기 (item 295, Task 4).

값 출처(스펙 §3)
- 3절: 첫 행 입력(S·지반분류·Ip·활하중 — 공통 조건이라 모든 행이 같음), ap·Rp·Ωp 는 엔진 intermediate
  (KDS 41 17 00:2022 표 18.3-1 「그밖의 벽과 칸막이」)
- 4절 수식: 기본식 값(식 18.2-1), 상한·하한 값(식 18.2-2·18.2-3), 상·하한 적용 뒤 최종 Fp 를 나눠 적음.
  모두 Fp 최대 행(소유자 결정 Q6 A) 값이다. Fa·SDS 는 첫 행 intermediate(KDS 41 17 00:2022 4.2.2·4.2.3)
- 결과표: STUD 는 DB 규격 이름(Q11 A), 높이는 EvaluatedRow.height_mm(Q17 A)
"""

from __future__ import annotations

from typing import Sequence

from backend.certificate.format import (
  format_fa,
  format_factor,
  format_fp_kn,
  format_live_load,
  format_mm,
  format_s,
  format_sds,
  format_trimmed,
  format_zone,
)
from backend.certificate.hwpx_fill import CertificateDocument
from backend.certificate.model import CertificateInfo, EvaluatedRow, SignatureSettings
from backend.engine.constants import (
  SEISMIC_FP_BASE_FACTOR,
  SEISMIC_FP_HEIGHT_FACTOR,
  SEISMIC_FP_MAX_COEFFICIENT,
  SEISMIC_FP_MIN_COEFFICIENT,
)

# 파일 이름에 쓸 수 없는 글자(Windows)
_FILE_NAME_FORBIDDEN = '\\/:*?"<>|'


def fp_max_kN(rows: Sequence[EvaluatedRow]) -> float:
  return max(row.result.intermediate["Fp_kN"] for row in rows)


def _fp_governing_row(rows: Sequence[EvaluatedRow]) -> EvaluatedRow:
  return max(rows, key=lambda row: row.result.intermediate["Fp_kN"])


def fp_base_kN(row: EvaluatedRow) -> float:
  """KDS 41 17 00:2022 식 (18.2-1) 기본식 값(상·하한 적용 전).

  엔진 Fp_kN = c·SDS·Ip·Wp(c 는 0.3~1.6 으로 묶음)이므로 같은 계산값에서 묶기 전 계수로 다시 쓴다.
  """
  intermediate = row.result.intermediate
  coefficient = (
    SEISMIC_FP_BASE_FACTOR * intermediate["seismic_ap"] * (1.0 + SEISMIC_FP_HEIGHT_FACTOR * intermediate["seismic_z_over_h"])
    / intermediate["seismic_rp"]
  )
  return coefficient * intermediate["Sds"] * row.request.seismic.Ip * intermediate["seismic_weight_kN"]


def fp_bound_kN(row: EvaluatedRow, coefficient: float) -> float:
  """KDS 41 17 00:2022 식 (18.2-2)·(18.2-3) 상·하한 값 = 계수·SDS·Ip·Wp (엔진과 같은 계수 상수)."""
  intermediate = row.result.intermediate
  return coefficient * intermediate["Sds"] * row.request.seismic.Ip * intermediate["seismic_weight_kN"]


def build_document(info: CertificateInfo, rows: Sequence[EvaluatedRow], settings: SignatureSettings) -> CertificateDocument:
  first = rows[0]
  seismic = first.request.seismic
  intermediate = first.result.intermediate
  governing = _fp_governing_row(rows)
  values = {
    "round_no": str(info.round_no),
    "project_name": info.project_name.strip(),
    "project_location": info.project_location.strip(),
    "structure_type": info.structure_type.strip(),
    "importance_class": info.importance_class,
    "live_load_kn_m2": format_live_load(first.request.live_load_kN_m2),
    "seismic_zone_factor": format_zone(info.seismic_zone_factor),
    "seismic_s": format_s(seismic.S),
    "site_class": seismic.site_class,
    "ip": format_trimmed(seismic.Ip, 2),
    "ap": format_factor(intermediate["seismic_ap"]),
    "rp": format_factor(intermediate["seismic_rp"]),
    "omega_p": format_factor(intermediate["anchor_seismic_overstrength_factor"]),
    # 기본식 값과 최종값은 Fp 가 가장 큰 행(Q6) 하나의 값이다
    "fp_base_kn": format_fp_kn(fp_base_kN(governing)),
    "fp_upper_kn": format_fp_kn(fp_bound_kN(governing, SEISMIC_FP_MAX_COEFFICIENT)),
    "fp_lower_kn": format_fp_kn(fp_bound_kN(governing, SEISMIC_FP_MIN_COEFFICIENT)),
    "fp_kn": format_fp_kn(fp_max_kN(rows)),
    "fa": format_fa(intermediate["Fa"]),
    "sds": format_sds(intermediate["Sds"]),
    "office_address_1": settings.office_address_1.strip(),
    "office_address_2": settings.office_address_2.strip(),
    "office_phone": settings.office_phone.strip(),
    "engineer_title": settings.engineer_title.strip(),
    "engineer_name": settings.engineer_name.strip(),
  }
  table_rows = [
    {
      "row.stud": row.request.stud.spec,
      "row.spacing_mm": format_mm(row.request.spacing_mm),
      "row.height_mm": format_mm(row.height_mm),
      "row.runner": row.row.runner.strip(),
      "row.anchor_spacing_mm": format_mm(row.request.anchor_spacing_mm),
    }
    for row in rows
  ]
  return CertificateDocument(values=values, rows=table_rows, logo_png=settings.logo_png)


def suggested_file_name(info: CertificateInfo) -> str:
  name = "".join("_" if char in _FILE_NAME_FORBIDDEN else char for char in info.project_name.strip())
  return f"구조안전확인서_{name}_{info.round_no}차.hwpx"
