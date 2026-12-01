# 비구조요소 구조안전확인서(HWPX) 내보내기 Implementation Plan (item 295)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 여러 검토 결과(행)를 모아 사무소 양식과 같은 모양의 「비구조요소 구조안전확인서」 HWPX 를 Windows 배포본에서 단독으로 만든다.

**Architecture:** 견본 값을 뺀 자리표시 양식(HWPX)을 앱에 동봉한다. FastAPI 백엔드가 행마다 다시 계산하고 발급 조건을 검사한 뒤, 표준 라이브러리(`zipfile`·`xml.etree`)로 `Contents/section0.xml` 자리표시를 채우고 결과표 행을 복제한다. 렌더러는 행 목록·건축물 개요를 모으고, Electron IPC 로 파일을 저장한다.

**Tech Stack:** Python 3.14(FastAPI·pydantic, 새 의존 없음), Next.js 15·React 19·Zustand·React Hook Form + Zod, Electron 42, 검증용 ieumoffice 0.13.3(맥미니 개발 전용).

**Spec:** `docs/superpowers/specs/2026-12-01-nonstructural-safety-certificate-hwpx-design.md`

## 0. 상태·전제

- 이 문서는 **계획만** 담는다. 코드 변경·push·PR 없음. 착수는 아래 「소유자 결정 필요」 답을 받은 뒤 한다.
- 계획은 각 질문의 권장안을 가정한다. 권장안과 다른 답이면 「영향 Task」만 고친다.
- 직전 세션 미완료(DevVault): issues #22(KDS 41 17 00 18장 Fp 식·ap/Rp 표 번호 확인) — 이번 조사로 KDS 41 17 00:2022 18.2.1.1(1) 식 (18.2-1)~(18.2-3), 표 18.3-1(그밖의 벽과 칸막이 ap 1·Rp 2.5·Ωp 2)을 원문(`DY_Load_Module/__reference/KDS 41 17 00 원문(API).txt`)에서 확인함. 코드 주석 보강은 별도 항목(T8 에서 DevVault 기록만).

## 1. 양식 판독 요약 (상세는 스펙 §2)

| 절 | 칸 | 채움 |
|---|---|---|
| 제목 | 「비구조요소 구조안전확인서 ({{round_no}}차)」 | 차수 입력 |
| 1 | 「검토대상 : 석고보드 건식벽체」 | 고정 |
| 2 | 공사명·위치·구조형식·중요도분류(4×2) | 화면 입력 |
| 3 | 고정하중 「석고보드 자중」(고정), 활하중 「수평하중 (x kN/㎡)」, 지진하중 S(Z·2400년 환산 문구)·지반분류·Ip·ap·Rp·Ωp | 엔진 입력·상수 |
| 4 | 수식 Fp·상하한·Wp·Fa·SDS, 결과표 STUD·간격·높이·러너·러너고정못 간격(25mm 이상 매입), 맺음 문장 | 엔진 결과 + 러너 입력 |
| 서명 | 로고·주소 2줄·전화·「건축구조기술사」·성명 (인) | 설정 파일 |

## 2. 소유자 결정 필요

`/Users/jihun/.orca/bots/cw-dev/handoff/item295/owner_questions.md` 와 같다.

