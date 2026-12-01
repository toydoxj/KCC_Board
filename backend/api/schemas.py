"""API 요청·응답 스키마와 계산엔진 변환."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.engine.constants import (
  ANCHOR_SPACING_INCREMENT_MM,
  ANCHOR_SPACING_MAX_MM,
  ANCHOR_SPACING_MIN_MM,
  DEFAULT_ANCHOR_CAPACITY_KN,
  DEFAULT_ANCHOR_SPACING_MM,
  DEFAULT_DEFLECTION_LIMIT_DENOM,
  DEFAULT_HORIZONTAL_LOAD_KG_M2,
  DEFAULT_OMEGA,
  DEFAULT_SCREW_PULL_THROUGH_NOMINAL_N,
  DEFAULT_SEISMIC_Z_OVER_H,
  GRAVITY,
  STANDARD_SCREW_COUNT,
)
from backend.certificate.config import (
  CERTIFICATE_ROUND_NO_MAX,
  CERTIFICATE_SEISMIC_ZONE_FACTOR_MAX,
  CERTIFICATE_SEISMIC_ZONE_FACTOR_MIN,
)
from backend.certificate.format import zone_factor_printable
from backend.engine.anchor import AnchorResolution
from backend.engine.models import (
  AnchorLoadRow,
  AnchorProduct,
  AnchorSeismicCap,
  BoardLayer,
  BoltInput,
  LayerResult,
  SeismicInput,
  StudInput,
  WallCheckRequest,
  WallCheckResult,
)
from backend.engine.repository import BoardCatalogItem, BoltMaterial, StudMethod, StudSection
from backend.engine.seismic import SITE_CLASSES


class ApiModel(BaseModel):
  model_config = ConfigDict(extra="forbid")


class ErrorPayload(ApiModel):
  code: str
  message: str


class ErrorResponse(ApiModel):
  success: Literal[False] = False
  data: None = None
  error: ErrorPayload


class HealthData(ApiModel):
  status: Literal["ok"]


class HealthResponse(ApiModel):
  success: Literal[True] = True
  data: HealthData
  error: None = None


class BoardLayerPayload(ApiModel):
  kind: str = Field(min_length=1)
  thickness: float = Field(gt=0)
  order: int | None = Field(default=None, ge=1)

  def to_engine(self) -> BoardLayer:
    return BoardLayer(kind=self.kind, thickness=self.thickness, order=self.order)


class StudPayload(ApiModel):
  stud_type: str = Field(min_length=1)
  spec: str = Field(min_length=1)
  method: str | None = None

  def to_engine(self) -> StudInput:
    return StudInput(stud_type=self.stud_type, spec=self.spec, method=self.method)


class BoltPayload(ApiModel):
  diameter: float = Field(gt=0)
  # 피스 항복강도 Fy(전단강도 Fv = 0.6 × Fy). 과거 Fu 값을 받던 fracture_strength 별칭은 제거됨
  yield_strength: float = Field(gt=0)
  pitch: list[float] = Field(min_length=1)
  # 단일값이면 전 층 동일, 목록이면 [외측, 중간, 내측]. 생략 시 표준(누계 1-3-5 = 층별 2·2·1)
  count: float | list[float] = Field(default_factory=lambda: list(STANDARD_SCREW_COUNT))

  @field_validator("pitch")
  @classmethod
  def validate_pitch(cls, pitch: list[float]) -> list[float]:
    if any(value <= 0 for value in pitch):
      raise ValueError("볼트 간격은 모두 0보다 커야 합니다.")
    return pitch

  @field_validator("count")
  @classmethod
  def validate_count(cls, count: float | list[float]) -> float | list[float]:
    if isinstance(count, list):
      if not count:
        raise ValueError("볼트 개수는 최소 1개 이상 입력해야 합니다.")
      if any(value <= 0 for value in count):
        raise ValueError("볼트 개수는 모두 0보다 커야 합니다.")
      return count
    if count <= 0:
      raise ValueError("볼트 개수는 0보다 커야 합니다.")
    return count

  def to_engine(self) -> BoltInput:
    count = (self.count,) if isinstance(self.count, float) else tuple(self.count)
    return BoltInput(
      diameter=self.diameter,
      yield_strength=self.yield_strength,
      pitch=tuple(self.pitch),
      count=count,
    )


class SeismicPayload(ApiModel):
  S: float = Field(gt=0)
  Ip: float = Field(gt=0)
  site_class: Literal["S1", "S2", "S3", "S4", "S5"] = "S5"
  s5_bedrock_depth_unknown: bool = False
  Fa: float | None = Field(default=None, gt=0)
  # 설치높이비 z/h (2차 심사의견 D-2). 범위(0.0~1.0)는 엔진이 검사하여 명시적 오류 문구를 반환한다
  z_over_h: float = DEFAULT_SEISMIC_Z_OVER_H

  def to_engine(self) -> SeismicInput:
    if self.site_class not in SITE_CLASSES:
      raise ValueError(f"자동 Fa 산정 대상이 아닌 지반등급입니다: {self.site_class}")
    return SeismicInput(
      S=self.S,
      Ip=self.Ip,
      site_class=self.site_class,
      s5_bedrock_depth_unknown=self.s5_bedrock_depth_unknown,
      Fa=self.Fa,
      z_over_h=self.z_over_h,
    )


class WallCheckRequestPayload(ApiModel):
  rear_boards: list[BoardLayerPayload] = Field(default_factory=list)
  front_boards: list[BoardLayerPayload] = Field(default_factory=list)
  stud: StudPayload
  design_case: Literal["seismic", "non_seismic"] = "seismic"
  strength_check_mode: Literal["composite", "stud_only"] = "composite"
  horizontal_load_kg_m2: float = Field(default=DEFAULT_HORIZONTAL_LOAD_KG_M2, gt=0)
  live_load_kN_m2: float | None = Field(default=None, ge=0)
  vertical_load_kN_m: float = Field(default=0.0, ge=0)
  spacing_mm: float = Field(gt=0)
  span_mm: float = Field(gt=0)
  deflection_limit_denom: int = Field(default=DEFAULT_DEFLECTION_LIMIT_DENOM, ge=1)
  bolt: BoltPayload
  seismic: SeismicPayload
  omega: float = Field(default=DEFAULT_OMEGA, gt=0)
  anchor_capacity_kN: float = Field(default=DEFAULT_ANCHOR_CAPACITY_KN, gt=0)
  anchor_spacing_mm: float = Field(
    default=DEFAULT_ANCHOR_SPACING_MM,
    ge=ANCHOR_SPACING_MIN_MM,
    le=ANCHOR_SPACING_MAX_MM,
  )
  screw_pull_through_nominal_N: float = Field(default=DEFAULT_SCREW_PULL_THROUGH_NOMINAL_N, gt=0)
  # 런너 고정못 허용내력 출처(2차 심사의견 D-1). 계산에 미사용, 계산서 표기 전용
  anchor_capacity_source: str | None = Field(default=None, max_length=200)
  # 런너 고정 앵커 제품 선택(anchor_product.json). None/'custom'이면 anchor_capacity_kN 직접 입력값을 쓴다.
  # 제품이 지정되면 API 계층이 허용하중 표를 조회해 anchor_capacity_kN을 덮어쓴다(엔진은 kN 값만 사용)
  anchor_product_id: str | None = Field(default=None, max_length=100)
  # gt=0만으로는 Infinity를 거르지 못하므로 allow_inf_nan=False로 유한값만 받는다
  anchor_embedment_mm: float | None = Field(default=None, gt=0, allow_inf_nan=False)
  anchor_concrete_fc_MPa: float | None = Field(default=None, gt=0, allow_inf_nan=False)
  anchor_apply_seismic_cap: bool = True

  @field_validator("anchor_spacing_mm")
  @classmethod
  def validate_anchor_spacing(cls, anchor_spacing_mm: float) -> float:
    quotient = anchor_spacing_mm / ANCHOR_SPACING_INCREMENT_MM
    if not quotient.is_integer():
      raise ValueError(f"앵커 간격은 {ANCHOR_SPACING_INCREMENT_MM:g}mm 단위로 입력해야 합니다.")
    return anchor_spacing_mm

  def to_engine(self) -> WallCheckRequest:
    live_load = self.live_load_kN_m2
    if live_load is None:
      live_load = self.horizontal_load_kg_m2 * GRAVITY / 1000.0
    return WallCheckRequest(
      rear_boards=tuple(board.to_engine() for board in self.rear_boards),
      front_boards=tuple(board.to_engine() for board in self.front_boards),
      stud=self.stud.to_engine(),
      design_case=self.design_case,
      strength_check_mode=self.strength_check_mode,
      horizontal_load_kg_m2=self.horizontal_load_kg_m2,
      live_load_kN_m2=live_load,
      vertical_load_kN_m=self.vertical_load_kN_m,
      spacing_mm=self.spacing_mm,
      span_mm=self.span_mm,
      deflection_limit_denom=self.deflection_limit_denom,
      bolt=self.bolt.to_engine(),
      seismic=self.seismic.to_engine(),
      omega=self.omega,
      anchor_capacity_kN=self.anchor_capacity_kN,
      anchor_spacing_mm=self.anchor_spacing_mm,
      screw_pull_through_nominal_N=self.screw_pull_through_nominal_N,
      anchor_capacity_source=self.anchor_capacity_source,
      anchor_product_id=self.anchor_product_id,
      anchor_embedment_mm=self.anchor_embedment_mm,
      anchor_concrete_fc_MPa=self.anchor_concrete_fc_MPa,
      anchor_apply_seismic_cap=self.anchor_apply_seismic_cap,
    )


class LayerResultData(ApiModel):
  name: str
  layer_type: str
  y_centroid_mm: float
  transformed_area_mm2: float
  distance_to_neutral_axis_mm: float
  inertia_about_neutral_axis_mm4: float
  axial_strength_kN: float
  cumulative_shear_kN: float
  strength_shear_kN: float = 0.0

  @classmethod
  def from_engine(cls, result: LayerResult) -> "LayerResultData":
    return cls(
      name=result.name,
      layer_type=result.layer_type,
      y_centroid_mm=result.y_centroid_mm,
      transformed_area_mm2=result.transformed_area_mm2,
      distance_to_neutral_axis_mm=result.distance_to_neutral_axis_mm,
      inertia_about_neutral_axis_mm4=result.inertia_about_neutral_axis_mm4,
      axial_strength_kN=result.axial_strength_kN,
      cumulative_shear_kN=result.cumulative_shear_kN,
      strength_shear_kN=result.strength_shear_kN,
    )


class WallCheckResultData(ApiModel):
  strength_check_mode: Literal["composite", "stud_only"]
  design_case: Literal["seismic", "non_seismic"]
  neutral_axis_mm: float
  I_full_mm4: float
  eta: float
  I_eff_mm4: float
  Mn_kNm: float
  Mu_kNm: float
  stress_ratio: float
  deflection_mm: float
  deflection_limit_mm: float
  seismic_moment_kNm: float
  deflection_verdict: str
  stress_verdict: str
  screw_tension_verdict: str
  max_height_mm: float
  anchor_max_height_mm: float
  max_height_increment_mm: float
  anchor_spacing_increment_mm: float
  layers: list[LayerResultData]
  intermediate: dict[str, float]
  notices: list[str]
  # 시험 시편 구성과 다른 항목 키(2차 심사의견 A-1·F-2). intermediate는 숫자만 허용하므로 별도 키로 둔다
  tested_configuration_mismatch_fields: list[str]
  # 런너 고정 앵커 제품 조회(anchor_product.json). 제품 미지정(사용자 정의)이면 None/False
  # "{maker} {product} / hET {hET} mm / f'c {fc} MPa / {basis_label} / {source}"
  anchor_product_summary: str | None = None
  # 클라이언트가 보낸 anchor_capacity_kN과 서버 조회값이 달라 서버값으로 덮어썼는지
  anchor_capacity_overridden: bool = False

  @classmethod
  def from_engine(
    cls,
    result: WallCheckResult,
    anchor: AnchorResolution | None = None,
    client_anchor_capacity_kN: float | None = None,
  ) -> "WallCheckResultData":
    intermediate = dict(result.intermediate)
    if anchor is not None:
      # intermediate는 숫자만 허용 — cap 적용 여부는 0/1
      intermediate["anchor_capacity_resolved_N"] = anchor.allowable_shear_N
      intermediate["anchor_table_shear_N"] = anchor.table_shear_N
      intermediate["anchor_seismic_cap_applied"] = 1.0 if anchor.cap_applied else 0.0
      # 제품군이 상한 적용 대상(dx·gx)인지. 0이면 screw 등 — 내진 적격성 별도 확인(결정 2)
      intermediate["anchor_seismic_cap_eligible"] = 1.0 if anchor.cap_eligible else 0.0
      intermediate["anchor_allowable_tension_N"] = anchor.allowable_tension_kN * 1000.0
      if anchor.cap_N is not None:
        intermediate["anchor_seismic_cap_N"] = anchor.cap_N
    overridden = (
      anchor is not None
      and client_anchor_capacity_kN is not None
      and abs(client_anchor_capacity_kN - anchor.anchor_capacity_kN) > 1e-9
    )
    return cls(
      anchor_product_summary=None if anchor is None else anchor.summary,
      anchor_capacity_overridden=overridden,
      strength_check_mode=result.strength_check_mode,  # type: ignore[arg-type]
      design_case=result.design_case,  # type: ignore[arg-type]
      neutral_axis_mm=result.neutral_axis_mm,
      I_full_mm4=result.I_full_mm4,
      eta=result.eta,
      I_eff_mm4=result.I_eff_mm4,
      Mn_kNm=result.Mn_kNm,
      Mu_kNm=result.Mu_kNm,
      stress_ratio=result.stress_ratio,
      deflection_mm=result.deflection_mm,
      deflection_limit_mm=result.deflection_limit_mm,
      seismic_moment_kNm=result.seismic_moment_kNm,
      deflection_verdict=result.deflection_verdict,
      stress_verdict=result.stress_verdict,
      screw_tension_verdict=result.screw_tension_verdict,
      max_height_mm=result.max_height_mm,
      anchor_max_height_mm=result.anchor_max_height_mm,
      max_height_increment_mm=result.max_height_increment_mm,
      anchor_spacing_increment_mm=result.anchor_spacing_increment_mm,
      layers=[LayerResultData.from_engine(layer) for layer in result.layers],
      intermediate=intermediate,
      notices=list(result.notices),
      tested_configuration_mismatch_fields=list(result.tested_configuration_mismatch_fields),
    )


class WallCheckResponse(ApiModel):
  success: Literal[True] = True
  data: WallCheckResultData
  error: None = None


class BoardPropertyData(ApiModel):
  kind: str
  thickness: float
  mass_kg_m2: float | None
  Fy: float | None
  Fu: float | None
  E_GPa: float | None
  is_complete: bool
  missing_fields: list[str]
  # 항복비 Fy/Fu와 근거(시험 / 준용: 유사 보드 / 기본값)
  yield_ratio: float
  yield_ratio_source: str

  @classmethod
  def from_repository(cls, board: BoardCatalogItem) -> "BoardPropertyData":
    return cls(
      kind=board.kind,
      thickness=board.thickness,
      mass_kg_m2=board.mass_kg_m2,
      Fy=board.Fy,
      Fu=board.Fu,
      E_GPa=board.E_GPa,
      is_complete=board.is_complete,
      missing_fields=list(board.missing_fields),
      yield_ratio=board.yield_ratio,
      yield_ratio_source=board.yield_ratio_source,
    )


class StudSectionData(ApiModel):
  group: str
  name: str
  H: float
  B: float
  t: float | None
  A: float
  cx: float
  cy: float
  Ix: float
  Iy: float
  Sx: float
  Sy: float
  rx: float
  ry: float
  section_class: str
  Se: float | None = None
  Se_basis_Fy_MPa: float | None = None
  # 연결 강재(심사의견 B-8). steel_status '확정'/'미확정'으로 강종 확인 여부를 표시
  steel_grade: str | None = None
  Fy: float | None = None
  Fu: float | None = None
  steel_status: str | None = None

  @classmethod
  def from_repository(cls, stud: StudSection) -> "StudSectionData":
    steel = stud.steel
    return cls(
      group=stud.group,
      name=stud.name,
      H=stud.H,
      B=stud.B,
      t=stud.t,
      A=stud.A,
      cx=stud.cx,
      cy=stud.cy,
      Ix=stud.Ix,
      Iy=stud.Iy,
      Sx=stud.Sx,
      Sy=stud.Sy,
      rx=stud.rx,
      ry=stud.ry,
      section_class=stud.section_class,
      Se=stud.Se,
      Se_basis_Fy_MPa=stud.Se_basis_Fy_MPa,
      steel_grade=None if steel is None else steel.steel_grade,
      Fy=None if steel is None else steel.Fy,
      Fu=None if steel is None else steel.Fu,
      steel_status=None if steel is None else steel.status,
    )


class StudMethodData(ApiModel):
  stud_type: str
  method: str | None

  @classmethod
  def from_repository(cls, stud_method: StudMethod) -> "StudMethodData":
    return cls(stud_type=stud_method.stud_type, method=stud_method.method)


class BoltMaterialData(ApiModel):
  material: str
  Fu: float

  @classmethod
  def from_repository(cls, bolt: BoltMaterial) -> "BoltMaterialData":
    return cls(material=bolt.material, Fu=bolt.Fu)


class BoardListResponse(ApiModel):
  success: Literal[True] = True
  data: list[BoardPropertyData]
  error: None = None


class StudListResponse(ApiModel):
  success: Literal[True] = True
  data: list[StudSectionData]
  error: None = None


class StudMethodListResponse(ApiModel):
  success: Literal[True] = True
  data: list[StudMethodData]
  error: None = None


class BoltListResponse(ApiModel):
  success: Literal[True] = True
  data: list[BoltMaterialData]
  error: None = None


class AnchorLoadRowData(ApiModel):
  embedment_mm: float
  concrete_fc_MPa: float | None
  allowable_shear_N: float
  allowable_tension_N: float
  label: str | None

  @classmethod
  def from_repository(cls, row: AnchorLoadRow) -> "AnchorLoadRowData":
    return cls(
      embedment_mm=row.embedment_mm,
      concrete_fc_MPa=row.concrete_fc_MPa,
      allowable_shear_N=row.allowable_shear_N,
      allowable_tension_N=row.allowable_tension_N,
      label=row.label,
    )


class AnchorProductData(ApiModel):
  anchor_id: str
  maker: str
  product: str
  family: str
  family_label: str
  shank_diameter_mm: float | None
  basis: str
  basis_label: str
  concrete_condition: str
  min_concrete_thickness_mm: float | None
  min_edge_mm: float | None
  min_spacing_mm: float | None
  min_fasteners_per_unit: float | None
  approvals: str
  source: str
  is_default: bool
  default_embedment_mm: float | None
  table: list[AnchorLoadRowData]

  @classmethod
  def from_repository(cls, product: AnchorProduct) -> "AnchorProductData":
    return cls(
      anchor_id=product.anchor_id,
      maker=product.maker,
      product=product.product,
      family=product.family,
      family_label=product.family_label,
      shank_diameter_mm=product.shank_diameter_mm,
      basis=product.basis,
      basis_label=product.basis_label,
      concrete_condition=product.concrete_condition,
      min_concrete_thickness_mm=product.min_concrete_thickness_mm,
      min_edge_mm=product.min_edge_mm,
      min_spacing_mm=product.min_spacing_mm,
      min_fasteners_per_unit=product.min_fasteners_per_unit,
      approvals=product.approvals,
      source=product.source,
      is_default=product.is_default,
      default_embedment_mm=product.default_embedment_mm,
      table=[AnchorLoadRowData.from_repository(row) for row in product.table],
    )


class AnchorProductCatalogData(ApiModel):
  """제품 목록 + 내진 전단 상한. UI가 선택지(제품 → hET → f'c)를 이 응답만으로 구성한다."""

  seismic_shear_cap_N: float
  seismic_shear_cap_note: str
  # 상한 적용 대상 제품군(dx·gx). 그 외 family는 체크박스 비활성·비적용 안내
  seismic_shear_cap_families: list[str]
  items: list[AnchorProductData]

  @classmethod
  def from_repository(cls, products: tuple[AnchorProduct, ...], cap: AnchorSeismicCap) -> "AnchorProductCatalogData":
    return cls(
      seismic_shear_cap_N=cap.cap_N,
      seismic_shear_cap_note=cap.note,
      seismic_shear_cap_families=list(cap.families),
      items=[AnchorProductData.from_repository(product) for product in products],
    )


class AnchorProductListResponse(ApiModel):
  success: Literal[True] = True
  data: AnchorProductCatalogData
  error: None = None


# --- 비구조요소 구조안전확인서 HWPX 내보내기 (item 295) ---


class CertificateRowPayload(ApiModel):
  check: WallCheckRequestPayload
  calculation_mode: Literal["heightCheck", "maxHeight", "anchorHeight"]
  runner: str = Field(max_length=100)


class CertificateInfoPayload(ApiModel):
  # 빈 값·범위는 backend/certificate/model.validate_document 가 화면용 코드(MISSING_FIELD)로 거부한다
  round_no: int = Field(ge=1, le=CERTIFICATE_ROUND_NO_MAX)
  project_name: str = Field(max_length=200)
  project_location: str = Field(max_length=200)
  structure_type: str = Field(max_length=100)
  importance_class: Literal["특", "1", "2", "3"]
  seismic_zone_factor: float = Field(
    ge=CERTIFICATE_SEISMIC_ZONE_FACTOR_MIN, le=CERTIFICATE_SEISMIC_ZONE_FACTOR_MAX, allow_inf_nan=False
  )

  @field_validator("seismic_zone_factor")
  @classmethod
  def _zone_factor_step(cls, value: float) -> float:
    # 확인서 인쇄 자릿수(0.01) 그대로여야 한다(0.001 → 인쇄 0.00 방지, Codex 4차)
    if not zone_factor_printable(value):
      raise ValueError("지진구역계수는 0.01 단위여야 합니다.")
    return value


class CertificateRequestPayload(ApiModel):
  info: CertificateInfoPayload
  rows: list[CertificateRowPayload]
  # 서명은 받지 않는다(앱 서명 설정 파일에서 읽음, backend/certificate/settings.py)


class CertificateRowsPayload(ApiModel):
  """확인서 목록 표시 높이 산정 요청(프로젝트 열기, Codex 5차). 서명·양식 없이 행 계산만 한다."""

  rows: list[CertificateRowPayload]


class CertificateRowHeightData(ApiModel):
  height_mm: float
  overall_ok: bool


class CertificateRowsResponse(ApiModel):
  success: Literal[True] = True
  data: list[CertificateRowHeightData]
  error: None = None


class CertificateExportData(ApiModel):
  file_base64: str
  suggested_file_name: str
  row_count: int
  fp_max_kN: float


class CertificateExportResponse(ApiModel):
  success: Literal[True] = True
  data: CertificateExportData
  error: None = None
