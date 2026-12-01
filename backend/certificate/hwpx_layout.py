"""구조안전확인서 HWPX 배치 조작 (item 295).

section0.xml 을 문자열로 다룬다. ElementTree 로 다시 쓰면 네임스페이스 접두사·속성 순서가 바뀌어
한글에서 다른 문서로 보일 수 있으므로, 바꾸는 부분만 문자열 구간으로 고친다.

결과표 행 수가 바뀌면 다음 높이를 같은 양(delta)만큼 함께 고친다(2026-12-01 렌더 시험 근거).
1. 결과표 hp:sz height
2. 결과표가 든 문단 줄(lineseg) 높이·기준선
3. 상자 안 결과표 뒤 문단(맺음 문장) 줄 위치
4. 상자 칸 cellSz height, 상자 표 hp:sz height
5. 상자가 든 문단 줄 높이·기준선
6. 상자 뒤 본문 문단(서명란) 줄 위치
"""

from __future__ import annotations

import re

from backend.certificate.config import (
  BOX_TABLE_ID,
  LINESEG_BASELINE_RATIO,
  RESULT_ROW_HEIGHT_HWPUNIT,
  RESULT_TABLE_ID,
  SIGNATURE_TABLE_ID,
)


class TemplateError(ValueError):
  """양식 구조가 예상과 다르거나 자리표시가 맞지 않을 때."""


_TABLE_TAG = re.compile(r"<hp:tbl |</hp:tbl>")
_ROW = re.compile(r"<hp:tr>.*?</hp:tr>", re.S)
_LINESEG_ARRAY = re.compile(r"<hp:linesegarray>(.*?)</hp:linesegarray>", re.S)


def table_span(xml: str, table_id: str) -> tuple[int, int]:
  """hp:tbl id 요소의 [시작, 끝) 위치. 중첩 표를 센다."""
  start = xml.find(f'<hp:tbl id="{table_id}"')
  if start < 0 or xml.find(f'<hp:tbl id="{table_id}"', start + 1) >= 0:
    raise TemplateError(f"양식에서 표 {table_id} 를 하나만 찾아야 합니다.")
  depth = 0
  for match in _TABLE_TAG.finditer(xml, start):
    depth += 1 if match.group(0).startswith("<hp:tbl") else -1
    if depth == 0:
      return start, match.end()
  raise TemplateError(f"표 {table_id} 의 끝을 찾지 못했습니다.")


def result_rows(xml: str) -> list[str]:
  """결과표 행(hp:tr) 목록. 0번은 머리 행."""
  start, end = table_span(xml, RESULT_TABLE_ID)
  return _ROW.findall(xml, start, end)


def replace_result_rows(xml: str, body_rows: list[str]) -> str:
  """결과표 머리 행 뒤 행들을 body_rows 로 바꾸고 rowAddr·rowCnt·높이를 맞춘다."""
  if not body_rows:
    raise TemplateError("결과표 행이 1개 이상이어야 합니다.")
  start, end = table_span(xml, RESULT_TABLE_ID)
  table = xml[start:end]
  rows = _ROW.findall(table)
  old_count = len(rows) - 1
  first = table.find("<hp:tr>")
  last = table.rfind("</hp:tr>") + len("</hp:tr>")
  numbered = [
    re.sub(r'rowAddr="\d+"', f'rowAddr="{index + 1}"', row)
    for index, row in enumerate(body_rows)
  ]
  head = table[:first]
  head, count = re.subn(r'rowCnt="\d+"', f'rowCnt="{len(body_rows) + 1}"', head, count=1)
  if count != 1:
    raise TemplateError("결과표 rowCnt 를 찾지 못했습니다.")
  new_table = head + rows[0] + "".join(numbered) + table[last:]
  xml = xml[:start] + new_table + xml[end:]
  return shift_layout(xml, (len(body_rows) - old_count) * RESULT_ROW_HEIGHT_HWPUNIT)


def _add_attr(fragment: str, name: str, delta: int) -> str:
  def repl(match: re.Match[str]) -> str:
    return f'{name}="{int(match.group(1)) + delta}"'

  out, count = re.subn(rf'\b{name}="(-?\d+)"', repl, fragment, count=1)
  if count != 1:
    raise TemplateError(f"{name} 속성을 찾지 못했습니다.")
  return out


