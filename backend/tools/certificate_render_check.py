"""구조안전확인서 HWPX 렌더 대조 도구 (item 295, Task 7, 맥 개발용).

1. 복원 대조: 소유자 원본 사본(--original)의 견본 값으로 자리표시 양식을 채워 원본과 같은 그림이 나오는지 본다.
   견본 값은 원본 사본에서 읽기만 하고 저장소에는 두지 않는다.
2. 행 수 대조: API(/api/certificate/hwpx)로 n 행 확인서를 만들고 쪽 수·넘침 칸(check_layout)을 본다.
3. N.G 차단: N.G 행이 든 요청이 422 로 거부되는지 본다.

결과(HWPX·PNG·report.md)는 --out 폴더에만 쓴다. 원본은 읽기만 한다.
ieumoffice 가 없으면 종료 코드 2 로 멈춘다(조용히 건너뛰지 않음).

실행: python -m backend.tools.certificate_render_check --out <폴더> [--original <원본 사본.hwpx>]
"""

from __future__ import annotations

import argparse
import base64
import copy
import json
import os
import secrets
import re
import shutil
import struct
import subprocess
import sys
import zipfile
import zlib
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from backend.certificate.config import (
  CERTIFICATE_MAX_ROWS,
  CERTIFICATE_TOKEN_ENV,
  CERTIFICATE_TOKEN_HEADER,
  DEFAULT_TEMPLATE_DIR,
  SIGNATURE_SETTINGS_ENV,
  TEMPLATE_DIR_ENV,
  TEMPLATE_FILE_NAME,
)
from backend.certificate.hwpx_fill import CertificateDocument, fill_certificate
from backend.certificate.hwpx_layout import result_rows
from backend.tools.make_certificate_template import DEFAULT_SPEC, SECTION, make_template, source_values

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PAYLOAD = ROOT / "tests" / "fixtures" / "certificate" / "base_check_payload.json"
RENDER_SCALE = "1"
EXIT_TOOL_MISSING = 2
EXIT_CHECK_FAILED = 1
# 행 수 대조에 쓰는 가짜 개요·서명(실제 사무소 정보 아님)
FAKE_INFO = {
  "round_no": 1,
  "project_name": "시험 공사",
  "project_location": "가상시 가상구 1",
  "structure_type": "철근콘크리트 구조",
  "importance_class": "1",
  "seismic_zone_factor": 0.11,
}
# 앱 서명 설정 파일 형식(camelCase). 발급 API 는 이 파일에서만 서명을 읽는다
FAKE_SETTINGS = {
  "officeAddress1": "가상시 가상구 시험로 1",
  "officeAddress2": "시험빌딩 101호",
  "officePhone": "000-0000-0000",
  "engineerTitle": "건축구조기술사",
  "engineerName": "홍 길 동",
  "logoPath": None,
}
# 행마다 바꾸는 입력(STUD 간격·고정못 간격). 모두 anchorHeight 모드(지배 높이로 다시 계산)
ROW_VARIANTS: list[dict[str, int]] = [
  {"spacing_mm": 450, "anchor_spacing_mm": 300},
  {"spacing_mm": 400, "anchor_spacing_mm": 300},
  {"spacing_mm": 300, "anchor_spacing_mm": 300},
  {"spacing_mm": 450, "anchor_spacing_mm": 400},
  {"spacing_mm": 400, "anchor_spacing_mm": 400},
  {"spacing_mm": 300, "anchor_spacing_mm": 400},
  {"spacing_mm": 450, "anchor_spacing_mm": 450},
  {"spacing_mm": 400, "anchor_spacing_mm": 450},
]
NG_HEIGHT_MARGIN_MM = 500
FP_LOWER_BOUND_SPAN_MM = 2000


class RenderCheckError(RuntimeError):
  pass


# ---------- PNG 비교 (Pillow 없이 8비트 비월 없는 PNG 만 읽는다) ----------

def _paeth(a: int, b: int, c: int) -> int:
  p = a + b - c
  pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
  if pa <= pb and pa <= pc:
    return a
  return b if pb <= pc else c


