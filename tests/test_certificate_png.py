"""로고 PNG 검사 시험 (item 295, Codex 1차 검수: 손상 PNG 차단)."""

from __future__ import annotations

import struct
import zlib

import pytest

from backend.certificate.config import LOGO_MAX_BYTES, LOGO_MAX_SIDE_PX
from backend.certificate.png import PngError, validate_png


def _chunk(kind: bytes, data: bytes) -> bytes:
  return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def _png(width: int = 2, height: int = 2, color: int = 0, raw: bytes | None = None, interlace: int = 0, tail: bool = True) -> bytes:
  channels = {0: 1, 2: 3, 6: 4}[color]
  if raw is None:
    raw = b"".join(b"\x00" + bytes(width * channels) for _ in range(height))
  data = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, color, 0, 0, interlace))
  data += _chunk(b"IDAT", zlib.compress(raw))
  return data + (_chunk(b"IEND", b"") if tail else b"")


def test_valid_png() -> None:
  assert validate_png(_png()) == (2, 2)
  assert validate_png(_png(3, 1, color=6)) == (3, 1)


def test_adam7_png() -> None:
  # 2x2 비월: 패스 1(1x1)·패스 6(1x1)·패스 7(2x1) → 행 3개
  raw = b"\x00\x00" + b"\x00\x00" + b"\x00\x00\x00"
  assert validate_png(_png(2, 2, raw=raw, interlace=1)) == (2, 2)


@pytest.mark.parametrize(
  "data",
  [
    b"\x89PNG\r\n\x1a\n",
    _png(tail=False),
    _png(raw=b"\x00\x00"),
    _png()[:-5] + b"XXXXX",
    _png()[:24] + b"\x09" + _png()[25:],
  ],
  ids=["header-only", "no-iend", "short-data", "bad-iend-crc", "bad-ihdr-crc"],
)
def test_broken_png(data: bytes) -> None:
  with pytest.raises(PngError):
    validate_png(data)


def test_png_limits() -> None:
  with pytest.raises(PngError, match="크기"):
    validate_png(_png() + b"\x00" * LOGO_MAX_BYTES)
  wide = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", LOGO_MAX_SIDE_PX + 1, 1, 8, 0, 0, 0, 0))
  with pytest.raises(PngError, match="픽셀"):
    validate_png(wide + _chunk(b"IDAT", zlib.compress(b"")) + _chunk(b"IEND", b""))


# ── Codex 2차 검수: 스캔라인 필터·팔레트 검사 ──


def _palette_png(raw: bytes, width: int = 2, height: int = 2, depth: int = 8, palette: bytes | None = b"\x00\x00\x00\xff\xff\xff") -> bytes:
  data = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, depth, 3, 0, 0, 0))
  if palette is not None:
    data += _chunk(b"PLTE", palette)
  return data + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b"")


def test_valid_palette_png() -> None:
  # 색 번호 0·1 (팔레트 2색). Sub 필터(1)로 [0, 1] 을 [0, 1] 로 부호화
  raw = b"\x00\x00\x01" + b"\x01\x00\x01"
  assert validate_png(_palette_png(raw)) == (2, 2)
  # 1비트 깊이, 팔레트 2색이면 모든 번호가 유효
  assert validate_png(_palette_png(b"\x00\xc0\x00\x40", depth=1)) == (2, 2)


def test_bad_filter_byte() -> None:
  raw = b"\x00\x00\x00" + b"\x05\x00\x00"
  with pytest.raises(PngError, match="필터"):
    validate_png(_png(2, 2, raw=raw))


def test_palette_index_out_of_range() -> None:
  # 날값 1 은 범위 안이지만 Up 필터(2)를 되돌리면 1+1=2 → 2색 팔레트 밖
  raw = b"\x00\x01\x01" + b"\x02\x01\x00"
  with pytest.raises(PngError, match="팔레트 수"):
    validate_png(_palette_png(raw))
  # 2비트 깊이·3색 팔레트에서 번호 3
  with pytest.raises(PngError, match="팔레트 수"):
    validate_png(_palette_png(b"\x00\xc0\x00\x00", depth=2, palette=bytes(9)))


@pytest.mark.parametrize(
  "palette",
  [None, b"\x00\x00\x00\xff", b"", bytes(3 * 3)],
  ids=["missing", "not-multiple-of-3", "empty", "more-than-2^depth"],
)
def test_bad_palette(palette: bytes | None) -> None:
  depth = 1
  raw = b"\x00\x00" + b"\x00\x00"
  with pytest.raises(PngError, match="팔레트|PLTE"):
    validate_png(_palette_png(raw, depth=depth, palette=palette))


def test_palette_not_allowed_for_gray() -> None:
  data = _png()
  ihdr_end = 8 + 25
  with pytest.raises(PngError, match="PLTE"):
    validate_png(data[:ihdr_end] + _chunk(b"PLTE", bytes(6)) + data[ihdr_end:])
