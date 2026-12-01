"""구조안전확인서 자리표시 양식 만들기 (item 295, Task 1).

원본(소유자 양식 사본)은 저장소에 넣지 않는다. 이 도구는 원본 사본을 읽어 견본 값·로고·서명 정보를 뺀
자리표시 양식을 새 파일로 쓴다. 칸의 현재 글이 규칙(template_spec.json)의 expect 와 다르면 멈춘다.

실행: python -m backend.tools.make_certificate_template --source <원본 사본.hwpx> --out data/templates/nonstructural_safety_certificate.hwpx
"""

from __future__ import annotations

import argparse
import json
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape, unescape

from backend.certificate.hwpx_layout import (
  TemplateError,
  replace_result_rows,
  result_rows,
  table_span,
  transparent_png,
)

DEFAULT_SPEC = Path(__file__).resolve().parents[1] / "certificate" / "template_spec.json"
SECTION = "Contents/section0.xml"


def _replace_once(xml: str, scope: str | None, old: str, new: str) -> str:
  start, end = (0, len(xml)) if scope is None else table_span(xml, scope)
  where = f"표 {scope}" if scope else "본문"
  found = [match.start() for match in re.finditer(re.escape(old), xml[start:end])]
  if len(found) != 1:
    raise TemplateError(f"{where} 에서 '{old}' 를 정확히 1번 찾아야 합니다(찾은 수 {len(found)}).")
  position = start + found[0]
  return xml[:position] + new + xml[position + len(old):]


TEXT_PATTERN = re.compile(r"<hp:t>([^<]*)</hp:t>")
PICTURE_COMMENT = re.compile(r"<hp:shapeComment>그림입니다\.[^<]*</hp:shapeComment>")


def _replace_at(xml: str, item: dict) -> str:
  """표(scope) 안 at 번째 hp:t 를 바꾼다. 견본 글 대신 글자 수(length)·끝 글(suffix)로 원본 칸인지 확인한다."""
  scope = item["scope"]
  if scope is None:
    raise TemplateError("순번(at) 규칙에는 scope 표가 있어야 합니다.")
  start, end = table_span(xml, scope)
  matches = list(TEXT_PATTERN.finditer(xml, start, end))
  at = item["at"]
  if not 0 <= at < len(matches):
    raise TemplateError(f"표 {scope} 에 {at} 번째 글 칸이 없습니다(글 칸 수 {len(matches)}).")
  match = matches[at]
  text = unescape(match.group(1))
  suffix = item.get("suffix", "")
  if len(text) != item["length"] or not text.endswith(suffix):
    raise TemplateError(f"표 {scope} 의 {at} 번째 글 칸이 원본과 다릅니다(글자 수 {len(text)}, 규칙 {item['length']}).")
  return xml[:match.start()] + f"<hp:t>{escape(item['replace'])}</hp:t>" + xml[match.end():]


def source_values(xml: str, spec: dict) -> dict[str, str]:
  """원본 사본의 순번 규칙 칸 글을 자리표시 키별로 읽는다(복원 대조용, 저장소에는 두지 않는다)."""
  values: dict[str, str] = {}
  for item in spec["text"]:
    if "at" not in item:
      continue
    start, end = table_span(xml, item["scope"])
    text = unescape(TEXT_PATTERN.findall(xml, start, end)[item["at"]])
    key = re.search(r"\{\{([^}]+)\}\}", item["replace"]).group(1)  # type: ignore[union-attr]
    suffix_text = item["replace"].split("}}", 1)[1]
    values[key] = text[: len(text) - len(suffix_text)] if suffix_text and text.endswith(suffix_text) else text
  return values


EQUATION_PATTERN = re.compile(r"<hp:equation [^>]*>.*?</hp:equation>", re.S)
TAB = '<hp:tab width="4000" leader="0" type="1"/>'


def _widen_equation(xml: str, script: str, width_add: int) -> str:
  """수식 글을 늘린 수식 상자의 폭(hp:sz width)을 width_add 만큼 늘린다(글이 상자 밖으로 넘치지 않게)."""
  found = [match for match in EQUATION_PATTERN.finditer(xml) if f">{escape(script)}</hp:script>" in match.group(0)]
  if len(found) != 1:
    raise TemplateError(f"수식 '{script}' 를 정확히 1번 찾아야 합니다(찾은 수 {len(found)}).")
  source = found[0]
  widened, count = re.subn(
    r'(<hp:sz width=")(\d+)(")', lambda m: f"{m.group(1)}{int(m.group(2)) + width_add}{m.group(3)}", source.group(0), count=1
  )
  if count != 1:
    raise TemplateError(f"수식 '{script}' 상자 폭(hp:sz)을 찾지 못했습니다.")
  return xml[:source.start()] + widened + xml[source.end():]


def _add_equation(xml: str, item: dict) -> str:
  """기존 수식(after_script)을 복제해 새 수식(script)을 바로 뒤(같은 줄)에 넣는다. id·zOrder 는 문서 최대값 + 1."""
  found = [match for match in EQUATION_PATTERN.finditer(xml) if f">{escape(item['after_script'])}</hp:script>" in match.group(0)]
  if len(found) != 1:
    raise TemplateError(f"수식 '{item['after_script']}' 를 정확히 1번 찾아야 합니다(찾은 수 {len(found)}).")
  source = found[0]
  new_id = max(int(value) for value in re.findall(r' id="(\d{6,})"', xml)) + 1
  z_order = max(int(value) for value in re.findall(r' zOrder="(\d+)"', xml)) + 1
  clone = re.sub(r' id="\d+"', f' id="{new_id}"', source.group(0), count=1)
  clone = re.sub(r' zOrder="\d+"', f' zOrder="{z_order}"', clone, count=1)
  clone = re.sub(r"(<hp:script[^>]*>).*?(</hp:script>)", lambda m: m.group(1) + escape(item["script"]) + m.group(2), clone, flags=re.S)
  insert = f"<hp:t>{TAB * item['tabs']}</hp:t>{clone}"
  return xml[:source.end()] + insert + xml[source.end():]


