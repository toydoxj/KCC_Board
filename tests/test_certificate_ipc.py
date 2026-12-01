"""구조안전확인서 IPC 도우미 시험 (item 295, Task 5·Codex 검수).

electron/certificate-ipc.cjs 의 함수(설정·프로젝트 파일 검사, 파일 이름·경로, PNG 검사, 발급+저장)를 node 로 실행한다.
대화상자는 가짜 함수로 바꾼다. 실제 Electron 대화상자 동작은 Electron 실행으로 확인한다.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

from fastapi.testclient import TestClient

from backend.api.main import create_app
from backend.engine.repository import JsonSeedRepository
import pytest

from tests.certificate_fixtures import FAKE_TOKEN, ROOT, SETTINGS_ENV, TOKEN_ENV, TOKEN_HEADERS, base_check_payload, write_fake_settings

MODULE = ROOT / "renderer/electron/certificate-ipc.cjs"

SCRIPT = r"""
const m = require(process.argv[1]);
const input = JSON.parse(process.argv[2]);
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const zlib = require('node:zlib');
const out = {};
const tryRun = (fn) => { try { return { ok: fn() }; } catch (error) { return { error: error.message }; } };
const tryAsync = async (fn) => { try { return { ok: await fn() }; } catch (error) { return { error: error.message }; } };

out.name = m.safeFileName('공사:1/2', 'x', 'hwpx');
out.nameKeep = m.safeFileName('a.HWPX', 'x', 'hwpx');
out.nameFallback = m.safeFileName('  ', '구조안전확인서', 'kccc.json');
const settings = { officeAddress1: '가상 1', officeAddress2: '가상 2', officePhone: '000', engineerTitle: '직함', engineerName: '홍 길 동', logoPath: '' };
out.settings = tryRun(() => m.validateSettings(settings));
out.settingsMissing = tryRun(() => m.validateSettings({ ...settings, engineerName: 3 }));
out.settingsTooLong = tryRun(() => m.validateSettings({ ...settings, officePhone: 'x'.repeat(37) }));
out.settingsAtLimit = tryRun(() => m.validateSettings({ ...settings, officePhone: 'x'.repeat(36) }).officePhone.length);

// 프로젝트 파일 스키마
const project = input.project;
out.project = tryRun(() => m.validateProject(project).rows.length);
const withInfo = (patch) => ({ ...project, info: { ...project.info, ...patch } });
const withRow = (patch) => ({ ...project, rows: [{ ...project.rows[0], ...patch }] });
const withCheck = (patch) => withRow({ check: { ...project.rows[0].check, ...patch } });
out.projectBad = {
  format: tryRun(() => m.validateProject({ ...project, format: 'other' })),
  info: tryRun(() => m.validateProject({ ...project, info: null })),
  round0: tryRun(() => m.validateProject(withInfo({ roundNo: 0 }))),
  roundFraction: tryRun(() => m.validateProject(withInfo({ roundNo: 1.5 }))),
  zoneNaN: tryRun(() => m.validateProject(withInfo({ seismicZoneFactor: 'x' }))),
  zoneLarge: tryRun(() => m.validateProject(withInfo({ seismicZoneFactor: 2 }))),
  round1000: tryRun(() => m.validateProject(withInfo({ roundNo: 1000 }))),
  zoneOver1: tryRun(() => m.validateProject(withInfo({ seismicZoneFactor: 1.01 }))),
  zoneMilli: tryRun(() => m.validateProject(withInfo({ seismicZoneFactor: 0.001 }))),
  zoneThird: tryRun(() => m.validateProject(withInfo({ seismicZoneFactor: 0.115 }))),
  importance: tryRun(() => m.validateProject(withInfo({ importanceClass: '9' }))),
  nameLong: tryRun(() => m.validateProject(withInfo({ projectName: '가'.repeat(61) }))),
  rowsMany: tryRun(() => m.validateProject({ ...project, rows: Array(8).fill(project.rows[0]) })),
  mode: tryRun(() => m.validateProject(withRow({ calculationMode: 'x' }))),
  runnerLong: tryRun(() => m.validateProject(withRow({ runner: 'x'.repeat(14) }))),
  checkEmpty: tryRun(() => m.validateProject(withRow({ check: {} }))),
  spanNegative: tryRun(() => m.validateProject(withCheck({ span_mm: -1 }))),
  seismicS: tryRun(() => m.validateProject(withCheck({ seismic: { ...project.rows[0].check.seismic, S: Infinity } }))),
};
out.request = m.certificateApiRequest(m.validateProject(project));
// 경계값(Codex 3차): 차수 999·Z 1 은 받는다
out.infoEdge = tryRun(() => m.validateProject(withInfo({ roundNo: 999, seismicZoneFactor: 1 })).info);
out.zoneMin = tryRun(() => m.validateProject(withInfo({ seismicZoneFactor: 0.01 })).info.seismicZoneFactor);