def _decode_png(data: bytes) -> tuple[int, int, int, bytes]:
  if not data.startswith(b"\x89PNG\r\n\x1a\n"):
    raise ValueError("PNG 파일이 아닙니다.")
  position = 8
  idat = b""
  width = height = channels = 0
  while position < len(data):
    length, kind = struct.unpack(">I4s", data[position:position + 8])
    body = data[position + 8:position + 8 + length]
    if kind == b"IHDR":
      width, height, depth, color, _, _, interlace = struct.unpack(">IIBBBBB", body)
      channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(color, 0)
      if depth != 8 or interlace != 0 or channels == 0:
        raise ValueError(f"지원하지 않는 PNG 형식입니다(비트 {depth}, 색 {color}, 비월 {interlace}).")
    elif kind == b"IDAT":
      idat += body
    position += 12 + length
  raw = zlib.decompress(idat)
  stride = width * channels
  pixels = bytearray(height * stride)
  previous = bytearray(stride)
  for row in range(height):
    start = row * (stride + 1)
    kind = raw[start]
    line = bytearray(raw[start + 1:start + 1 + stride])
    for index in range(stride):
      left = line[index - channels] if index >= channels else 0
      up = previous[index]
      up_left = previous[index - channels] if index >= channels else 0
      if kind == 1:
        line[index] = (line[index] + left) & 0xFF
      elif kind == 2:
        line[index] = (line[index] + up) & 0xFF
      elif kind == 3:
        line[index] = (line[index] + ((left + up) >> 1)) & 0xFF
      elif kind == 4:
        line[index] = (line[index] + _paeth(left, up, up_left)) & 0xFF
      elif kind != 0:
        raise ValueError(f"PNG 필터 {kind} 를 알 수 없습니다.")
    pixels[row * stride:(row + 1) * stride] = line
    previous = line
  return width, height, channels, bytes(pixels)


def pixel_difference(first: bytes, second: bytes) -> tuple[int, int]:
  """(다른 화소 수, 전체 화소 수). 크기·형식이 다르면 예외."""
  w1, h1, c1, p1 = _decode_png(first)
  w2, h2, c2, p2 = _decode_png(second)
  if (w1, h1, c1) != (w2, h2, c2):
    raise ValueError(f"PNG 크기·형식이 다릅니다({w1}x{h1}x{c1} / {w2}x{h2}x{c2}).")
  different = sum(1 for index in range(0, len(p1), c1) if p1[index:index + c1] != p2[index:index + c1])
  return different, w1 * h1


# ---------- 복원 값 ----------

def _match_value(pattern: str, marker: str, text: str) -> tuple[str, str]:
  key_match = re.search(marker, pattern)
  if key_match is None:
    raise RenderCheckError(f"자리표시가 없는 규칙입니다: {pattern}")
  regex = re.escape(pattern[:key_match.start()]) + "(.*)" + re.escape(pattern[key_match.end():])
  value = re.fullmatch(regex, text, flags=re.S)
  if value is None:
    raise RenderCheckError(f"원본 글 '{text}' 가 규칙 '{pattern}' 과 맞지 않습니다.")
  return key_match.group(1), value.group(1)


def expect_values(spec: dict[str, Any]) -> dict[str, str]:
  """규칙의 expect(원본 글)에서 자리표시 키 값을 읽는다. 순번(at) 규칙은 source_values 가 원본에서 읽는다."""
  values: dict[str, str] = {}
  for item in spec["text"]:
    if "expect" in item:
      key, value = _match_value(item["replace"], r"\{\{([^}]+)\}\}", item["expect"])
      values[key] = value
  for item in spec["scripts"]:
    key, value = _match_value(item["replace"], r"@@([^@]+)@@", item["expect"])
    values[key] = value
  return values


def restore_document(original: Path, spec: dict[str, Any]) -> CertificateDocument:
  with zipfile.ZipFile(original) as archive:
    xml = archive.read(SECTION).decode("utf-8")
    logo = archive.read("BinData/image1.PNG")
  values = {**expect_values(spec), **source_values(xml, spec)}
  keys = spec["prototype_row"]["keys"]
  rows = []
  for row in result_rows(xml)[1:]:
    texts = re.findall(r"<hp:t>([^<]*)</hp:t>", row)
    if len(texts) != len(keys):
      raise RenderCheckError(f"원본 결과표 행의 글 칸 수가 {len(keys)} 가 아닙니다: {len(texts)}")
    rows.append(dict(zip(keys, texts)))
  return CertificateDocument(values=values, rows=rows, logo_png=logo)


# ---------- ieumoffice ----------

def _run(command: Sequence[str], stdin: str | None = None) -> str:
  completed = subprocess.run(command, input=stdin, capture_output=True, text=True, check=False)
  if completed.returncode != 0:
    raise RenderCheckError(f"{' '.join(command[:3])} 실패({completed.returncode}): {completed.stderr.strip() or completed.stdout.strip()}")
  return completed.stdout


def render(hwpx: Path, out_dir: Path) -> list[Path]:
  out_dir.mkdir(parents=True, exist_ok=True)
  _run(["ieumoffice", "render", str(hwpx), "--out", str(out_dir), "--scale", RENDER_SCALE])
  pages = sorted(out_dir.glob(f"{hwpx.stem}-*.png"))
  if not pages:
    raise RenderCheckError(f"렌더 결과 PNG 가 없습니다: {hwpx}")
  return pages


