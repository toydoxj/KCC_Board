# CLAUDE.md

건식벽체(석고보드·스터드 부분합성) 면외 구조검토 Electron 데스크톱 앱. Claude Code 작업 시 본 문서를 먼저 읽고 진행할 것.

## 1. 프로젝트 개요
- 경량 스터드 + 전·후면 석고보드 부분합성 단면의 **면외 휨·처짐·지진 검토** 엔진과, **단면 자동선정·계산서 자동생성** 데스크톱 앱이다.
- 원본 엑셀(`refs/계산_SHEET_260528_.xlsx` VAR. 시트)의 검증된 역학 로직을 이관한다.
- 상세 요구사항은 `docs/PRD.md`, 계산식은 `docs/var_formula_spec.md` 를 참조한다.

## 2. 기술 스택 / 아키텍처
- **Electron 데스크톱 앱**: Shell=Electron(main/preload), Renderer=Next.js, Local Backend=FastAPI 사이드카.
- Renderer ↔ Backend 는 localhost HTTP(JSON, 127.0.0.1 임의포트 — OS 할당 동적 포트, §9 동적 포트). 파일 저장 등 OS 연동은 Electron IPC(preload + contextIsolation) 경유.
- FastAPI 사이드카는 Electron main이 spawn·관리. 배포 시 PyInstaller 번들 또는 프로세스 spawn.
- 계산엔진은 **UI/Electron 비종속 순수함수 파이프라인**으로 분리한다. (DY_MIDAS_PROJECT의 Electron+Next.js+FastAPI / pure functions + Repository/DI + 테스트 우선 패턴과 동일)
- 최적화 모듈은 계산엔진을 **재사용**하며 로직을 중복 구현하지 않는다.
- DB는 **로컬 SQLite**(사용자 데이터 경로). 외부 서버/RDS/Supabase 미사용, 전 기능 오프라인 동작.
- **비구조요소 구조안전확인서(HWPX, item 295)**: `backend/certificate/`(config·model·document·format·hwpx_layout·hwpx_fill, `template_spec.json`)가 계산 결과로 확인서를 만든다. 자리표시 양식은 `data/templates/nonstructural_safety_certificate.hwpx`(배포본 `extraResources` → `data/templates`, 경로는 env `KCC_BOARD_TEMPLATE_DIR`)이며 `backend/tools/make_certificate_template.py`로 소유자 원본 사본에서 다시 만든다. 원본·견본 공사 정보·서명 정보는 저장소에 두지 않는다(규칙은 칸 순번 at·글자 수 length). API `POST /api/certificate/hwpx`는 행마다 다시 계산하고 발급 조건(내진·O.K·공통 조건·서명·고정못 매입 25mm 이상·행 수 1~`CERTIFICATE_MAX_ROWS`=7)을 검사해 422로 거부한다. 서명 설정은 사용자 데이터 폴더 `certificate_settings.json`(기본값 빈칸), 프로젝트를 열면 목록 높이는 발급과 같은 규칙(Q17)으로 `POST /api/certificate/rows`(서명·문서 없음, 비밀값 불요)가 산정하며 산정 전에는 「산정 중」으로 두고 저장 버튼을 끈다. 응답은 요청 당시 행 ID 로 남은 행에 넣고(산정 중 이동·삭제 허용), 새 프로젝트를 열면 이전 응답은 버리며, 빈 목록은 산정 요청을 생략한다(`renderer/src/lib/certificate-open.ts`). 목록 칸은 발급본 결과표와 같은 정수 mm 서식(`formatCertificateMm` = 백엔드 `format_mm`)으로 보이고 계산 입력은 원래 정밀도로 둔다. 재계산 판정은 높이와 같은 행 ID 에 대응해 「판정」 칸에 O.K / N.G 로 보이며 N.G 행이 있으면 저장 버튼을 끈다(소유자 Q5). 확인서 목록은 프로젝트 파일(`*.kccc.json`, format `kcc-certificate` v1, 1MB 이하, 저장·열기·발급 공통 스키마 검사)로 보관한다(IPC `renderer/electron/certificate-ipc.cjs`). HWPX 저장은 Electron main 이 발급 API 를 부르고 성공 응답의 파일만 저장하는 한 작업이다(`export-certificate-hwpx`). 발급 API 는 요청 본문에 서명을 받지 않고, 앱이 관리하는 서명 설정 파일(env `KCC_BOARD_CERTIFICATE_SETTINGS`, `backend/certificate/settings.py`)에서만 서명·로고를 읽는다. 파일이 없거나 형식이 틀리면 422로 거부한다. 발급 API 는 Electron main 전용이다. main 이 실행마다 만든 비밀값을 백엔드 env `KCC_BOARD_CERTIFICATE_TOKEN` 과 요청 헤더 `X-KCC-Certificate-Token` 에 같이 쓰고, 백엔드는 헤더가 없거나 틀리면 403으로 거부한다(`backend/certificate/auth.py`, 일반 계산 API 는 비밀값을 쓰지 않음). CORS 는 앱 출처만 허용하고(null 출처 불허) 허용 헤더는 Content-Type 뿐이다. 차수 1~999·지진구역계수 0.01 단위 0.01~1.00(확인서 인쇄 자릿수와 같게)은 API·IPC·화면 공통 범위이다. 확인서 IPC 는 등록된 메인 창 최상위 프레임의 앱 출처 문서(배포 `kcc-board://kcc-board`, 개발 모드만 `http://127.0.0.1:3000`)에서 온 호출만 처리하고, 메인·도움말 창은 앱 출처 밖 이동·새 창을 막는다(`renderer/electron/app-origin.cjs`). 설정·프로젝트·HWPX 저장은 같은 폴더에 배타적으로 만든 임시 파일을 거쳐 이름을 바꾼다. 프로젝트 파일은 저장할 바이트와 여는 파일 모두 같은 1MB 상한으로 검사한다. 로고는 정상으로 풀리는 PNG(2MB·한 변 4000px 이하, 스캔라인 필터 0~4, 팔레트 번호 범위·PLTE 형식)만 받는다(`backend/certificate/png.py`, IPC `validatePng` 같은 규칙). 4절 Fp 는 기본식 값(식 18.2-1), 상·하한 값(식 18.2-2·18.2-3), 상·하한 적용 뒤 최종값(∴ F_p)을 모두 수치로 적는다. 렌더 대조는 `backend/tools/certificate_render_check.py`(맥 개발용, ieumoffice).

