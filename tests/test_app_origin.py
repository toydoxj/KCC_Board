"""앱 화면 출처 확인·창 이동 제한 시험 (item 295, Codex 4차 검수).

renderer/electron/app-origin.cjs 를 node 로 실행한다.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

import pytest

from tests.certificate_fixtures import ROOT

MODULE = ROOT / "renderer/electron/app-origin.cjs"
SCRIPT = r"""
const m = require(process.argv[1]);
const out = {};
out.originApp = m.urlOrigin('kcc-board://kcc-board/help');
out.originDev = m.urlOrigin('http://127.0.0.1:3000/x?y=1');
out.originBad = m.urlOrigin('not a url');
out.packaged = m.appOrigins(true);
out.dev = m.appOrigins(false);
out.isAppPackaged = ['kcc-board://kcc-board/', 'http://127.0.0.1:3000/', 'https://example.com/', 'kcc-board://other/', 'file:///x'].map((url) => m.isAppUrl(url, m.appOrigins(true)));
// 창 이동 제한: 가짜 webContents 로 will-navigate·will-redirect·window.open 처리 확인
const listeners = {};
let openHandler = null;
const logs = [];
const contents = { on: (name, fn) => { listeners[name] = fn; }, setWindowOpenHandler: (fn) => { openHandler = fn; } };
m.restrictNavigation(contents, m.appOrigins(true), (line) => logs.push(line));
const navigate = (name, url) => { let prevented = false; listeners[name]({ preventDefault: () => { prevented = true; } }, url); return prevented; };
out.navApp = navigate('will-navigate', 'kcc-board://kcc-board/help');
out.navExternal = navigate('will-navigate', 'https://example.com/');
out.redirectExternal = navigate('will-redirect', 'http://127.0.0.1:3000/');
out.open = openHandler({ url: 'kcc-board://kcc-board/' });
out.logs = logs.length;
process.stdout.write(JSON.stringify(out));
"""


def _run() -> dict[str, Any]:
  node = shutil.which("node")
  if node is None:
    pytest.fail("node 가 없어 app-origin.cjs 시험을 실행할 수 없습니다.")
  completed = subprocess.run([node, "-e", SCRIPT, str(MODULE)], capture_output=True, text=True, encoding="utf-8", check=True)
  return json.loads(completed.stdout)


OUT = _run()


def test_url_origin() -> None:
  assert OUT["originApp"] == "kcc-board://kcc-board"
  assert OUT["originDev"] == "http://127.0.0.1:3000"
  assert OUT["originBad"] is None


def test_dev_origin_only_in_dev_mode() -> None:
  assert OUT["packaged"] == ["kcc-board://kcc-board"]
  assert OUT["dev"] == ["http://127.0.0.1:3000"]
  assert OUT["isAppPackaged"] == [True, False, False, False, False]


def test_restrict_navigation() -> None:
  assert OUT["navApp"] is False
  assert OUT["navExternal"] is True
  assert OUT["redirectExternal"] is True
  assert OUT["open"] == {"action": "deny"}
  assert OUT["logs"] == 3
