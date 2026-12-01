// 비구조요소 구조안전확인서(HWPX) 화면 로직 (item 295)
// 판정·발급 조건의 최종 검사는 백엔드(/api/certificate/hwpx)가 한다. 여기서는 목록 추가 전 공통 조건 비교,
// 저장 전 유보 문구 필드 목록, 요청·프로젝트 파일 변환만 한다.
import type { CalculationMode } from "./calculation-mode";
import type { CertificateRowHeight, CertificateRowRequest, WallCheckPayload } from "./api";
import type { CertificateSettings } from "@/types/electron";
import { findForbiddenWording } from "./report-wording";
import visibleTextTable from "./visible-text-ranges.json";

export type ImportanceClass = "특" | "1" | "2" | "3";
export const importanceClassOptions: ImportanceClass[] = ["특", "1", "2", "3"];
// 지진구역계수 기본값(지진구역 I, KDS 41 17 00:2022 3.1(1) → KDS 17 10 00 표 4.2-2). 백엔드 config 와 같은 값
export const defaultSeismicZoneFactor = 0.11;
// 1쪽 결과표 행 수 상한(백엔드 CERTIFICATE_MAX_ROWS 와 같은 값, 2026-12-01 렌더 시험)
export const certificateMaxRows = 7;
// 차수·지진구역계수 범위(IPC certificate-ipc.cjs·백엔드 config CERTIFICATE_ROUND_NO_MAX·
// CERTIFICATE_SEISMIC_ZONE_FACTOR_MAX 와 같은 값, Codex 3차 검수)
export const roundNoMax = 999;
export const seismicZoneFactorMax = 1;
// 확인서에 소수 2자리로 인쇄하므로 0.01 단위 0.01~1.00 만 받는다(백엔드 zone_factor_printable·IPC 와 같은 규칙, Codex 4차)
export const seismicZoneFactorMin = 0.01;
const zoneFactorScale = 100;
const zoneStepTolerance = 1e-9;

export function zoneFactorPrintable(value: unknown): boolean {
  if (typeof value !== "number" || !Number.isFinite(value)) return false;
  const scaled = value * zoneFactorScale;
  return Math.abs(scaled - Math.round(scaled)) <= zoneStepTolerance
    && value >= seismicZoneFactorMin - zoneStepTolerance && value <= seismicZoneFactorMax + zoneStepTolerance;
}

// 화면 입력 차수·Z 가 발급 범위 밖이면 안내 문구, 범위 안이면 null
export function certificateInfoRangeError(info: Pick<CertificateInfoDraft, "roundNo" | "seismicZoneFactor">): string | null {
  if (!(Number.isInteger(info.roundNo) && info.roundNo >= 1 && info.roundNo <= roundNoMax)) {
    return `차수는 1~${roundNoMax} 정수로 입력해야 HWPX 를 저장할 수 있음.`;
  }
  if (!zoneFactorPrintable(info.seismicZoneFactor)) {
    return `지진구역계수 Z 는 0.01 단위로 ${seismicZoneFactorMin.toFixed(2)}~${seismicZoneFactorMax.toFixed(2)} 를 입력해야 HWPX 를 저장할 수 있음.`;
  }
  return null;
}
// KDS 41 17 00:2022 3.2(1): 국가지진위험지도 S 는 Z × 위험도계수(2.0)의 80% 이상
const hazardFactor2400 = 2.0;
const hazardMapMinimumRatio = 0.8;
// 확인서 칸 한 줄 글자 수 상한(백엔드 config CERTIFICATE_TEXT_MAX_LENGTH 와 같은 값). 넘으면 1쪽 배치가 깨진다
export const CERTIFICATE_TEXT_MAX_LENGTH = {
  projectName: 60,
  projectLocation: 60,
  structureType: 60,
  runner: 13,
  officeAddress1: 36,
  officeAddress2: 36,
  officePhone: 36,
  engineerTitle: 12,
  engineerName: 14,
} as const;

export interface CertificateInfoDraft {
  roundNo: number;
  projectName: string;
  projectLocation: string;
  structureType: string;
  importanceClass: ImportanceClass;
  seismicZoneFactor: number;
}

export interface CertificateRowSummary {
  stud: string;
  spacingMm: number;
  // 발급과 같은 규칙(Q17)으로 산정한 높이. 프로젝트를 연 직후 백엔드 산정 전에는 null(미산정)
  heightMm: number | null;
  anchorSpacingMm: number;
  // 발급과 같은 재계산 종합 판정(O.K true, N.G false). 백엔드 산정 전에는 null(Codex 7차, 소유자 Q5)
  overallOk: boolean | null;
}

