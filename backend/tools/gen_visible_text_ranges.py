"""확인서 필수 입력의 「식별 가능한 글자」 범위표 생성 CLI (item 301, Codex 1차).

백엔드 model._blank 를 모든 코드 포인트에 적용해 글자로 보는 범위를 JSON 으로 낸다.
화면(renderer/src/lib/certificate.ts hasVisibleText)은 이 표만 쓴다. 그래서 Electron(JS 엔진)과
백엔드 Python 의 유니코드 판수가 달라도 화면 판정이 백엔드와 같다.
Python 유니코드 판수가 바뀌면 tests/test_certificate_renderer.py 가 실패하므로 이 CLI 를 다시 실행한다.
"""

from __future__ import annotations

import argparse
import json
import unicodedata
from pathlib import Path

from backend.certificate.model import _blank

DEFAULT_OUTPUT = Path("renderer/src/lib/visible-text-ranges.json")
CODE_POINT_LIMIT = 0x110000


def visible_ranges() -> list[list[int]]:
  ranges: list[list[int]] = []
  start: int | None = None
  for code in range(CODE_POINT_LIMIT):
    visible = not _blank(chr(code))
    if visible and start is None:
      start = code
    elif not visible and start is not None:
      ranges.append([start, code - 1])
      start = None
  if start is not None:
    ranges.append([start, CODE_POINT_LIMIT - 1])
  return ranges


def table() -> dict[str, object]:
  return {
    "_source": "backend/tools/gen_visible_text_ranges.py 생성. 손으로 고치지 않음",
    "unicodeVersion": unicodedata.unidata_version,
    "ranges": visible_ranges(),
  }


def render(data: dict[str, object]) -> str:
  # 범위 한 쌍을 한 줄에 써서 diff 를 읽기 쉽게 한다
  ranges = ",\n".join(f"    [{low}, {high}]" for low, high in data["ranges"])  # type: ignore[misc]
  return (
    "{\n"
    f'  "_source": {json.dumps(data["_source"], ensure_ascii=False)},\n'
    f'  "unicodeVersion": {json.dumps(data["unicodeVersion"])},\n'
    f'  "ranges": [\n{ranges}\n  ]\n'
    "}\n"
  )


def main() -> None:
  parser = argparse.ArgumentParser(description="확인서 필수 입력 글자 범위표(JSON)를 만든다.")
  parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help="출력 JSON 경로")
  args = parser.parse_args()
  output = Path(args.output)
  output.write_text(render(table()), encoding="utf-8", newline="\n")
  print(f"{output} 작성 (Unicode {unicodedata.unidata_version})")


if __name__ == "__main__":
  main()