```
repo/
├─ CLAUDE.md
├─ docs/        PRD.md, var_formula_spec.md, (kds_references.md)
├─ tests/golden/cases.json    ← 엑셀 회귀 골든값
├─ data/seed/   stud_section / board_property / bolt_material / stud_method (.json)
├─ refs/        원본 xlsx, 단면 시각화 png
└─ (src/)
    ├─ electron/   main, preload (윈도우·IPC·사이드카 관리)
    ├─ renderer/   Next.js (UI)
    └─ backend/    FastAPI(api) + engine(순수함수) + repository + report
```

## 3. 단위계 규약 (엄수)
- 내부 단위: 길이 mm, 면적 mm², 단면계수 mm³, 단면2차 mm⁴, 힘 N/kN, 모멘트 kN·m, 응력 N/mm²
- 표시단위 변환은 표현계층에서만 수행한다. 엔진 내부는 단일 단위계를 유지한다.

## 4. 계산 파이프라인 (11단계, var_formula_spec.md 상세)
1. 탄성계수비 n=E_board/E_stud → 2. 환산유효폭·환산단면적 → 3. 단위·총중량 →
4. 중립축 N15=ΣAy/ΣA → 5. 완전합성 I_full(평행축) → 6. 볼트 전단·지압 →
7. 전단연계 누계·합성률 η(min) → 8. 유효강성 I_eff=I_s+√η·(I_f−I_s) →
9. 공칭휨강도 Mn → 10. 처짐 δ=5wL⁴/384EI(수평하중, 지진제외) →
11. 지진력 Fp(집중하중)·하중조합 → 판정(Ω·Mu/Mn≤1, δ≤L/240)

## 5. 확정된 설계 의도 (변경 금지)
- 24 kg/m² 는 **수평하중**(활하중과 동일 성격), 처짐·휨에 일관 적용.
- 지진하중은 **집중하중**으로 고려 → 면외 모멘트 계수 1/4 적용은 의도된 값.
- 처짐 검토에서 지진은 **제외**.
- ASD 안전계수 Ω=1.5, 처짐한계 기본 L/240. (둘 다 설정값으로 분리, 하드코딩 금지)

