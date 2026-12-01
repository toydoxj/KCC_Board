"""로고 PNG 검사 (item 295, Codex 1차 검수).

PNG 덩이(chunk) CRC·IHDR·PLTE·IEND 를 확인하고 이미지 데이터를 끝까지 풀어 길이가 맞는지 본다.
행마다 스캔라인 필터 형식(0~4)을 확인하고, 팔레트 그림은 필터를 되돌려 모든 색 번호가
팔레트 안에 있는지 본다(Codex 2차 검수). 픽셀 수는 IHDR 단계에서 한 변 LOGO_MAX_SIDE_PX 로 제한한다.
정상으로 풀리는 PNG 만 확인서에 넣는다(손상 그림이 한글에서 깨지지 않게).
"""

from __future__ import annotations

import struct
import zlib

from backend.certificate.config import LOGO_MAX_BYTES, LOGO_MAX_SIDE_PX

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# 색 형식별 채널 수와 허용 비트 깊이(PNG 명세 11.2.2)
_COLOR_TYPES = {0: (1, (1, 2, 4, 8, 16)), 2: (3, (8, 16)), 3: (1, (1, 2, 4, 8)), 4: (2, (8, 16)), 6: (4, (8, 16))}
# Adam7 비월 패스(시작 열, 시작 행, 열 간격, 행 간격)
_ADAM7 = ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2))


class PngError(ValueError):
  pass


def _row_bytes(width: int, bits_per_pixel: int) -> int:
  return 1 + (width * bits_per_pixel + 7) // 8


def _expected_size(width: int, height: int, bits_per_pixel: int, interlace: int) -> int:
  if interlace == 0:
    return height * _row_bytes(width, bits_per_pixel)
  total = 0
  for start_x, start_y, step_x, step_y in _ADAM7:
    columns = (width - start_x + step_x - 1) // step_x if width > start_x else 0
    rows = (height - start_y + step_y - 1) // step_y if height > start_y else 0
    if columns and rows:
      total += rows * _row_bytes(columns, bits_per_pixel)
  return total


def _passes(width: int, height: int, interlace: int) -> list[tuple[int, int]]:
  """패스별 (열 수, 행 수). 비월이 아니면 한 패스."""
  if interlace == 0:
    return [(width, height)]
  result = []
  for start_x, start_y, step_x, step_y in _ADAM7:
    columns = (width - start_x + step_x - 1) // step_x if width > start_x else 0
    rows = (height - start_y + step_y - 1) // step_y if height > start_y else 0
    if columns and rows:
      result.append((columns, rows))
  return result


def _paeth(left: int, up: int, up_left: int) -> int:
  estimate = left + up - up_left
  distance_left, distance_up, distance_up_left = abs(estimate - left), abs(estimate - up), abs(estimate - up_left)
  if distance_left <= distance_up and distance_left <= distance_up_left:
    return left
  return up if distance_up <= distance_up_left else up_left


def _unfilter_row(kind: int, row: bytearray, previous: bytearray, step: int) -> None:
  """PNG 명세 9.2 필터를 되돌린다(row 를 제자리에서 바꿈). step = 한 픽셀 바이트 수(최소 1)."""
  if kind == 0:
    return
  for index in range(len(row)):
    left = row[index - step] if index >= step else 0
    up = previous[index]
    if kind == 1:
      predictor = left
    elif kind == 2:
      predictor = up
    elif kind == 3:
      predictor = (left + up) >> 1
    else:
      predictor = _paeth(left, up, previous[index - step] if index >= step else 0)
    row[index] = (row[index] + predictor) & 0xFF