| # | 질문 | 선택지 | 권장 | 영향 Task |
|---|---|---|---|---|
| Q1 | 확인서 기능을 어느 배포본에 넣을까? (KCC 배포 앱 + 동양구조 양식) | A. 모든 배포본, 서명 설정이 있을 때만 「HWPX 저장」 활성 / B. 사내 빌드만 / C. 모든 배포본 항상 활성 | **A** | T5·T6 |
| Q2 | 서명란(주소 2줄·전화·직함·성명) 값 | A. 설정 화면 입력, 사용자 데이터 폴더 `certificate_settings.json`, 기본 빈칸 / B. A + 양식 값을 기본값으로 / C. 양식 값 고정 | **A** | T1·T5·T6 |
| Q3 | 서명란 로고 | A. 설정에서 PNG 경로, 없으면 빈칸 / B. 양식 로고 그대로 동봉 / C. 로고 칸 없앰 | **A** | T1·T3·T5 |
| Q4 | 행 목록 보관 | A. 확인서 프로젝트 파일 `.kccc.json` 저장·열기(새 IPC) / B. 실행 중 메모리만 / C. localStorage | **A**(아키텍처 추가, 승인 대상) | T5·T6 |
| Q5 | N.G 행이 있으면 | A. 발급 차단 / B. 판정 열 추가 + 맺음 문장 변경 / C. N.G 행 빼고 발급 | **A** | T2·T4 |
| Q6 | Fp 값 1개 vs 행마다 다른 Fp | A. 최댓값 / B. Fp 열 추가, 수식 값 삭제 / C. 수식 값 삭제 | **A** | T3·T4 |
| Q7 | 행마다 S·지반·S5 110%·Ip·활하중·설계구분이 다르면 | A. 첫 행과 다른 행은 추가 거부(z/h 는 허용) / B. 조건별 파일 분리 / C. 첫 행 값 인쇄 | **A** | T2·T6 |
| Q8 | 「(1차)」 차수 | A. 정수 입력(기본 1), 프로젝트 파일 저장 / B. 저장 때 자동 증가 / C. 표기 안 함 | **A** | T3·T6 |
| Q9 | 1쪽 상한(추정 7행) 초과 | A. 상한 초과 차단 + 「나누어 발급」 안내 / B. 결과표를 다음 쪽으로 이음 / C. 상한 단위 여러 장 | **A** | T3·T4 |
| Q10 | 지진구역계수 0.11 | A. Z 입력칸(기본 0.11), S 는 엔진 입력값 / B. 고정 글 / C. 괄호 문구 삭제 | **A** | T1·T6 |
| Q11 | STUD 표기 | A. DB 이름(75S-45-08) / B. 양식식(75S45-08) | **A** | T4 |
| Q12 | 러너 규격 | A. 행 추가 시 자유 입력 / B. 러너 대응표 seed(소유자 제공) / C. A + 기본 제안값 | **A** | T6 |
| Q13 | SDS·Fa 자릿수(엔진 0.4107, 양식 0.4) | A. SDS 3자리·Fa 2자리(끝 0 제거) / B. SDS 1자리 | **A** | T4 |
| Q14 | 「25mm 이상 매입」과 고정못 매입깊이 불일치 | A. 매입깊이 < 25 mm 또는 사용자 정의 제품이면 차단 / B. 머리 글을 값으로 / C. 검사 안 함 | **A** | T2 |
| Q15 | 내보내기 위치 | A. 결과 영역 「확인서 목록에 추가」 + 새 패널 「HWPX 저장」 / B. 메뉴 / C. 둘 다 | **A** | T6 |
| Q16 | 생성 방식 | A. 동봉 양식 + 백엔드 Python 채우기 / B. 키 JSON → DY_Office(ieumoffice) | **A** | T1~T4 |
| Q17 | 결과표 「높이」 | A. 산정 모드는 `governingHeight`, 높이 검토 모드는 현장 높이 / B. 항상 지배 높이 / C. 항상 현장 높이 | **A** | T4 |
| Q18 | 자리표시 양식 커밋 | A. 견본·로고·서명 뺀 양식만 커밋 / B. 빌드 때 외부 복사 / C. 원본째 커밋 | **A** | T1 |

## Global Constraints

- 결과·판정 계산 변경 금지. `tests/golden/cases.json` 변경 금지. 판정 표기는 O.K / N.G, 종합은 적합 / 부적합만.
- 산출 문서(확인서 HWPX)에 「확인 필요」「확인이 필요」「근거 없음」「미검증」「검증하지 않음」「초안」「보류」「확정 필요」「검토 필요」「추후 확인」「별도 확인」「주의」「WARN」류 프로그램 문구 0곳(CODEX.md §11). 사용자 자유입력은 원문 인쇄 + 저장 직전 확인 창.
- 하드코딩 금지: 행 수 상한·행 높이·자릿수·기본 Z·25 mm 매입 기준은 `backend/certificate/config.py` 상수 또는 설정 파일. 사무소 정보는 코드·저장소·설치본에 넣지 않음.
- silent 실패 금지: 남은 자리표시, 양식 파일 없음, 견본 글 검출, 칸 `expect` 불일치는 모두 예외.
- API 응답은 기존 형식 `{success, data, error:{code,message}}` 유지(`backend/api/schemas.py`).
- 새 Python 의존 없음. 들여쓰기 2칸. TypeScript `any` 금지. 주석·커밋 메시지 한국어.
- Python 실행: Windows `.\.venv-win\Scripts\python.exe`, 맥 개발 시 저장소 `.venv`(uv). 검증 루프는 AGENTS.md §5.
- ieumoffice 는 개발 검증(render·check_layout)에만 쓰고, 원본이 아닌 사본에 `--out` 으로만 쓴다. 외부 전송 명령(search·image·media·read-url 등) 금지.

## Review Focus

