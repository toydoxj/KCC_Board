"""확인서 발급 호출자 확인 (item 295, Codex 3차 검수).

발급 API 는 서명 설정(사무소 주소·성명·로고)이 인쇄된 문서를 돌려주므로 Electron main 만 부를 수 있게 한다.
main 이 실행마다 만든 비밀값을 env(CERTIFICATE_TOKEN_ENV)로 받고, 요청 헤더(CERTIFICATE_TOKEN_HEADER)와 대조한다.
비밀값이 없거나 짧으면 발급 자체를 막는다(설정 누락을 허용으로 바꾸지 않음).
"""

from __future__ import annotations

import hmac
import os

from backend.certificate.config import CERTIFICATE_TOKEN_ENV, CERTIFICATE_TOKEN_MIN_LENGTH


class CertificateForbidden(Exception):
  """발급 자격이 없는 요청(HTTP 403)."""

  def __init__(self, code: str, message: str) -> None:
    super().__init__(message)
    self.code = code


def check_issue_token(provided: str | None) -> None:
  expected = os.environ.get(CERTIFICATE_TOKEN_ENV, "")
  if len(expected) < CERTIFICATE_TOKEN_MIN_LENGTH:
    raise CertificateForbidden("CERTIFICATE_TOKEN_NOT_CONFIGURED", "확인서 발급은 앱에서만 할 수 있습니다(발급 자격 설정 없음).")
  if not provided or not hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8")):
    raise CertificateForbidden("CERTIFICATE_FORBIDDEN", "확인서 발급 자격이 없는 요청입니다.")
