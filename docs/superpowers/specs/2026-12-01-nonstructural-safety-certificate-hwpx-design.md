# 비구조요소 구조안전확인서(HWPX) 내보내기 — 설계 (item 295)

- 작성: 2026-12-01, 기준 main 6692d8f(v0.9.4)
- 상태: 설계안. 「소유자 결정 필요」(§9) 답을 받은 뒤 확정한다. 코드 변경 없음.
- 근거 렌더: `handoff/item295/render/양식_비구조요소_구조안전확인서-01.png`(ieumoffice 0.13.3, scale 2), 시험 렌더 `handoff/item295/spike/render/spike_rows9-01.png`

## 1. 목적

KCC_board 검토 결과(스터드 규격·간격·허용높이·러너 고정못 간격)를 사무소 양식 「비구조요소 구조안전확인서」 HWPX 한 장으로 내보낸다. 사람이 한글에서 옮겨 적는 일을 없애고, 옮겨 적기 오류를 막는다.

| 구분 | 내용 |
|---|---|
| 목표 | 여러 검토 결과(행)를 모아 양식과 같은 모양의 HWPX 를 만든다. Windows 배포본(Electron + PyInstaller 백엔드)에서 외부 프로그램 없이 동작한다 |
| 비목표 | 계산·판정 로직 변경. 계산서·요약 PDF 변경. HWP(바이너리) 출력. 한글 COM 자동화 |
| 실패로 보는 것 | 양식 견본 값(견본 공사 정보, 서명 정보 등)이 결과 파일에 남음. 산출 문서 금지 문구가 들어감. N.G 결과가 「안전성 확보」 문장과 함께 나감. 화면 값과 확인서 값이 다름 |

## 2. 양식 판독 (렌더 PNG·section0.xml 근거)

A4 세로 1쪽. 본문 표 6개(ieumoffice `list_tables` 번호). 모든 표는 글자처럼 취급(`treatAsChar="1"`)되어 문단 흐름을 따른다.

| 위치 | 내용 | 구조 |
|---|---|---|
| 제목 | 「비구조요소 구조안전확인서 (1차)」 | 표1(1×1, 회색 상자). 글 조각 1개 `charPrIDRef=11` |
| 1절 | 「1. 검토대상 : 석고보드 건식벽체」 | 본문 문단(고정 글) |
| 2절 건축물 개요 | 공사명 / 위치 / 구조형식 / 중요도분류 | 표2(4×2). 값 칸 견본: 공사명 / 주소 / 구조형식 / 중요도 (1) (견본 글은 저장소에 적지 않음) |
| 3절 설계개요(KDS 41 17 00) | 고정하중 「석고보드 자중」, 활하중 「수평하중 (0.25 kN/㎡)」, 지진하중 6칸 | 표3(4×7). 지진하중 머리: 지역계수(S)「(지진구역계수 : 0.11, 재현주기2400년 환산)」, 지반분류, 비구조요소의 중요도계수(Ip), 증폭계수(ap), 반응수정계수(Rp), 초과강도계수(Ωp). 값: 0.176 / S2 / 1.5 / 1.0 / 2.5 / 2.0 |
| 4절 구조 검토 결과 | 수식 + 「여기서」 3줄 + 결과표 + 맺음 문장 | 표4(1×1 상자, 높이 고정 24493 HWPUNIT) 안에 수식 6개와 표5(6×5)가 들어 있음 |
| 4절 수식 | `F_p = {0.4a_p S_DS W_P} over {R_p / I_p } left(1+2 z overh right) = 0.340 kN`, `LE F_p = 1.6S_DS I_P W_p`, `GE F_p = 0.3S_DS I_P W_p`, `W _{p}`, `F_a = 1.4`, `S_DS = 0.4` | `hp:equation` 의 `hp:script`. 한글 수식 문법. 값이 든 것은 Fp·Fa·SDS 3개 |
| 4절 결과표 열 | STUD / 간격 / 높이 / 러너 / 러너고정못 간격 (25mm 이상 매입) | 표5 머리 1행 + 견본 5행. 행 높이 1565, 머리 회색. 모든 칸 `paraPrIDRef=20`(가운데) |
| 4절 견본 행 | 75S45-08·450·6450·77x40x0.8·300 / 75S45-08·450·3400·77x40x0.8·600 / 75CHS-08·600·6500·77x(25/45)x0.8·300 / 75CHS-08·600·3500·77x(25/45)x0.8·600 / MP-100·450·4500·102x40x0.8(타공)·600 | 「러너 뒤 숫자 열」 = 러너고정못 간격(mm) |
| 맺음 문장 | 「상기 내용과 같이 KDS 41 17 00의 비구조요소 내진설계에 따른 지진하중을 산정하여 구조 검토 시 구조적 안전성은 확보된 것으로 확인됨.」 | 표4 안 마지막 문단 |
| 서명란 | 로고(사무소 그림 `BinData/image1.PNG`) / 「사무소 주소 2줄 / 전화」 / 「직함 / 성명 (인)」 (견본 글은 저장소에 적지 않음) | 표6(1×3) |
| 부속 파일 | `Preview/PrvText.txt`(견본 글 전체), `Preview/PrvImage.png`(견본 미리보기), `content.hpf` 메타(creator·날짜) | 채운 뒤 견본 글이 남지 않게 다시 써야 함 |

