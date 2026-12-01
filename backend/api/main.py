"""FastAPI 앱 엔트리포인트."""

import base64
import os
from pathlib import Path
from typing import cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.api.schemas import (
  AnchorProductCatalogData,
  CertificateExportData,
  CertificateExportResponse,
  CertificateRowPayload,
  CertificateRequestPayload,
  CertificateRowHeightData,
  CertificateRowsPayload,
  CertificateRowsResponse,
  AnchorProductListResponse,
  BoardListResponse,
  BoardPropertyData,
  BoltListResponse,
  BoltMaterialData,
  ErrorPayload,
  ErrorResponse,
  HealthData,
  HealthResponse,
  StudListResponse,
  StudMethodData,
  StudMethodListResponse,
  StudSectionData,
  WallCheckRequestPayload,
  WallCheckResponse,
  WallCheckResultData,
)
from backend.certificate.config import DEFAULT_TEMPLATE_DIR, TEMPLATE_DIR_ENV, TEMPLATE_FILE_NAME
from backend.certificate.document import build_document, fp_max_kN, suggested_file_name
from backend.certificate.hwpx_fill import TemplateError, fill_certificate
from backend.certificate.model import (
  CertificateInfo,
  CertificateRejected,
  CertificateRow,
  check_row_count,
  evaluate_rows,
  validate_document,
)
from backend.certificate.auth import CertificateForbidden, check_issue_token
from backend.certificate.config import CERTIFICATE_TOKEN_HEADER
from backend.certificate.settings import load_signature_settings
from backend.engine.anchor import resolve_request_anchor
from backend.engine.calculator import calculate_wall_check
from backend.engine.repository import JsonSeedRepository, MaterialRepository, RepositoryLookupError, SqliteRepository


ROOT_DIR = Path(__file__).resolve().parents[2]


def _certificate_rows(rows: list[CertificateRowPayload]) -> list[CertificateRow]:
  return [
    CertificateRow(request=row.check.to_engine(), calculation_mode=row.calculation_mode, runner=row.runner) for row in rows
  ]