def check_layout(hwpx: Path) -> str:
  output = _run(["ieumoffice", "hwp", "apply", str(hwpx), "--ops", "-", "--dry-run"], stdin='[{"op":"check_layout"}]')
  match = re.search(r'"output":"((?:[^"\\]|\\.)*)"', output)
  if match is None:
    raise RenderCheckError(f"check_layout 결과를 읽지 못했습니다: {output.strip()}")
  return json.loads(f'"{match.group(1)}"')


# ---------- API ----------

def _client() -> Any:
  from fastapi.testclient import TestClient

  from backend.api.main import create_app
  from backend.engine.repository import JsonSeedRepository

  # 발급은 실행별 비밀값 헤더가 맞아야 한다(Electron main 과 같은 방식). 이 실행 전용 난수를 env 와 헤더에 같이 쓴다
  token = secrets.token_hex(32)
  os.environ[CERTIFICATE_TOKEN_ENV] = token
  return TestClient(create_app(JsonSeedRepository(ROOT / "data" / "seed")), headers={CERTIFICATE_TOKEN_HEADER: token})


def _payload(path: Path, **overrides: Any) -> dict[str, Any]:
  data = json.loads(path.read_text(encoding="utf-8"))
  data.pop("_source", None)
  for key, value in overrides.items():
    data[key] = copy.deepcopy(value)
  return data


def export_rows(client: Any, payload_path: Path, count: int) -> tuple[int, dict[str, Any]]:
  rows = [
    {"check": _payload(payload_path, **ROW_VARIANTS[index % len(ROW_VARIANTS)]), "calculation_mode": "anchorHeight", "runner": "77x40x0.8"}
    for index in range(count)
  ]
  response = client.post("/api/certificate/hwpx", json={"info": FAKE_INFO, "rows": rows})
  return response.status_code, response.json()


def export_ng(client: Any, payload_path: Path) -> tuple[int, dict[str, Any]]:
  check = client.post("/api/check", json=_payload(payload_path)).json()["data"]
  rows = [
    {"check": _payload(payload_path), "calculation_mode": "anchorHeight", "runner": "77x40x0.8"},
    {
      "check": _payload(payload_path, span_mm=check["anchor_max_height_mm"] + NG_HEIGHT_MARGIN_MM),
      "calculation_mode": "heightCheck",
      "runner": "77x40x0.8",
    },
  ]
  response = client.post("/api/certificate/hwpx", json={"info": FAKE_INFO, "rows": rows})
  return response.status_code, response.json()


# ---------- 실행 ----------

def _row_counts(text: str) -> list[int]:
  counts = sorted({int(value) for value in text.split(",") if value.strip()})
  if not counts or counts[0] < 1:
    raise RenderCheckError("--rows 는 1 이상 정수 목록이어야 합니다.")
  return counts