// PNG 검사
const crcChunk = (kind, data) => {
  const head = Buffer.alloc(4); head.writeUInt32BE(data.length);
  const body = Buffer.concat([Buffer.from(kind, 'latin1'), data]);
  const crc = Buffer.alloc(4); crc.writeUInt32BE(zlib.crc32(body));
  return Buffer.concat([head, body, crc]);
};
const ihdr = (w, h) => { const b = Buffer.alloc(13); b.writeUInt32BE(w, 0); b.writeUInt32BE(h, 4); b[8] = 8; b[9] = 0; return b; };
const sig = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
const goodPng = Buffer.concat([sig, crcChunk('IHDR', ihdr(2, 2)), crcChunk('IDAT', zlib.deflateSync(Buffer.alloc(6))), crcChunk('IEND', Buffer.alloc(0))]);
out.goodPngLength = goodPng.length;
out.png = {
  ok: tryRun(() => m.validatePng(goodPng)),
  headerOnly: tryRun(() => m.validatePng(Buffer.concat([sig, crcChunk('IHDR', ihdr(2, 2))]))),
  shortData: tryRun(() => m.validatePng(Buffer.concat([sig, crcChunk('IHDR', ihdr(2, 2)), crcChunk('IDAT', zlib.deflateSync(Buffer.alloc(2))), crcChunk('IEND', Buffer.alloc(0))]))),
  badCrc: tryRun(() => { const b = Buffer.from(goodPng); b[20] ^= 1; return m.validatePng(b); }),
  wide: tryRun(() => m.validatePng(Buffer.concat([sig, crcChunk('IHDR', ihdr(m.LOGO_MAX_SIDE_PX + 1, 1)), crcChunk('IDAT', zlib.deflateSync(Buffer.alloc(0))), crcChunk('IEND', Buffer.alloc(0))]))),
  badFilter: tryRun(() => m.validatePng(Buffer.concat([sig, crcChunk('IHDR', ihdr(2, 2)), crcChunk('IDAT', zlib.deflateSync(Buffer.from([0, 0, 0, 5, 0, 0]))), crcChunk('IEND', Buffer.alloc(0))]))),
};
// 팔레트 PNG(색 형식 3). Codex 2차 검수: 필터를 되돌린 색 번호·PLTE 형식 검사
const paletteIhdr = (depth) => { const b = ihdr(2, 2); b[8] = depth; b[9] = 3; return b; };
const palettePng = (raw, depth = 8, palette = Buffer.alloc(6)) => Buffer.concat([
  sig, crcChunk('IHDR', paletteIhdr(depth)), ...(palette ? [crcChunk('PLTE', palette)] : []),
  crcChunk('IDAT', zlib.deflateSync(Buffer.from(raw))), crcChunk('IEND', Buffer.alloc(0)),
]);
out.palette = {
  ok: tryRun(() => m.validatePng(palettePng([0, 0, 1, 1, 0, 1]))),
  okOneBit: tryRun(() => m.validatePng(palettePng([0, 0xc0, 0, 0x40], 1))),
  // Up 필터를 되돌리면 1+1=2 → 2색 팔레트 밖
  indexUp: tryRun(() => m.validatePng(palettePng([0, 1, 1, 2, 1, 0]))),
  indexTwoBit: tryRun(() => m.validatePng(palettePng([0, 0xc0, 0, 0], 2, Buffer.alloc(9)))),
  missing: tryRun(() => m.validatePng(palettePng([0, 0, 0, 0], 1, null))),
  notMultiple: tryRun(() => m.validatePng(palettePng([0, 0, 0, 0], 1, Buffer.alloc(4)))),
  tooMany: tryRun(() => m.validatePng(palettePng([0, 0, 0, 0], 1, Buffer.alloc(9)))),
  gray: tryRun(() => m.validatePng(Buffer.concat([sig, crcChunk('IHDR', ihdr(2, 2)), crcChunk('PLTE', Buffer.alloc(6)), crcChunk('IDAT', zlib.deflateSync(Buffer.alloc(6))), crcChunk('IEND', Buffer.alloc(0))]))),
};
// 프로젝트 저장 바이트 상한·appVersion 길이
out.projectBytes = tryRun(() => m.projectFileBytes(m.validateProject(project)).length > 0);
out.projectBytesBig = tryRun(() => {
  const big = m.validateProject(structuredClone(project));
  big.rows[0].check.extra = 'x'.repeat(m.PROJECT_MAX_BYTES);
  return m.projectFileBytes(big).length;
});
out.appVersionLong = tryRun(() => m.validateProject({ ...project, appVersion: 'x'.repeat(33) }));
out.appVersionNumber = tryRun(() => m.validateProject({ ...project, appVersion: 5 }));