def _check_scanlines(raw: bytes, header: tuple[int, int, int, int, int], palette_entries: int) -> None:
  """행 필터 형식을 확인하고, 팔레트 그림이면 색 번호가 팔레트 안에 있는지 확인한다."""
  width, height, depth, color, interlace = header
  bits_per_pixel = _COLOR_TYPES[color][0] * depth
  step = max(1, bits_per_pixel // 8)
  # 팔레트가 비트 깊이로 낼 수 있는 번호를 모두 덮으면 번호 검사가 필요 없다
  check_index = color == 3 and palette_entries < (1 << depth)
  position = 0
  for columns, rows in _passes(width, height, interlace):
    length = _row_bytes(columns, bits_per_pixel) - 1
    previous = bytearray(length)
    for _ in range(rows):
      kind = raw[position]
      if kind > 4:
        raise PngError(f"PNG 스캔라인 필터 형식이 올바르지 않습니다({kind}).")
      if check_index:
        row = bytearray(raw[position + 1:position + 1 + length])
        _unfilter_row(kind, row, previous, step)
        _check_indices(row, columns, depth, palette_entries)
        previous = row
      position += 1 + length


def _check_indices(row: bytearray, columns: int, depth: int, palette_entries: int) -> None:
  if depth == 8:
    largest = max(row[:columns])
  else:
    per_byte = 8 // depth
    mask = (1 << depth) - 1
    largest = max(
      (row[column // per_byte] >> (8 - depth * (column % per_byte + 1))) & mask for column in range(columns)
    )
  if largest >= palette_entries:
    raise PngError(f"PNG 색 번호({largest})가 팔레트 수({palette_entries})를 넘습니다.")


def validate_png(data: bytes) -> tuple[int, int]:
  """정상 PNG 이면 (가로, 세로) 픽셀 수를 돌려준다. 아니면 PngError."""
  if len(data) > LOGO_MAX_BYTES:
    raise PngError(f"로고 그림 크기가 {LOGO_MAX_BYTES // (1024 * 1024)}MB 를 넘습니다.")
  if not data.startswith(PNG_SIGNATURE):
    raise PngError("로고 그림은 PNG 파일이어야 합니다.")
  position = len(PNG_SIGNATURE)
  header: tuple[int, int, int, int, int] | None = None
  palette_entries = 0
  compressed = bytearray()
  ended = False
  while position < len(data):
    if position + 12 > len(data):
      raise PngError("PNG 덩이가 잘렸습니다.")
    length, kind = struct.unpack(">I4s", data[position:position + 8])
    body = data[position + 8:position + 8 + length]
    crc_end = position + 12 + length
    if crc_end > len(data) or len(body) != length:
      raise PngError("PNG 덩이가 잘렸습니다.")
    (crc,) = struct.unpack(">I", data[crc_end - 4:crc_end])
    if zlib.crc32(kind + body) != crc:
      raise PngError(f"PNG {kind.decode('latin1')} 덩이 CRC 가 맞지 않습니다.")
    if header is None and kind != b"IHDR":
      raise PngError("PNG 첫 덩이가 IHDR 이 아닙니다.")
    if kind == b"IHDR":
      if header is not None or length != 13:
        raise PngError("PNG IHDR 이 올바르지 않습니다.")
      width, height, depth, color, compression, filtering, interlace = struct.unpack(">IIBBBBB", body)
      if not (0 < width <= LOGO_MAX_SIDE_PX and 0 < height <= LOGO_MAX_SIDE_PX):
        raise PngError(f"로고 그림 픽셀 수는 한 변 {LOGO_MAX_SIDE_PX} 이하여야 합니다({width}x{height}).")
      if color not in _COLOR_TYPES or depth not in _COLOR_TYPES[color][1] or compression or filtering or interlace not in (0, 1):
        raise PngError("PNG 형식 값이 올바르지 않습니다.")
      header = (width, height, depth, color, interlace)
    elif kind == b"PLTE":
      _, _, depth, color, _ = header
      entries = length // 3
      if (
        palette_entries
        or compressed
        or color in (0, 4)
        or length % 3
        or not 1 <= entries <= 256
        or (color == 3 and entries > 1 << depth)
      ):
        raise PngError("PNG 팔레트(PLTE)가 올바르지 않습니다.")
      palette_entries = entries
    elif kind == b"IDAT":
      compressed += body
    elif kind == b"IEND":
      ended = crc_end == len(data)
      break
    position = crc_end
  if header is None or not ended:
    raise PngError("PNG 가 IEND 로 끝나지 않습니다.")
  width, height, depth, color, interlace = header
  if color == 3 and not palette_entries:
    raise PngError("팔레트 PNG 에 PLTE 덩이가 없습니다.")
  expected = _expected_size(width, height, _COLOR_TYPES[color][0] * depth, interlace)
  inflater = zlib.decompressobj()
  try:
    raw = inflater.decompress(bytes(compressed), expected + 1)
  except zlib.error as error:
    raise PngError(f"PNG 이미지 데이터를 풀지 못했습니다: {error}") from error
  if len(raw) != expected or not inflater.eof:
    raise PngError("PNG 이미지 데이터 길이가 맞지 않습니다.")
  _check_scanlines(raw, header, palette_entries)
  return width, height
