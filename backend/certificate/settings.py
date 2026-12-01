"""앱 서명 설정 읽기 (item 295, Codex 2차 검수).

서명란 값은 앱이 관리하는 설정 파일(Electron 사용자 데이터 폴더 certificate_settings.json)에서만 읽는다.
경로는 환경변수 KCC_BOARD_CERTIFICATE_SETTINGS 로 받는다. 파일 형식은 Electron 설정과 같은 camelCase 이다.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from backend.certificate.config import LOGO_MAX_BYTES, SIGNATURE_SETTINGS_ENV, SIGNATURE_SETTINGS_MAX_BYTES
from backend.certificate.model import CertificateRejected, SignatureSettings
from backend.certificate.png import PngError, validate_png

# 설정 파일 키 → SignatureSettings 필드
_FIELDS = {
  "officeAddress1": "office_address_1",
  "officeAddress2": "office_address_2",
  "officePhone": "office_phone",
  "engineerTitle": "engineer_title",
  "engineerName": "engineer_name",
}


def _read_limited(path: Path, limit: int) -> bytes:
  with path.open("rb") as file:
    data = file.read(limit + 1)
  if len(data) > limit:
    raise ValueError(f"파일 크기가 {limit} 바이트를 넘습니다: {path}")
  return data


def load_signature_settings() -> SignatureSettings:
  location = os.environ.get(SIGNATURE_SETTINGS_ENV, "")
  path = Path(location) if location else None
  if path is None or not path.is_file():
    raise CertificateRejected("SIGNATURE_SETTINGS_MISSING", "서명 설정이 없습니다. 「서명 설정」에서 입력하십시오.")
  try:
    data = json.loads(_read_limited(path, SIGNATURE_SETTINGS_MAX_BYTES).decode("utf-8"))
  except (OSError, ValueError) as error:
    raise CertificateRejected("SIGNATURE_SETTINGS_INVALID", f"서명 설정 파일을 읽지 못했습니다: {error}") from error
  if not isinstance(data, dict):
    raise CertificateRejected("SIGNATURE_SETTINGS_INVALID", "서명 설정 파일 형식이 올바르지 않습니다.")
  values: dict[str, str] = {}
  for key, field in _FIELDS.items():
    value = data.get(key)
    if not isinstance(value, str):
      raise CertificateRejected("SIGNATURE_SETTINGS_INVALID", f"서명 설정 {key} 값이 올바르지 않습니다.", fields=(field,))
    values[field] = value
  logo_path = data.get("logoPath")
  if logo_path is not None and not isinstance(logo_path, str):
    raise CertificateRejected("SIGNATURE_SETTINGS_INVALID", "서명 설정 로고 경로가 올바르지 않습니다.")
  logo: bytes | None = None
  if logo_path:
    try:
      logo = _read_limited(Path(logo_path), LOGO_MAX_BYTES)
      validate_png(logo)
    except (OSError, ValueError) as error:
      message = str(error) if isinstance(error, PngError) else f"로고 그림을 읽지 못했습니다: {error}"
      raise CertificateRejected("LOGO_INVALID", message) from error
  return SignatureSettings(**values, logo_png=logo)