def run_checks(args: argparse.Namespace) -> list[str]:
  out: Path = args.out
  out.mkdir(parents=True, exist_ok=True)
  spec = json.loads(args.spec.read_text(encoding="utf-8"))
  report = ["# 구조안전확인서 렌더 대조", "", f"- 양식: `{args.template.name}`", f"- 1쪽 행 수 상한(config): {CERTIFICATE_MAX_ROWS}", ""]
  failures: list[str] = []

  if args.original:
    # 복원 대조용 양식은 원본에 없는 더한 수식(add_equations)과 원본 수식 뒤에 값을 덧붙인 규칙(width_add,
    # 상·하한 수치) 없이 원본에서 다시 만든다
    restore_spec = {
      **spec,
      "scripts": [item for item in spec["scripts"] if "width_add" not in item],
      "add_equations": [],
    }
    restore_spec_path = out / "restore_spec.json"
    restore_spec_path.write_text(json.dumps(restore_spec, ensure_ascii=False), encoding="utf-8")
    restore_template = out / "restore_template.hwpx"
    make_template(args.original, restore_spec_path, restore_template)
    restored = out / "restore.hwpx"
    restored.write_bytes(fill_certificate(restore_template.read_bytes(), restore_document(args.original, restore_spec)))
    original_copy = out / "original_copy.hwpx"
    shutil.copyfile(args.original, original_copy)
    restored_pages = render(restored, out / "restore")
    original_pages = render(original_copy, out / "original")
    report += ["## 복원 대조", "", "| 쪽 | 다른 화소 | 전체 화소 | 비율 |", "|---|---|---|---|"]
    if len(restored_pages) != len(original_pages):
      failures.append(f"복원본 쪽 수 {len(restored_pages)} ≠ 원본 {len(original_pages)}")
    for page, (left, right) in enumerate(zip(original_pages, restored_pages), start=1):
      different, total = pixel_difference(left.read_bytes(), right.read_bytes())
      report.append(f"| {page} | {different} | {total} | {different / total:.6f} |")
      if different:
        failures.append(f"복원본 {page}쪽 화소 차이 {different}")
    report.append("")

  # API 도 같은 양식을 쓰게 한다(복원 대조와 행 수 대조가 다른 양식을 보지 않게)
  os.environ[TEMPLATE_DIR_ENV] = str(args.template.resolve().parent)
  settings_path = out / "certificate_settings.json"
  settings_path.write_text(json.dumps(FAKE_SETTINGS, ensure_ascii=False), encoding="utf-8")
  os.environ[SIGNATURE_SETTINGS_ENV] = str(settings_path)
  client = _client()
  report += ["## 행 수 대조", "", "| 행 | API | 쪽 수 | check_layout |", "|---|---|---|---|"]
  for count in _row_counts(args.rows):
    status, body = export_rows(client, args.payload, count)
    if status != 200:
      code = body.get("error", {}).get("code")
      report.append(f"| {count} | {status} {code} | - | - |")
      if count <= CERTIFICATE_MAX_ROWS:
        failures.append(f"{count}행 API 거부: {code}")
      continue
    hwpx = out / f"rows-{count}.hwpx"
    hwpx.write_bytes(base64.b64decode(body["data"]["file_base64"]))
    pages = render(hwpx, out / f"rows-{count}")
    layout = check_layout(hwpx)
    report.append(f"| {count} | 200 | {len(pages)} | {layout} |")
    if len(pages) != 1:
      failures.append(f"{count}행 쪽 수 {len(pages)}")
    if not layout.startswith("Every table cell's text fits"):
      failures.append(f"{count}행 넘침 칸: {layout}")
  report.append("")

  # Fp 하한 지배 사례(z/h = 0): 기본식 값과 최종값이 나뉘어 인쇄되는지 그림으로 본다
  low_row = {
    "check": _payload(args.payload, span_mm=FP_LOWER_BOUND_SPAN_MM, seismic={**_payload(args.payload)["seismic"], "z_over_h": 0.0}),
    "calculation_mode": "heightCheck",
    "runner": "77x40x0.8",
  }
  response = client.post("/api/certificate/hwpx", json={"info": FAKE_INFO, "rows": [low_row]})
  if response.status_code != 200:
    failures.append(f"Fp 하한 사례 API 거부: {response.text}")
  else:
    low = out / "fp-lower-bound.hwpx"
    low.write_bytes(base64.b64decode(response.json()["data"]["file_base64"]))
    pages = render(low, out / "fp-lower-bound")
    report += ["## Fp 하한 지배 사례", "", f"- z/h 0, 높이 {FP_LOWER_BOUND_SPAN_MM}mm: 쪽 수 {len(pages)}, check_layout {check_layout(low)}", ""]

  status, body = export_ng(client, args.payload)
  (out / "ng-blocked.json").write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
  report += ["## N.G 차단", "", f"- 상태 {status}, 오류 {json.dumps(body.get('error'), ensure_ascii=False)}", ""]
  if status != 422 or body.get("error", {}).get("code") != "NG_ROW":
    failures.append(f"N.G 행이 차단되지 않음(상태 {status})")

  report += ["## 판정", "", "통과" if not failures else "실패: " + "; ".join(failures), ""]
  (out / "report.md").write_text("\n".join(report), encoding="utf-8")
  return failures


def main(argv: Sequence[str] | None = None) -> None:
  parser = argparse.ArgumentParser(description="구조안전확인서 HWPX 렌더 대조(맥 개발용)")
  parser.add_argument("--out", type=Path, required=True)
  parser.add_argument("--original", type=Path, default=None, help="소유자 원본 사본(읽기만 함)")
  parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE_DIR / TEMPLATE_FILE_NAME)
  parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC)
  parser.add_argument("--payload", type=Path, default=DEFAULT_PAYLOAD)
  parser.add_argument("--rows", default=f"1,3,5,{CERTIFICATE_MAX_ROWS}")
  args = parser.parse_args(argv)
  if args.template.name != TEMPLATE_FILE_NAME:
    raise SystemExit(f"--template 파일 이름은 {TEMPLATE_FILE_NAME} 이어야 합니다(API 가 폴더에서 이 이름으로 읽음).")
  if shutil.which("ieumoffice") is None:
    print("ieumoffice 명령을 찾지 못함. IeumOffice CLI 를 설치하고 PATH 에 넣은 뒤 다시 실행함.", file=sys.stderr)
    raise SystemExit(EXIT_TOOL_MISSING)
  if args.original and args.original.resolve().parent == args.out.resolve():
    raise SystemExit("--out 은 원본이 있는 폴더와 달라야 합니다.")
  failures = run_checks(args)
  print((args.out / "report.md").read_text(encoding="utf-8"))
  if failures:
    raise SystemExit(EXIT_CHECK_FAILED)


if __name__ == "__main__":
  main()