1. 공사명·러너 등 자유입력에 `<`, `&`, `"`, 줄바꿈이 들어오면 XML 이 깨지지 않고 글 그대로 보여야 한다 → T3 `test_fill_escapes_xml_special_characters`.
2. 화면 계산 뒤 자재 DB·앱 버전이 바뀐 상태에서 저장된 행을 내보내면, 옛 결과가 아닌 재계산 결과가 인쇄되어야 한다 → T4 `test_export_recalculates_rows`.
3. 행이 1개일 때도 상자·서명란이 겹치지 않아야 한다(견본보다 행이 적은 경우) → T3 `test_fill_one_row_shrinks_box` + T7 렌더.
4. 같은 확인서에 같은 STUD 가 여러 번(간격·고정못 간격만 다름) 나와도 순서 그대로 모두 인쇄되어야 한다 → T3 `test_fill_keeps_row_order_with_duplicates`.
5. 고정못 매입깊이가 사용자 정의(값 없음)인 행은 「25mm 이상 매입」 머리 글과 어긋나므로 거부되어야 한다 → T2 `test_validate_rejects_custom_anchor_without_embedment`.

---

## File Structure

| 파일 | 책임 | 신규/수정 |
|---|---|---|
| `backend/certificate/__init__.py` | 패키지 | 신규 |
| `backend/certificate/config.py` | 상수: `CERTIFICATE_MAX_ROWS`, `TEMPLATE_ROW_HEIGHT_HWPUNIT=1565`, `TEMPLATE_SAMPLE_ROW_COUNT=5`, `MIN_ANCHOR_EMBEDMENT_MM=25.0`, `DEFAULT_SEISMIC_ZONE_FACTOR=0.11`, 자릿수, `TEMPLATE_FILE_NAME` | 신규 |
| `backend/certificate/template_spec.json` | 칸별 `{table,row,col,expect,key}`·수식별 `{expect_script,script}` | 신규 |
| `backend/certificate/model.py` | `CertificateInfo`, `CertificateRow`, `CertificateDocument`, `SignatureSettings` dataclass + `validate_rows` | 신규 |
| `backend/certificate/format.py` | 값 서식 함수(행·3절·수식 값) | 신규 |
| `backend/certificate/hwpx_fill.py` | `fill_certificate` | 신규 |
| `backend/tools/make_certificate_template.py` | 원본 사본 → 자리표시 양식 | 신규 |
| `data/templates/nonstructural_safety_certificate.hwpx` | 자리표시 양식(커밋) | 신규 |
| `backend/api/schemas.py` | 확인서 요청·응답 모델 | 수정 |
| `backend/api/main.py` | `POST /api/certificate/hwpx` | 수정 |
| `renderer/electron/main.cjs`, `preload.cjs`, `src/types/electron.d.ts` | IPC 4종, `KCC_BOARD_TEMPLATE_DIR` | 수정 |
| `renderer/package.json` | `extraResources` 에 `../data/templates` | 수정 |
| `renderer/src/lib/certificate.ts` | 행 만들기·공통 조건 비교·유보 문구 필드 | 신규 |
| `renderer/src/store/certificate-store.ts` | 행 목록·개요·차수 상태 | 신규 |
| `renderer/src/components/certificate-panel.tsx`, `certificate-settings-dialog.tsx` | 화면 | 신규 |
| `renderer/src/app/page.tsx:846-880` | 「확인서 목록에 추가」 버튼, 패널 배치 | 수정 |
| `tests/test_certificate_template.py`, `test_certificate_fill.py`, `test_certificate_validate.py`, `test_api_certificate.py` | 시험 | 신규 |
| `tests/fixtures/certificate/form_sample_document.json` | 양식 견본 값(복원 시험용, 사무소 정보는 가짜 값) | 신규 |
| `backend/tools/certificate_render_check.py` | 맥 개발용 렌더 대조·`check_layout` | 신규 |
| `CODEX.md` §11·§6, `docs/user_manual.md` | 규칙·사용법 | 수정 |

---

### Task 1: 자리표시 양식 만들기

**Files:**
- Create: `backend/certificate/__init__.py`, `backend/certificate/config.py`, `backend/certificate/template_spec.json`, `backend/tools/make_certificate_template.py`, `data/templates/nonstructural_safety_certificate.hwpx`
- Test: `tests/test_certificate_template.py`

**Interfaces:**
- Produces: `make_template(source: Path, spec: Path, out: Path) -> None`(CLI `python -m backend.tools.make_certificate_template --source <사본> --out data/templates/nonstructural_safety_certificate.hwpx`). 양식 안 자리표시: 본문 `{{key}}`, 수식 `@@key@@`, 행 원형 `{{row.stud}}`·`{{row.spacing_mm}}`·`{{row.height_mm}}`·`{{row.runner}}`·`{{row.anchor_spacing_mm}}`. 행 원형 `hp:tr` 에 속성 `data` 대신 첫 칸 글 `{{row.stud}}` 로 찾는다.
- 본문 키: `round_no, project_name, project_location, structure_type, importance_class, live_load_kn_m2, seismic_zone_factor, seismic_s, site_class, ip, ap, rp, omega_p, office_address_1, office_address_2, office_phone, engineer_title, engineer_name`. 수식 키: `fp_kn, fa, sds`.