## 6. 자재 DB (data/seed)
- `stud_section.json`: 정본 = `stud.dxf`(KCC 단면도, 9그룹·69규격, 2026-10 교체; 이전 `스터드_단면성능_2.xlsx`). 컬럼 H,B,t,A,cx,cy,Ix,Iy,Sx,Sy,rx,ry + section_class + Se(유효단면계수, AISI S100-16 부록 1, f=Fy=295MPa). Sx = Ix/c_max. I-STUD Se는 2겹 플랜지 일체 거동 기준(2026-10-21 확정) — `backend/tools/se_istud.py`로 산정·대조(`--check`).
- section_class: closed(직접적분) / thin_plate(T.silent, 박판) / composite_channel(MP·RV, 2채널 합).
- `board_property.json`: 종류×두께 → mass, Fy, E_GPa (E는 *10³ 후 N/mm²).
- `stud_steel.json`(심사의견 B-8): 스터드 강재 Fy·Fu. 기본 강재는 정확히 1개(`is_default`). 현재 1종 `legacy_stud_295_400`(KS D 3030 SGMH295Y, Fy 295·Fu 400, status '확정' — 2026-10-21 사용자 확정. 식별자는 안정 키로 유지). `stud_section.json` 항목의 선택 필드 `steel_grade`가 없으면 기본 강재, 미등록 식별자는 오류. 각 규격의 `Se_basis_Fy_MPa`(Se 산정 Fy)가 연결 강재 Fy와 다르면 계산 차단 — Fy 변경 시 Se 재산정 필수.
- SQLite schema 7: `stud_steel` 테이블, `stud_section.steel_grade`·`Se_basis_Fy_MPa` 열. 구 DB(schema 6 이하)는 `SqliteRepository(db, seed_dir)`가 트랜잭션으로 이관하나 Se 기준이 없어 계산은 `init_db` 재실행 후 가능.
- `bolt_material.json`, `stud_method.json`.
- 시험 구성 대조(2차 심사의견 A-1·F-2): KCC 11종 시험 시편 구성의 단일 출처는 `stud_method.json`의 `tested_configurations`(시편 번호·스터드 형식·규격·시공방식·간격·전·후면 보드, 시험 높이 `tested_height_mm` 2,400). R 보정 시편 입력(`tests/golden/requested_shape_cases.json`)과 일치해야 한다(`tests/test_review_round2.py` 검사). 엔진 `_tested_configuration_match`는 판정에 영향하지 않으며, 결과 intermediate `tested_configuration_match`·`matched_specimen_no`와 응답 `tested_configuration_mismatch_fields`(문자열 목록)를 반환한다.
- SQLite schema 8: `specimen_configuration` 테이블. 구 DB(schema 7 이하)는 seed 경로가 있으면 이관 시 채우고, 없으면 명시적 오류(롤백).
- `anchor_product.json`(v0.9.0): 런너 고정 앵커 제품 허용하중 DB의 단일 출처(제품 12 + 사용자 정의 `custom` 1, 허용하중 표 74행, 제조사 Data Sheet·ICC-ES 전재 — 초안, 국내 인증값 아님). `anchor_id`는 안정 키(변경 금지), `is_default` 정확히 1개(`hilti_x_u`, `default_embedment_mm` 27 → 400 N = 0.4 kN — 2026-11-09 사용자 확정, v0.8.0 기본값과 동일; hET 22는 300 N), 최상위 `seismic_shear_cap_N` 400과 적용 대상 제품군 `seismic_shear_cap_families` ["dx","gx"](v0.9.3 결정 2: ICC-ES PAF 평가서 §4.1 Item 2가 타정못·가스핀 전용. `screw`는 상한 비적용. 계산서 표기는 "내진 상한 비적용(스크류 앵커 — ICC-ES PAF 상한 대상 아님)"이고, 내진 적격성(ACI 318 Ch.17 / KDS 14 20 54) 안내는 입력 화면 전용). 조회 규칙(rec: hET 이하 최대 행, asd: (hET, f'c) 정확 일치, 보간 금지, 내진 cap은 대상 family만)은 `backend/engine/anchor.py`에 두고 **API 계층이 `anchor_capacity_kN`을 채운다 — 엔진은 kN 값만 사용**(판정 로직 불변). v0.9.0~0.9.2에서는 기본 매입 22 mm로 화면 기본 허용내력이 0.3 kN/개였고, v0.9.3에서 27 mm로 확정되어 기본 경로 anchorHeight가 v0.8.0과 같다(`docs/anchor_product_db_changes.md`). `anchor_seismic_cap_eligible`(0/1)이 응답 intermediate에 실린다.
- SQLite schema 9: `anchor_product`(메타, `seq` 시드 순서) + `anchor_load_row` 테이블, metadata `anchor_seismic_shear_cap_N`·`_note`. 구 DB(schema 8 이하)는 seed 경로가 있으면 이관, 없으면 명시적 오류(롤백). ADR-002.
- SQLite schema 10(v0.9.3): metadata `anchor_seismic_shear_cap_families`(JSON 배열 문자열). schema 9 DB는 seed 경로가 있으면 이관(note도 갱신), 없으면 명시적 오류(롤백).
- SQLite schema 11(item 182, 2026-11-26): 수치 변경 없음. 앵커 카탈로그 출력 문자열(`hilti_x_c.approvals`, `simpson_pdpa.concrete_condition`)에서 내부 검토 문구를 뺐다. schema 10 이하 DB는 두 필드가 구버전 문자열과 정확히 같을 때만 seed 값으로 갱신(`_migrate_anchor_schema_11`, 로컬 편집 수치·문자열 보존). 갱신 대상이 있는데 seed 경로가 없으면 명시적 오류(롤백).
- DB 조회는 **그룹+단면명 키** 사용(엑셀 VLOOKUP 인덱스 의존 제거). 미스 시 **명시적 예외**(silent #N/A 금지).

## 7. 검증 규칙 (필수)
- `tests/golden/cases.json` 의 expected 와 엔진 출력을 **상대오차 ≤ 0.1%** 로 대조하는 회귀테스트를 포함한다.
- 골든값은 2026-10 1차 심사의견 반영 엔진 기준으로 재산정되었다(종전 엑셀 기준값은 `expected_legacy`에 보존).
- 단면값 변동(신규 단면성능의 T.silent 등) 케이스를 추가할 때는 골든값을 재산정한다.
- 모든 계산 단계의 중간값을 반환하여(계산서·디버깅) 셀 단위 대조가 가능해야 한다.

## 8. 기존 엑셀 로직 개선 항목 (승인 기반 반영)
- FIX-01 지진중량 후면보드 포함: **현재 엑셀에 이미 반영됨**(`SUM(G13:M13)`). 엔진도 전 레이어 합산.
- FIX-02 합성률 η 분모 비일관 → 완전합성 필요전단력 정의를 단일 규칙으로 통일(승인 후).
- FIX-03 중립축 IF 분기(`OR(C5,C6)→1`) → 시공방식 무관 적층높이 누계 적용.
- FIX-04 SCREWBOLT `#REF!` → 볼트강도식 재바인딩/재정식화.
- FIX-05 빈 레이어 `----` 제거 → 가변 레이어 모델.
- **결과(판정)에 영향하는 변경은 사용자 승인 후 반영한다. 무단 변경 금지.**

## 9. 출처 표기 의무 (Open Issues)
KDS/AISC 인용 시 기준명+조항번호를 코드 주석·계산서에 명시한다. 미확정 항목의 "확인 필요" 표기는 코드 주석·내부 문서(PRD·docs·DevVault)에만 쓰고, **산출 문서(계산서·요약페이지 PDF·인쇄)에는 쓰지 않는다**(§11).
- OI-01 부분합성 √η (AISC 360 / KDS 41 30 30 — 확인 필요)
- OI-02 지진력 Sds 2.5·Fp (KDS 41 17 00 — 확인 필요). Fp = 0.4·ap·SDS·Ip·Wp·(1+2z/h)/Rp, ap 1.0·Rp 2.5, 계수 상·하한 0.3·1.6(2차 심사의견 D-2). 설치높이비 z/h는 선택 입력(기본 1.0 → 계수 0.48, 종전과 같음). 모멘트·피스 인장 경로는 `_fp_coefficient`만 경유한다. 18장 식·조항 번호, ap·Rp 표 번호 확인 필요
- 동적 포트(2차 심사의견 E-3): Electron main이 OS 할당 빈 포트로 백엔드를 띄우고 preload `getApiBaseUrl`로 렌더러에 전달한다. 백엔드는 `KCC_BOARD_PARENT_PID` 감시로 부모 소멸 시 종료한다. 고정 포트 8000은 브라우저 개발 모드 기본값으로만 남는다
- OI-08 박판 유효폭 (KDS 41 30 30 — 반영 여부 확인 필요)
- OI-11 CH 끼움 보드 연결 모델: A안(피스 300 mm/피치당 4개 체결 상당 + 피스 인장 검토 제외, R 0.66) 채택. γ안(비합성, R 0.82) 보류. 12.5T형 시편 없음 — 확인 필요
- OI-12 I-STUD M* 0.890(시험 최대모멘트 1.690 대비 급감): 시험 M–δ 곡선 대조 전 값 유지. 민감도 `backend/tools/kl_sensitivity.py`(75-08 부분합성 +50 mm) — 확인 필요

## 10. 코드 스타일 / 금지사항
- 한국어 주석 허용(기술용어·변수명 영문). 응답·문서는 보고서체(~이다/~임).
- 파일 단위 작성, 변경 전/후 및 테스트 방법 명시. 50줄 이하 단순수정만 인라인.
- 기존 아키텍처 패턴을 사전 파악하고, 불명확하면 질문한다. **무단 아키텍처 변경 금지.**
- 하드코딩 금지(상수는 설정 분리). silent 실패 금지(예외 명시).
- 작업 전 단계별 계획 제시 후 진행.

## 11. 산출 문서 문구 규칙 (소유자 상시 지시, APP_DEV item 182 · 2026-11-26)
- 산출 문서(상세 계산서·요약페이지 PDF·인쇄 등 프로그램이 만드는 문서)에 「확인 필요」「확인이 필요」「근거 없음」「미검증」「검증하지 않음」「초안」「보류」「확정 필요」「검토 필요」「추후 확인」「별도 확인」「확인하시기 바랍니다」「주의」「WARN」류 문구를 쓰지 않는다. 시드 출력 필드(`anchor_product.json`의 `approvals`·`concrete_condition`·`source` 등)도 같다.
- 판정은 계산값 기준이다. 행은 O.K / N.G, 검토의견·종합은 적합 / 부적합 둘만 쓴다. 엔진의 보류·WARN 성격 판정도 계산값 비 ≤ 1.0 이면 O.K, 초과면 N.G로 적는다.
- 일부 검토를 계산하지 않은 행은 O.K만 적지 않고 계산한 범위를 붙인다(예: 'O.K (휨·전단)', '(…검토 생략)'). 계산값이 전혀 없는 '판정 불가' 행은 산출 문서에서 빼고 화면 메시지로만 알린다.
- 판정 로직·출력 차단·계산 한계는 바꾸지 않는다. 안내 사유(원문 미확보·국내 적용 타당성 등)는 입력·결과 화면 메시지로 옮긴다. KDS 조항번호 인용은 그대로 둔다.
- 화면 경고 검출식(유보 문구 검출)은 `renderer/src/lib/report-wording.ts`(`reportForbiddenPatternSource`, 영문 대소문자 무관)이다. 한국어 조사·어미 변형(확인이/확인을/검토가 필요합니다, 요망·요청·바람), 경고·잠정·추후·미확인·미확정, 영문 WARN·CAUTION·DRAFT·TBD·TBC·PENDING·PRELIMINARY·UNVERIFIED·TO BE CONFIRMED·REVIEW REQUIRED 등을 포함한다. 확인·검토 요청 어미(확인해 주시기 바랍니다, 검토해 주십시오, Please verify, verify before use)도 포함한다. 화면 경고는 과탐이 무해하므로 넓게, 낱말이 아니라 형태로 잡는다: '…주의' 합성어 전부("취급주의", "폭발주의"), '확인|검토|검증|확정' 뒤 8자 안의 '필요·요망·요청·바람'("확인할 필요가 있음"), '미'+'확인|검토|검증|확정|승인'("성능미검증")과 공백 변형을 경고한다. 예외는 앞 두 글자 고유 어휘 목록('건축주의' = 건축주+의, '민주주의' 등 '…주의(ism)')과 "기초안"뿐이며, 영문 단어는 앞 글자가 영문이 아닐 때만 잡는다("DEPENDING" 제외). 검사는 NFKC·폭 없는 문자 제거·공백/줄바꿈 정규화 후 원문형과 공백 제거형으로 한다(`findForbiddenWording`).
- 사용자 자유입력·식별 필드(허용내력 출처·제품명·자재명·앵커 source·approvals·concrete_condition 등 입력·로컬 자재 DB 값)는 유보 문구가 있어도 산출 문서에서 지우거나 바꾸지 않고 원문 그대로 인쇄한다(소유자 결정 2026-11-26, Curtainwall item 177 공통 방식). 대신 PDF 출력 전 결과 화면에 「유보 문구가 있는 필드」 목록을 경고로 보이고(`findReservationFields`·`reservationWarningTitle`, `renderer/src/lib/report-reservation.ts`), 계산서·요약페이지 PDF 저장 직전에 해당 문서에 인쇄되는 항목으로 확인 창을 띄우고, 거절하면 저장하지 않는다(`runGuardedReportOutput`, `page.tsx`). 목록은 원본 필드 경로별로 따로 세고(출처·승인 분리), 문서 종류별 인쇄용 DOM 텍스트에 원문이 실제로 있는 필드만 넣는다(비내진 문서의 앵커 출처 등 제외). 레이어 이름 같은 파생 표기는 원본 보드 종류 항목에 합친다. 인쇄용 문서 DOM은 앱 확인 절차를 통과해 `data-print-kind`가 설정됐을 때만 인쇄되고, 브라우저 인쇄 명령을 직접 쓰면 저장 버튼 안내만 인쇄된다(`globals.css`). 입력 화면은 허용내력 출처 필드 옆에 같은 경고를 보인다(`input-workspace.tsx`). 대체 표기("등록명 n")·문서 범례·인쇄 필터는 쓰지 않는다.
- 피스 인장: 피스 체결층은 실제 보드 구성으로 판별한다(전면 보드 = 피스 체결, 후면 보드는 CH-STUD만 끼움). 체결층이 없으면(CH 끼움 보드만) 'O.K (피스 인장 검토 생략)', CH 일부 체결이면 'O.K (전면 피스 체결층)'으로 적는다(`screwTensionScope`). 하중 0으로 엔진 지배 피치가 0이어도 체결층이 있으면 생략으로 적지 않는다. 엔진 판정은 그대로다.
- 엔진 입력 조건 안내(notices: 중립축 위치·표준 외 피스 간격)는 사실과 계산 범위만 쓴다. 적용 판단 안내는 결과 화면(`result-panel.tsx` screenGuidance)에만 둔다.
- 프로그램이 만든 문구(엔진·시드·고정 문자열)는 원천에서 사실 서술로 쓴다. 검사는 화면 경고 검출식과 독립된 검색식(`renderer/scripts/report-wording-check.mjs`의 `PROGRAM_TEXT_PATTERN`)으로, 렌더링 텍스트에서 사용자 입력 원문을 뺀 나머지가 0곳이어야 한다. 프로그램 문구만 있는 구성은 화면 경고 목록도 비어야 한다(시험 고정).
- 구조안전확인서 HWPX(item 295)도 산출 문서다. 프로그램 문구는 위 규칙을 따르고, 결과 행은 O.K 행만 넣는다(N.G 행이 있으면 발급하지 않음). 공사명·위치·구조형식·러너·서명 정보 같은 사용자 자유입력은 원문 그대로 넣고, 「HWPX 저장」 직전에 유보 문구가 있는 필드 목록으로 확인 창을 띄운다(`certificateReservationFields`, `renderer/src/lib/certificate.ts`). 거절하면 저장하지 않는다. 확인서 문구 회귀는 `tests/test_api_certificate.py`(금지 문구 0곳)가 맡는다.
- 산출 문서에서 뺀 확인 필요 사항은 DevVault `projects/KCC_board/unverified.md`에 기록한다.
- 회귀 시험: `tests/test_report_wording.py`(API 출력 문자열·계산서 소스·표준 예제와 분기 예제의 실제 렌더링 텍스트, 사용자 입력 반례의 원문 인쇄·화면 경고 표시, `renderer/scripts/report-wording-check.mjs`). 렌더링 시험은 `renderer/node_modules`가 없으면 실패한다(의도적 생략만 `KCC_ALLOW_SKIP_RENDER=1`).
