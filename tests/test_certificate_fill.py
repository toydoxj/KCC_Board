"""구조안전확인서 HWPX 채우기 시험 (item 295, Task 3).

양식 원본은 저장소에 없으므로 원본 복원 대조는 backend/tools/certificate_render_check.py(맥 개발용)가 한다.
여기서는 가짜 값으로 채운 결과의 구조·글·높이를 본다.
"""

from __future__ import annotations

import re
import struct
import zipfile
import zlib
from io import BytesIO
from xml.etree import ElementTree

import pytest

from backend.certificate.config import DEFAULT_TEMPLATE_DIR, RESULT_ROW_HEIGHT_HWPUNIT, TEMPLATE_FILE_NAME
from backend.certificate.format import (
  format_factor,
  format_fa,
  format_fp_kn,
  format_live_load,
  format_mm,
  format_s,
  format_sds,
  format_zone,
)
from backend.certificate.hwpx_fill import CertificateDocument, TemplateError, extract_text, fill_certificate
from backend.certificate.hwpx_layout import table_span, transparent_png
from tests.certificate_fixtures import FAKE_SIGNATURE

TEMPLATE = (DEFAULT_TEMPLATE_DIR / TEMPLATE_FILE_NAME).read_bytes()
# 자리표시 양식(행 1개)의 표 높이. 원본 견본(5행) 높이 − 1565 × 4
TEMPLATE_RESULT_HEIGHT = 10707 - RESULT_ROW_HEIGHT_HWPUNIT * 4
TEMPLATE_BOX_HEIGHT = 24493 - RESULT_ROW_HEIGHT_HWPUNIT * 4

VALUES = {
  "round_no": "2",
  "project_name": "시험 공사",
  "project_location": "가상시 가상구 1",
  "structure_type": "철근콘크리트 구조",
  "importance_class": "1",
  "live_load_kn_m2": "0.25",
  "seismic_zone_factor": "0.11",
  "seismic_s": "0.176",
  "site_class": "S2",
  "ip": "1.5",
  "ap": "1.0",
  "rp": "2.5",
  "omega_p": "2.0",
  "fp_base_kn": "0.100",
  "fp_upper_kn": "0.600",
  "fp_lower_kn": "0.090",
  "fp_kn": "0.123",
  "fa": "1.4",
  "sds": "0.411",
  **FAKE_SIGNATURE,
}


def _rows(count: int, stud: str = "75S-45-08") -> list[dict[str, str]]:
  return [
    {
      "row.stud": stud,
      "row.spacing_mm": "450",
      "row.height_mm": str(3000 + index * 100),
      "row.runner": "77x40x0.8",
      "row.anchor_spacing_mm": "300",
    }
    for index in range(count)
  ]


def _fill(rows: int = 3, **values: str) -> bytes:
  return fill_certificate(TEMPLATE, CertificateDocument(values={**VALUES, **values}, rows=_rows(rows), logo_png=None))


def _section(hwpx: bytes) -> str:
  with zipfile.ZipFile(BytesIO(hwpx)) as data:
    return data.read("Contents/section0.xml").decode("utf-8")


def _table_height(xml: str, table_id: str) -> int:
  start, _ = table_span(xml, table_id)
  return int(re.search(r'<hp:sz [^>]*height="(\d+)"', xml[start:]).group(1))  # type: ignore[union-attr]


def test_fill_writes_values_and_rows() -> None:
  text = extract_text(_fill(3))
  for value in ("비구조요소 구조안전확인서 (2차)", "시험 공사", "중요도 (1)", "수평하중 (0.25 kN/㎡)", "(지진구역계수 : 0.11,", "홍 길 동   (인)"):
    assert value in text
  assert "= 0.123 kN" in text and "F_a = 1.4" in text and "S_DS = 0.411" in text
  assert text.count("75S-45-08") == 3
  assert "3000" in text and "3200" in text


def test_fill_no_placeholder_left() -> None:
  xml = _section(_fill(3))
  assert "{{" not in xml and "@@" not in xml


def test_fill_missing_or_unused_key_raises() -> None:
  values = dict(VALUES)
  values.pop("project_name")
  with pytest.raises(TemplateError, match="project_name"):
    fill_certificate(TEMPLATE, CertificateDocument(values=values, rows=_rows(1), logo_png=None))
  with pytest.raises(TemplateError, match="extra_key"):
    fill_certificate(TEMPLATE, CertificateDocument(values={**VALUES, "extra_key": "x"}, rows=_rows(1), logo_png=None))
  bad_row = _rows(1)
  bad_row[0].pop("row.runner")
  with pytest.raises(TemplateError, match="row.runner"):
    fill_certificate(TEMPLATE, CertificateDocument(values=VALUES, rows=bad_row, logo_png=None))
  with pytest.raises(TemplateError):
    fill_certificate(TEMPLATE, CertificateDocument(values=VALUES, rows=[], logo_png=None))


def test_fill_escapes_xml_special_characters() -> None:
  hwpx = _fill(1, project_name='A&B <동> "1"', project_location="첫 줄\n둘째 줄")
  ElementTree.fromstring(_section(hwpx))
  text = extract_text(hwpx)
  assert 'A&B <동> "1"' in text
  # hp:t 는 줄바꿈을 담지 않으므로 공백으로 바꾼다
  assert "첫 줄 둘째 줄" in text