- [ ] **Step 1: 실패 시험 작성** — `tests/test_certificate_template.py`
  - `test_template_has_every_key_once`: 양식 `section0.xml` 글에서 위 본문 키 18개 각 1회, 행 키 5개 각 1회, 수식 키 3개 각 1회(`@@fp_kn@@` 등).
  - `test_template_has_no_sample_text`: zip 안 모든 항목(`section0.xml`, `header.xml`, `content.hpf`, `Preview/PrvText.txt`, `settings.xml`)에 견본 행·계산값 `["75S45-08", "75CHS-08", "102x40x0.8", "0.340"]` 0회. 공사 정보·서명 칸은 자리표시만 담는지로 확인(견본 글은 저장소에 적지 않음, 위치 규칙 at·length).
  - `test_template_logo_is_placeholder`: `BinData/image1.PNG` 가 1×1 PNG(헤더 IHDR 폭·높이 1).
  - `test_template_result_table_has_one_row_prototype`: 표5 `rowCnt="2"`.
  - `test_make_template_stops_on_expect_mismatch`: `expect` 를 바꾼 spec 으로 실행하면 `ValueError`(메시지에 표·행·열).
- [ ] **Step 2:** `.venv-win\Scripts\python.exe -m pytest tests/test_certificate_template.py -v` → FAIL(모듈 없음).
- [ ] **Step 3: 구현** — `make_template` 은 `section0.xml` 을 문자열로 읽고 spec 순서대로 `<hp:t>expect</hp:t>` 를 자리표시로 바꾼다(칸 글 조각은 1개임을 판독으로 확인). 제목은 `(1차)` → `({{round_no}}차)`, 3절 「(0.25 kN/㎡)」·「(지진구역계수 : 0.11,」은 숫자만 자리표시. 표5 견본 2~6행 중 2행을 원형으로, 3~6행 삭제 후 `rowCnt`·표 `hp:sz height` 를 맞춘다. `PrvText.txt` 빈 글, `PrvImage.png` 와 `image1.PNG` 는 1×1 투명 PNG, `content.hpf` creator·lastsaveby·날짜 값 빈 글. `mimetype` 첫 항목 무압축.
- [ ] **Step 4:** 원본 사본(`/Users/jihun/.orca/bots/cw-dev/handoff/item295/양식_비구조요소_구조안전확인서.hwpx` 를 작업 폴더로 복사)으로 도구 실행 → `data/templates/…hwpx` 생성. 원본은 커밋하지 않는다.
- [ ] **Step 5:** 시험 PASS 확인. `ieumoffice render` 로 양식 렌더를 `handoff/item295/render/template-01.png` 에 두고 눈으로 본다.
- [ ] **Step 6: 커밋** `feat(item 295): 확인서 자리표시 양식과 생성 도구`

### Task 2: 행 모델과 발급 조건 검사

**Files:**
- Create: `backend/certificate/model.py`
- Test: `tests/test_certificate_validate.py`

**Interfaces:**
- Consumes: `WallCheckRequest`, `WallCheckResult`(`backend/engine/models.py:48,144`), `calculate_wall_check`.
- Produces:
  - `@dataclass(frozen=True) CertificateRow(request: WallCheckRequest, calculation_mode: Literal["heightCheck","maxHeight","anchorHeight"], runner: str, anchor_embedment_mm: float | None)`
  - `@dataclass(frozen=True) CertificateInfo(round_no: int, project_name: str, project_location: str, structure_type: str, importance_class: Literal["특","1","2","3"], seismic_zone_factor: float)`
  - `@dataclass(frozen=True) SignatureSettings(office_address_1: str, office_address_2: str, office_phone: str, engineer_title: str, engineer_name: str, logo_png: bytes | None)`
  - `@dataclass(frozen=True) EvaluatedRow(row: CertificateRow, result: WallCheckResult, height_mm: float, overall_ok: bool)`
  - `class CertificateRejected(ValueError)` with `code: str`, `row_index: int | None`.
  - `evaluate_rows(rows: Sequence[CertificateRow], repository) -> list[EvaluatedRow]`
  - `validate_document(info: CertificateInfo, rows: Sequence[EvaluatedRow], settings: SignatureSettings) -> None`
- 거부 코드: `NO_ROWS`, `TOO_MANY_ROWS`, `NON_SEISMIC_ROW`, `NG_ROW`, `COMMON_CONDITION_MISMATCH`(필드 이름 목록 포함), `ANCHOR_EMBEDMENT_BELOW_MIN`, `MISSING_FIELD`(필드 이름), `MISSING_SIGNATURE`.

- [ ] **Step 1: 실패 시험 작성**
  - `test_overall_ok_matches_height_review`: `overall_ok` 는 `renderer/src/lib/height-review.ts:9-16` `heightReview` 와 같은 규칙(높이 ≤ 지배 높이, 내진이면 `anchor_utilization` 0~1, stress·deflection·screw_tension O.K). 기본 예제(`request_from_golden_case` 1건) → True.
  - `test_validate_rejects_ng_row`: heightCheck 모드에서 `span_mm` 을 지배 높이 + 500 으로 한 행 → `CertificateRejected(code="NG_ROW", row_index=0)`.
  - `test_validate_rejects_non_seismic_row` → `NON_SEISMIC_ROW`.
  - `test_validate_rejects_common_condition_mismatch`: 두 번째 행 `Ip=1.0` → `COMMON_CONDITION_MISMATCH`, 필드 `["Ip"]`. 비교 필드: `S, site_class, s5_bedrock_depth_unknown, Ip, live_load_kN_m2, design_case`. `z_over_h` 만 다르면 통과.
  - `test_validate_rejects_custom_anchor_without_embedment`: `anchor_embedment_mm=None` → `ANCHOR_EMBEDMENT_BELOW_MIN`; 22.0 → 같은 코드; 27.0 → 통과.
  - `test_validate_row_limits`: 0행 `NO_ROWS`, `CERTIFICATE_MAX_ROWS + 1` 행 `TOO_MANY_ROWS`.
  - `test_validate_requires_fields`: 공사명 공백만 → `MISSING_FIELD`; 서명 성명 빈칸 → `MISSING_SIGNATURE`.
- [ ] **Step 2:** pytest → FAIL.
- [ ] **Step 3: 구현.** `height_mm` 은 Q17 A: heightCheck 이면 `request.span_mm`, 아니면 내진 `result.anchor_max_height_mm`(비내진 행은 이미 거부). 산정 모드 행은 `page.tsx:592-604` 처럼 지배 높이로 `span_mm` 을 바꿔 한 번 더 계산한 결과를 쓴다.
- [ ] **Step 4:** pytest PASS. 골든 회귀 포함 전체 pytest PASS.
- [ ] **Step 5: 커밋** `feat(item 295): 확인서 행 재계산·발급 조건 검사`

### Task 3: HWPX 채우기

**Files:**
- Create: `backend/certificate/format.py`, `backend/certificate/hwpx_fill.py`, `tests/fixtures/certificate/form_sample_document.json`
- Test: `tests/test_certificate_fill.py`

**Interfaces:**
- Consumes: T1 양식·키, T2 dataclass.
- Produces:
  - `@dataclass(frozen=True) CertificateDocument(values: Mapping[str, str], rows: Sequence[Mapping[str, str]], logo_png: bytes | None)` — 값은 모두 서식이 끝난 문자열(DY_Office V2 준용: 채우기 단계는 숫자를 다시 서식하지 않음).
  - `fill_certificate(template: bytes, document: CertificateDocument) -> bytes`
  - `extract_text(hwpx: bytes) -> str`(시험·금지 문구 검사용, 문단마다 줄바꿈, 수식 script 포함)
  - `class TemplateError(ValueError)`

- [ ] **Step 1: 실패 시험 작성**
  - `test_fill_restores_form_sample`: 픽스처(양식 견본 값 5행, 서명은 가짜 값 `테스트 주소 1`…)로 채운 글이 원본 `hwp read` 글(픽스처에 저장한 기대 글, 서명 부분만 가짜 값)과 같음.
  - `test_fill_no_placeholder_left`: 결과에 `{{`·`@@` 0회.
  - `test_fill_missing_key_raises`: 키 하나 뺀 document → `TemplateError`(키 이름 포함). 남는 키도 `TemplateError`(DY_Office 「채우지 못한 키 0·쓰이지 않은 키 0」).
  - `test_fill_escapes_xml_special_characters`: 공사명 `A&B <동> "1"` → `ElementTree` 파싱 성공, `extract_text` 에 원문 그대로.
  - `test_fill_row_count_heights`: n = 1, 5, 7 에서 표5 `rowCnt == n+1`, 표5 `hp:sz height == 머리 높이 + 1565·n`, 표4 `hp:sz height == 24493 + 1565·(n−5)`, 각 행 `rowAddr` 0..n 연속.
  - `test_fill_one_row_shrinks_box`: n=1 에서 표4 높이 = 24493 − 1565·4.
  - `test_fill_keeps_row_order_with_duplicates`: 같은 STUD 3행 순서 유지.
  - `test_fill_rewrites_preview_and_metadata`: `PrvText.txt` 에 공사명 포함, 견본 글 0회. `mimetype` 이 첫 항목·`ZIP_STORED`.
  - `test_fill_logo`: `logo_png` 있으면 `BinData/image1.PNG` 바이트 같음, 없으면 양식의 1×1 그대로.
  - `test_format_values`: `format_sds(0.41066)=="0.411"`, `format_fa(1.4)=="1.4"`, `format_fa(1.12)=="1.12"`, `format_fp_kn(0.34)=="0.340"`, `format_factor(2.0)=="2.0"`, `format_mm(6450.0)=="6450"`, `format_s(0.176)=="0.176"`, `format_live_load(0.25)=="0.25"`, `format_zone(0.11)=="0.11"`.
- [ ] **Step 2:** pytest → FAIL.
- [ ] **Step 3: 구현.** 원형 행 `hp:tr`(첫 칸 글 `{{row.stud}}`)을 정규식이 아닌 `section0.xml` 문자열 구간 복제로 다룬다(네임스페이스 접두사 보존 위해 ElementTree 재직렬화 금지). 칸 `cellAddr rowAddr` 를 고치고, 표 `rowCnt`·`hp:sz height` 와 상자 표4(`id="1777125679"`)·안쪽 칸 `cellSz height` 를 고친다. 다른 zip 항목은 바이트 그대로 복사한다.
- [ ] **Step 4:** pytest PASS.
- [ ] **Step 5: 커밋** `feat(item 295): 확인서 HWPX 채우기`

### Task 4: API 엔드포인트

**Files:**
- Modify: `backend/api/schemas.py`(끝에 추가), `backend/api/main.py:80-89` 다음
- Test: `tests/test_api_certificate.py`

**Interfaces:**
- Consumes: `WallCheckRequestPayload`(`schemas.py:141`), T2 `evaluate_rows`·`validate_document`, T3 `fill_certificate`·서식 함수.
- Produces:
  - `CertificateRowPayload(check: WallCheckRequestPayload, calculation_mode: Literal[...], runner: str = Field(min_length=1, max_length=100))` — 매입깊이는 `check.anchor_embedment_mm`(제품 선택 시 API 가 채운 값; `custom` 이면 None).
  - `CertificateInfoPayload`, `SignaturePayload(logo_png_base64: str | None)`, `CertificateRequestPayload(info, rows: list[CertificateRowPayload], signature)`.
  - `POST /api/certificate/hwpx` → `{success: true, data: {file_base64: str, suggested_file_name: str, row_count: int, fp_max_kN: float}, error: null}`; 거부는 HTTP 422 `{success:false, error:{code, message}}`, `message` 에 행 번호(1부터)·필드 이름.
  - 양식 경로: 환경변수 `KCC_BOARD_TEMPLATE_DIR`, 없으면 저장소 `data/templates`(개발). 파일 없으면 500 `TEMPLATE_NOT_FOUND`.
  - 문서 값: `fp_kn` = 행 `intermediate.Fp_kN` 최댓값(Q6 A), `fa`·`sds` = 첫 행 값(공통 조건이라 같음), `ap`·`rp`·`omega_p` = 첫 행 `intermediate.seismic_ap`·`seismic_rp`·`anchor_seismic_overstrength_factor`, `row.stud` = `check.stud.spec`(Q11 A), `row.height_mm` = `EvaluatedRow.height_mm`.

- [ ] **Step 1: 실패 시험 작성**
  - `test_export_returns_hwpx`: 기본 예제 2행 → 200, base64 해독이 zip, `extract_text` 에 공사명·`75S-45-08` 류 DB 이름.
  - `test_export_recalculates_rows`: 요청에 화면 결과 필드가 없어도(스키마에 없음) 높이가 `/api/check` 결과의 지배 높이와 같음.
  - `test_export_rejects_ng`: 422, `error.code == "NG_ROW"`, message 에 「1행」.
  - `test_export_fp_is_max_of_rows`: z/h 0.5·1.0 두 행 → `fp_max_kN` = 두 행 `Fp_kN` 최댓값, 글에 3자리 값.
  - `test_export_program_text_has_no_forbidden_wording`: `extract_text` 에서 사용자 입력 원문을 뺀 글을 `renderer/scripts/report-wording-check.mjs` 의 `PROGRAM_TEXT_PATTERN` 으로 검사 → 0곳(기존 `tests/test_report_wording.py` 의 node 호출 방식 재사용, `renderer/node_modules` 필요).
  - `test_export_template_missing`: `KCC_BOARD_TEMPLATE_DIR` 를 빈 폴더로 → 500 `TEMPLATE_NOT_FOUND`.
- [ ] **Step 2:** pytest → FAIL.
- [ ] **Step 3: 구현.** 파일 이름 `구조안전확인서_{project_name}_{round_no}차.hwpx`(파일 이름 금지 문자 `\/:*?"<>|` 를 `_` 로).
- [ ] **Step 4:** 전체 pytest PASS(골든 ≤ 0.1%).
- [ ] **Step 5: 커밋** `feat(item 295): 확인서 HWPX 내보내기 API`

### Task 5: Electron IPC·배포 자원

**Files:**
- Modify: `renderer/electron/main.cjs:150-162`(환경변수), `:340` 근처(IPC 등록), `renderer/electron/preload.cjs:3-6`, `renderer/src/types/electron.d.ts`, `renderer/package.json` `build.extraResources`

**Interfaces:**
- Produces(preload `window.kccBoard`):
  - `saveCertificateHwpx({suggestedFileName: string, fileBase64: string}) => Promise<{success: boolean; canceled: boolean; path?: string; error?: string}>` — 저장 대화상자(필터 `hwpx`), 임시 파일 → 복사(기존 PDF 저장과 같은 방식).
  - `loadCertificateSettings() => Promise<{success: boolean; settings: CertificateSettings | null; error?: string}>`, `saveCertificateSettings(settings: CertificateSettings) => Promise<{success: boolean; error?: string}>` — `app.getPath("userData")/certificate_settings.json`. `CertificateSettings = {officeAddress1, officeAddress2, officePhone, engineerTitle, engineerName, logoPath: string | null}`. 로고는 읽어서 base64 로 돌려준다(`logoPngBase64`), PNG 시그니처가 아니면 오류.
  - `saveCertificateProject(project: CertificateProjectFile)`, `openCertificateProject()` — `.kccc.json`(Q4 A). 파일 형식 `{format: "kcc-certificate", version: 1, appVersion, info, rows: [{check, calculationMode, runner}]}`; 형식·version 불일치 시 오류.
  - main 이 백엔드에 `KCC_BOARD_TEMPLATE_DIR = path.join(projectRoot, "data", "templates")` 전달.
- [ ] **Step 1:** 개발 모드 Electron 에서 각 IPC 를 DevTools 콘솔로 호출해 성공·취소·잘못된 파일 3경우 결과를 확인(자동 시험 없음 — 기존 PDF IPC 와 같음. 결과를 커밋 메시지에 적음).
- [ ] **Step 2:** `cd renderer; npm run build` 성공.
- [ ] **Step 3: 커밋** `feat(item 295): 확인서 저장·설정·프로젝트 IPC`

### Task 6: 렌더러 화면

**Files:**
- Create: `renderer/src/lib/certificate.ts`, `renderer/src/store/certificate-store.ts`, `renderer/src/components/certificate-panel.tsx`, `renderer/src/components/certificate-settings-dialog.tsx`
- Modify: `renderer/src/app/page.tsx`(버튼 `:846-880`, 패널 배치), `renderer/src/lib/api.ts`(확인서 요청 함수 `exportCertificate`)
- Test: `renderer/scripts/certificate-check.mjs` + `tests/test_certificate_renderer.py`(node 실행, 기존 문구 시험 방식)

**Interfaces:**
- Consumes: T4 API, T5 IPC, `buildPayload`(page.tsx), `findReservationFields`(`renderer/src/lib/report-reservation.ts`).
- Produces:
  - `certificateRowFromForm(values: CheckFormValues, payload: WallCheckRequestPayload, runner: string): CertificateRowDraft`
  - `commonConditionMismatch(first: CertificateRowDraft, next: CertificateRowDraft): string[]`(T2 와 같은 필드·같은 이름)
  - `certificateReservationFields(info, rows, settings): ReservationField[]` — 공사명·위치·구조형식·러너·서명 필드의 유보 문구.
  - Zustand `useCertificateStore`: `{info, rows, addRow, removeRow, moveRow, setInfo, loadProject, reset}`.
- 화면 동작:
  - 「확인서 목록에 추가」: 결과가 있고 내진일 때만 활성. 러너 입력 작은 창. 첫 행과 공통 조건이 다르면 추가하지 않고 다른 필드 이름을 메시지로.
  - 패널: 개요 4칸(중요도는 선택 특·1·2·3), 차수(정수 ≥ 1), Z(기본 `DEFAULT_SEISMIC_ZONE_FACTOR`), 행 표(STUD·간격·높이·러너·고정못 간격, 위·아래·삭제). 「HWPX 저장」은 서명 설정이 있을 때만 활성(Q1 A). 저장 직전 `certificateReservationFields` 가 있으면 `window.confirm`(기존 `runGuardedReportOutput` 재사용). API 거부는 code 별 화면 메시지.
  - S < 0.8 × 2.0 × Z 이면 패널에 안내 문장(KDS 41 17 00:2022 3.2(1)), 발급은 막지 않음(Q10 A).
- [ ] **Step 1: 실패 시험 작성** — `certificate-check.mjs` 가 `certificate.ts` 를 불러 `commonConditionMismatch` 표(같음·Ip 다름·z/h 만 다름), `certificateReservationFields`(공사명 「확인 필요」 → 1건)를 JSON 으로 출력, pytest 가 기대값 대조.
- [ ] **Step 2:** FAIL 확인.
- [ ] **Step 3:** 구현.
- [ ] **Step 4:** `npm run build` 성공, pytest PASS.
- [ ] **Step 5: 커밋** `feat(item 295): 확인서 패널·목록 추가 버튼`

### Task 7: 양식 회귀(렌더 대조)

**Files:**
- Create: `backend/tools/certificate_render_check.py`
- 결과: `handoff/item295/verify/`(저장소 밖)

**Interfaces:**
- `python -m backend.tools.certificate_render_check --original <원본 사본> --out <폴더>`: ① 픽스처로 채운 복원본과 원본을 `ieumoffice render --scale 1` → 화소 차이 비율 출력(서명 칸 영역 제외) ② n = 1, 3, 5, 7, `CERTIFICATE_MAX_ROWS` 결과에 `ieumoffice hwp apply --dry-run` `[{"op":"check_layout"}]` → 넘침 칸 0 ③ 결과 표를 Markdown 으로 저장. ieumoffice 가 없으면 종료 코드 2 와 명시 메시지(조용히 건너뛰지 않음).
- [ ] **Step 1:** 도구 실행. 1쪽 상한 행 수를 확인하고 `CERTIFICATE_MAX_ROWS` 를 그 값으로 확정(추정 7, 불확실). 상한 행에서 넘침 0, 상한+1 에서 쪽 넘김 확인.
- [ ] **Step 2:** 복원본 화소 차이가 서명 칸 밖에서 0 이 아니면 원인 기록 후 T3 수정.
- [ ] **Step 3: 커밋** `test(item 295): 확인서 렌더 대조 도구, 행 수 상한 확정`

### Task 8: 문서·검수·VERIFY

**Files:**
- Modify: `CODEX.md` §11(확인서도 산출 문서, 자유입력 원문 인쇄 + 저장 전 확인), §2(확인서 패키지·양식 자원), `docs/user_manual.md`(확인서 절), `docs/PRD.md`(FR 추가)

- [ ] **Step 1:** 문서 갱신.
- [ ] **Step 2:** Codex 검수(전역 지침 §8): `codex exec --profile consult --sandbox read-only -o .codex-last.md "<item 295 변경 diff 검수: XML 이스케이프·행 복제 높이·발급 조건·금지 문구·IPC 경로 검사>"`. 지적 반영 또는 미반영 사유 기록. 한도 초과(429)면 커밋·병합 보류.
- [ ] **Step 3: VERIFY(Windows 호스트 `ssh windows`, `D:\DEV\KCC_board`)**
  - `.\.venv-win\Scripts\python.exe -m pytest -v` 전체 PASS(골든 ≤ 0.1%).
  - `cd renderer; npm ci; npm run build; npm run dist` 성공.
  - 설치본에서 기본 예제 3행 확인서 저장 → 한글(한컴오피스)로 열어 모양·수식(Fp·Fa·SDS) 표시·인쇄 미리보기 확인(사람). 미리보기 그림·문서 정보에 견본 글이 없는지 확인.
  - N.G 행·비내진 행·공통 조건 불일치·서명 설정 없음 4경우 화면 메시지 확인.
- [ ] **Step 4:** DevVault `projects/KCC_board/unverified.md` 에 산출 문서에서 뺀 사항(Ωp 코드 주석 KDS 조항 보강, 러너 대응표 부재) 기록. ADR-003(확인서 프로젝트 파일·양식 자원) 작성.
- [ ] **Step 5: 커밋** `docs(item 295): 확인서 규칙·사용법`. push·PR 은 소유자 지시 후.

---

## Self-Review 기록

| 점검 | 결과 |
|---|---|
| 스펙 대응 | 양식 판독(§1·스펙 §2), 대응표(스펙 §3, T4 값 규칙), 없는 값 입력(T5·T6), NG(Q5·T2), 차수(Q8·T1·T6), 행 수(Q9·T3·T7), 생성 방식(Q16·T1~T4), 내보내기 위치(Q15·T6), 서명 설정(Q2·Q3·T5), 금지 문구(T4 시험), 시험·Codex·VERIFY(T7·T8) |
| 이름 일치 | `CertificateRow`·`EvaluatedRow`·`CertificateDocument`·`fill_certificate`·`extract_text`·`CERTIFICATE_MAX_ROWS`·`KCC_BOARD_TEMPLATE_DIR` 를 T1~T7 에서 같은 이름으로 씀 |
| 불확실 | 1쪽 상한 행 수(T7 에서 확정), 한글에서 고친 높이 표시(VERIFY 사람 확인), 양식 Fp 0.340 의 근거 행(양식만으로 재현 불가) |