판독 결과 특이 사항
- 양식 Fp 「0.340 kN」은 행이 5개인데 값이 1개다. Fp 는 Wp(행마다 다른 높이·간격·보드)에 따라 바뀐다. 어느 행 값인지 양식에서 알 수 없다(§9 Q6).
- 양식 SDS 「0.4」는 엔진 식으로 0.176 × 2.5 × 1.4 × 2/3 = 0.4107 이다. 양식은 반올림 표기로 보인다(불확실, §9 Q13).
- 양식 S 0.176 = 0.11 × 2.0 × 0.8 이다. KDS 41 17 00:2022 3.2(1) 의 「지진구역계수 × 위험도계수 2.0 의 80%」 하한값과 같다.
- 양식에는 판정(O.K/N.G) 열이 없다. 맺음 문장이 모든 행 적합을 전제한다.
- 시험(사본 `spike/spike_rows9.hwpx`): 표5에 3행을 더하면 표4 상자 높이가 고정이라 9행이 잘리고 맺음 문장이 서명란과 겹친다. 새 행은 왼쪽 정렬로 들어간다. 행 추가는 상자·표 높이를 함께 다시 계산해야 한다.

## 3. 대응표 — KCC_board 값 → 양식 칸

| 양식 칸 | 출처(코드) | 기준 | 비고 |
|---|---|---|---|
| 활하중 0.25 kN/㎡ | 입력 `liveLoadKnM2` `renderer/src/app/page.tsx:109`(기본 0.25 `:179`), 엔진 기본 `DEFAULT_LIVE_LOAD_KN_M2` `backend/engine/constants.py:8`, API `live_load_kN_m2` `backend/api/schemas.py:148` | KDS 41 12 00:2022 3.7.2(1) 내벽 횡하중(높이 1.8 m 이상 내벽 0.25 kN/m² 이상) | 행마다 같아야 함(§9 Q7) |
| 지역계수 S | 입력 `seismicS` `page.tsx:132`(기본 0.22 `:197`), `SeismicPayload.S` `schemas.py:120` | KDS 41 17 00:2022 3.2(1) 유효지반가속도 S | 엔진 입력값 그대로 |
| 지진구역계수 0.11·재현주기 2400년 | KCC_board 에 없음 | KDS 41 17 00:2022 3.1(1)(KDS 17 10 00 표 4.2-1·4.2-2), 3.2(1) 위험도계수 2.0 | 새 입력(§9 Q10) |
| 지반분류 S2 | 입력 `seismicSiteClass` `page.tsx:133`, `SeismicPayload.site_class` `schemas.py:122` | KDS 41 17 00:2022 4.2.3(1) 표 4.2-1 | S5 110%(4.2.2(3)) 적용 시 표기 「S5」 유지, Fa 에 반영 |
| Ip 1.5 | 입력 `seismicIp` `page.tsx:135`(기본 1.5 `:200`), `SeismicPayload.Ip` `schemas.py:121` | KDS 41 17 00:2022 18.1.2(1)①(피난경로 칸막이벽 1.5, 그 밖 1.0) | |
| ap 1.0 | `SEISMIC_AP` `constants.py:65`, 결과 `intermediate.seismic_ap` `calculator.py:1333` | KDS 41 17 00:2022 표 18.3-1 「내부 비구조벽체 및 칸막이벽 — 그밖의 벽과 칸막이」 증폭계수 1 | 상수(입력 없음) |
| Rp 2.5 | `SEISMIC_RP` `constants.py:66`, `intermediate.seismic_rp` | 같은 표 18.3-1 반응수정계수 2.5 | 상수 |
| Ωp 2.0 | `ANCHOR_SEISMIC_OVERSTRENGTH_FACTOR` `constants.py:73`, `intermediate.anchor_seismic_overstrength_factor` | 같은 표 18.3-1 초과강도계수 2. 적용 범위 18.2.1.1 끝 문단·18.5(콘크리트 정착 앵커) | 코드 주석은 ASCE 7-16 Table 13.5-1 만 적음 → KDS 조항 보강은 별도 항목 |
| Fp 식·상하한 | `_seismic_moment_kNm` `calculator.py:1280-1290`, `_fp_coefficient` `:1305-1321`, `intermediate.Fp_kN` `:412` | KDS 41 17 00:2022 18.2.1.1(1) 식 (18.2-1)·(18.2-2)·(18.2-3) | 값은 §9 Q6 |
| Fa 1.4 | `calculate_fa` `backend/engine/seismic.py:17-46`(표 `:7-13`), `intermediate.Fa` `calculator.py:410` | KDS 41 17 00:2022 4.2.3(1) 표 4.2-1(중간값 직선보간) | |
| SDS 0.4 | `sds = S × 2.5 × 2/3 × Fa` `calculator.py:1286`, `intermediate.Sds` `:411` | KDS 41 17 00:2022 4.2.2(1) 식 (4.2-4) | 자릿수 §9 Q13 |
| Wp | `intermediate.seismic_weight_kN` `calculator.py:409` | 18.2.1.1(1) | 양식은 기호만 표기 |
| STUD | 입력 `studSpec` `page.tsx:108`, 스터드 DB 이름 `data/seed/stud_section.json` | — | 표기 §9 Q11 |
| 간격 | 입력 `spacingMm` `page.tsx:112`, `spacing_mm` | — | mm 정수 |
| 높이 | `governingHeight` `renderer/src/lib/height-review.ts:5-7`(내진 `anchor_max_height_mm`), 높이 검토 모드는 `spanMm` | — | §9 Q17 |
| 러너 | KCC_board 에 없음 | — | 새 입력(§9 Q12) |
| 러너고정못 간격 | 입력 `anchorSpacingMm` `page.tsx:124`(기본 450), `anchor_spacing_mm` | 머리 글 「25mm 이상 매입」은 양식 고정 글 | 고정못 제품의 매입깊이(`anchorEmbedmentMm`)가 25 mm 미만이면 발급 차단(§9 Q14) |
| 고정하중 「석고보드 자중」, 1절 「석고보드 건식벽체」 | 양식 고정 글 | — | |

