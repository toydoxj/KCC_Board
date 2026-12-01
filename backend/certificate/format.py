"""구조안전확인서 값 서식 (item 295). 채우기 단계는 숫자를 다시 서식하지 않는다(DY_Office V2 준용)."""

from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal

from backend.certificate.config import (
  DIGITS_FA_MAX,
  DIGITS_FACTOR,
  DIGITS_FP_KN,
  DIGITS_LIVE_LOAD,
  DIGITS_SDS,
  DIGITS_SEISMIC_S,
  DIGITS_ZONE_FACTOR,
  CERTIFICATE_SEISMIC_ZONE_FACTOR_MAX,
  CERTIFICATE_SEISMIC_ZONE_FACTOR_MIN,
)

# 0.01 단위 판정 허용 오차(부동소수 표현 오차만 흡수)
_ZONE_STEP_TOLERANCE = 1e-9


def zone_factor_printable(value: float) -> bool:
  """지진구역계수가 인쇄 자릿수(0.01 단위) 그대로 0.01~1.00 인지. 인쇄값이 입력값과 같아야 한다."""
  if not math.isfinite(value):
    return False
  scaled = value * 10**DIGITS_ZONE_FACTOR
  on_step = abs(scaled - round(scaled)) <= _ZONE_STEP_TOLERANCE
  return on_step and CERTIFICATE_SEISMIC_ZONE_FACTOR_MIN - _ZONE_STEP_TOLERANCE <= value <= CERTIFICATE_SEISMIC_ZONE_FACTOR_MAX + _ZONE_STEP_TOLERANCE


def format_fixed(value: float, digits: int) -> str:
  if not math.isfinite(value):
    raise ValueError(f"서식할 수 없는 값입니다: {value}")
  quantum = Decimal(1).scaleb(-digits)
  return str(Decimal(repr(value)).quantize(quantum, rounding=ROUND_HALF_UP))


def format_trimmed(value: float, digits: int) -> str:
  """소수 digits 자리로 반올림하고 끝 0 을 지우되 소수 1자리는 남긴다(1.0, 1.4, 1.12)."""
  text = format_fixed(value, digits).rstrip("0")
  return text + "0" if text.endswith(".") else text


def format_sds(value: float) -> str:
  return format_fixed(value, DIGITS_SDS)


def format_fa(value: float) -> str:
  return format_trimmed(value, DIGITS_FA_MAX)


def format_fp_kn(value: float) -> str:
  return format_fixed(value, DIGITS_FP_KN)


def format_factor(value: float) -> str:
  return format_fixed(value, DIGITS_FACTOR)


def format_s(value: float) -> str:
  # 입력값 그대로 보이도록 끝 0 을 지운다(0.22 → 0.22, 0.176 → 0.176)
  return format_trimmed(value, DIGITS_SEISMIC_S)


def format_live_load(value: float) -> str:
  return format_fixed(value, DIGITS_LIVE_LOAD)


def format_zone(value: float) -> str:
  return format_fixed(value, DIGITS_ZONE_FACTOR)


def format_mm(value: float) -> str:
  return format_fixed(value, 0)