(async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'kcc-cert-'));
  try {
    fs.writeFileSync(path.join(dir, 'ok.png'), goodPng);
    fs.writeFileSync(path.join(dir, 'big.png'), Buffer.concat([goodPng, Buffer.alloc(m.LOGO_MAX_BYTES)]));
    out.readPng = {
      ok: await tryAsync(async () => (await m.readPng(path.join(dir, 'ok.png'))).length),
      big: await tryAsync(() => m.readPng(path.join(dir, 'big.png'))),
    };
    out.logoChosen = tryRun(() => m.checkLogoPath('/a.png', new Set(['/a.png']), null));
    out.logoCurrent = tryRun(() => m.checkLogoPath('/b.png', new Set(), '/b.png'));
    out.logoNone = tryRun(() => m.checkLogoPath(null, new Set(), '/b.png'));
    out.logoOther = tryRun(() => m.checkLogoPath('/etc/c.png', new Set(['/a.png']), '/b.png'));

    const target = path.join(dir, 'settings.json');
    fs.writeFileSync(target, 'old');
    // 다른 사람이 둔 임시 파일 이름은 건드리지 않는다
    fs.writeFileSync(path.join(dir, 'other.tmp'), 'keep');
    m.writeAtomic(target, 'new');
    out.atomic = fs.readFileSync(target, 'utf-8');
    // 이름 바꾸기가 실패하면(대상이 폴더) 이 호출이 만든 임시 파일만 지운다
    const folderTarget = path.join(dir, 'folder-target');
    fs.mkdirSync(folderTarget);
    out.atomicFail = tryRun(() => m.writeAtomic(folderTarget, 'x'));
    out.atomicLeft = fs.readdirSync(dir).filter((name) => name.endsWith('.tmp') && name !== 'other.tmp').length;
    out.atomicOtherKept = fs.readFileSync(path.join(dir, 'other.tmp'), 'utf-8');
    fs.rmSync(path.join(dir, 'other.tmp'));

    // 등록된 IPC 처리기: 발급 비밀값 헤더, 손상된 서명 설정 복구
    const handlers = {};
    const userData = path.join(dir, 'user-data');
    fs.mkdirSync(userData);
    // 등록된 메인 창·최상위 프레임(앱 출처) 가짜 객체. 처리기 호출 event 는 이 창에서 온 것으로 만든다
    const appOrigin = 'kcc-board://kcc-board';
    const mainContents = { id: 1 };
    const mainWindow = { webContents: mainContents, isDestroyed: () => false };
    const topFrame = (url) => ({ parent: null, url });
    const appEvent = () => ({ sender: mainContents, senderFrame: topFrame(`${appOrigin}/`) });
    const fakeElectron = {
      getMainWindow: () => mainWindow,
      allowedOrigins: [appOrigin],
      app: { getPath: () => userData },
      BrowserWindow: { fromWebContents: () => null },
      dialog: {},
      ipcMain: { removeHandler: () => {}, handle: (channel, handler) => { handlers[channel] = handler; } },
      appendLog: () => {},
      apiBaseUrl: () => 'http://127.0.0.1:9',
    };
    out.registerNoToken = tryRun(() => m.registerCertificateHandlers(fakeElectron));
    const token = m.createCertificateToken();
    out.tokenLength = token.length;
    out.tokenDiffers = token !== m.createCertificateToken();
    m.registerCertificateHandlers({ ...fakeElectron, certificateToken: token });
    const settingsFile = path.join(userData, 'certificate_settings.json');
    fs.writeFileSync(settingsFile, '{broken');
    out.loadBroken = await handlers['load-certificate-settings'](appEvent());
    const goodSettings = { officeAddress1: '가상시 1', officeAddress2: '101호', officePhone: '000-0000-0000', engineerTitle: '건축구조기술사', engineerName: '홍 길 동', logoPath: null };
    out.saveOverBroken = await handlers['save-certificate-settings'](appEvent(), goodSettings);
    out.savedSettings = JSON.parse(fs.readFileSync(settingsFile, 'utf-8'));
    // 기존 로고 재사용을 요청하면 현재 설정을 읽어야 하므로 손상 파일은 오류로 알린다
    fs.writeFileSync(settingsFile, '{broken');
    out.saveReuseBroken = await handlers['save-certificate-settings'](appEvent(), { ...goodSettings, logoPath: '/old.png' });
    // 호출 출처 검사(Codex 4차): 다른 창·하위 프레임·외부 출처·개발 출처(배포 목록)·창 없음은 처리하지 않는다
    fs.writeFileSync(settingsFile, JSON.stringify(goodSettings));
    const load = (event) => handlers['load-certificate-settings'](event);
    out.senderApp = await load(appEvent());
    out.senderOtherWindow = await load({ sender: { id: 2 }, senderFrame: topFrame(`${appOrigin}/`) });
    out.senderChildFrame = await load({ sender: mainContents, senderFrame: { parent: {}, url: `${appOrigin}/` } });
    out.senderExternal = await load({ sender: mainContents, senderFrame: topFrame('https://example.com/') });
    out.senderDevOrigin = await load({ sender: mainContents, senderFrame: topFrame('http://127.0.0.1:3000/') });
    out.senderNoFrame = await load({ sender: mainContents, senderFrame: null });
    out.saveExternal = await handlers['save-certificate-settings'](
      { sender: mainContents, senderFrame: topFrame('https://example.com/') }, { ...goodSettings, engineerName: '바뀜' },
    );
    out.saveExternalUnchanged = JSON.parse(fs.readFileSync(settingsFile, 'utf-8')).engineerName;
    out.registerNoWindow = tryRun(() => m.registerCertificateHandlers({ ...fakeElectron, certificateToken: token, getMainWindow: undefined }));
    const captured = [];
    const realFetch = globalThis.fetch;
    globalThis.fetch = async (url, init) => {
      captured.push({ url, headers: init.headers });
      return { json: async () => ({ success: false, data: null, error: { code: 'NG_ROW', message: 'N.G' } }) };
    };
    try {
      await handlers['export-certificate-hwpx'](appEvent(), { project });
    } finally {
      globalThis.fetch = realFetch;
    }
    out.exportHeader = captured.length === 1 && captured[0].headers[m.CERTIFICATE_TOKEN_HEADER] === token;

    out.projectPath = m.withExtension('/x/현장.json', 'kccc.json', '.json');
    out.projectPathKeep = m.withExtension('/x/현장.kccc.json', 'kccc.json', '.json');
    out.hwpxPath = m.withExtension('/x/확인서', 'hwpx');
    out.hwpxPathKeep = m.withExtension('/x/확인서.HWPX', 'hwpx');

    // 프로젝트 파일 읽기: 크기 상한·스키마
    const projectPath = path.join(dir, 'p.kccc.json');
    fs.writeFileSync(projectPath, JSON.stringify(project));
    out.readProject = await tryAsync(async () => (await m.readProjectFile(projectPath)).rows.length);
    const bigPath = path.join(dir, 'big.kccc.json');
    fs.writeFileSync(bigPath, ' '.repeat(m.PROJECT_MAX_BYTES + 1));
    out.readProjectBig = await tryAsync(() => m.readProjectFile(bigPath));
    const brokenPath = path.join(dir, 'broken.kccc.json');
    fs.writeFileSync(brokenPath, '{');
    out.readProjectBroken = await tryAsync(() => m.readProjectFile(brokenPath));
    out.readProjectDir = await tryAsync(() => m.readProjectFile(dir));

    // 발급+저장: API 거부면 저장하지 않음, 성공이면 고른 경로(+확장자)에 저장, 확장자 보정 경로 충돌은 거부
    const hwpx = Buffer.from('PK\u0003\u0004rest').toString('base64');
    const okPost = async () => ({ success: true, data: { file_base64: hwpx, suggested_file_name: '구조안전확인서_시험_1차.hwpx' }, error: null });
    const rejectPost = async () => ({ success: false, data: null, error: { code: 'NG_ROW', message: '1행 검토 결과가 N.G 입니다.' } });
    const saveAs = (name) => async () => path.join(dir, name);
    const issue = (post, choose) => m.issueCertificate({ request: out.request, postJson: post, choosePath: choose });
    out.issueRejected = await issue(rejectPost, saveAs('no.hwpx'));
    out.issueRejectedWritten = fs.existsSync(path.join(dir, 'no.hwpx'));
    out.issueOk = await issue(okPost, saveAs('확인서'));
    out.issueOkWritten = fs.existsSync(path.join(dir, '확인서.hwpx'));
    out.issueConflict = await issue(okPost, saveAs('확인서'));
    out.issueCanceled = await issue(okPost, async () => null);
  } finally {
    fs.rmSync(dir, { recursive: true });
  }
  process.stdout.write(JSON.stringify(out));
})();
"""


def _project() -> dict[str, Any]:
  check = base_check_payload()
  return {
    "format": "kcc-certificate",
    "version": 1,
    "appVersion": "0.0.0",
    "info": {
      "roundNo": 1,
      "projectName": "시험 공사",
      "projectLocation": "가상시 가상구 1",
      "structureType": "철근콘크리트 구조",
      "importanceClass": "1",
      "seismicZoneFactor": 0.11,
    },
    "rows": [{"check": check, "calculationMode": "anchorHeight", "runner": "77x40x0.8", "summary": {}}],
  }


def _run() -> dict[str, Any]:
  node = shutil.which("node")
  if node is None:
    raise AssertionError("node 없음 — Node.js 설치 후 다시 실행할 것")
  completed = subprocess.run(
    [node, "-e", SCRIPT, str(MODULE), json.dumps({"project": _project()}, ensure_ascii=False)],
    capture_output=True,
    check=True,
    encoding="utf-8",
  )
  return json.loads(completed.stdout)


OUT = _run()


def test_file_names_and_settings() -> None:
  assert OUT["name"] == "공사_1_2.hwpx"
  assert OUT["nameKeep"] == "a.HWPX"
  assert OUT["nameFallback"] == "구조안전확인서.kccc.json"
  assert OUT["settings"]["ok"]["logoPath"] is None
  assert "engineerName" in OUT["settingsMissing"]["error"]
  assert "officePhone" in OUT["settingsTooLong"]["error"]
  assert OUT["settingsAtLimit"] == {"ok": 36}


def test_project_schema() -> None:
  assert OUT["project"] == {"ok": 1}
  for name, result in OUT["projectBad"].items():
    assert "error" in result, name


def test_png_validation() -> None:
  assert OUT["png"]["ok"] == {"ok": [2, 2]}
  for name in ("headerOnly", "shortData", "badCrc", "wide"):
    assert "error" in OUT["png"][name], name
  assert "필터" in OUT["png"]["badFilter"]["error"]
  assert OUT["readPng"]["ok"] == {"ok": OUT["goodPngLength"]}
  assert "크기" in OUT["readPng"]["big"]["error"]


def test_png_palette_validation() -> None:
  assert OUT["palette"]["ok"] == {"ok": [2, 2]}
  assert OUT["palette"]["okOneBit"] == {"ok": [2, 2]}
  for name in ("indexUp", "indexTwoBit"):
    assert "팔레트 수" in OUT["palette"][name]["error"], name
  for name in ("missing", "notMultiple", "tooMany", "gray"):
    assert "PLTE" in OUT["palette"][name]["error"], name


def test_project_save_bytes_limit() -> None:
  assert OUT["projectBytes"] == {"ok": True}
  assert "크기" in OUT["projectBytesBig"]["error"]
  assert "appVersion" in OUT["appVersionLong"]["error"]
  assert "appVersion" in OUT["appVersionNumber"]["error"]


def test_info_bounds_ipc() -> None:
  assert "error" in OUT["projectBad"]["round1000"]
  assert "error" in OUT["projectBad"]["zoneOver1"]
  for name in ("zoneMilli", "zoneThird"):
    assert "0.01 단위" in OUT["projectBad"][name]["error"], name
  assert OUT["zoneMin"] == {"ok": 0.01}
  assert OUT["infoEdge"]["ok"]["roundNo"] == 999 and OUT["infoEdge"]["ok"]["seismicZoneFactor"] == 1


def test_handlers_send_token_and_recover_broken_settings() -> None:
  assert "비밀값" in OUT["registerNoToken"]["error"]
  assert OUT["tokenLength"] == 64 and OUT["tokenDiffers"] is True
  assert OUT["exportHeader"] is True
  assert OUT["loadBroken"]["success"] is False and "손상" in OUT["loadBroken"]["error"]
  assert OUT["saveOverBroken"] == {"success": True}
  assert OUT["savedSettings"]["engineerName"] == "홍 길 동" and OUT["savedSettings"]["logoPath"] is None
  assert OUT["saveReuseBroken"]["success"] is False and "손상" in OUT["saveReuseBroken"]["error"]


def test_handlers_check_sender_frame_and_origin() -> None:
  assert OUT["senderApp"]["success"] is True and OUT["senderApp"]["settings"]["engineerName"] == "홍 길 동"
  for name in ("senderOtherWindow", "senderChildFrame", "senderExternal", "senderDevOrigin", "senderNoFrame", "saveExternal"):
    result = OUT[name]
    assert result["success"] is False, name
    assert "settings" not in result, name
  assert "메인 창" in OUT["senderOtherWindow"]["error"]
  assert "최상위" in OUT["senderChildFrame"]["error"]
  assert "출처" in OUT["senderExternal"]["error"] and "출처" in OUT["senderDevOrigin"]["error"]
  assert OUT["saveExternalUnchanged"] == "홍 길 동"
  assert "메인 창" in OUT["registerNoWindow"]["error"]


def test_logo_path_and_atomic_write() -> None:
  assert OUT["logoChosen"] == {"ok": "/a.png"}
  assert OUT["logoCurrent"] == {"ok": "/b.png"}
  assert OUT["logoNone"] == {"ok": None}
  assert "선택한 로고" in OUT["logoOther"]["error"]
  assert OUT["atomic"] == "new" and OUT["atomicLeft"] == 0
  assert "error" in OUT["atomicFail"]
  assert OUT["atomicOtherKept"] == "keep"


def test_extension_paths() -> None:
  assert OUT["projectPath"] == "/x/현장.kccc.json"
  assert OUT["projectPathKeep"] == "/x/현장.kccc.json"
  assert OUT["hwpxPath"] == "/x/확인서.hwpx"
  assert OUT["hwpxPathKeep"] == "/x/확인서.HWPX"


def test_read_project_file() -> None:
  assert OUT["readProject"] == {"ok": 1}
  assert "크기" in OUT["readProjectBig"]["error"]
  assert "error" in OUT["readProjectBroken"]
  assert "일반 파일" in OUT["readProjectDir"]["error"]


def test_issue_certificate_saves_only_api_success() -> None:
  assert OUT["issueRejected"]["success"] is False
  assert "N.G" in OUT["issueRejected"]["error"]
  assert OUT["issueRejectedWritten"] is False
  assert OUT["issueOk"]["success"] is True and OUT["issueOk"]["path"].endswith("확인서.hwpx")
  assert OUT["issueOkWritten"] is True
  # 확장자를 붙인 경로가 이미 있으면 덮어쓰지 않는다(대화상자 덮어쓰기 확인을 거치지 않은 파일)
  assert OUT["issueConflict"]["success"] is False and "다른 이름" in OUT["issueConflict"]["error"]
  assert OUT["issueCanceled"] == {"success": True, "canceled": True}


def test_api_request_from_project_is_accepted(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
  assert "signature" not in OUT["request"]
  monkeypatch.setenv(SETTINGS_ENV, str(write_fake_settings(tmp_path / "certificate_settings.json")))
  monkeypatch.setenv(TOKEN_ENV, FAKE_TOKEN)
  client = TestClient(create_app(JsonSeedRepository(ROOT / "data/seed")), headers=TOKEN_HEADERS)
  response = client.post("/api/certificate/hwpx", json=OUT["request"])
  assert response.status_code == 200, response.text