def create_app(repository: MaterialRepository | None = None) -> FastAPI:
  app = FastAPI(title="KCC Board API", version="0.3.0")
  app.state.repository = repository or _default_repository()
  app.add_middleware(
    CORSMiddleware,
    allow_origins=[
      "http://127.0.0.1:3000",
      "http://localhost:3000",
      "http://127.0.0.1:3001",
      "http://localhost:3001",
      "kcc-board://kcc-board",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    # 화면은 Content-Type 만 보낸다. 확인서 발급 비밀값 헤더는 브라우저 출처에 허용하지 않는다(Electron main 만 씀).
    # 배포본 화면 출처는 kcc-board:// 이므로 null 출처(file:// 등)는 허용하지 않는다(Codex 3차 검수)
    allow_headers=["Content-Type"],
  )

  @app.exception_handler(RequestValidationError)
  async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
  ) -> JSONResponse:
    return _error_response(
      status_code=422,
      code="VALIDATION_ERROR",
      message=f"요청 형식이 올바르지 않습니다. 오류 수: {len(exc.errors())}",
    )

  @app.exception_handler(RepositoryLookupError)
  async def lookup_exception_handler(request: Request, exc: RepositoryLookupError) -> JSONResponse:
    return _error_response(status_code=400, code="LOOKUP_ERROR", message=str(exc))

  # 구조안전확인서(item 295): 발급 조건 거부는 422 + 화면 분기용 코드, 양식 문제는 500
  @app.exception_handler(CertificateRejected)
  async def certificate_rejected_handler(request: Request, exc: CertificateRejected) -> JSONResponse:
    return _error_response(status_code=422, code=exc.code, message=str(exc))

  @app.exception_handler(CertificateForbidden)
  async def certificate_forbidden_handler(request: Request, exc: CertificateForbidden) -> JSONResponse:
    return _error_response(status_code=403, code=exc.code, message=str(exc))

  @app.exception_handler(TemplateError)
  async def template_error_handler(request: Request, exc: TemplateError) -> JSONResponse:
    return _error_response(status_code=500, code="TEMPLATE_ERROR", message=str(exc))

  @app.exception_handler(ValueError)
  async def value_exception_handler(request: Request, exc: ValueError) -> JSONResponse:
    return _error_response(status_code=400, code="CALCULATION_ERROR", message=str(exc))

  @app.get("/api/health", response_model=HealthResponse)
  def health() -> HealthResponse:
    return HealthResponse(data=HealthData(status="ok"))

  @app.post("/api/check", response_model=WallCheckResponse)
  def check(payload: WallCheckRequestPayload, request: Request) -> WallCheckResponse:
    repo = cast(MaterialRepository, request.app.state.repository)
    # 앵커 제품이 지정되면 허용하중 표를 조회해 anchor_capacity_kN을 서버값으로 채운다(엔진은 kN 값만 사용)
    engine_request, anchor = resolve_request_anchor(payload.to_engine(), repo)
    result = calculate_wall_check(engine_request, repo)
    return WallCheckResponse(
      data=WallCheckResultData.from_engine(result, anchor=anchor, client_anchor_capacity_kN=payload.anchor_capacity_kN),
    )

  @app.post("/api/certificate/rows", response_model=CertificateRowsResponse)
  def certificate_rows(payload: CertificateRowsPayload, request: Request) -> CertificateRowsResponse:
    # 확인서 목록 표시 높이: 발급과 같은 evaluate_rows(Q17: 높이 검토는 입력 높이, 산정 모드는 재계산 지배 높이).
    # 서명·문서를 만들지 않으므로 발급 비밀값을 요구하지 않는다(Codex 5차)
    repo = cast(MaterialRepository, request.app.state.repository)
    rows = evaluate_rows(_certificate_rows(payload.rows), repo)
    return CertificateRowsResponse(
      data=[CertificateRowHeightData(height_mm=row.height_mm, overall_ok=row.overall_ok) for row in rows],
    )

  @app.post("/api/certificate/hwpx", response_model=CertificateExportResponse)
  def export_certificate(payload: CertificateRequestPayload, request: Request) -> CertificateExportResponse | JSONResponse:
    # 발급은 Electron main 전용: 실행별 비밀값 헤더가 맞아야 한다(없거나 틀리면 403, 서명 설정을 읽기 전에 거부)
    check_issue_token(request.headers.get(CERTIFICATE_TOKEN_HEADER))
    repo = cast(MaterialRepository, request.app.state.repository)
    template_path = _template_path()
    if not template_path.is_file():
      return _error_response(status_code=500, code="TEMPLATE_NOT_FOUND", message=f"확인서 양식 파일이 없습니다: {template_path}")
    info = CertificateInfo(**payload.info.model_dump())
    # 서명은 요청 본문이 아니라 앱 서명 설정 파일에서만 읽는다(없으면 422)
    signature = load_signature_settings()
    check_row_count(len(payload.rows))
    rows = evaluate_rows(_certificate_rows(payload.rows), repo)
    validate_document(info, rows, signature)
    hwpx = fill_certificate(template_path.read_bytes(), build_document(info, rows, signature))
    return CertificateExportResponse(
      data=CertificateExportData(
        file_base64=base64.b64encode(hwpx).decode("ascii"),
        suggested_file_name=suggested_file_name(info),
        row_count=len(rows),
        fp_max_kN=fp_max_kN(rows),
      ),
    )

  @app.get("/api/db/boards", response_model=BoardListResponse)
  def list_boards(request: Request) -> BoardListResponse:
    repo = cast(MaterialRepository, request.app.state.repository)
    return BoardListResponse(data=[BoardPropertyData.from_repository(board) for board in repo.list_board_catalog()])

  @app.get("/api/db/studs", response_model=StudListResponse)
  def list_studs(request: Request) -> StudListResponse:
    repo = cast(MaterialRepository, request.app.state.repository)
    return StudListResponse(data=[StudSectionData.from_repository(stud) for stud in repo.list_studs()])

  @app.get("/api/db/stud-methods", response_model=StudMethodListResponse)
  def list_stud_methods(request: Request) -> StudMethodListResponse:
    repo = cast(MaterialRepository, request.app.state.repository)
    return StudMethodListResponse(
      data=[StudMethodData.from_repository(stud_method) for stud_method in repo.list_stud_methods()],
    )

  @app.get("/api/db/bolts", response_model=BoltListResponse)
  def list_bolts(request: Request) -> BoltListResponse:
    repo = cast(MaterialRepository, request.app.state.repository)
    return BoltListResponse(data=[BoltMaterialData.from_repository(bolt) for bolt in repo.list_bolt_materials()])

  @app.get("/api/db/anchor-products", response_model=AnchorProductListResponse)
  def list_anchor_products(request: Request) -> AnchorProductListResponse:
    repo = cast(MaterialRepository, request.app.state.repository)
    return AnchorProductListResponse(
      data=AnchorProductCatalogData.from_repository(repo.list_anchor_products(), repo.get_anchor_seismic_cap()),
    )

  return app


def _default_repository() -> MaterialRepository:
  seed_dir = Path(os.environ.get("KCC_BOARD_SEED_DIR", str(ROOT_DIR / "data/seed")))
  if os.environ.get("KCC_BOARD_REPOSITORY", "").lower() == "json":
    return JsonSeedRepository(seed_dir)

  sqlite_path = Path(os.environ.get("KCC_BOARD_SQLITE_PATH", str(ROOT_DIR / "data/local/materials.sqlite3")))
  if sqlite_path.exists():
    return SqliteRepository(sqlite_path, seed_dir)
  return JsonSeedRepository(seed_dir)


def _template_path() -> Path:
  return Path(os.environ.get(TEMPLATE_DIR_ENV, str(DEFAULT_TEMPLATE_DIR))) / TEMPLATE_FILE_NAME


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
  body = ErrorResponse(error=ErrorPayload(code=code, message=message))
  return JSONResponse(status_code=status_code, content=body.model_dump(mode="json"))


app = create_app()