export interface CertificateRowDraft {
  id: string;
  check: WallCheckPayload;
  calculationMode: CalculationMode;
  runner: string;
  summary: CertificateRowSummary;
}

export interface CertificateProjectFile {
  format: "kcc-certificate";
  version: 1;
  appVersion: string;
  info: CertificateInfoDraft;
  rows: Array<Pick<CertificateRowDraft, "check" | "calculationMode" | "runner" | "summary">>;
}

export const emptyCertificateInfo: CertificateInfoDraft = {
  roundNo: 1,
  projectName: "",
  projectLocation: "",
  structureType: "",
  importanceClass: "1",
  seismicZoneFactor: defaultSeismicZoneFactor,
};

export const emptyCertificateSettings: CertificateSettings = {
  officeAddress1: "",
  officeAddress2: "",
  officePhone: "",
  engineerTitle: "",
  engineerName: "",
  logoPath: null,
};

// 3절에 값 하나로 인쇄되므로 모든 행이 같아야 하는 입력(소유자 결정 Q7 A).
// 백엔드 model.validate_rows 와 같은 기준으로 비교한다(item 301 Codex 2차):
// - 입력 필드(COMMON_CONDITION_FIELDS): API 기본값을 채운 뒤 정확히 같아야 함
//   (프로젝트 파일은 s5_bedrock_depth_unknown 생략을 허용하고 API 는 false 로 받음)
// - Fa: 백엔드는 계산 결과 Fa 를 허용차 1e-9 로 비교한다(COMMON_RESULT_FIELDS). 화면은 결과를 모르므로
//   두 행 모두 직접 입력일 때만(결과 = 입력값) 같은 허용차로 비교하고, 나머지는 발급 때 백엔드가 판정한다
// - Sds 결과 비교도 백엔드에 둔다. 화면은 백엔드가 받는 목록을 막지 않는다
const commonResultTolerance = 1e-9;
const commonConditionGetters: ReadonlyArray<readonly [string, (payload: WallCheckPayload) => unknown]> = [
  ["S", (p) => p.seismic.S],
  ["site_class", (p) => p.seismic.site_class ?? "S5"],
  ["s5_bedrock_depth_unknown", (p) => p.seismic.s5_bedrock_depth_unknown ?? false],
  ["Ip", (p) => p.seismic.Ip],
  ["live_load_kN_m2", (p) => p.live_load_kN_m2],
  ["design_case", (p) => p.design_case ?? "seismic"],
];

export const commonConditionLabels: Record<string, string> = {
  S: "지역계수 S",
  site_class: "지반분류",
  s5_bedrock_depth_unknown: "S5 110% 적용",
  Ip: "중요도계수 Ip",
  Fa: "단주기 지반증폭계수 Fa 직접 입력",
  live_load_kN_m2: "활하중",
  design_case: "검토 구분",
};

