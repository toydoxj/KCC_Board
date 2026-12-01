// 구조안전확인서 화면 로직 검사 (item 295)
// 사용법: node scripts/certificate-check.mjs <base_check_payload.json>
// lib/certificate.ts 의 공통 조건 비교·유보 문구 필드·S/Z 안내·프로젝트 파일 왕복 결과를 JSON 으로 낸다
// (tests/test_certificate_renderer.py 가 기대값과 대조). TS 는 renderer 의 typescript 로 즉시 변환한다.

import { readFileSync, existsSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { registerHooks } from "node:module";
import ts from "typescript";
import { createRequire } from "node:module";

const here = path.dirname(fileURLToPath(import.meta.url));
const rendererDir = path.resolve(here, "..");
const srcDir = path.join(rendererDir, "src");
const nodeModulesDir = path.join(rendererDir, "node_modules");
// 변환 대상: renderer 소스(src, package.json 등). node_modules 는 Node 기본 로더에 맡긴다
const isOwnFile = (filePath) => filePath.startsWith(rendererDir) && !filePath.startsWith(nodeModulesDir);
const sourceExtensions = [".ts", ".tsx", ".json"];

function resolveFile(basePath) {
  if (existsSync(basePath) && statSync(basePath).isFile()) return basePath;
  for (const ext of sourceExtensions) {
    if (existsSync(basePath + ext)) return basePath + ext;
  }
  for (const ext of sourceExtensions) {
    const indexPath = path.join(basePath, `index${ext}`);
    if (existsSync(indexPath)) return indexPath;
  }
  return null;
}

registerHooks({
  resolve(specifier, context, nextResolve) {
    let basePath = null;
    if (specifier.startsWith("@/")) {
      basePath = path.join(srcDir, specifier.slice(2));
    } else if ((specifier.startsWith("./") || specifier.startsWith("../")) && context.parentURL?.startsWith("file:")) {
      basePath = fileURLToPath(new URL(specifier, context.parentURL));
    }
    if (basePath !== null && isOwnFile(basePath)) {
      const resolved = resolveFile(basePath);
      if (resolved === null) {
        throw new Error(`모듈을 찾을 수 없음: ${specifier} (from ${context.parentURL})`);
      }
      return { url: pathToFileURL(resolved).href, shortCircuit: true };
    }
    return nextResolve(specifier, context);
  },
  load(url, context, nextLoad) {
    if (url.startsWith("file:") && isOwnFile(fileURLToPath(url)) && /\.(tsx?|json)$/.test(url)) {
      const filePath = fileURLToPath(url);
      const source = readFileSync(filePath, "utf8");
      if (filePath.endsWith(".json")) {
        return { format: "module", source: `export default ${source};`, shortCircuit: true };
      }
      const output = ts.transpileModule(source, {
        fileName: filePath,
        compilerOptions: {
          module: ts.ModuleKind.ESNext,
          target: ts.ScriptTarget.ES2022,
          jsx: ts.JsxEmit.ReactJSX,
          esModuleInterop: true,
        },
      });
      return { format: "module", source: output.outputText, shortCircuit: true };
    }
    return nextLoad(url, context);
  },
});


const ipc = createRequire(import.meta.url)(path.join(rendererDir, "electron/certificate-ipc.cjs"));
const certificate = await import(pathToFileURL(path.join(srcDir, "lib/certificate.ts")).href);
const base = JSON.parse(readFileSync(process.argv[2], "utf8"));
delete base._source;
const withSeismic = (values) => ({ ...base, seismic: { ...base.seismic, ...values } });
const settings = { ...certificate.emptyCertificateSettings, officeAddress1: "가상시 1", officeAddress2: "시험빌딩", officePhone: "000", engineerTitle: "건축구조기술사", engineerName: "홍 길 동" };
const info = { ...certificate.emptyCertificateInfo, projectName: "시험 공사 확인 필요", projectLocation: "가상시", structureType: "RC" };
const row = certificate.certificateRowDraft(base, "anchorHeight", " 77x40x0.8 ", 2950);
const project = certificate.certificateProjectFile(info, [row], "0.0.0");
const parsed = certificate.parseCertificateProject(JSON.parse(JSON.stringify(project)));
let badProject = null;
try { certificate.parseCertificateProject({ format: "other", version: 1 }); } catch (error) { badProject = error.message; }
const badRange = [{ roundNo: 0 }, { roundNo: 1.5 }, { seismicZoneFactor: Number.NaN }, { seismicZoneFactor: 2 }].map((patch) => {
  try { certificate.parseCertificateProject({ ...project, info: { ...project.info, ...patch } }); return null; } catch (error) { return error.message; }
});
let badCheck = null;
try { certificate.parseCertificateProject({ ...project, rows: [{ ...project.rows[0], check: {} }] }); } catch (error) { badCheck = error.message; }
// 프로젝트 열기 뒤 높이: 백엔드 산정 전 null, 산정값을 행 순서대로 넣음(Codex 5차)
let heightCountError = null;
try { certificate.withEvaluatedHeights(parsed.rows, []); } catch (error) { heightCountError = error.message; }
const evaluated = certificate.withEvaluatedHeights(parsed.rows, [{ height_mm: 2950, overall_ok: true }]);
// 프로젝트 열기 산정 흐름(Codex 6차): 실제 store 와 지연 응답(손으로 푸는 Promise)으로 이동·삭제·새 열기를 시험한다
const { useCertificateStore } = await import(pathToFileURL(path.join(srcDir, "store/certificate-store.ts")).href);
const { loadProjectWithHeights } = await import(pathToFileURL(path.join(srcDir, "lib/certificate-open.ts")).href);
const store = useCertificateStore.getState();
const actions = await import(pathToFileURL(path.join(srcDir, "lib/certificate-actions.ts")).href);

const deferred = () => { let resolve; let reject; const promise = new Promise((ok, fail) => { resolve = ok; reject = fail; }); return { promise, resolve, reject }; };
const openRows = (spans) => spans.map((span) => certificate.certificateRowDraft({ ...base, span_mm: span }, "anchorHeight", "77x40x0.8", null));
const rowView = () => useCertificateStore.getState().rows.map((r) => [r.check.span_mm, r.summary.heightMm]);
// 작업 결과 문구와 목록 높이 산정 상태를 함께 본다(item 301 Codex 2차: 둘을 따로 둠)
const shown = () => { const state = useCertificateStore.getState(); return [state.message, state.loadStatus]; };
const flow = {};
{
  // 산정 중 행 이동·삭제 → 응답을 요청 당시 ID 로 남은 행에 넣고 현재 순서 유지
  const pending = deferred();
  const rows = openRows([5000, 4000, 3000]);
  let requested = null;
  const opening = loadProjectWithHeights(store, { info, rows }, "a.kccc.json", (body) => { requested = body.length; return pending.promise; });
  flow.pendingMessage = shown();
  flow.pendingReady = certificate.rowsHeightReady(useCertificateStore.getState().rows);
  store.moveRow(rows[2].id, -1);
  store.removeRow(rows[0].id);
  pending.resolve([{ height_mm: 2950, overall_ok: true }, { height_mm: 2900, overall_ok: true }, { height_mm: 2850, overall_ok: true }]);
  await opening;
  flow.requested = requested;
  flow.afterMoveDelete = rowView();
  flow.afterMoveDeleteReady = certificate.rowsHeightReady(useCertificateStore.getState().rows);
  flow.afterMoveDeleteMessage = shown();
}
{
  // 첫 열기 산정 중 새 프로젝트를 열면 첫 요청의 성공 응답·높이는 버린다
  const first = deferred();
  const second = deferred();
  const firstOpening = loadProjectWithHeights(store, { info, rows: openRows([5000]) }, "first.kccc.json", () => first.promise);
  const secondOpening = loadProjectWithHeights(store, { info, rows: openRows([4000]) }, "second.kccc.json", () => second.promise);
  first.resolve([{ height_mm: 1111, overall_ok: true }]);
  await firstOpening;
  flow.staleSuccessRows = rowView();
  flow.staleSuccessMessage = shown();
  second.resolve([{ height_mm: 2900, overall_ok: true }]);
  await secondOpening;
  flow.secondRows = rowView();
  flow.secondMessage = shown();
}
{
  // 첫 요청 실패가 새 프로젝트 열기 뒤에 와도 실패 안내를 내지 않는다
  const first = deferred();
  const firstOpening = loadProjectWithHeights(store, { info, rows: openRows([5000]) }, "first.kccc.json", () => first.promise);
  const secondOpening = loadProjectWithHeights(store, { info, rows: openRows([4000]) }, "second.kccc.json", async () => [{ height_mm: 2900, overall_ok: true }]);
  await secondOpening;
  first.reject(new Error("산정 오류"));
  await firstOpening;
  flow.staleFailureMessage = shown();
  // 현재 열기의 실패는 안내한다
  await loadProjectWithHeights(store, { info, rows: openRows([5000]) }, "third.kccc.json", async () => { throw new Error("산정 오류"); });
  flow.currentFailureMessage = shown();
  flow.currentFailureReady = certificate.rowsHeightReady(useCertificateStore.getState().rows);
}
{
  // 0행 프로젝트: 산정 요청 없이 정상 열기
  let called = false;
  await loadProjectWithHeights(store, { info, rows: [] }, "empty.kccc.json", async () => { called = true; return []; });
  flow.emptyCalled = called;
  flow.emptyMessage = shown();
}
{
  // Codex 7차: 재계산 판정(N.G)을 높이와 같은 행 ID 에 대응, 이동 뒤에도 그 행을 따라감
  const pending = deferred();
  const rows = openRows([5000, 4000]);
  const opening = loadProjectWithHeights(store, { info, rows }, "ng.kccc.json", () => pending.promise);
  flow.verdictPending = useCertificateStore.getState().rows.map((r) => certificate.certificateRowCells(r).verdict);
  store.moveRow(rows[1].id, -1);
  pending.resolve([{ height_mm: 5000, overall_ok: false }, { height_mm: 2900, overall_ok: true }]);
  await opening;
  flow.verdictAfterMove = useCertificateStore.getState().rows.map((r) => [r.check.span_mm, certificate.certificateRowCells(r).verdict]);
  flow.hasNg = certificate.rowsHaveNg(useCertificateStore.getState().rows);
  store.moveRow(rows[0].id, -1);
  flow.verdictAfterSecondMove = useCertificateStore.getState().rows.map((r) => [r.check.span_mm, certificate.certificateRowCells(r).verdict]);
  store.removeRow(rows[0].id);
  flow.hasNgAfterDelete = certificate.rowsHaveNg(useCertificateStore.getState().rows);
}
{
  // Codex 2차 재현: 열기 산정 중 프로젝트 저장 실패 → 늦게 온 산정 응답(성공·실패)이 저장 실패 문구를 지우지 않음
  for (const outcome of ["resolve", "reject"]) {
    const pending = deferred();
    const opening = loadProjectWithHeights(store, { info, rows: openRows([5000]) }, "late.kccc.json", () => pending.promise);
    store.setMessage(await actions.saveProjectAction({ bridge: { saveCertificateProject: async () => ({ success: false, error: "확인서 프로젝트 저장 실패: disk full" }) }, suggestedFileName: "a", project: {} }));
    const beforeLate = shown();
    if (outcome === "resolve") pending.resolve([{ height_mm: 2950, overall_ok: true }]);
    else pending.reject(new Error("network"));
    await opening;
    flow[`lateHeights_${outcome}`] = { beforeLate, afterLate: shown(), ready: certificate.rowsHeightReady(useCertificateStore.getState().rows) };
  }
}
// Codex 7차: 소수 현장 높이·간격의 목록 글(발급본 정수 mm 서식과 같아야 함). 계산 입력은 원래 정밀도
const fractionalRow = certificate.certificateRowDraft({ ...base, span_mm: 2000.6, spacing_mm: 450.4, anchor_spacing_mm: 299.5 }, "heightCheck", "77x40x0.8", 2000.6);
const fractionalCells = certificate.certificateRowCells(fractionalRow);
const fractionalSpan = fractionalRow.check.span_mm;
const roundingCases = [2000.5, 2000.4999, 0.4, 1999.5].map((value) => certificate.formatCertificateMm(value));
const draftStud = certificate.certificateRowDraft({ ...base, stud: { ...base.stud, spec: "75S 초안" } }, "anchorHeight", "77x40x0.8", 2950);
// 저장·열기 작업의 모든 결과 경로(item 301 Codex 1차): 가짜 브리지로 성공·취소·거부·오류를 낸다
const actionPaths = {};
{
  const project = certificate.certificateProjectFile(info, [evaluated[0]], "0.0.0");
  const exportWith = (exportCertificateHwpx, extra = {}) => actions.exportHwpxAction({ bridge: exportCertificateHwpx === undefined ? undefined : { exportCertificateHwpx }, project, warnings: [], confirm: () => true, ...extra });
  actionPaths.exportOk = await exportWith(async () => ({ success: true, canceled: false, path: "C:/a.hwpx" }));
  actionPaths.exportApiReject = await exportWith(async () => ({ success: false, code: "MISSING_FIELD", error: "확인서 저장 실패: 확인서 발급 거부: 건축물 개요 입력이 비어 있습니다." }));
  actionPaths.exportNetwork = await exportWith(async () => ({ success: false, error: "확인서 저장 실패: fetch failed" }));
  actionPaths.exportCancel = await exportWith(async () => ({ success: true, canceled: true }));
  actionPaths.exportWrite = await exportWith(async () => ({ success: false, error: "확인서 저장 실패: EACCES: permission denied" }));
  actionPaths.exportIpcReject = await exportWith(async () => { throw new Error("No handler registered for 'export-certificate-hwpx'"); });
  actionPaths.exportNoError = await exportWith(async () => ({ success: false }));
  actionPaths.exportNoBridge = await exportWith(undefined);
  let confirmCalls = 0;
  let exportCalls = 0;
  actionPaths.exportConfirmCancel = await exportWith(async () => { exportCalls += 1; return { success: true, canceled: false }; }, {
    warnings: [{ label: "공사명", value: "시험 공사 확인 필요" }],
    confirm: () => { confirmCalls += 1; return false; },
  });
  actionPaths.exportConfirmCalls = [confirmCalls, exportCalls];
  const saveWith = (saveCertificateProject) => actions.saveProjectAction({ bridge: saveCertificateProject === undefined ? undefined : { saveCertificateProject }, suggestedFileName: "a", project });
  actionPaths.saveOk = await saveWith(async () => ({ success: true, canceled: false, path: "C:/a.kccc.json" }));
  actionPaths.saveCancel = await saveWith(async () => ({ success: true, canceled: true }));
  actionPaths.saveZone = await saveWith(async () => ({ success: false, error: "확인서 프로젝트 저장 실패: 지진구역계수 값이 올바르지 않습니다(0.01 단위 0.01~1.00)." }));
  actionPaths.saveWrite = await saveWith(async () => ({ success: false, error: "확인서 프로젝트 저장 실패: ENOSPC" }));
  actionPaths.saveIpcReject = await saveWith(async () => { throw new Error("No handler registered for 'save-certificate-project'"); });
  actionPaths.saveNoBridge = await saveWith(undefined);
  // 성공 → 취소 → 같은 실패 두 번: store 문구가 매번 바뀌고 번호가 늘어난다(같은 문구도 다시 알림)
  const sequence = [];
  for (const responder of [async () => ({ success: true, canceled: false, path: "C:/a.kccc.json" }), async () => ({ success: true, canceled: true }), async () => ({ success: false, error: "확인서 프로젝트 저장 실패: ENOSPC" }), async () => ({ success: false, error: "확인서 프로젝트 저장 실패: ENOSPC" })]) {
    useCertificateStore.getState().setMessage(await saveWith(responder));
    const state = useCertificateStore.getState();
    sequence.push([state.message, state.messageSeq]);
  }
  actionPaths.saveSequence = sequence;
  // 열기: 취소·IPC 거부·main 실패·형식 오류·브리지 없음·정상(높이 산정은 뒤이어)
  useCertificateStore.getState().reset();
  const openWith = async (openCertificateProject) => {
    useCertificateStore.getState().setMessage("직전 결과");
    // 높이 산정은 손으로 푸는 Promise 로 늦춘다. 열기 작업은 산정을 기다리지 않고 끝나야 한다
    const heights = deferred();
    const result = await actions.openProjectAction({ bridge: openCertificateProject === undefined ? undefined : { openCertificateProject }, store: useCertificateStore.getState(), evaluate: () => heights.promise });
    const immediate = shown();
    heights.resolve([{ height_mm: 2950, overall_ok: true }]);
    if (result) await result.heights;
    return [immediate, shown()];
  };
  actionPaths.openCancel = await openWith(async () => ({ success: true, canceled: true }));
  actionPaths.openIpcReject = await openWith(async () => { throw new Error("No handler registered for 'open-certificate-project'"); });
  actionPaths.openFail = await openWith(async () => ({ success: false, error: "확인서 프로젝트 열기 실패: 파일이 너무 큽니다." }));
  actionPaths.openBad = await openWith(async () => ({ success: true, canceled: false, path: "b.kccc.json", project: { format: "other", version: 1 } }));
  actionPaths.openNoBridge = await openWith(undefined);
  actionPaths.openOk = await openWith(async () => ({ success: true, canceled: false, path: "c.kccc.json", project: JSON.parse(JSON.stringify(project)) }));
  useCertificateStore.getState().reset();
}
// 포커스 판정: 작업 전·작업 요소 유지·body·다른 입력으로 이동(늦은 응답)
{
  const body = { name: "body" };
  const button = { name: "button" };
  const input = { name: "input" };
  actionPaths.focus = {
    notAttempted: actions.shouldFocusResult(body, null, body, false),
    stillOnButton: actions.shouldFocusResult(button, button, body, true),
    onBody: actions.shouldFocusResult(body, button, body, true),
    noActive: actions.shouldFocusResult(null, button, body, true),
    movedToInput: actions.shouldFocusResult(input, button, body, true),
    movedToOtherButton: actions.shouldFocusResult({ name: "other" }, button, body, true),
  };
}
// 연속 클릭: 진행 중 두 번째 실행은 무시, 예외도 문구로 남기고 풀림
{
  const log = [];
  const guard = actions.createActionGuard({ onBegin: (a) => log.push(`begin:${a}`), onEnd: () => log.push("end"), onError: (t) => log.push(`error:${t}`) });
  const pending = deferred();
  let works = 0;
  const first = guard.run("save", async () => { works += 1; await pending.promise; });
  const busyDuring = guard.busy;
  const second = await guard.run("save", async () => { works += 1; });
  const third = await guard.run("hwpx", async () => { works += 1; });
  pending.resolve();
  const firstRan = await first;
  const afterThrow = await guard.run("open", async () => { throw new Error("boom"); });
  const again = await guard.run("save", async () => { works += 1; });
  actionPaths.guard = { busyDuring, second, third, firstRan, afterThrow, again, works, busyAfter: guard.busy, log };
}

// 확인서 패널 정적 렌더(item 301): 개요 빈 칸 → 저장 버튼 꺼짐·안내, 채우면 켜짐, 결과 문구는 버튼 바로 아래
const { createElement } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { CertificatePanel } = await import(pathToFileURL(path.join(srcDir, "components/certificate-panel.tsx")).href);
globalThis.window = { kccBoard: { exportCertificateHwpx: async () => ({ success: true, canceled: true }) } };
const exportButton = (html) => {
  const match = html.match(/<button[^>]*title="구조안전확인서 HWPX 저장"[^>]*>/);
  if (!match) throw new Error("HWPX 저장 버튼을 찾지 못함");
  return { disabled: /\sdisabled=""/.test(match[0]), index: match.index };
};
const renderPanel = (state) => {
  useCertificateStore.setState({ info, rows: evaluated, settings, logoPngBase64: null, message: null, ...state });
  // 서버 렌더는 store 초기 상태(getInitialState)를 읽는다. 시험 전용으로 초기 상태 객체에 현재 상태를 덮어쓴다(이 뒤 다른 store 시험 없음)
  Object.assign(useCertificateStore.getInitialState(), useCertificateStore.getState());
  const html = renderToStaticMarkup(createElement(CertificatePanel, { canAdd: false, onAdd: () => {} }));
  const button = exportButton(html);
  const indexOf = (needle) => html.indexOf(needle);
  return {
    disabled: button.disabled,
    overviewBlocker: html.match(/data-certificate-blocker="overview">([^<]*)</)?.[1] ?? null,
    zoneInputNotice: html.match(/data-zone-input-notice="?[^>]*>([^<]*)</)?.[1] ?? null,
    blockers: [...html.matchAll(/data-certificate-blocker="([a-zA-Z]+)">([^<]*)</g)].map((m) => [m[1], m[2]]),
    resultRegion: indexOf("data-certificate-result"),
    message: html.match(/data-certificate-message="?[^>]*>([^<]*)</)?.[1] ?? null,
    buttonIndex: button.index,
    messageIndex: indexOf("data-certificate-message"),
    firstFieldIndex: indexOf('aria-label="공사명"'),
    tableIndex: indexOf("data-certificate-rows"),
  };
};
const panel = {
  filled: renderPanel({}),
  emptyOverview: renderPanel({ info: { ...info, projectName: "", projectLocation: " \u3164", structureType: "RC" } }),
  rejected: renderPanel({ info: { ...info, projectName: "" }, message: "건축물 개요 입력이 비어 있습니다." }),
  zoneThird: renderPanel({ info: { ...info, seismicZoneFactor: 0.176 } }),
  emptyRows: renderPanel({ rows: [] }),
  mismatch: renderPanel({ rows: [evaluated[0], { ...evaluated[0], id: "row-x", check: { ...evaluated[0].check, seismic: { ...evaluated[0].check.seismic, S: 0.3 } } }] }),
  pending: renderPanel({ rows: parsed.rows }),
};
delete globalThis.window;

// 화면 글자 판별을 모든 코드 포인트에 적용한 범위(백엔드 _blank 범위와 pytest 가 대조, Codex 1차)
const visibleScan = [];
{
  let start = null;
  for (let code = 0; code < 0x110000; code += 1) {
    const visible = certificate.hasVisibleText(String.fromCodePoint(code));
    if (visible && start === null) start = code;
    else if (!visible && start !== null) { visibleScan.push([start, code - 1]); start = null; }
  }
  if (start !== null) visibleScan.push([start, 0x10ffff]);
}

// 화면·백엔드 공통 조건 대조 사례(tests/fixtures/certificate/common_condition_cases.json, Codex 2차)
const commonCases = {};
{
  const casesFile = path.join(path.dirname(process.argv[2]), "common_condition_cases.json");
  const { cases } = JSON.parse(readFileSync(casesFile, "utf8"));
  // 저장 파일 행을 만든 뒤 seismic 원값(숫자·문자열 플래그 포함)을 그대로 넣고, 실제 열기 경로
  // (IPC validateProject → 화면 parseCertificateProject)를 거쳐 비교한다(Codex 3차)
  const buildRow = ({ patch, omit }) => {
    const seismic = { ...base.seismic, ...patch };
    for (const key of omit) delete seismic[key];
    return { check: { ...base, seismic }, calculationMode: "anchorHeight", runner: "77x40x0.8" };
  };
  for (const item of cases) {
    const file = { format: "kcc-certificate", version: 1, appVersion: "0.0.0", info, rows: [buildRow(item.first), buildRow(item.second)] };
    let opened;
    try {
      opened = certificate.parseCertificateProject(ipc.validateProject(JSON.parse(JSON.stringify(file))));
    } catch (error) {
      let screenError = null;
      try { certificate.parseCertificateProject(JSON.parse(JSON.stringify(file))); } catch (inner) { screenError = inner.message; }
      commonCases[item.name] = { openError: error.message, screenOpenError: screenError };
      continue;
    }
    // 산정 뒤 상태(높이 있음)로 차단 사유를 본다
    const rows = certificate.withEvaluatedHeights(opened.rows, opened.rows.map(() => ({ height_mm: 2950, overall_ok: true })));
    commonCases[item.name] = {
      mismatch: certificate.rowsCommonConditionMismatch(rows),
      blockerKeys: certificate.certificateExportBlockers(info, rows, settings).map((blocker) => blocker.key),
      s5: rows.map((row) => row.check.seismic.s5_bedrock_depth_unknown ?? null),
    };
  }
}

// 참·거짓 변환 표(화면 apiBoolean·IPC apiBoolean). pytest 가 pydantic bool 변환과 값별로 대조한다(Codex 3차)
const boolSamples = [true, false, 0, 1, 2, -1, 0.5, 1.0, "true", "false", "True", "FALSE", "TRUE", " true", "true ", "1", "0", "yes", "no", "Yes", "on", "off", "t", "f", "y", "n", "", "none", null, [], {}];
const boolTable = boolSamples.map((value) => {
  const run = (fn) => { try { return fn(value, "시험"); } catch { return "ERR"; } };
  return { value, screen: run(certificate.apiBoolean), ipc: run(ipc.apiBoolean) };
});
// 서명 설정 읽기: 결과는 설정 자리에만, 작업 결과 문구는 그대로(Codex 3차)
const settingsLoad = {};
{
  const runLoad = async (bridge, cancelled = false) => {
    useCertificateStore.getState().setMessage("프로젝트 저장 완료: 최근.kccc.json");
    const seen = { settings: "unset", error: "unset" };
    await actions.loadSettingsAction({ bridge, isCancelled: () => cancelled, setSettings: (value) => { seen.settings = value; }, setSettingsError: (text) => { seen.error = text; } });
    return { ...seen, message: useCertificateStore.getState().message };
  };
  settingsLoad.ok = await runLoad({ loadCertificateSettings: async () => ({ success: true, settings, logoPngBase64: null }) });
  settingsLoad.fail = await runLoad({ loadCertificateSettings: async () => ({ success: false, error: "서명 설정 읽기 실패: 파일 손상" }) });
  settingsLoad.reject = await runLoad({ loadCertificateSettings: async () => { throw new Error("No handler registered"); } });
  settingsLoad.cancelled = await runLoad({ loadCertificateSettings: async () => ({ success: false, error: "x" }) }, true);
  settingsLoad.noBridge = await runLoad(undefined);
  useCertificateStore.getState().reset();
}

const out = {
  // Fa 는 두 행 모두 직접 입력일 때만 허용차 1e-9 로 비교(백엔드 결과 Fa 비교와 같은 기준, Codex 2차)
  faDiffers: certificate.commonConditionMismatch(base, withSeismic({ Fa: 1.2 })),
  faBothExplicit: certificate.commonConditionMismatch(withSeismic({ Fa: 1.2 }), withSeismic({ Fa: 1.3 })),
  faWithinTolerance: certificate.commonConditionMismatch(withSeismic({ Fa: 1.4 }), withSeismic({ Fa: 1.4 + 5e-10 })),
  commonCases,
  boolTable,
  settingsLoad,
  invisibleSignature: certificate.signatureComplete({ ...settings, engineerName: "\u200b\ufeff" }),
  invisibleTexts: ["\u2800", "\u3164", "\u115f\u1160", "\uffa0", "\u2800 \u3164", "·", "-"].map((value) => certificate.hasVisibleText(value)),
  visibleTexts: ["홍", "A", "1", "\u3164홍"].map((value) => certificate.hasVisibleText(value)),
  studReservation: certificate.certificateReservationFields({ ...info, projectName: "시험 공사" }, [draftStud], settings),
  badCheck,
  badRange,
  summaryFromCheck: parsed.rows[0].summary,
  textLimits: certificate.CERTIFICATE_TEXT_MAX_LENGTH,
  sameCondition: certificate.commonConditionMismatch(base, base),
  ipDiffers: certificate.commonConditionMismatch(base, withSeismic({ Ip: 1.0 })),
  zOverHOnly: certificate.commonConditionMismatch(base, withSeismic({ z_over_h: 0.5 })),
  liveLoadDiffers: certificate.commonConditionMismatch(base, { ...base, live_load_kN_m2: 0.5 }),
  reservation: certificate.certificateReservationFields(info, [row], settings),
  signatureComplete: certificate.signatureComplete(settings),
  signatureIncomplete: certificate.signatureComplete({ ...settings, engineerName: " " }),
  zoneNoticeOk: certificate.seismicZoneNotice(0.176, 0.11),
  zoneNoticeLow: certificate.seismicZoneNotice(0.15, 0.11),
  // 차수·Z 경계값(Codex 3차 검수)
  infoRange: [[999, 1], [1000, 0.11], [0, 0.11], [1, 1.01], [1, 0], [1.5, 0.11], [1, 0.001], [1, 0.01], [1, 0.115], [1, 0.07]].map(
    ([roundNo, seismicZoneFactor]) => certificate.certificateInfoRangeError({ roundNo, seismicZoneFactor }),
  ),
  // 개요 빈 칸·Z 입력칸 안내(item 301)
  missingOverview: [
    certificate.certificateMissingOverview(info),
    certificate.certificateMissingOverview({ projectName: "", projectLocation: "\u3164", structureType: "RC" }),
    certificate.certificateMissingOverview({ projectName: "", projectLocation: "", structureType: "" }),
  ],
  missingOverviewMessage: [certificate.certificateMissingOverviewMessage([]), certificate.certificateMissingOverviewMessage(["공사명", "위치"])],
  zoneInputNotice: [0.11, 0.07, 0.176, 0.115, 0, Number.NaN, 1.01].map((value) => certificate.seismicZoneInputNotice(value)),
  panel,
  actionPaths,
  visibleScan,
  visibleSamples: ["\u088f", " \u3164 ", "\u3000서울\u3000", "\u2800", "가"].map((value) => [value, certificate.hasVisibleText(value)]),
  runner: row.runner,
  summary: row.summary,
  flow,
  fractionalCells,
  fractionalSpan,
  roundingCases,
  openedHeight: parsed.rows[0].summary.heightMm,
  openedReady: certificate.rowsHeightReady(parsed.rows),
  evaluatedHeight: evaluated[0].summary.heightMm,
  evaluatedReady: certificate.rowsHeightReady(evaluated),
  heightCountError,
  rowRequests: certificate.certificateRowRequests(parsed.rows).map(({ calculation_mode, runner }) => ({ calculation_mode, runner })),
  projectRoundTrip: { info: parsed.info, runner: parsed.rows[0].runner, summary: parsed.rows[0].summary, check: parsed.rows[0].check },
  badProject,
  maxRows: certificate.certificateMaxRows,
  defaultZone: certificate.defaultSeismicZoneFactor,
};
process.stdout.write(JSON.stringify(out));