@pytest.mark.parametrize("count", [1, 5, 7])
def test_fill_row_count_heights(count: int) -> None:
  xml = _section(_fill(count))
  start, end = table_span(xml, "1103556814")
  table = xml[start:end]
  assert f'rowCnt="{count + 1}"' in table[:400]
  assert re.findall(r'<hp:cellAddr colAddr="0" rowAddr="(\d+)"/>', table) == [str(index) for index in range(count + 1)]
  delta = (count - 1) * RESULT_ROW_HEIGHT_HWPUNIT
  assert _table_height(xml, "1103556814") == TEMPLATE_RESULT_HEIGHT + delta
  assert _table_height(xml, "1777125679") == TEMPLATE_BOX_HEIGHT + delta


def test_fill_one_row_shrinks_box() -> None:
  xml = _section(_fill(1))
  assert _table_height(xml, "1777125679") == 24493 - RESULT_ROW_HEIGHT_HWPUNIT * 4


def test_fill_keeps_row_order_with_duplicates() -> None:
  text = extract_text(_fill(3))
  heights = [line for line in text.splitlines() if line in ("3000", "3100", "3200")]
  assert heights == ["3000", "3100", "3200"]


def test_fill_rewrites_preview_and_keeps_zip_order() -> None:
  hwpx = _fill(2)
  with zipfile.ZipFile(BytesIO(hwpx)) as data:
    first = data.infolist()[0]
    preview = data.read("Preview/PrvText.txt").decode("utf-8")
  assert (first.filename, first.compress_type) == ("mimetype", zipfile.ZIP_STORED)
  assert "시험 공사" in preview and "{{" not in preview


def _png_content(data: bytes) -> tuple[bytes, bytes]:
  """PNG 내용(IHDR 본문, 풀어낸 IDAT). 덩이 CRC·구조는 validate_png 로 확인한다.

  압축 바이트는 zlib 구현(예 Windows Python 3.14 의 zlib-ng)마다 달라지므로 비교하지 않는다(Windows 실기, 수정 8회차).
  """
  from backend.certificate.png import validate_png

  validate_png(data)
  position, header, compressed = 8, b"", b""
  while position < len(data):
    (length,) = struct.unpack(">I", data[position:position + 4])
    kind, body = data[position + 4:position + 8], data[position + 8:position + 8 + length]
    if kind == b"IHDR":
      header = body
    elif kind == b"IDAT":
      compressed += body
    position += 12 + length
  return header, zlib.decompress(compressed)


def test_fill_logo() -> None:
  from tests.test_certificate_png import _png

  custom = _png(3, 2)
  hwpx = fill_certificate(TEMPLATE, CertificateDocument(values=VALUES, rows=_rows(1), logo_png=custom))
  with zipfile.ZipFile(BytesIO(hwpx)) as data:
    assert data.read("BinData/image1.PNG") == custom
  hwpx = fill_certificate(TEMPLATE, CertificateDocument(values=VALUES, rows=_rows(1), logo_png=None))
  with zipfile.ZipFile(BytesIO(hwpx)) as data:
    # 로고가 없으면 양식의 1×1 투명 PNG 를 그대로 둔다. 압축 바이트가 아니라 내용(IHDR·풀어낸 IDAT·CRC)으로 비교
    assert _png_content(data.read("BinData/image1.PNG")) == _png_content(transparent_png())
  with pytest.raises(TemplateError, match="PNG"):
    fill_certificate(TEMPLATE, CertificateDocument(values=VALUES, rows=_rows(1), logo_png=b"GIF89a"))
  with pytest.raises(TemplateError, match="PNG"):
    fill_certificate(TEMPLATE, CertificateDocument(values=VALUES, rows=_rows(1), logo_png=b"\x89PNG\r\n\x1a\n" + b"custom-logo"))


def test_format_values() -> None:
  assert format_sds(0.41066) == "0.411"
  assert format_fa(1.4) == "1.4"
  assert format_fa(1.12) == "1.12"
  assert format_fa(1.0) == "1.0"
  assert format_fa(1.435) == "1.44"
  assert format_fp_kn(0.34) == "0.340"
  assert format_factor(2.0) == "2.0"
  assert format_factor(2.5) == "2.5"
  assert format_mm(6450.0) == "6450"
  assert format_s(0.176) == "0.176"
  assert format_s(0.22) == "0.22"
  assert format_live_load(0.25) == "0.25"
  assert format_zone(0.11) == "0.11"


# ---------- Codex 검수 반영 (item 295, Task 8) ----------

def test_fill_does_not_reinterpret_values_as_placeholders() -> None:
  rows = _rows(1)
  rows[0]["row.runner"] = "{{project_name}}"
  hwpx = fill_certificate(TEMPLATE, CertificateDocument(values={**VALUES, "project_name": "@@fa@@ A@@B {{x}}"}, rows=rows, logo_png=None))
  text = extract_text(hwpx)
  assert "\n{{project_name}}\n" in f"\n{text}\n"
  assert "@@fa@@ A@@B {{x}}" in text


def test_extract_text_reads_text_with_line_break() -> None:
  text = extract_text(_fill(1))
  assert "러너고정못 간격" in text and "(25mm 이상 매입)" in text
  with zipfile.ZipFile(BytesIO(_fill(1))) as data:
    preview = data.read("Preview/PrvText.txt").decode("utf-8")
  assert "(25mm 이상 매입)" in preview
