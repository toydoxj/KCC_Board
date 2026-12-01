"""구조안전확인서 자리표시 양식 시험 (item 295, Task 1).

소유자 결정 Q18 A: 견본 값·로고·서명 정보를 뺀 자리표시 양식만 저장소에 둔다.
"""

from __future__ import annotations

import json
import re
import struct
import zipfile
from pathlib import Path

import pytest

from backend.certificate.config import DEFAULT_TEMPLATE_DIR, TEMPLATE_FILE_NAME
from backend.certificate.hwpx_layout import TemplateError, result_rows, table_span

TEMPLATE = DEFAULT_TEMPLATE_DIR / TEMPLATE_FILE_NAME
SPEC = Path("backend/certificate/template_spec.json")

TEXT_KEYS = [
  "round_no", "project_name", "project_location", "structure_type", "importance_class",
  "live_load_kn_m2", "seismic_zone_factor", "seismic_s", "site_class", "ip", "ap", "rp", "omega_p",
  "office_address_1", "office_address_2", "office_phone", "engineer_title", "engineer_name",
]
ROW_KEYS = ["row.stud", "row.spacing_mm", "row.height_mm", "row.runner", "row.anchor_spacing_mm"]
SCRIPT_KEYS = ["fp_base_kn", "fp_upper_kn", "fp_lower_kn", "fp_kn", "fa", "sds"]
# 양식 견본 행·견본 계산값. 자리표시 양식에 0회여야 한다.
# 공사 정보·사무소 정보 견본 글은 저장소에 두지 않으므로(개인 정보) 칸이 자리표시만 담는지로 확인한다
SAMPLE_TEXTS = ["75S45-08", "75CHS-08", "102x40x0.8", "0.340"]
PROJECT_TABLE_ID = "1777125669"
SIGNATURE_TABLE_ID = "1777125699"


def _section(data: zipfile.ZipFile) -> str:
  return data.read("Contents/section0.xml").decode("utf-8")


def test_template_has_every_key_once() -> None:
  with zipfile.ZipFile(TEMPLATE) as data:
    xml = _section(data)
  for key in TEXT_KEYS + ROW_KEYS:
    assert xml.count("{{" + key + "}}") == 1, key
  for key in SCRIPT_KEYS:
    assert xml.count("@@" + key + "@@") == 1, key
  assert len(re.findall(r"\{\{[^}]*\}\}", xml)) == len(TEXT_KEYS) + len(ROW_KEYS)


def test_template_has_no_sample_text() -> None:
  with zipfile.ZipFile(TEMPLATE) as data:
    for name in data.namelist():
      if name.endswith((".xml", ".hpf", ".txt", ".rdf")):
        text = data.read(name).decode("utf-8")
        for sample in SAMPLE_TEXTS:
          assert sample not in text, f"{name}: {sample}"


def _table_texts(xml: str, table_id: str) -> list[str]:
  start, end = table_span(xml, table_id)
  return re.findall(r"<hp:t>([^<]*)</hp:t>", xml[start:end])


def test_template_project_and_signature_cells_hold_only_placeholders() -> None:
  with zipfile.ZipFile(TEMPLATE) as data:
    xml = _section(data)
  assert _table_texts(xml, SIGNATURE_TABLE_ID) == [
    "{{office_address_1}}", "{{office_address_2}}", "{{office_phone}}", "{{engineer_title}}", "{{engineer_name}}   (인)",
  ]
  project = _table_texts(xml, PROJECT_TABLE_ID)
  assert project[1::2] == ["{{project_name}}", "{{project_location}}", "{{structure_type}}", "중요도 ({{importance_class}})"]


def test_spec_keeps_no_project_or_signature_sample_text() -> None:
  spec = json.loads(SPEC.read_text(encoding="utf-8"))
  for item in spec["text"]:
    if item["scope"] in (PROJECT_TABLE_ID, SIGNATURE_TABLE_ID) and "importance_class" not in item["replace"]:
      assert "expect" not in item, item["replace"]
      assert isinstance(item["at"], int) and isinstance(item["length"], int)


def test_template_logo_and_preview_are_placeholder() -> None:
  with zipfile.ZipFile(TEMPLATE) as data:
    for name in ("BinData/image1.PNG", "Preview/PrvImage.png"):
      png = data.read(name)
      assert png.startswith(b"\x89PNG\r\n\x1a\n")
      width, height = struct.unpack(">II", png[16:24])
      assert (width, height) == (1, 1), name
    assert data.read("Preview/PrvText.txt") == b""
    hpf = data.read("Contents/content.hpf").decode("utf-8")
    assert '<opf:meta name="creator" content="text"/>' in hpf or '<opf:meta name="creator" content="text"></opf:meta>' in hpf


def test_template_zip_order() -> None:
  with zipfile.ZipFile(TEMPLATE) as data:
    first = data.infolist()[0]
  assert first.filename == "mimetype"
  assert first.compress_type == zipfile.ZIP_STORED


def test_template_result_table_has_one_row_prototype() -> None:
  with zipfile.ZipFile(TEMPLATE) as data:
    xml = _section(data)
  rows = result_rows(xml)
  assert len(rows) == 2
  assert 'rowCnt="2"' in xml[xml.find('<hp:tbl id="1103556814"'):][:400]
  for key in ROW_KEYS:
    assert "{{" + key + "}}" in rows[1]


def test_make_template_stops_on_expect_mismatch(tmp_path: Path) -> None:
  from backend.tools.make_certificate_template import make_template

  spec = json.loads(SPEC.read_text(encoding="utf-8"))
  spec["text"] = [{**spec["text"][1], "length": 99}]
  bad_spec = tmp_path / "spec.json"
  bad_spec.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
  # 칸 글자 수가 규칙과 다르면(원본이 아닌 파일) 멈춘다
  with pytest.raises(TemplateError, match="표 1777125669"):
    make_template(TEMPLATE, bad_spec, tmp_path / "out.hwpx")


def test_template_picture_comment_has_no_original_file_info() -> None:
  # 그림 설명(hp:shapeComment)에 원본 로고 파일 이름·크기가 남지 않아야 한다(소유자 결정 Q18)
  with zipfile.ZipFile(TEMPLATE) as data:
    xml = _section(data)
  assert "원본 그림의 이름" not in xml
  assert "원본 그림의 크기" not in xml