def _grow_lineseg(lineseg: str, delta: int) -> str:
  lineseg = _add_attr(lineseg, "vertsize", delta)
  lineseg = _add_attr(lineseg, "textheight", delta)
  vertsize = int(re.search(r'vertsize="(\d+)"', lineseg).group(1))  # type: ignore[union-attr]
  return re.sub(r'baseline="\d+"', f'baseline="{round(vertsize * LINESEG_BASELINE_RATIO)}"', lineseg, count=1)


def _shift_linesegs(fragment: str, delta: int) -> str:
  return re.sub(
    r'<hp:lineseg [^>]*>',
    lambda match: _add_attr(match.group(0), "vertpos", delta),
    fragment,
  )


def _first_lineseg_after(xml: str, position: int) -> tuple[int, int]:
  match = _LINESEG_ARRAY.search(xml, position)
  if match is None:
    raise TemplateError("표 뒤 줄 정보(linesegarray)를 찾지 못했습니다.")
  return match.start(), match.end()


def _table_size_height(xml: str, table_id: str, delta: int) -> str:
  start, _ = table_span(xml, table_id)
  size_start = xml.find("<hp:sz ", start)
  size_end = xml.find(">", size_start) + 1
  return xml[:size_start] + _add_attr(xml[size_start:size_end], "height", delta) + xml[size_end:]


def shift_layout(xml: str, delta: int) -> str:
  """결과표 높이가 delta(HWPUNIT)만큼 바뀔 때 관련 높이·위치를 함께 고친다."""
  if delta == 0:
    return xml
  # 1. 결과표 크기
  xml = _table_size_height(xml, RESULT_TABLE_ID, delta)
  # 2. 결과표가 든 문단 줄
  _, result_end = table_span(xml, RESULT_TABLE_ID)
  seg_start, seg_end = _first_lineseg_after(xml, result_end)
  xml = xml[:seg_start] + _grow_lineseg(xml[seg_start:seg_end], delta) + xml[seg_end:]
  # 3. 상자 안 결과표 뒤 문단 줄 위치(상자 칸 subList 끝까지)
  _, seg_end = _first_lineseg_after(xml, result_end)
  box_start, box_end = table_span(xml, BOX_TABLE_ID)
  sublist_end = xml.rfind("</hp:subList>", box_start, box_end)
  if sublist_end < seg_end:
    raise TemplateError("상자 칸 구조가 예상과 다릅니다.")
  xml = xml[:seg_end] + _shift_linesegs(xml[seg_end:sublist_end], delta) + xml[sublist_end:]
  # 4. 상자 칸·상자 크기
  box_start, box_end = table_span(xml, BOX_TABLE_ID)
  cell_size = xml.rfind("<hp:cellSz ", box_start, box_end)
  cell_size_end = xml.find(">", cell_size) + 1
  xml = xml[:cell_size] + _add_attr(xml[cell_size:cell_size_end], "height", delta) + xml[cell_size_end:]
  xml = _table_size_height(xml, BOX_TABLE_ID, delta)
  # 5. 상자가 든 문단 줄
  _, box_end = table_span(xml, BOX_TABLE_ID)
  seg_start, seg_end = _first_lineseg_after(xml, box_end)
  xml = xml[:seg_start] + _grow_lineseg(xml[seg_start:seg_end], delta) + xml[seg_end:]
  # 6. 서명란 문단 줄 위치(서명란 표 뒤 문단 줄)
  _, signature_end = table_span(xml, SIGNATURE_TABLE_ID)
  seg_start, seg_end = _first_lineseg_after(xml, signature_end)
  return xml[:seg_start] + _shift_linesegs(xml[seg_start:seg_end], delta) + xml[seg_end:]


def transparent_png() -> bytes:
  """1×1 투명 PNG(견본 로고·미리보기 그림 대체용)."""
  import struct
  import zlib

  def chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

  header = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
  pixels = zlib.compress(b"\x00\x00\x00\x00\x00")
  return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels) + chunk(b"IEND", b"")