function explicitFa(payload: WallCheckPayload): number | null {
  const value = payload.seismic.Fa;
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export function commonConditionMismatch(first: WallCheckPayload, next: WallCheckPayload): string[] {
  const names = commonConditionGetters.filter(([, get]) => get(first) !== get(next)).map(([name]) => name);
  const firstFa = explicitFa(first);
  const nextFa = explicitFa(next);
  if (firstFa !== null && nextFa !== null && Math.abs(firstFa - nextFa) > commonResultTolerance) names.push("Fa");
  return names;
}

let rowSequence = 0;
export function newCertificateRowId() {
  rowSequence += 1;
  return `row-${Date.now()}-${rowSequence}`;
}

export function certificateRowDraft(
  check: WallCheckPayload,
  calculationMode: CalculationMode,
  runner: string,
  heightMm: number | null,
  // 계산 화면에서 추가하는 행은 O.K 행만 받으므로 기본값은 높이가 있으면 O.K, 미산정이면 null
  overallOk: boolean | null = heightMm === null ? null : true,
): CertificateRowDraft {
  return {
    id: newCertificateRowId(),
    check: structuredClone(check),
    calculationMode,
    runner: runner.trim(),
    summary: { stud: check.stud.spec, spacingMm: check.spacing_mm, heightMm, anchorSpacingMm: check.anchor_spacing_mm, overallOk },
  };
}

// 확인서 결과표의 mm 칸 서식. 백엔드 format.py format_mm(소수 0자리, ROUND_HALF_UP)과 같은 규칙이다.
// 목록과 발급본이 같은 글을 보이게 표시에만 쓰고 계산 입력은 원래 정밀도로 둔다(Codex 7차)
export function formatCertificateMm(value: number): string {
  if (!Number.isFinite(value)) throw new Error(`서식할 수 없는 값입니다: ${value}`);
  const rounded = Math.sign(value) * Math.round(Math.abs(value));
  return String(rounded === 0 ? 0 : rounded);
}

export interface CertificateRowCells {
  stud: string;
  spacing: string;
  height: string;
  runner: string;
  anchorSpacing: string;
  verdict: string;
}

// 확인서 목록 한 행의 표시 글(발급본 결과표와 같은 서식). 판정은 O.K / N.G, 산정 전에는 「산정 중」
export function certificateRowCells(row: CertificateRowDraft): CertificateRowCells {
  const { summary } = row;
  return {
    stud: summary.stud,
    spacing: formatCertificateMm(summary.spacingMm),
    height: summary.heightMm === null ? "산정 중" : formatCertificateMm(summary.heightMm),
    runner: row.runner,
    anchorSpacing: formatCertificateMm(summary.anchorSpacingMm),
    verdict: summary.overallOk === null ? "산정 중" : summary.overallOk ? "O.K" : "N.G",
  };
}

export function rowsHaveNg(rows: CertificateRowDraft[]): boolean {
  return rows.some((row) => row.summary.overallOk === false);
}

// 백엔드 행 산정 요청 본문(발급 요청 rows 와 같은 형식)
export function certificateRowRequests(rows: CertificateRowDraft[]): CertificateRowRequest[] {
  return rows.map((row) => ({ check: row.check, calculation_mode: row.calculationMode, runner: row.runner }));
}

export interface CertificateRowEvaluation {
  heightMm: number;
  overallOk: boolean;
}

// 백엔드 산정 높이·판정을 요청 당시 행 ID 로 대응시킨다. 개수가 다르면 예외(silent 실패 금지)
export function heightsByRowId(requested: CertificateRowDraft[], heights: CertificateRowHeight[]): Map<string, CertificateRowEvaluation> {
  if (heights.length !== requested.length) throw new Error(`산정한 높이 수(${heights.length})가 행 수(${requested.length})와 다릅니다.`);
  return new Map(requested.map((row, index) => [row.id, { heightMm: heights[index].height_mm, overallOk: heights[index].overall_ok }]));
}

// 현재 목록 순서를 지키며 ID 가 대응되는 행에만 높이·판정을 넣는다(산정 중 이동·삭제·추가가 있어도 남은 행에 넣음, Codex 6·7차)
export function applyRowHeights(rows: CertificateRowDraft[], evaluations: Map<string, CertificateRowEvaluation>): CertificateRowDraft[] {
  return rows.map((row) => {
    const evaluation = evaluations.get(row.id);
    return evaluation === undefined ? row : { ...row, summary: { ...row.summary, ...evaluation } };
  });
}

// 백엔드가 산정한 높이를 행 순서대로 목록 표시값에 넣는다. 개수가 다르면 예외(silent 실패 금지)
export function withEvaluatedHeights(rows: CertificateRowDraft[], heights: CertificateRowHeight[]): CertificateRowDraft[] {
  return applyRowHeights(rows, heightsByRowId(rows, heights));
}

export function rowsHeightReady(rows: CertificateRowDraft[]): boolean {
  return rows.every((row) => row.summary.heightMm !== null);
}

export interface CertificateFieldWarning {
  label: string;
  value: string;
}

// 사용자 자유입력은 원문 그대로 인쇄한다(CODEX.md §11). 유보 문구가 있으면 저장 직전에 목록으로 확인받는다
export function certificateReservationFields(
  info: CertificateInfoDraft,
  rows: CertificateRowDraft[],
  settings: CertificateSettings,
): CertificateFieldWarning[] {
  const candidates: CertificateFieldWarning[] = [
    { label: "공사명", value: info.projectName },
    { label: "위치", value: info.projectLocation },
    { label: "구조형식", value: info.structureType },
    ...rows.flatMap((row, index) => [
      { label: `${index + 1}행 STUD`, value: row.check.stud.spec },
      { label: `${index + 1}행 러너`, value: row.runner },
    ]),
    { label: "사무소 주소 1", value: settings.officeAddress1 },
    { label: "사무소 주소 2", value: settings.officeAddress2 },
    { label: "전화", value: settings.officePhone },
    { label: "직함", value: settings.engineerTitle },
    { label: "성명", value: settings.engineerName },
  ];
  return candidates.filter((field) => findForbiddenWording(field.value).length > 0);
}

export function certificateConfirmMessage(fields: CertificateFieldWarning[]) {
  const list = fields.map((field) => `- ${field.label}: ${field.value}`).join("\n");
  return `다음 입력에 유보 문구가 있으며 확인서에 원문 그대로 인쇄됩니다.\n${list}\n그대로 저장하시겠습니까?`;
}

// 식별 가능한 글자(문자·숫자, 채움 글자 제외)가 있는지. 백엔드 model._blank 와 같은 규칙
// JS 엔진의 \p{L}·\p{N} 은 Electron 판의 유니코드 표를 따라 백엔드 Python 판과 어긋날 수 있다(Codex 1차, item 301).
// 그래서 백엔드 _blank 로 만든 범위표(visible-text-ranges.json, backend/tools/gen_visible_text_ranges.py)만 쓴다
const visibleRanges: ReadonlyArray<readonly [number, number]> = (visibleTextTable.ranges as number[][]).map(([low, high]) => [low, high] as const);

function isVisibleCodePoint(code: number): boolean {
  let low = 0;
  let high = visibleRanges.length - 1;
  while (low <= high) {
    const middle = (low + high) >> 1;
    const [start, end] = visibleRanges[middle];
    if (code < start) high = middle - 1;
    else if (code > end) low = middle + 1;
    else return true;
  }
  return false;
}

export function hasVisibleText(value: string): boolean {
  for (const character of value) {
    const code = character.codePointAt(0);
    if (code !== undefined && isVisibleCodePoint(code)) return true;
  }
  return false;
}

export function signatureComplete(settings: CertificateSettings | null): boolean {
  if (!settings) return false;
  return [settings.officeAddress1, settings.officeAddress2, settings.officePhone, settings.engineerTitle, settings.engineerName]
    .every(hasVisibleText);
}

// 건축물 개요 필수 칸(백엔드 model.validate_document 의 MISSING_FIELD 와 같은 칸, item 301)
const overviewFields = [
  { key: "projectName", label: "공사명" },
  { key: "projectLocation", label: "위치" },
  { key: "structureType", label: "구조형식" },
] as const;

// 비어 있는 개요 칸 이름 목록(화면 순서). 모두 채웠으면 빈 배열
export function certificateMissingOverview(info: Pick<CertificateInfoDraft, "projectName" | "projectLocation" | "structureType">): string[] {
  return overviewFields.filter((field) => !hasVisibleText(info[field.key])).map((field) => field.label);
}

// 개요 빈 칸 안내 문구(저장 버튼 옆 차단 안내). 빈 칸이 없으면 null
export function certificateMissingOverviewMessage(missing: string[]): string | null {
  if (missing.length === 0) return null;
  return `건축물 개요(${missing.join("·")})를 입력해야 HWPX 를 저장할 수 있음.`;
}

// HWPX 저장 버튼을 끄는 사유(버튼 바로 아래에 이 순서로 모두 보인다, item 301 Codex 1차)
export type CertificateBlockerKey = "signature" | "overview" | "range" | "empty" | "tooMany" | "height" | "common" | "ng";
export interface CertificateBlocker {
  key: CertificateBlockerKey;
  text: string;
}

// 열어 온 프로젝트도 목록 추가 때와 같은 공통 조건 비교를 한다. 1행과 다른 행 번호와 항목 이름
export function rowsCommonConditionMismatch(rows: CertificateRowDraft[]): Array<{ rowNumber: number; labels: string[] }> {
  if (rows.length < 2) return [];
  const first = rows[0].check;
  return rows.slice(1).flatMap((row, index) => {
    const names = commonConditionMismatch(first, row.check);
    return names.length > 0 ? [{ rowNumber: index + 2, labels: names.map((name) => commonConditionLabels[name] ?? name) }] : [];
  });
}

export function certificateExportBlockers(info: CertificateInfoDraft, rows: CertificateRowDraft[], settings: CertificateSettings | null): CertificateBlocker[] {
  const blockers: CertificateBlocker[] = [];
  if (!signatureComplete(settings)) blockers.push({ key: "signature", text: "서명 설정(주소·전화·직함·성명)을 입력해야 HWPX 를 저장할 수 있음." });
  const overview = certificateMissingOverviewMessage(certificateMissingOverview(info));
  if (overview) blockers.push({ key: "overview", text: overview });
  const range = certificateInfoRangeError(info);
  if (range) blockers.push({ key: "range", text: range });
  if (rows.length === 0) blockers.push({ key: "empty", text: "확인서 목록에 1행 이상 추가해야 HWPX 를 저장할 수 있음." });
  if (rows.length > certificateMaxRows) blockers.push({ key: "tooMany", text: `확인서 1장에는 ${certificateMaxRows}행까지 넣음. 행을 줄여야 HWPX 를 저장할 수 있음.` });
  if (!rowsHeightReady(rows)) blockers.push({ key: "height", text: "목록 높이 산정이 끝나야 HWPX 를 저장할 수 있음. 산정에 실패했으면 프로젝트를 다시 엶." });
  for (const mismatch of rowsCommonConditionMismatch(rows)) {
    blockers.push({ key: "common", text: `${mismatch.rowNumber}행이 1행과 공통 조건이 다름(${mismatch.labels.join(", ")}). 해당 행을 삭제해야 HWPX 를 저장할 수 있음.` });
  }
  if (rowsHaveNg(rows)) blockers.push({ key: "ng", text: "N.G 행이 있어 HWPX 를 저장할 수 없음. 해당 행을 삭제하거나 입력을 고쳐 다시 추가함." });
  return blockers;
}

// 지진구역계수 입력칸 옆 안내. 값을 반올림하지 않고 0.01 단위가 아니면 바로 알린다(item 301)
export function seismicZoneInputNotice(value: number): string | null {
  if (zoneFactorPrintable(value)) return null;
  const shown = Number.isFinite(value) ? String(value) : "빈 값";
  return `입력값 ${shown}: 지진구역계수 Z 는 0.01 단위 ${seismicZoneFactorMin.toFixed(2)}~${seismicZoneFactorMax.toFixed(2)} 로 입력함(지진구역 I 0.11, II 0.07). 지역계수 S 와 다른 값임.`;
}

// S 와 Z 의 관계 안내(발급은 막지 않음, 소유자 결정 Q10 A)
export function seismicZoneNotice(S: number, zoneFactor: number): string | null {
  if (!(S > 0) || !(zoneFactor > 0)) return null;
  const minimum = zoneFactor * hazardFactor2400 * hazardMapMinimumRatio;
  if (S + 1e-9 >= minimum) return null;
  return `지역계수 S ${S} 가 지진구역계수 ${zoneFactor} × 2.0 × 0.8 = ${Number(minimum.toFixed(3))} 보다 작음(KDS 41 17 00:2022 3.2(1)).`;
}

export function certificateProjectFile(info: CertificateInfoDraft, rows: CertificateRowDraft[], appVersion: string): CertificateProjectFile {
  return {
    format: "kcc-certificate",
    version: 1,
    appVersion,
    info: { ...info },
    rows: rows.map(({ check, calculationMode, runner, summary }) => ({ check, calculationMode, runner, summary })),
  };
}

const calculationModes: CalculationMode[] = ["heightCheck", "maxHeight", "anchorHeight"];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isFiniteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

// 확인서 목록·요청에 쓰는 입력만 확인한다. 나머지 계산 입력 검사는 저장할 때 백엔드가 한다
function isCheckPayload(value: unknown): value is WallCheckPayload {
  if (!isRecord(value) || !isRecord(value.seismic) || !isRecord(value.stud)) return false;
  return (
    typeof value.stud.spec === "string"
    && isFiniteNumber(value.seismic.S)
    && isFiniteNumber(value.seismic.Ip)
    && typeof value.seismic.site_class === "string"
    && isFiniteNumber(value.spacing_mm)
    && isFiniteNumber(value.span_mm)
    && isFiniteNumber(value.anchor_spacing_mm)
    && isFiniteNumber(value.live_load_kN_m2)
    && (value.design_case === "seismic" || value.design_case === "non_seismic")
  );
}

// 참·거짓 입력을 백엔드 API(pydantic v2 bool 변환)와 같은 규칙으로 boolean 으로 바꾼다(IPC certificate-ipc.cjs apiBoolean 과 같은 규칙).
// 받는 값: true·false, 숫자 0·1, 대소문자 무관 "0"·"off"·"f"·"false"·"n"·"no"·"1"·"on"·"t"·"true"·"y"·"yes"(앞뒤 공백 없음). 그 밖은 예외
const apiBoolTrueTexts = ["1", "on", "t", "true", "y", "yes"];
const apiBoolFalseTexts = ["0", "off", "f", "false", "n", "no"];

export function apiBoolean(value: unknown, label: string): boolean {
  if (typeof value === "boolean") return value;
  if (typeof value === "number" && (value === 0 || value === 1)) return value === 1;
  if (typeof value === "string") {
    const text = value.toLowerCase();
    if (apiBoolTrueTexts.includes(text)) return true;
    if (apiBoolFalseTexts.includes(text)) return false;
  }
  throw new Error(`${label} 값이 올바르지 않습니다(참·거짓).`);
}

// 열 때 참·거짓·선택 숫자 입력을 한 번 정규화한다. 이후 공통 조건 비교·발급 요청은 정규화된 값을 쓴다(item 301 Codex 3차)
function normalizedCheckPayload(check: WallCheckPayload, label: string): WallCheckPayload {
  const seismic: Record<string, unknown> = { ...check.seismic };
  if (Object.prototype.hasOwnProperty.call(seismic, "s5_bedrock_depth_unknown")) {
    seismic.s5_bedrock_depth_unknown = apiBoolean(seismic.s5_bedrock_depth_unknown, `${label} S5 110% 적용`);
  }
  if (seismic.Fa !== undefined && seismic.Fa !== null && !(isFiniteNumber(seismic.Fa) && seismic.Fa > 0)) {
    throw new Error(`${label} 단주기 지반증폭계수 Fa 값이 올바르지 않습니다.`);
  }
  const normalized: Record<string, unknown> = { ...check, seismic };
  if (Object.prototype.hasOwnProperty.call(normalized, "anchor_apply_seismic_cap")) {
    normalized.anchor_apply_seismic_cap = apiBoolean(normalized.anchor_apply_seismic_cap, `${label} 앵커 내진 상한 적용`);
  }
  return normalized as unknown as WallCheckPayload;
}

// 프로젝트 파일을 화면 상태로 바꾼다. 형식이 다르면 예외(silent 실패 금지)
export function parseCertificateProject(value: unknown): { info: CertificateInfoDraft; rows: CertificateRowDraft[] } {
  if (!isRecord(value) || value.format !== "kcc-certificate" || value.version !== 1) {
    throw new Error("확인서 프로젝트 파일 형식이 올바르지 않습니다.");
  }
  const info = value.info;
  if (!isRecord(info)) throw new Error("확인서 프로젝트 파일에 건축물 개요가 없습니다.");
  const importance = info.importanceClass;
  if (!importanceClassOptions.includes(importance as ImportanceClass)) throw new Error("중요도분류 값이 올바르지 않습니다.");
  if (!(Number.isInteger(info.roundNo) && Number(info.roundNo) >= 1 && Number(info.roundNo) <= roundNoMax)) {
    throw new Error("차수 값이 올바르지 않습니다.");
  }
  if (!zoneFactorPrintable(info.seismicZoneFactor)) {
    throw new Error("지진구역계수 값이 올바르지 않습니다.");
  }
  const parsedInfo: CertificateInfoDraft = {
    roundNo: Number(info.roundNo),
    projectName: String(info.projectName ?? ""),
    projectLocation: String(info.projectLocation ?? ""),
    structureType: String(info.structureType ?? ""),
    importanceClass: importance as ImportanceClass,
    seismicZoneFactor: Number(info.seismicZoneFactor),
  };
  if (!Array.isArray(value.rows)) throw new Error("확인서 프로젝트 파일에 행 목록이 없습니다.");
  const rows = value.rows.map((row, index) => {
    if (!isRecord(row) || !isCheckPayload(row.check)) throw new Error(`${index + 1}행 계산 입력 형식이 올바르지 않습니다.`);
    if (!calculationModes.includes(row.calculationMode as CalculationMode)) throw new Error(`${index + 1}행 계산 모드가 올바르지 않습니다.`);
    // 목록 표시값은 파일의 summary 가 아니라 계산 입력에서 다시 만든다. 높이는 발급과 같은 규칙(Q17)으로
    // 백엔드가 산정할 때까지 미산정(null)이다(산정 모드의 저장 입력 높이를 결과처럼 보이지 않게, Codex 5차)
    const check = normalizedCheckPayload(row.check, `${index + 1}행`);
    return certificateRowDraft(check, row.calculationMode as CalculationMode, String(row.runner ?? ""), null);
  });
  return { info: parsedInfo, rows };
}
