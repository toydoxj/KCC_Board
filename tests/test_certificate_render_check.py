"""구조안전확인서 렌더 대조 도구의 순수 부분 시험 (item 295, Task 7).

ieumoffice 렌더 자체는 맥 개발 도구로만 돌린다. 여기서는 PNG 비교·복원 값 읽기·도구 없음 처리만 본다.
"""

from __future__ import annotations

import struct
import zlib

import pytest

from backend.tools import certificate_render_check as tool


def _png(width: int, height: int, pixels: list[int]) -> bytes:
  raw = b"".join(b"\x00" + bytes(pixels[row * width:(row + 1) * width]) for row in range(height))

  def chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

  header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
  return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def test_pixel_difference_ratio() -> None:
  same = _png(2, 2, [0, 255, 255, 0])
  assert tool.pixel_difference(same, same) == (0, 4)
  assert tool.pixel_difference(same, _png(2, 2, [0, 255, 255, 255])) == (1, 4)


def test_pixel_difference_size_mismatch_raises() -> None:
  with pytest.raises(ValueError, match="크기"):
    tool.pixel_difference(_png(2, 2, [0] * 4), _png(1, 2, [0] * 2))


def test_values_from_expect_patterns() -> None:
  spec = {
    "text": [
      {"scope": None, "expect": "확인서 (1차)", "replace": "확인서 ({{round_no}}차)"},
      {"scope": "x", "expect": "중요도 (1)", "replace": "중요도 ({{importance_class}})"},
    ],
    "scripts": [{"expect": "F_a = 1.4", "replace": "F_a = @@fa@@"}],
  }
  assert tool.expect_values(spec) == {"round_no": "1", "importance_class": "1", "fa": "1.4"}


def test_missing_ieumoffice_exits_2(monkeypatch: pytest.MonkeyPatch, tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
  monkeypatch.setattr(tool.shutil, "which", lambda name: None)
  with pytest.raises(SystemExit) as stopped:
    tool.main(["--out", str(tmp_path)])
  assert stopped.value.code == 2
  assert "ieumoffice" in capsys.readouterr().err