## 4. 양식에 있으나 KCC_board 에 없는 값

| 값 | 입력 방법(제안) | 저장 |
|---|---|---|
| 공사명·위치·구조형식 | 확인서 패널의 글 입력칸(자유 입력, 원문 인쇄) | 확인서 프로젝트 파일(§9 Q4) |
| 중요도분류 | 선택: 중요도(특)·(1)·(2)·(3) (KDS 41 17 00:2022 표 2.2-1) | 같음 |
| 차수 | 정수 입력, 기본 1 | 같음(§9 Q8) |
| 지진구역계수 Z | 숫자 입력, 기본 0.11 | 같음(§9 Q10) |
| 러너 규격 | 행 추가 시 입력 | 행 데이터 |
| 사무소 주소 2줄·전화·직함·성명·로고 | 설정 화면 → 사용자 데이터 폴더 `certificate_settings.json` | 사용자 PC 설정. 저장소·설치본에 넣지 않음(§9 Q2·Q3) |

## 5. 접근 방법

| 안 | 방법 | 장점 | 단점 | 판단 |
|---|---|---|---|---|
| A | 자리표시 양식(HWPX)을 앱에 동봉하고, 백엔드 Python(표준 라이브러리 `zipfile`·`xml`)이 `section0.xml` 자리표시를 채우고 결과표 행을 복제한다 | Windows 배포본에서 외부 프로그램 없이 동작. 원본 서식·병합·그림 유지. 바꾼 부분만 다시 씀 | 행 수 변경 시 높이 계산을 직접 구현 | **권장** |
| B | 앱은 키 JSON 만 내보내고 DY_Office(맥미니 ieumoffice `hwp apply`)가 채운다(08 보이음부 방식) | DY_Office 규칙·검사 재사용 | 사용자 PC(Windows)에서 단독 발급 불가. ieumoffice 는 파일 전체를 다시 쓰고 미리보기를 비움(DY_Office issues #2). hwp 규칙(묶음 A) 미정 | 기각(키 이름만 DY_Office 규칙 K1·K5·K8 을 따름) |
| C | 빈 문서에서 새로 생성(`ieumoffice create --type hwpx`, 라이브러리) | 양식 파일 불필요 | 양식 모양 재현 불가 | 기각 |

ieumoffice 는 개발용 검증에만 쓴다: `render`(PNG 대조)와 `hwp apply --dry-run` 의 `check_layout`(칸 넘침 검사). 사용자 배포본은 ieumoffice 에 기대지 않는다.

## 6. 설계 (A안)

### 6.1 자리표시 양식
- 만드는 도구: `backend/tools/make_certificate_template.py`. 입력은 원본 사본 경로(인자). 원본은 저장소에 넣지 않는다.
- 설정 `backend/certificate/template_spec.json`: 칸마다 `{table, row, col, expect, key}`. 현재 글이 `expect` 와 다르면 멈춘다(DY_Office `make_template.py` 방식).
- 본문 글 자리표시는 `{{key}}`. 수식 `hp:script` 안은 중괄호가 수식 문법이므로 `@@key@@` 를 쓴다.
- 결과표는 견본 5행 중 1행만 남기고 그 행 칸에 `{{row.stud}}` 등 행 자리표시를 넣는다(행 원형).
- 서명란 글 3칸·로고 그림은 자리표시(`{{office_address_1}}`, `{{office_address_2}}`, `{{office_phone}}`, `{{engineer_title}}`, `{{engineer_name}}`)로 바꾸고 견본 그림은 1×1 투명 PNG 로 바꾼다(§9 Q2·Q3).
- `Preview/PrvText.txt` 는 비우고, `PrvImage.png` 는 투명 그림으로 바꾸고, `content.hpf` 의 creator·lastsaveby·날짜를 비운다.
- 결과 파일 `data/templates/nonstructural_safety_certificate.hwpx` 를 커밋한다(견본 값 없음 시험으로 보증, §9 Q18).

### 6.2 키 (DY_Office splice-report-keys K1·K5·K8 준용: snake_case, 단위 접미사, 단위 글자는 양식 글)

| 키 | 칸 | 서식 |
|---|---|---|
| `round_no` | 제목 「(n차)」의 n | 정수 |
| `project_name`, `project_location`, `structure_type` | 표2 값 칸 | 원문 |
| `importance_class` | 표2 「중요도 (…)」 괄호 안 | 특·1·2·3 |
| `live_load_kn_m2` | 표3 「수평하중 ({{live_load_kn_m2}} kN/㎡)」 | 소수 2자리 |
| `seismic_zone_factor` | 표3 「(지진구역계수 : {{…}},」 | 소수 2자리 |
| `seismic_s`, `site_class`, `ip`, `ap`, `rp`, `omega_p` | 표3 값 행 | S 소수 3자리, 계수 소수 1자리 |
| `fp_kn`, `fa`, `sds` | 수식 script `@@…@@` | Fp 소수 3자리, Fa 소수 2자리(끝 0 제거), SDS §9 Q13 |
| `row.stud`, `row.spacing_mm`, `row.height_mm`, `row.runner`, `row.anchor_spacing_mm` | 표5 행 원형 | mm 정수 |
| 서명 5키 | 표6 | 원문 |

### 6.3 채우기 (`backend/certificate/hwpx_fill.py`)
- `fill_certificate(template: bytes, doc: CertificateDocument) -> bytes`.
- 순서: ① 값 XML 이스케이프 ② 행 원형 `hp:tr` 를 행 수만큼 복제하고 `rowAddr`·`rowCnt` 를 고침 ③ 표5 높이 = 머리 높이 + 행 높이 × n, 표4 상자 높이 = 원래 높이 + 1565 × (n − 5) ④ 자리표시 치환 ⑤ 남은 `{{`·`@@` 0개 검사(있으면 예외) ⑥ `PrvText.txt` 를 채운 글로 다시 씀 ⑦ `mimetype` 을 첫 항목·무압축으로 zip.
- 행 수 상한 `CERTIFICATE_MAX_ROWS`(설정값). 1쪽 안 상한은 렌더 시험으로 정한다(추정 7행, 불확실). 넘으면 §9 Q9 결정대로 처리한다.

### 6.4 발급 조건(백엔드 검사, 화면 메시지)
- 행마다 백엔드가 저장된 입력으로 다시 계산한다(`calculate_wall_check`). 화면 결과 사본을 믿지 않는다.
- 차단: 설계구분 비내진 행, 판정 N.G 행(§9 Q5), 공통 조건 불일치(§9 Q7), 행 0개, 행 수 상한 초과, 필수 입력(공사명·위치·구조형식·중요도·서명 설정) 빈칸.
- 사용자 자유입력(공사명·위치·구조형식·러너·서명 정보)은 CODEX.md §11 대로 원문 인쇄한다. 유보 문구가 있으면 내보내기 직전 확인 창을 띄운다(`findReservationFields` 방식).
- 프로그램 고정 글(양식 글·맺음 문장)은 금지 문구 0곳이어야 한다(시험).

### 6.5 화면
- 결과 영역 PDF 버튼 옆(`page.tsx:846-880`)에 「확인서 목록에 추가」 버튼. 현재 입력·계산 모드·러너 규격을 행으로 저장.
- 새 패널 「구조안전확인서」: 건축물 개요 입력, 차수, Z, 행 목록(순서 바꾸기·삭제·N.G 표시), 「HWPX 저장」 버튼, 「서명 설정」 버튼.
- Electron IPC: `save-certificate-hwpx`(저장 대화상자, 받은 바이트 쓰기), `load/save-certificate-settings`, (Q4 A안이면) `save/open-certificate-project`.

## 7. 제약
- 결과·판정 계산 변경 없음. 골든값 변경 없음.
- Windows 배포본: `renderer/package.json` `build.extraResources` 에 `../data/templates` → `data/templates` 추가. 백엔드는 환경변수 `KCC_BOARD_TEMPLATE_DIR`(main.cjs 가 `KCC_BOARD_SEED_DIR` 옆에 설정, `main.cjs:157`)로 찾는다. 없으면 명시적 오류.
- 새 Python 의존 없음(표준 라이브러리만). PyInstaller 번들 그대로.
- 한글(한컴오피스)에서 연 모양은 사람이 Windows 호스트에서 확인한다(맥미니에 한글 없음).

## 8. 시험
| 시험 | 내용 |
|---|---|
| 양식 무견본 | 자리표시 양식의 모든 XML·부속 파일에 견본 글(견본 행·계산값 75S45-08 등) 0곳. 공사 정보·서명 칸은 자리표시만 담음 |
| 복원 | 양식 견본 값으로 채운 결과의 본문 글이 원본 `hwp read` 글과 같음(08T 방식) |
| 렌더 대조 | 복원본과 원본의 ieumoffice 렌더 화소 비교. 3행·5행·7행·상한 행 렌더에 `check_layout` 넘침 0 |
| 금지 문구 | 채운 HWPX 글을 `renderer/scripts/report-wording-check.mjs` `PROGRAM_TEXT_PATTERN` 으로 검사, 사용자 입력 제외 0곳 |
| N.G·비내진·불일치 | 발급 거부, 오류 코드·메시지 확인 |
| 행 수 | 1·5·상한 행 정상, 상한+1 거부 |

## 9. 소유자 결정 필요
`handoff/item295/owner_questions.md` 와 계획 문서 「소유자 결정 필요」 표가 같다. 결정 전에는 각 질문의 권장안을 가정하여 계획을 썼다.
