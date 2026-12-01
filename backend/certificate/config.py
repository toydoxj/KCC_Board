"""구조안전확인서 설정값 (item 295). 하드코딩 금지 — 값은 여기서만 정한다."""

from pathlib import Path

# 동봉 양식 파일 이름(data/templates/ 아래). 배포본은 환경변수 KCC_BOARD_TEMPLATE_DIR 로 폴더를 받는다
TEMPLATE_FILE_NAME = "nonstructural_safety_certificate.hwpx"
TEMPLATE_DIR_ENV = "KCC_BOARD_TEMPLATE_DIR"
DEFAULT_TEMPLATE_DIR = Path(__file__).resolve().parents[2] / "data" / "templates"

# 양식 표 식별자(section0.xml hp:tbl id) — 양식 판독(스펙 §2)
BOX_TABLE_ID = "1777125679"  # 4절 상자(1×1)
RESULT_TABLE_ID = "1103556814"  # 4절 결과표(상자 안)
SIGNATURE_TABLE_ID = "1777125699"  # 서명란

# 결과표 행 높이(HWPUNIT). 견본 행 높이와 같다
RESULT_ROW_HEIGHT_HWPUNIT = 1565
# 줄 높이에서 기준선 위치 비율(양식 lineseg: baseline = 0.85 × vertsize)
LINESEG_BASELINE_RATIO = 0.85
# 1쪽 안에 들어가는 결과표 행 수 상한(2026-12-01 ieumoffice 렌더 시험: 7행 1쪽, 8행이면 서명란이 2쪽으로 넘어감)
CERTIFICATE_MAX_ROWS = 7

# 「러너고정못 간격 (25mm 이상 매입)」 머리 글의 매입깊이 기준(mm)
MIN_ANCHOR_EMBEDMENT_MM = 25.0
# 지진구역계수 기본값(지진구역 I, KDS 17 10 00 표 4.2-2 — KDS 41 17 00:2022 3.1(1) 인용)
DEFAULT_SEISMIC_ZONE_FACTOR = 0.11

# 값 서식 자릿수
DIGITS_SEISMIC_S = 3
DIGITS_SDS = 3
DIGITS_FA_MAX = 2
DIGITS_FP_KN = 3
DIGITS_FACTOR = 1
DIGITS_LIVE_LOAD = 2
DIGITS_ZONE_FACTOR = 2

# 자유입력 글자 수 상한. 칸 한 줄을 넘으면 칸이 늘어 1쪽 배치(서명란 위치)가 깨진다.
# 2026-12-01 ieumoffice check_layout 측정(가장 넓은 글자 '가'·'W' 기준 한 줄 최대: 개요 77, 러너 16, 주소·전화 45,
# 직함 15, 성명 18)의 약 80%. 한글 글꼴 차이 여유. 화면(renderer/src/lib/certificate.ts)·IPC(certificate-ipc.cjs)와 같은 값
CERTIFICATE_TEXT_MAX_LENGTH = {
  "project_name": 60,
  "project_location": 60,
  "structure_type": 60,
  "runner": 13,
  "office_address_1": 36,
  "office_address_2": 36,
  "office_phone": 36,
  "engineer_title": 12,
  "engineer_name": 14,
}

# 로고 PNG 상한(바이트·한 변 픽셀). 서명란 로고 칸에 넣는 그림이며, 큰 파일이 문서·메모리를 키우지 않게 막는다
LOGO_MAX_BYTES = 2 * 1024 * 1024
LOGO_MAX_SIDE_PX = 4000

# 앱 서명 설정 파일 경로 환경변수(Electron main 이 사용자 데이터 폴더 certificate_settings.json 경로를 넘김).
# 발급 API 는 서명을 요청 본문이 아니라 이 파일에서만 읽는다(Codex 2차 검수). 없으면 발급하지 않는다
SIGNATURE_SETTINGS_ENV = "KCC_BOARD_CERTIFICATE_SETTINGS"
SIGNATURE_SETTINGS_MAX_BYTES = 64 * 1024

# 발급 호출자 확인(Codex 3차 검수). Electron main 이 실행마다 만든 비밀값을 백엔드 env 로 넘기고,
# 발급 요청 헤더에 같은 값을 넣는다. 일반 계산 API 는 이 값을 쓰지 않는다
CERTIFICATE_TOKEN_ENV = "KCC_BOARD_CERTIFICATE_TOKEN"
CERTIFICATE_TOKEN_HEADER = "X-KCC-Certificate-Token"
# 비밀값 최소 글자 수(main 은 32바이트 난수의 16진수 64자를 씀)
CERTIFICATE_TOKEN_MIN_LENGTH = 32
# 확인서 차수·지진구역계수 상한(API·IPC·화면 공통, Codex 3차 검수)
CERTIFICATE_ROUND_NO_MAX = 999
CERTIFICATE_SEISMIC_ZONE_FACTOR_MAX = 1.0
# 지진구역계수는 확인서에 소수 DIGITS_ZONE_FACTOR(2)자리로 인쇄하므로 0.01 단위 0.01~1.00 만 받는다(Codex 4차 검수)
CERTIFICATE_SEISMIC_ZONE_FACTOR_MIN = 0.01
