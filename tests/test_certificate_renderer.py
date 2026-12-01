"""구조안전확인서 화면 로직 시험 (item 295, Task 6).

renderer/scripts/certificate-check.mjs 로 lib/certificate.ts 를 실행해 기대값과 대조한다.
화면이 만든 요청 본문을 실제 API 에 보내 백엔드 스키마와 맞는지도 본다. renderer/node_modules 가 없으면 실패한다.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any


from backend.certificate.config import CERTIFICATE_MAX_ROWS, DEFAULT_SEISMIC_ZONE_FACTOR
from tests.certificate_fixtures import FIXTURES, ROOT, base_check_payload

SCRIPT = ROOT / "renderer/scripts/certificate-check.mjs"


def _run() -> dict[str, Any]:
  node = shutil.which("node")
  if node is None or not (ROOT / "renderer/node_modules/typescript").is_dir():
    raise AssertionError("node 또는 renderer/node_modules 없음 — `cd renderer; npm ci` 후 다시 실행할 것")
  completed = subprocess.run(
    [node, str(SCRIPT), str(FIXTURES / "base_check_payload.json")],
    capture_output=True,
    check=True,
    encoding="utf-8",
    cwd=ROOT / "renderer",
  )
  return json.loads(completed.stdout)


OUT = _run()


def test_common_condition_mismatch() -> None:
  assert OUT["sameCondition"] == []
  assert OUT["ipDiffers"] == ["Ip"]
  assert OUT["zOverHOnly"] == []
  assert OUT["liveLoadDiffers"] == ["live_load_kN_m2"]


def test_reservation_fields_and_signature() -> None:
  assert OUT["reservation"] == [{"label": "공사명", "value": "시험 공사 확인 필요"}]
  assert OUT["signatureComplete"] is True
  assert OUT["signatureIncomplete"] is False


def test_seismic_zone_notice() -> None:
  assert OUT["zoneNoticeOk"] is None
  assert "KDS 41 17 00:2022 3.2(1)" in OUT["zoneNoticeLow"]


def test_info_range_bounds() -> None:
  ok, round_over, round_zero, zone_over, zone_zero, round_fraction, zone_milli, zone_min, zone_third, zone_007 = OUT["infoRange"]
  assert ok is None and zone_min is None and zone_007 is None
  for message in (zone_milli, zone_third):
    assert "0.01 단위" in message
  for message in (round_over, round_zero, round_fraction):
    assert "차수" in message
  for message in (zone_over, zone_zero):
    assert "지진구역계수" in message


def test_row_draft_and_project_round_trip() -> None:
  assert OUT["runner"] == "77x40x0.8"
  assert OUT["summary"] == {"stud": "75S-45-08", "spacingMm": 450, "heightMm": 2950, "anchorSpacingMm": 450, "overallOk": True}
  round_trip = OUT["projectRoundTrip"]
  assert round_trip["runner"] == "77x40x0.8"
  assert round_trip["info"]["projectName"] == "시험 공사 확인 필요"
  assert round_trip["check"] == base_check_payload()
  assert "형식이 올바르지 않습니다" in OUT["badProject"]


def test_opened_project_height_waits_for_backend() -> None:
  # 프로젝트를 열면 저장 입력 높이(5000)를 결과처럼 보이지 않고 미산정(null)으로 둔다. 저장 버튼도 꺼짐(Codex 5차)
  assert OUT["openedHeight"] is None and OUT["openedReady"] is False
  assert OUT["evaluatedHeight"] == 2950 and OUT["evaluatedReady"] is True
  assert "행 수" in OUT["heightCountError"]
  assert OUT["rowRequests"] == [{"calculation_mode": "anchorHeight", "runner": "77x40x0.8"}]


def test_open_flow_heights_follow_row_ids() -> None:
  # Codex 6차: 산정 중 이동·삭제 뒤에도 응답을 행 ID 로 남은 행에 넣고 현재 순서 유지, 저장 가능
  flow = OUT["flow"]
  # 작업 결과(열기 완료)와 산정 상태를 따로 둔다(item 301 Codex 2차)
  assert flow["pendingMessage"] == ["프로젝트 열기 완료: a.kccc.json", "목록 높이 산정 중."] and flow["pendingReady"] is False
  assert flow["requested"] == 3
  # 처음 [5000, 4000, 3000] → 3000 을 위로 → [5000, 3000, 4000] → 5000 삭제 → [3000, 4000]
  assert flow["afterMoveDelete"] == [[3000, 2850], [4000, 2900]]
  assert flow["afterMoveDeleteReady"] is True
  assert flow["afterMoveDeleteMessage"] == ["프로젝트 열기 완료: a.kccc.json", None]


def test_open_flow_discards_stale_responses() -> None:
  flow = OUT["flow"]
  assert flow["staleSuccessRows"] == [[4000, None]]
  assert flow["staleSuccessMessage"] == ["프로젝트 열기 완료: second.kccc.json", "목록 높이 산정 중."]
  assert flow["secondRows"] == [[4000, 2900]] and flow["secondMessage"] == ["프로젝트 열기 완료: second.kccc.json", None]
  assert flow["staleFailureMessage"] == ["프로젝트 열기 완료: second.kccc.json", None]
  assert flow["currentFailureMessage"][0] == "프로젝트 열기 완료: third.kccc.json"
  assert flow["currentFailureMessage"][1].startswith("목록 높이 산정 실패: 산정 오류")
  assert flow["currentFailureReady"] is False


def test_open_flow_ng_verdict_follows_row() -> None:
  # Codex 7차(소유자 Q5): 재계산 N.G 를 그 행에 표시하고, 이동·삭제 뒤에도 표시가 그 행을 따라감
  flow = OUT["flow"]
  assert flow["verdictPending"] == ["산정 중", "산정 중"]
  # [5000, 4000] → 4000 위로 → [4000, 5000]; 응답은 요청 순서(5000 N.G, 4000 O.K)
  assert flow["verdictAfterMove"] == [[4000, "O.K"], [5000, "N.G"]]
  assert flow["hasNg"] is True
  assert flow["verdictAfterSecondMove"] == [[5000, "N.G"], [4000, "O.K"]]
  assert flow["hasNgAfterDelete"] is False


def test_row_cells_use_issued_mm_format() -> None:
  # 기대값은 서식 함수가 아니라 글로 적는다(Codex 7차)
  assert OUT["fractionalCells"]["height"] == "2001"
  assert OUT["fractionalCells"]["spacing"] == "450"
  assert OUT["fractionalCells"]["anchorSpacing"] == "300"
  assert OUT["fractionalCells"]["verdict"] == "O.K"
  # 계산 입력은 원래 정밀도
  assert OUT["fractionalSpan"] == 2000.6
  assert OUT["roundingCases"] == ["2001", "2000", "0", "2000"]


def test_open_flow_empty_project_skips_evaluation() -> None:
  flow = OUT["flow"]
  assert flow["emptyCalled"] is False
  assert flow["emptyMessage"] == ["프로젝트 열기 완료: empty.kccc.json", None]


def test_constants_match_backend() -> None:
  assert OUT["maxRows"] == CERTIFICATE_MAX_ROWS
  assert OUT["defaultZone"] == DEFAULT_SEISMIC_ZONE_FACTOR


def test_codex_review_rules() -> None:
  # Codex 검수 반영(Task 8): Fa 직접 입력 비교, 보이지 않는 서명, STUD 규격 유보 문구, 프로젝트 파일 계산 입력 검사
  # 자동 Fa 행과 직접 입력 행은 화면에서 막지 않는다(결과 Fa 비교는 백엔드, Codex 2차). 둘 다 직접 입력이면 허용차 1e-9
  assert OUT["faDiffers"] == []
  assert OUT["faBothExplicit"] == ["Fa"]
  assert OUT["faWithinTolerance"] == []
  assert OUT["invisibleSignature"] is False
  # 점자 빈칸·한글 채움·기호만 있는 글은 빈칸(백엔드 model._blank 와 같은 규칙, Codex 1차)
  assert OUT["invisibleTexts"] == [False] * 7
  assert OUT["visibleTexts"] == [True] * 4
  assert OUT["studReservation"] == [{"label": "1행 STUD", "value": "75S 초안"}]
  assert "계산 입력 형식" in OUT["badCheck"]
  # 차수·지진구역계수 범위(Codex 1차)
  assert all(message and "올바르지 않습니다" in message for message in OUT["badRange"])
  base = base_check_payload()
  assert OUT["summaryFromCheck"] == {
    "stud": base["stud"]["spec"], "spacingMm": base["spacing_mm"], "heightMm": None, "anchorSpacingMm": base["anchor_spacing_mm"],
    "overallOk": None,
  }


def test_missing_overview_fields() -> None:
  # 개요 빈 칸(채움 글자만 있는 칸 포함)을 이름으로 알린다. 백엔드 MISSING_FIELD 와 같은 칸(item 301)
  assert OUT["missingOverview"] == [[], ["공사명", "위치"], ["공사명", "위치", "구조형식"]]
  empty, two = OUT["missingOverviewMessage"]
  assert empty is None
  assert two == "건축물 개요(공사명·위치)를 입력해야 HWPX 를 저장할 수 있음."


def test_zone_input_notice_without_rounding() -> None:
  # 0.01 단위가 아니면 입력값을 그대로 보여 주며 알린다. 반올림 값은 내지 않는다(item 301)
  ok_011, ok_007, third, milli, zero, nan, over = OUT["zoneInputNotice"]
  assert ok_011 is None and ok_007 is None
  assert "입력값 0.176" in third and "0.01 단위" in third
  assert "0.18" not in third
  for message in (milli, zero, nan, over):
    assert message is not None and "0.01 단위" in message


def test_panel_export_button_follows_overview() -> None:
  panel = OUT["panel"]
  assert panel["filled"]["disabled"] is False and panel["filled"]["overviewBlocker"] is None
  empty = panel["emptyOverview"]
  assert empty["disabled"] is True
  assert empty["overviewBlocker"] == "건축물 개요(공사명·위치)를 입력해야 HWPX 를 저장할 수 있음."
  assert panel["zoneThird"]["disabled"] is True
  assert panel["zoneThird"]["zoneInputNotice"].startswith("입력값 0.176")


def test_panel_message_renders_next_to_export_button() -> None:
  # 거부 문구가 패널 끝(목록 표 아래)이 아니라 저장 버튼과 개요 입력칸 사이에 나온다(item 301)
  rejected = OUT["panel"]["rejected"]
  assert rejected["message"] == "건축물 개요 입력이 비어 있습니다."
  assert rejected["buttonIndex"] < rejected["messageIndex"] < rejected["firstFieldIndex"] < rejected["tableIndex"]
  assert OUT["panel"]["filled"]["messageIndex"] == -1


def test_panel_wording_has_no_reserved_terms() -> None:
  # 새 화면 문구에 내부 검토 유보 표현을 쓰지 않는다
  texts = [*OUT["missingOverviewMessage"][1:], *(m for m in OUT["zoneInputNotice"] if m)]
  for text in texts:
    for word in FORBIDDEN_UI_WORDS:
      assert word not in text


# ---- item 301 Codex 1차 수정 ----

FORBIDDEN_UI_WORDS = ("확인필요", "확인 필요", "근거 없음", "미검증", "초안", "보류", "확정 필요", "주의")


def test_export_result_text_for_every_path() -> None:
  # HWPX 저장: 성공·API 거부·네트워크 오류·취소·파일 쓰기 실패·IPC 거부·브리지 없음·확인 창 취소가 모두 문구를 낸다
  paths = OUT["actionPaths"]
  assert paths["exportOk"] == "확인서 저장 완료: C:/a.hwpx"
  assert paths["exportApiReject"].endswith("건축물 개요 입력이 비어 있습니다.")
  assert paths["exportNetwork"] == "확인서 저장 실패: fetch failed"
  assert paths["exportCancel"] == "HWPX 저장을 취소함."
  assert "EACCES" in paths["exportWrite"]
  assert paths["exportIpcReject"].startswith("HWPX 저장 실패: No handler registered")
  assert paths["exportNoError"] == "HWPX 저장 실패."
  assert paths["exportNoBridge"] == "HWPX 저장은 데스크톱 앱에서만 가능함."
  # 유보 문구 확인 창에서 취소하면 발급을 부르지 않고 취소 문구를 낸다
  assert paths["exportConfirmCancel"] == "HWPX 저장을 취소함."
  assert paths["exportConfirmCalls"] == [1, 0]


def test_project_save_result_text_for_every_path() -> None:
  paths = OUT["actionPaths"]
  assert paths["saveOk"] == "프로젝트 저장 완료: C:/a.kccc.json"
  assert paths["saveCancel"] == "프로젝트 저장을 취소함."
  assert "0.01 단위" in paths["saveZone"]
  assert "ENOSPC" in paths["saveWrite"]
  assert paths["saveIpcReject"].startswith("프로젝트 저장 실패: No handler registered")
  assert paths["saveNoBridge"] == "프로젝트 저장은 데스크톱 앱에서만 가능함."


def test_result_sequence_replaces_and_reannounces() -> None:
  # 성공 뒤 취소면 성공 문구가 남지 않는다. 같은 실패를 두 번 내도 번호가 늘어 다시 알린다
  sequence = OUT["actionPaths"]["saveSequence"]
  messages = [message for message, _ in sequence]
  seqs = [seq for _, seq in sequence]
  assert messages[0].startswith("프로젝트 저장 완료") and messages[1] == "프로젝트 저장을 취소함."
  assert messages[2] == messages[3]
  assert seqs == sorted(set(seqs)) and len(set(seqs)) == 4


def test_project_open_result_text_for_every_path() -> None:
  paths = OUT["actionPaths"]
  # 값은 [작업 직후, 산정 뒤] 각각 [결과 문구, 산정 상태]
  assert paths["openCancel"] == [["프로젝트 열기를 취소함.", None]] * 2
  assert paths["openIpcReject"][1][0].startswith("프로젝트 열기 실패: No handler registered")
  assert paths["openFail"][1][0] == "확인서 프로젝트 열기 실패: 파일이 너무 큽니다."
  assert paths["openBad"][1][0].startswith("프로젝트 열기 실패:") and "형식이 올바르지 않습니다" in paths["openBad"][1][0]
  assert paths["openNoBridge"][1][0] == "프로젝트 열기는 데스크톱 앱에서만 가능함."
  # 열기 작업은 높이 산정을 기다리지 않고 끝난다(산정 중 상태) → 산정 뒤 상태 해제
  assert paths["openOk"] == [["프로젝트 열기 완료: c.kccc.json", "목록 높이 산정 중."], ["프로젝트 열기 완료: c.kccc.json", None]]


def test_result_focus_respects_user_move() -> None:
  # 늦은 응답 사이에 다른 입력으로 옮겼으면 포커스를 빼앗지 않는다. 작업 전(앱 시작) 문구도 포커스하지 않는다
  assert OUT["actionPaths"]["focus"] == {
    "notAttempted": False,
    "stillOnButton": True,
    "onBody": True,
    "noActive": True,
    "movedToInput": False,
    "movedToOtherButton": False,
  }


def test_action_guard_blocks_repeated_clicks() -> None:
  guard = OUT["actionPaths"]["guard"]
  assert guard["busyDuring"] == "save"
  assert guard["second"] is False and guard["third"] is False
  assert guard["firstRan"] is True and guard["again"] is True and guard["afterThrow"] is True
  assert guard["works"] == 2 and guard["busyAfter"] is None
  assert "error:작업 실패: boom" in guard["log"]


def test_panel_row_blockers_next_to_button() -> None:
  # 0행·높이 미산정·공통 조건 불일치도 저장 버튼 아래 사유로 보이고 버튼을 끈다
  panel = OUT["panel"]
  assert panel["emptyRows"]["disabled"] is True and [key for key, _ in panel["emptyRows"]["blockers"]] == ["empty"]
  assert panel["pending"]["disabled"] is True and [key for key, _ in panel["pending"]["blockers"]] == ["height"]
  mismatch = panel["mismatch"]
  assert mismatch["disabled"] is True
  assert mismatch["blockers"] == [["common", "2행이 1행과 공통 조건이 다름(지역계수 S). 해당 행을 삭제해야 HWPX 를 저장할 수 있음."]]
  # 결과 자리(aria-live)는 문구가 없어도 늘 붙어 있다
  for state in panel.values():
    assert state["buttonIndex"] < state["resultRegion"] < state["firstFieldIndex"]


def test_visible_text_matches_backend_blank() -> None:
  # 화면 글자 판별이 모든 코드 포인트에서 백엔드 _blank 와 같다(JS 엔진 유니코드 판수와 무관, Codex 1차)
  from backend.tools.gen_visible_text_ranges import render, table, visible_ranges

  expected = visible_ranges()
  assert OUT["visibleScan"] == expected
  committed = (ROOT / "renderer/src/lib/visible-text-ranges.json").read_text(encoding="utf-8")
  assert committed == render(table()), "Python 유니코드 판이 바뀜 — backend.tools.gen_visible_text_ranges 를 다시 실행할 것"
  # 표본 기대값도 현재 백엔드 _blank 에서 얻는다(유니코드 판이 바뀌어 표를 다시 만들어도 그대로 성립, Codex 2차)
  from backend.certificate.model import _blank

  for value, visible in OUT["visibleSamples"]:
    assert visible is (not _blank(value)), repr(value)
  # 판과 무관한 표본: 채움 글자·점자 빈칸은 빈칸, 전각 공백 둘레 글자는 통과
  assert [visible for _, visible in OUT["visibleSamples"]][1:] == [False, True, False, True]


def test_action_wording_has_no_reserved_terms() -> None:
  paths = OUT["actionPaths"]
  texts = [value for key, value in paths.items() if isinstance(value, str) and not key.endswith(("ApiReject", "Network", "Write", "IpcReject", "Zone"))]
  texts += [text for state in OUT["panel"].values() for _, text in state["blockers"]]
  for text in texts:
    for word in FORBIDDEN_UI_WORDS:
      assert word not in text


def test_late_height_response_keeps_save_result() -> None:
  # Codex 2차 재현: 열기 산정 중 저장 실패 → 늦은 산정 성공·실패가 저장 실패 문구를 지우지 않음
  flow = OUT["flow"]
  for outcome in ("resolve", "reject"):
    late = flow[f"lateHeights_{outcome}"]
    assert late["beforeLate"] == ["확인서 프로젝트 저장 실패: disk full", "목록 높이 산정 중."]
    assert late["afterLate"][0] == "확인서 프로젝트 저장 실패: disk full"
  assert flow["lateHeights_resolve"]["afterLate"][1] is None and flow["lateHeights_resolve"]["ready"] is True
  assert flow["lateHeights_reject"]["afterLate"][1] == "목록 높이 산정 실패: network. 프로젝트를 다시 여십시오."
  assert flow["lateHeights_reject"]["ready"] is False


def test_settings_load_error_does_not_replace_result() -> None:
  # 서명 설정 읽기 결과는 설정 자리에만 쓰고, 늦게 와도 최근 작업 결과 문구를 덮지 않는다(Codex 3차)
  load = OUT["settingsLoad"]
  for key in ("ok", "fail", "reject", "cancelled", "noBridge"):
    assert load[key]["message"] == "프로젝트 저장 완료: 최근.kccc.json", key
  assert load["ok"]["error"] is None and load["ok"]["settings"]["engineerName"] == "홍 길 동"
  assert load["fail"]["error"] == "서명 설정 읽기 실패: 파일 손상" and load["fail"]["settings"] == "unset"
  assert load["reject"]["error"] == "서명 설정 읽기 실패: No handler registered"
  assert load["cancelled"] == {"settings": "unset", "error": "unset", "message": "프로젝트 저장 완료: 최근.kccc.json"}