def build_section(xml: str, spec: dict) -> str:
  for item in spec["text"]:
    if "at" in item:
      xml = _replace_at(xml, item)
      continue
    xml = _replace_once(
      xml,
      item["scope"],
      f"<hp:t>{escape(item['expect'])}</hp:t>",
      f"<hp:t>{escape(item['replace'])}</hp:t>",
    )
  for item in spec["scripts"]:
    old = escape(item["expect"])
    pattern = re.compile(r"(<hp:script[^>]*>)" + re.escape(old) + r"(</hp:script>)")
    found = pattern.findall(xml)
    if len(found) != 1:
      raise TemplateError(f"수식 '{item['expect']}' 를 정확히 1번 찾아야 합니다(찾은 수 {len(found)}).")
    xml = pattern.sub(lambda match: match.group(1) + escape(item["replace"]) + match.group(2), xml)
    if "width_add" in item:
      xml = _widen_equation(xml, item["replace"], int(item["width_add"]))

  # 그림 설명에 남은 원본 그림 이름·크기를 지운다(로고 식별 정보, Q18)
  xml = PICTURE_COMMENT.sub("<hp:shapeComment>그림입니다.</hp:shapeComment>", xml)
  for item in spec.get("add_equations", []):
    xml = _add_equation(xml, item)
  prototype_spec = spec["prototype_row"]
  rows = result_rows(xml)
  if len(rows) - 1 != spec["sample_row_count"]:
    raise TemplateError(f"결과표 견본 행 수가 {spec['sample_row_count']} 가 아닙니다({len(rows) - 1}).")
  prototype = rows[1]
  texts = re.findall(r"<hp:t>([^<]*)</hp:t>", prototype)
  if texts != prototype_spec["expect"]:
    raise TemplateError(f"결과표 첫 견본 행 글이 다릅니다: {texts}")
  for text, key in zip(prototype_spec["expect"], prototype_spec["keys"]):
    prototype = prototype.replace(f"<hp:t>{escape(text)}</hp:t>", "<hp:t>{{" + key + "}}</hp:t>", 1)
  return replace_result_rows(xml, [prototype])


def _clean_content_hpf(hpf: str, title: str) -> str:
  hpf = re.sub(r"(<opf:title[^>]*>)[^<]*(</opf:title>)", lambda m: m.group(1) + escape(title) + m.group(2), hpf)
  for name in ("creator", "lastsaveby", "CreatedDate", "ModifiedDate", "date", "subject", "description", "keyword"):
    hpf = re.sub(
      rf'<opf:meta name="{name}" content="text">[^<]*</opf:meta>|<opf:meta name="{name}" content="text"/>',
      f'<opf:meta name="{name}" content="text"/>',
      hpf,
    )
  return hpf


def make_template(source: Path, spec_path: Path, out: Path) -> None:
  spec = json.loads(spec_path.read_text(encoding="utf-8"))
  with zipfile.ZipFile(source) as original:
    names = original.namelist()
    if names[0] != "mimetype" or SECTION not in names:
      raise TemplateError("HWPX 구조가 예상과 다릅니다(mimetype·section0.xml).")
    section = build_section(original.read(SECTION).decode("utf-8"), spec)
    replaced = {
      SECTION: section.encode("utf-8"),
      "Contents/content.hpf": _clean_content_hpf(original.read("Contents/content.hpf").decode("utf-8"), spec["content_title"]).encode("utf-8"),
      "Preview/PrvText.txt": b"",
      "Preview/PrvImage.png": transparent_png(),
      "BinData/image1.PNG": transparent_png(),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w") as result:
      for info in original.infolist():
        data = replaced.get(info.filename, original.read(info.filename))
        compress = zipfile.ZIP_STORED if info.filename == "mimetype" else zipfile.ZIP_DEFLATED
        result.writestr(zipfile.ZipInfo(info.filename, date_time=(2026, 12, 1, 0, 0, 0)), data, compress_type=compress)
  # 결과표 원형 행 확인(머리 + 원형 1행)
  with zipfile.ZipFile(out) as check:
    rows = result_rows(check.read(SECTION).decode("utf-8"))
  if len(rows) != 2:
    raise TemplateError("자리표시 양식 결과표가 머리 + 원형 1행이 아닙니다.")


def main() -> None:
  parser = argparse.ArgumentParser(description="구조안전확인서 자리표시 양식 만들기")
  parser.add_argument("--source", type=Path, required=True)
  parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC)
  parser.add_argument("--out", type=Path, required=True)
  args = parser.parse_args()
  if args.out.resolve() == args.source.resolve():
    raise SystemExit("--out 은 원본과 다른 경로여야 합니다.")
  make_template(args.source, args.spec, args.out)
  print(f"자리표시 양식: {args.out}")


if __name__ == "__main__":
  main()
