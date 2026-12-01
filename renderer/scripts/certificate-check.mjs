// 구조안전확인서 화면 로직 검사 (item 295)
// 사용법: node scripts/certificate-check.mjs <base_check_payload.json>
// lib/certificate.ts 의 공통 조건 비교·유보 문구 필드·S/Z 안내·프로젝트 파일 왕복 결과를 JSON 으로 낸다
// (tests/test_certificate_renderer.py 가 기대값과 대조). TS 는 renderer 의 typescript 로 즉시 변환한다.

import { readFileSync, existsSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { registerHooks } from "node:module";
import ts from "typescript";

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
const deferred = () => { let resolve; let reject; const promise = new Promise((ok, fail) => { resolve = ok; reject = fail; }); return { promise, resolve, reject }; };
const openRows = (spans) => spans.map((span) => certificate.certificateRowDraft({ ...base, span_mm: span }, "anchorHeight", "77x40x0.8", null));
const rowView = () => useCertificateStore.getState().rows.map((r) => [r.check.span_mm, r.summary.heightMm]);
const flow = {};
{
  // 산정 중 행 이동·삭제 → 응답을 요청 당시 ID 로 남은 행에 넣고 현재 순서 유지
  const pending = deferred();
  const rows = openRows([5000, 4000, 3000]);
  let requested = null;
  const opening = loadProjectWithHeights(store, { info, rows }, "a.kccc.json", (body) => { requested = body.length; return pending.promise; });
  flow.pendingMessage = useCertificateStore.getState().message;
  flow.pendingReady = certificate.rowsHeightReady(useCertificateStore.getState().rows);
  store.moveRow(rows[2].id, -1);
  store.removeRow(rows[0].id);
  pending.resolve([{ height_mm: 2950, overall_ok: true }, { height_mm: 2900, overall_ok: true }, { height_mm: 2850, overall_ok: true }]);
  await opening;
  flow.requested = requested;
  flow.afterMoveDelete = rowView();
  flow.afterMoveDeleteReady = certificate.rowsHeightReady(useCertificateStore.getState().rows);
  flow.afterMoveDeleteMessage = useCertificateStore.getState().message;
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
  flow.staleSuccessMessage = useCertificateStore.getState().message;
  second.resolve([{ height_mm: 2900, overall_ok: true }]);
  await secondOpening;
  flow.secondRows = rowView();
  flow.secondMessage = useCertificateStore.getState().message;
}
{
  // 첫 요청 실패가 새 프로젝트 열기 뒤에 와도 실패 안내를 내지 않는다
  const first = deferred();
  const firstOpening = loadProjectWithHeights(store, { info, rows: openRows([5000]) }, "first.kccc.json", () => first.promise);
  const secondOpening = loadProjectWithHeights(store, { info, rows: openRows([4000]) }, "second.kccc.json", async () => [{ height_mm: 2900, overall_ok: true }]);
  await secondOpening;
  first.reject(new Error("산정 오류"));
  await firstOpening;
  flow.staleFailureMessage = useCertificateStore.getState().message;
  // 현재 열기의 실패는 안내한다
  await loadProjectWithHeights(store, { info, rows: openRows([5000]) }, "third.kccc.json", async () => { throw new Error("산정 오류"); });
  flow.currentFailureMessage = useCertificateStore.getState().message;
  flow.currentFailureReady = certificate.rowsHeightReady(useCertificateStore.getState().rows);
}
{
  // 0행 프로젝트: 산정 요청 없이 정상 열기
  let called = false;
  await loadProjectWithHeights(store, { info, rows: [] }, "empty.kccc.json", async () => { called = true; return []; });
  flow.emptyCalled = called;
  flow.emptyMessage = useCertificateStore.getState().message;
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
// Codex 7차: 소수 현장 높이·간격의 목록 글(발급본 정수 mm 서식과 같아야 함). 계산 입력은 원래 정밀도
const fractionalRow = certificate.certificateRowDraft({ ...base, span_mm: 2000.6, spacing_mm: 450.4, anchor_spacing_mm: 299.5 }, "heightCheck", "77x40x0.8", 2000.6);
const fractionalCells = certificate.certificateRowCells(fractionalRow);
const fractionalSpan = fractionalRow.check.span_mm;
const roundingCases = [2000.5, 2000.4999, 0.4, 1999.5].map((value) => certificate.formatCertificateMm(value));
const draftStud = certificate.certificateRowDraft({ ...base, stud: { ...base.stud, spec: "75S 초안" } }, "anchorHeight", "77x40x0.8", 2950);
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
};
delete globalThis.window;

const out = {
  faDiffers: certificate.commonConditionMismatch(base, withSeismic({ Fa: 1.2 })),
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
