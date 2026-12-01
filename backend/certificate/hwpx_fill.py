"""구조안전확인서 HWPX 채우기 (item 295, Task 3).

자리표시 양식(data/templates/nonstructural_safety_certificate.hwpx)의 section0.xml 을 문자열로 고친다.
- 본문 글 자리표시 {{key}}, 수식 hp:script 자리표시 @@key@@
- 결과표 원형 행({{row.*}})을 행 수만큼 복제하고 상자·서명란 줄 위치를 함께 고친다(hwpx_layout)
- 채우지 못한 키·쓰이지 않은 키가 있으면 TemplateError(DY_Office 「채우지 못한 키 0·쓰이지 않은 키 0」 규칙)
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass
from io import BytesIO
from typing import Mapping, Sequence
from xml.sax.saxutils import escape, unescape

from backend.certificate.hwpx_layout import TemplateError, replace_result_rows, result_rows
from backend.certificate.png import PngError, validate_png

__all__ = ["CertificateDocument", "TemplateError", "extract_text", "fill_certificate"]

SECTION = "Contents/section0.xml"
PREVIEW_TEXT = "Preview/PrvText.txt"
LOGO = "BinData/image1.PNG"
_TEXT_KEY = re.compile(r"\{\{([a-z0-9_.]+)\}\}")
_SCRIPT_KEY = re.compile(r"@@([a-z0-9_]+)@@")
# hp:t 는 <hp:lineBreak/> 같은 자식 태그를 담을 수 있다
_TEXT_OR_SCRIPT = re.compile(r"<hp:t>(.*?)</hp:t>|<hp:script[^>]*>([^<]*)</hp:script>", re.S)
_CHILD_TAG = re.compile(r"<[^>]+>")
# 결과표 칸 값 자리(양식에 없는 글자 \x00 로 감싼 순번). 문서 값과 한 번에 치환해 값 안의 {{…}}·@@…@@ 를 다시 해석하지 않는다
_CELL_TOKEN = re.compile(r"\x00(\d+)\x00")
_ANY_KEY = re.compile(r"\{\{([a-z0-9_.]+)\}\}|@@([a-z0-9_]+)@@|\x00(\d+)\x00")
# hp:t 에 넣을 수 없는 제어 문자(줄바꿈·탭 포함)는 공백으로 바꾼다
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class CertificateDocument:
  # 값은 모두 서식이 끝난 문자열(backend/certificate/format.py)
  values: Mapping[str, str]
  rows: Sequence[Mapping[str, str]]
  logo_png: bytes | None


def _clean(value: str) -> str:
  return escape(_CONTROL.sub(" ", value), {'"': "&quot;"})


def _check_keys(where: str, expected: set[str], given: set[str]) -> None:
  missing = sorted(expected - given)
  unused = sorted(given - expected)
  if missing or unused:
    raise TemplateError(f"{where} 키가 맞지 않습니다. 채우지 못한 키: {missing}, 쓰이지 않은 키: {unused}")


def _fill_rows(xml: str, rows: Sequence[Mapping[str, str]], cells: list[str]) -> str:
  """원형 행을 복제하고 칸 자리표시를 순번 표식으로 바꾼다. 칸 값(이스케이프 끝난 글)은 cells 에 쌓는다."""
  if not rows:
    raise TemplateError("결과표 행이 1개 이상이어야 합니다.")
  table_rows = result_rows(xml)
  if len(table_rows) != 2:
    raise TemplateError("자리표시 양식 결과표는 머리 + 원형 1행이어야 합니다.")
  prototype = table_rows[1]
  row_keys = set(_TEXT_KEY.findall(prototype))
  filled = []
  for index, row in enumerate(rows):
    _check_keys(f"{index + 1}행", row_keys, set(row))

    def token(match: re.Match[str], row: Mapping[str, str] = row) -> str:
      cells.append(_clean(row[match.group(1)]))
      return f"\x00{len(cells) - 1}\x00"

    filled.append(_TEXT_KEY.sub(token, prototype))
  return replace_result_rows(xml, filled)


def _fill_values(xml: str, values: Mapping[str, str], cells: Sequence[str]) -> str:
  expected = set(_TEXT_KEY.findall(xml)) | set(_SCRIPT_KEY.findall(xml))
  _check_keys("문서", expected, set(values))
  if len(_CELL_TOKEN.findall(xml)) != len(cells):
    raise TemplateError("결과표 칸 수가 맞지 않습니다.")

  def fill(match: re.Match[str]) -> str:
    text_key, script_key, cell = match.groups()
    if cell is not None:
      return cells[int(cell)]
    return _clean(values[text_key or script_key])

  # 한 번만 훑으므로 넣은 값은 다시 자리표시로 해석되지 않는다
  return _ANY_KEY.sub(fill, xml)


def _section_text(xml: str) -> str:
  parts = [
    unescape(_CHILD_TAG.sub(" ", text) if text else script, {"&quot;": '"'}).strip()
    for text, script in _TEXT_OR_SCRIPT.findall(xml)
  ]
  return "\n".join(part for part in parts if part)


def extract_text(hwpx: bytes) -> str:
  """본문 글과 수식 script 를 문서 순서대로 줄마다 하나씩 꺼낸다(시험·금지 문구 검사용)."""
  with zipfile.ZipFile(BytesIO(hwpx)) as data:
    return _section_text(data.read(SECTION).decode("utf-8"))


def fill_certificate(template: bytes, document: CertificateDocument) -> bytes:
  if document.logo_png is not None:
    try:
      validate_png(document.logo_png)
    except PngError as error:
      raise TemplateError(f"로고 그림은 정상 PNG 파일이어야 합니다: {error}") from error
  with zipfile.ZipFile(BytesIO(template)) as source:
    names = source.namelist()
    if not names or names[0] != "mimetype" or SECTION not in names:
      raise TemplateError("양식 HWPX 구조가 예상과 다릅니다(mimetype·section0.xml).")
    template_xml = source.read(SECTION).decode("utf-8")
    if "\x00" in template_xml:
      raise TemplateError("양식에 쓸 수 없는 글자(\\x00)가 있습니다.")
    cells: list[str] = []
    xml = _fill_values(_fill_rows(template_xml, document.rows, cells), document.values, cells)
    replaced: dict[str, bytes] = {
      SECTION: xml.encode("utf-8"),
      PREVIEW_TEXT: _section_text(xml).encode("utf-8"),
    }
    if document.logo_png is not None:
      replaced[LOGO] = document.logo_png
    output = BytesIO()
    with zipfile.ZipFile(output, "w") as result:
      for info in source.infolist():
        data = replaced.get(info.filename, source.read(info.filename))
        compress = zipfile.ZIP_STORED if info.filename == "mimetype" else zipfile.ZIP_DEFLATED
        result.writestr(zipfile.ZipInfo(info.filename, date_time=info.date_time), data, compress_type=compress)
  return output.getvalue()
