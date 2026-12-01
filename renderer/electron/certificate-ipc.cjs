// 비구조요소 구조안전확인서 IPC (item 295)
// - 확인서 발급+저장: main 이 저장된 서명 설정으로 발급 API(/api/certificate/hwpx)를 부르고, 성공 응답의 파일만 저장한다
// - 서명 설정(사용자 데이터 폴더 certificate_settings.json) 읽기·쓰기, 로고 PNG 고르기
// - 확인서 프로젝트 파일(.kccc.json) 저장·열기(소유자 결정 Q4 A). 저장·열기·발급 모두 같은 스키마 검사를 거친다
// 사무소 정보는 사용자 PC 설정에만 둔다(코드·설치본에 넣지 않음, 소유자 결정 Q2 A).
const path = require("node:path");
const fs = require("node:fs");
const zlib = require("node:zlib");
const crypto = require("node:crypto");
const { checkTrustedSender } = require("./app-origin.cjs");

const SETTINGS_FILE_NAME = "certificate_settings.json";
const PROJECT_FORMAT = "kcc-certificate";
const PROJECT_VERSION = 1;
const PROJECT_EXTENSION = "kccc.json";
// 프로젝트 파일 크기 상한(7행 계산 입력이면 수십 KB)
// 저장할 바이트와 여는 파일 모두 같은 상한으로 검사한다(Codex 2차 검수)
const PROJECT_MAX_BYTES = 1024 * 1024;
// 프로젝트 파일 appVersion 글자 수 상한(예 "0.5.0")
const APP_VERSION_MAX_LENGTH = 32;
// 확인서 칸 한 줄 글자 수 상한(백엔드 config CERTIFICATE_TEXT_MAX_LENGTH 와 같은 값)
const CERTIFICATE_TEXT_MAX_LENGTH = {
  projectName: 60,
  projectLocation: 60,
  structureType: 60,
  runner: 13,
  officeAddress1: 36,
  officeAddress2: 36,
  officePhone: 36,
  engineerTitle: 12,
  engineerName: 14,
};
const SIGNATURE_FIELDS = ["officeAddress1", "officeAddress2", "officePhone", "engineerTitle", "engineerName"];
const INFO_TEXT_FIELDS = ["projectName", "projectLocation", "structureType"];
// 백엔드 config 와 같은 값: 1쪽 행 수 상한, 로고 상한
const CERTIFICATE_MAX_ROWS = 7;
const LOGO_MAX_BYTES = 2 * 1024 * 1024;
const LOGO_MAX_SIDE_PX = 4000;
const ROUND_NO_MAX = 999;
const SEISMIC_ZONE_FACTOR_MAX = 1;
// 확인서에 소수 2자리로 인쇄하므로 0.01 단위 0.01~1.00 만 받는다(백엔드 zone_factor_printable 과 같은 규칙, Codex 4차)
const SEISMIC_ZONE_FACTOR_MIN = 0.01;
const ZONE_FACTOR_SCALE = 100;
const ZONE_STEP_TOLERANCE = 1e-9;
const IMPORTANCE_CLASSES = ["특", "1", "2", "3"];
const CALCULATION_MODES = ["heightCheck", "maxHeight", "anchorHeight"];
const DESIGN_CASES = ["seismic", "non_seismic"];
const PNG_SIGNATURE = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
// 색 형식별 채널 수·허용 비트 깊이(PNG 명세 11.2.2), Adam7 패스(시작 열·행, 간격)
const PNG_COLOR_TYPES = { 0: [1, [1, 2, 4, 8, 16]], 2: [3, [8, 16]], 3: [1, [1, 2, 4, 8]], 4: [2, [8, 16]], 6: [4, [8, 16]] };
const ADAM7 = [[0, 0, 8, 8], [4, 0, 8, 8], [0, 4, 4, 8], [2, 0, 4, 4], [0, 2, 2, 4], [1, 0, 2, 2], [0, 1, 1, 2]];
const ZIP_SIGNATURE = Buffer.from([0x50, 0x4b, 0x03, 0x04]);
// 발급 호출자 확인 헤더(백엔드 config CERTIFICATE_TOKEN_HEADER 와 같은 값, Codex 3차 검수)
const CERTIFICATE_TOKEN_HEADER = "X-KCC-Certificate-Token";
// 실행별 비밀값 바이트 수(16진수 64자)
const CERTIFICATE_TOKEN_BYTES = 32;

function safeFileName(value, fallback, extension) {
  const name = typeof value === "string" && value.trim() ? value.trim() : fallback;
  const sanitized = name.replace(/[\\/:*?"<>|]/g, "_");
  return sanitized.toLowerCase().endsWith(`.${extension}`) ? sanitized : `${sanitized}.${extension}`;
}

// 고른 경로에 확장자를 붙인다. replaceSuffix(예 ".json")로 끝나면 그 부분을 바꾼다
function withExtension(selectedPath, extension, replaceSuffix = null) {
  if (selectedPath.toLowerCase().endsWith(`.${extension}`)) return selectedPath;
  const base = replaceSuffix && selectedPath.toLowerCase().endsWith(replaceSuffix) ? selectedPath.slice(0, -replaceSuffix.length) : selectedPath;
  return `${base}.${extension}`;
}

// 확장자를 붙여 대화상자의 덮어쓰기 확인을 거치지 않은 다른 파일이 되면 덮어쓰지 않는다
function checkAdjustedPath(selectedPath, outputPath) {
  if (outputPath !== selectedPath && fs.existsSync(outputPath)) {
    throw new Error(`같은 이름의 파일이 있습니다. 다른 이름을 고르십시오: ${outputPath}`);
  }
  return outputPath;
}

function isRecord(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function finiteNumber(value, label, { min = -Infinity, max = Infinity, exclusiveMin = false, integer = false } = {}) {
  const ok = typeof value === "number" && Number.isFinite(value) && (exclusiveMin ? value > min : value >= min) && value <= max
    && (!integer || Number.isInteger(value));
  if (!ok) throw new Error(`${label} 값이 올바르지 않습니다.`);
  return value;
}

function limitedText(value, field, label) {
  if (typeof value !== "string" || value.trim().length > CERTIFICATE_TEXT_MAX_LENGTH[field]) {
    throw new Error(`${label} 값이 올바르지 않습니다(${CERTIFICATE_TEXT_MAX_LENGTH[field]}자 이하).`);
  }
  return value;
}

function validateSettings(value) {
  if (!isRecord(value)) throw new Error("서명 설정 형식이 올바르지 않습니다.");
  const settings = {};
  for (const field of SIGNATURE_FIELDS) settings[field] = limitedText(value[field], field, `서명 설정 ${field}`);
  if (value.logoPath !== null && value.logoPath !== undefined && typeof value.logoPath !== "string") {
    throw new Error("로고 경로 형식이 올바르지 않습니다.");
  }
  settings.logoPath = value.logoPath ? value.logoPath : null;
  return settings;
}

// 참·거짓 입력을 백엔드 API(pydantic v2 bool 변환, backend/api/schemas.py)와 같은 규칙으로 boolean 으로 바꾼다.
// 받는 값: true·false, 숫자 0·1, 대소문자 무관 문자열 "0"·"off"·"f"·"false"·"n"·"no"·"1"·"on"·"t"·"true"·"y"·"yes"(앞뒤 공백 없음).
// 그 밖의 값은 API 도 거부하므로 열기 단계에서 이름을 밝혀 거부한다(item 301 Codex 3차)
const API_BOOL_TRUE_TEXTS = ["1", "on", "t", "true", "y", "yes"];
const API_BOOL_FALSE_TEXTS = ["0", "off", "f", "false", "n", "no"];

function apiBoolean(value, label) {
  if (typeof value === "boolean") return value;
  if (typeof value === "number" && (value === 0 || value === 1)) return value === 1;
  if (typeof value === "string") {
    const text = value.toLowerCase();
    if (API_BOOL_TRUE_TEXTS.includes(text)) return true;
    if (API_BOOL_FALSE_TEXTS.includes(text)) return false;
  }
  throw new Error(`${label} 값이 올바르지 않습니다(참·거짓).`);
}

// 열기 때 참·거짓·선택 숫자 입력을 한 번 정규화한 사본을 만든다. 공통 조건 비교와 발급 요청이 같은 값을 쓴다
function normalizedCheck(check, label) {
  const seismic = { ...check.seismic };
  if (Object.prototype.hasOwnProperty.call(seismic, "s5_bedrock_depth_unknown")) {
    seismic.s5_bedrock_depth_unknown = apiBoolean(seismic.s5_bedrock_depth_unknown, `${label} S5 110% 적용`);
  }
  if (seismic.Fa !== undefined && seismic.Fa !== null) {
    finiteNumber(seismic.Fa, `${label} 단주기 지반증폭계수 Fa`, { min: 0, exclusiveMin: true });
  }
  const normalized = { ...check, seismic };
  if (Object.prototype.hasOwnProperty.call(normalized, "anchor_apply_seismic_cap")) {
    normalized.anchor_apply_seismic_cap = apiBoolean(normalized.anchor_apply_seismic_cap, `${label} 앵커 내진 상한 적용`);
  }
  return normalized;
}

// 확인서 목록·요청에 쓰는 계산 입력만 확인한다. 나머지 계산 입력 검사는 발급 때 백엔드가 한다
function validateCheck(check, label) {
  if (!isRecord(check) || !isRecord(check.seismic) || !isRecord(check.stud)) throw new Error(`${label} 계산 입력 형식이 올바르지 않습니다.`);
  if (typeof check.stud.spec !== "string" || !check.stud.spec) throw new Error(`${label} STUD 규격이 없습니다.`);
  finiteNumber(check.seismic.S, `${label} 지역계수 S`, { min: 0, exclusiveMin: true });
  finiteNumber(check.seismic.Ip, `${label} 중요도계수 Ip`, { min: 0, exclusiveMin: true });
  if (typeof check.seismic.site_class !== "string") throw new Error(`${label} 지반분류 값이 올바르지 않습니다.`);
  for (const [name, text] of [["spacing_mm", "STUD 간격"], ["span_mm", "높이"], ["anchor_spacing_mm", "고정못 간격"]]) {
    finiteNumber(check[name], `${label} ${text}`, { min: 0, exclusiveMin: true });
  }
  finiteNumber(check.live_load_kN_m2, `${label} 활하중`, { min: 0 });
  if (!DESIGN_CASES.includes(check.design_case)) throw new Error(`${label} 검토 구분 값이 올바르지 않습니다.`);
  return normalizedCheck(check, label);
}

function zoneFactorPrintable(value) {
  if (typeof value !== "number" || !Number.isFinite(value)) return false;
  const scaled = value * ZONE_FACTOR_SCALE;
  return Math.abs(scaled - Math.round(scaled)) <= ZONE_STEP_TOLERANCE
    && value >= SEISMIC_ZONE_FACTOR_MIN - ZONE_STEP_TOLERANCE && value <= SEISMIC_ZONE_FACTOR_MAX + ZONE_STEP_TOLERANCE;
}

function zoneFactor(value) {
  if (!zoneFactorPrintable(value)) {
    throw new Error(`지진구역계수 값이 올바르지 않습니다(0.01 단위 ${SEISMIC_ZONE_FACTOR_MIN.toFixed(2)}~${SEISMIC_ZONE_FACTOR_MAX.toFixed(2)}).`);
  }
  return value;
}

function appVersionText(value) {
  if (value === undefined) return "";
  if (typeof value !== "string" || value.length > APP_VERSION_MAX_LENGTH) {
    throw new Error(`appVersion 값이 올바르지 않습니다(${APP_VERSION_MAX_LENGTH}자 이하 문자열).`);
  }
  return value;
}

// 프로젝트 파일 스키마(version 1). 저장·열기·발급에 같이 쓴다
function validateProject(value) {
  if (!isRecord(value)) throw new Error("확인서 프로젝트 파일 형식이 올바르지 않습니다.");
  if (value.format !== PROJECT_FORMAT || value.version !== PROJECT_VERSION) {
    throw new Error(`확인서 프로젝트 파일이 아닙니다(format ${String(value.format)}, version ${String(value.version)}).`);
  }
  if (!isRecord(value.info) || !Array.isArray(value.rows)) throw new Error("확인서 프로젝트 파일에 info·rows 가 없습니다.");
  const info = value.info;
  const normalizedInfo = {
    roundNo: finiteNumber(info.roundNo, "차수", { min: 1, max: ROUND_NO_MAX, integer: true }),
    importanceClass: IMPORTANCE_CLASSES.includes(info.importanceClass) ? info.importanceClass : (() => { throw new Error("중요도분류 값이 올바르지 않습니다."); })(),
    seismicZoneFactor: zoneFactor(info.seismicZoneFactor),
  };
  for (const field of INFO_TEXT_FIELDS) normalizedInfo[field] = limitedText(info[field], field, field);
  if (value.rows.length > CERTIFICATE_MAX_ROWS) throw new Error(`확인서 행은 ${CERTIFICATE_MAX_ROWS}행까지입니다.`);
  const rows = value.rows.map((row, index) => {
    const label = `${index + 1}행`;
    if (!isRecord(row)) throw new Error(`${label} 형식이 올바르지 않습니다.`);
    if (!CALCULATION_MODES.includes(row.calculationMode)) throw new Error(`${label} 계산 모드가 올바르지 않습니다.`);
    return {
      check: validateCheck(row.check, label),
      calculationMode: row.calculationMode,
      runner: limitedText(row.runner, "runner", `${label} 러너`),
    };
  });
  return {
    format: PROJECT_FORMAT,
    version: PROJECT_VERSION,
    appVersion: appVersionText(value.appVersion),
    info: normalizedInfo,
    rows,
  };
}

function projectSizeError(label) {
  return new Error(`확인서 프로젝트 파일 크기가 ${PROJECT_MAX_BYTES / 1024}KB 를 넘습니다: ${label}`);
}

// 저장할 바이트를 먼저 만들고 여는 쪽과 같은 상한을 확인한다(열 수 없는 파일을 쓰지 않게)
function projectFileBytes(project) {
  const data = Buffer.from(JSON.stringify(project, null, 2), "utf-8");
  if (data.length > PROJECT_MAX_BYTES) throw projectSizeError("저장할 내용");
  return data;
}

// 연 파일 핸들에서 상한+1 바이트까지만 읽는다(stat 뒤 파일이 바뀌어도 상한을 넘겨 읽지 않음)
async function readLimitedFile(filePath, limit) {
  const handle = await fs.promises.open(filePath, "r");
  try {
    if (!(await handle.stat()).isFile()) throw new Error(`일반 파일이 아닙니다: ${filePath}`);
    const buffer = Buffer.alloc(limit + 1);
    let total = 0;
    while (total < buffer.length) {
      const { bytesRead } = await handle.read(buffer, total, buffer.length - total, total);
      if (bytesRead === 0) break;
      total += bytesRead;
    }
    if (total > limit) throw projectSizeError(filePath);
    return buffer.subarray(0, total);
  } finally {
    await handle.close();
  }
}

async function readProjectFile(filePath) {
  const text = (await readLimitedFile(filePath, PROJECT_MAX_BYTES)).toString("utf-8");
  let parsed;
  try {
    parsed = JSON.parse(text);
  } catch (error) {
    throw new Error(`확인서 프로젝트 파일 JSON 을 읽지 못했습니다: ${error instanceof Error ? error.message : String(error)}`);
  }
  return validateProject(parsed);
}

function pngRowBytes(width, bitsPerPixel) {
  return 1 + Math.ceil((width * bitsPerPixel) / 8);
}

function pngExpectedSize(width, height, bitsPerPixel, interlace) {
  if (interlace === 0) return height * pngRowBytes(width, bitsPerPixel);
  let total = 0;
  for (const [startX, startY, stepX, stepY] of ADAM7) {
    const columns = width > startX ? Math.ceil((width - startX) / stepX) : 0;
    const rows = height > startY ? Math.ceil((height - startY) / stepY) : 0;
    if (columns && rows) total += rows * pngRowBytes(columns, bitsPerPixel);
  }
  return total;
}

function pngPasses(width, height, interlace) {
  if (interlace === 0) return [[width, height]];
  const passes = [];
  for (const [startX, startY, stepX, stepY] of ADAM7) {
    const columns = width > startX ? Math.ceil((width - startX) / stepX) : 0;
    const rows = height > startY ? Math.ceil((height - startY) / stepY) : 0;
    if (columns && rows) passes.push([columns, rows]);
  }
  return passes;
}

function paeth(left, up, upLeft) {
  const estimate = left + up - upLeft;
  const [distanceLeft, distanceUp, distanceUpLeft] = [Math.abs(estimate - left), Math.abs(estimate - up), Math.abs(estimate - upLeft)];
  if (distanceLeft <= distanceUp && distanceLeft <= distanceUpLeft) return left;
  return distanceUp <= distanceUpLeft ? up : upLeft;
}

// PNG 명세 9.2 필터를 되돌린다(row 를 제자리에서 바꿈)
function unfilterRow(kind, row, previous, step) {
  if (kind === 0) return;
  for (let index = 0; index < row.length; index += 1) {
    const left = index >= step ? row[index - step] : 0;
    const up = previous[index];
    let predictor;
    if (kind === 1) predictor = left;
    else if (kind === 2) predictor = up;
    else if (kind === 3) predictor = (left + up) >> 1;
    else predictor = paeth(left, up, index >= step ? previous[index - step] : 0);
    row[index] = (row[index] + predictor) & 0xff;
  }
}

// 행 필터 형식(0~4)을 확인하고, 팔레트 그림이면 색 번호가 팔레트 안에 있는지 확인한다(Codex 2차 검수)
function checkPngScanlines(raw, header, paletteEntries) {
  const bitsPerPixel = PNG_COLOR_TYPES[header.color][0] * header.depth;
  const step = Math.max(1, bitsPerPixel >> 3);
  const checkIndex = header.color === 3 && paletteEntries < 2 ** header.depth;
  let position = 0;
  for (const [columns, rows] of pngPasses(header.width, header.height, header.interlace)) {
    const length = pngRowBytes(columns, bitsPerPixel) - 1;
    let previous = new Uint8Array(length);
    for (let rowIndex = 0; rowIndex < rows; rowIndex += 1) {
      const kind = raw[position];
      if (kind > 4) throw new Error(`PNG 스캔라인 필터 형식이 올바르지 않습니다(${kind}).`);
      if (checkIndex) {
        const row = Uint8Array.from(raw.subarray(position + 1, position + 1 + length));
        unfilterRow(kind, row, previous, step);
        const perByte = 8 / header.depth;
        const mask = 2 ** header.depth - 1;
        for (let column = 0; column < columns; column += 1) {
          const value = header.depth === 8
            ? row[column]
            : (row[Math.floor(column / perByte)] >> (8 - header.depth * ((column % perByte) + 1))) & mask;
          if (value >= paletteEntries) throw new Error(`PNG 색 번호(${value})가 팔레트 수(${paletteEntries})를 넘습니다.`);
        }
        previous = row;
      }
      position += 1 + length;
    }
  }
}

// 정상으로 풀리는 PNG 인지 확인한다(덩이 CRC·IHDR·PLTE·IEND·이미지 데이터 길이·스캔라인 필터·팔레트 번호).
// 백엔드 backend/certificate/png.py 와 같은 규칙
function validatePng(data) {
  if (data.length > LOGO_MAX_BYTES) throw new Error(`로고 그림 크기가 ${LOGO_MAX_BYTES / 1024 / 1024}MB 를 넘습니다.`);
  if (data.length < PNG_SIGNATURE.length || !data.subarray(0, PNG_SIGNATURE.length).equals(PNG_SIGNATURE)) {
    throw new Error("로고 그림은 PNG 파일이어야 합니다.");
  }
  let position = PNG_SIGNATURE.length;
  let header = null;
  let paletteEntries = 0;
  let ended = false;
  const compressed = [];
  while (position < data.length) {
    if (position + 12 > data.length) throw new Error("PNG 덩이가 잘렸습니다.");
    const length = data.readUInt32BE(position);
    const kind = data.toString("latin1", position + 4, position + 8);
    const crcEnd = position + 12 + length;
    if (crcEnd > data.length) throw new Error("PNG 덩이가 잘렸습니다.");
    const body = data.subarray(position + 8, position + 8 + length);
    if (zlib.crc32(data.subarray(position + 4, position + 8 + length)) !== data.readUInt32BE(crcEnd - 4)) {
      throw new Error(`PNG ${kind} 덩이 CRC 가 맞지 않습니다.`);
    }
    if (header === null && kind !== "IHDR") throw new Error("PNG 첫 덩이가 IHDR 이 아닙니다.");
    if (kind === "IHDR") {
      if (header !== null || length !== 13) throw new Error("PNG IHDR 이 올바르지 않습니다.");
      const width = body.readUInt32BE(0);
      const height = body.readUInt32BE(4);
      const [depth, color, compression, filtering, interlace] = [body[8], body[9], body[10], body[11], body[12]];
      if (!(width > 0 && width <= LOGO_MAX_SIDE_PX && height > 0 && height <= LOGO_MAX_SIDE_PX)) {
        throw new Error(`로고 그림 픽셀 수는 한 변 ${LOGO_MAX_SIDE_PX} 이하여야 합니다(${width}x${height}).`);
      }
      const colorType = PNG_COLOR_TYPES[color];
      if (!colorType || !colorType[1].includes(depth) || compression || filtering || ![0, 1].includes(interlace)) {
        throw new Error("PNG 형식 값이 올바르지 않습니다.");
      }
      header = { width, height, depth, color, interlace };
    } else if (kind === "PLTE") {
      const entries = length / 3;
      if (
        paletteEntries
        || compressed.length
        || header.color === 0
        || header.color === 4
        || length % 3
        || entries < 1
        || entries > 256
        || (header.color === 3 && entries > 2 ** header.depth)
      ) {
        throw new Error("PNG 팔레트(PLTE)가 올바르지 않습니다.");
      }
      paletteEntries = entries;
    } else if (kind === "IDAT") {
      compressed.push(body);
    } else if (kind === "IEND") {
      ended = crcEnd === data.length;
      break;
    }
    position = crcEnd;
  }
  if (header === null || !ended) throw new Error("PNG 가 IEND 로 끝나지 않습니다.");
  if (header.color === 3 && !paletteEntries) throw new Error("팔레트 PNG 에 PLTE 덩이가 없습니다.");
  const expected = pngExpectedSize(header.width, header.height, PNG_COLOR_TYPES[header.color][0] * header.depth, header.interlace);
  let raw;
  try {
    raw = zlib.inflateSync(Buffer.concat(compressed), { maxOutputLength: expected + 1 });
  } catch (error) {
    throw new Error(`PNG 이미지 데이터를 풀지 못했습니다: ${error instanceof Error ? error.message : String(error)}`);
  }
  if (raw.length !== expected) throw new Error("PNG 이미지 데이터 길이가 맞지 않습니다.");
  checkPngScanlines(raw, header, paletteEntries);
  return [header.width, header.height];
}

async function readPng(filePath) {
  const { size } = await fs.promises.stat(filePath);
  if (size > LOGO_MAX_BYTES) throw new Error(`로고 그림 크기가 ${LOGO_MAX_BYTES / 1024 / 1024}MB 를 넘습니다: ${filePath}`);
  const data = await fs.promises.readFile(filePath);
  try {
    validatePng(data);
  } catch (error) {
    throw new Error(`${error instanceof Error ? error.message : String(error)} (${filePath})`);
  }
  return data;
}

// 로고 경로는 대화상자로 고른 파일이거나 이미 저장된 설정의 파일만 받는다(렌더러가 임의 파일을 읽지 못하게)
function checkLogoPath(requested, chosenPaths, currentPath) {
  if (!requested) return null;
  if (chosenPaths.has(requested) || requested === currentPath) return requested;
  throw new Error("로고는 「선택」 대화상자로 선택한 로고 파일만 저장할 수 있습니다.");
}

// 검사한 프로젝트로 발급 API 요청 본문을 만든다. 서명은 넣지 않는다
// (백엔드가 앱 서명 설정 파일 KCC_BOARD_CERTIFICATE_SETTINGS 에서 읽음, Codex 2차 검수)
function certificateApiRequest(project) {
  return {
    info: {
      round_no: project.info.roundNo,
      project_name: project.info.projectName,
      project_location: project.info.projectLocation,
      structure_type: project.info.structureType,
      importance_class: project.info.importanceClass,
      seismic_zone_factor: project.info.seismicZoneFactor,
    },
    rows: project.rows.map((row) => ({ check: row.check, calculation_mode: row.calculationMode, runner: row.runner })),
  };
}

function decodeHwpx(fileBase64) {
  if (typeof fileBase64 !== "string" || !fileBase64) throw new Error("저장할 HWPX 데이터가 없습니다.");
  const data = Buffer.from(fileBase64, "base64");
  if (data.length < ZIP_SIGNATURE.length || !data.subarray(0, ZIP_SIGNATURE.length).equals(ZIP_SIGNATURE)) {
    throw new Error("HWPX 데이터가 올바르지 않습니다.");
  }
  return data;
}

// 같은 폴더의 임시 파일을 다 쓴 뒤 이름 바꾸기로 교체한다(쓰는 도중 실패해도 기존 파일은 그대로)
// 같은 폴더에 새 임시 파일을 배타적으로(wx: 이미 있는 파일·링크면 실패) 만들어 그 핸들로 쓰고 이름을 바꾼다.
// 실패하면 이 호출이 만든 임시 파일만 지운다(Codex 3차 검수)
function writeAtomic(filePath, data) {
  const temporaryPath = path.join(
    path.dirname(filePath),
    `.${path.basename(filePath)}.${crypto.randomBytes(8).toString("hex")}.tmp`,
  );
  const descriptor = fs.openSync(temporaryPath, "wx");
  let renamed = false;
  try {
    try {
      fs.writeFileSync(descriptor, data);
      fs.fsyncSync(descriptor);
    } finally {
      fs.closeSync(descriptor);
    }
    fs.renameSync(temporaryPath, filePath);
    renamed = true;
  } finally {
    if (!renamed) fs.rmSync(temporaryPath, { force: true });
  }
}

// 실행마다 새 발급 비밀값을 만든다. main 이 백엔드 env 와 발급 요청 헤더에 같이 쓴다
function createCertificateToken() {
  return crypto.randomBytes(CERTIFICATE_TOKEN_BYTES).toString("hex");
}

// 발급 API 호출과 저장을 한 작업으로 한다. API 성공 응답의 파일만 저장한다
// postJson(body) → API 응답 봉투, choosePath(suggestedFileName) → 고른 경로 또는 null(취소)
async function issueCertificate({ request, postJson, choosePath }) {
  try {
    const envelope = await postJson(request);
    if (!isRecord(envelope) || envelope.success !== true || !isRecord(envelope.data)) {
      const message = isRecord(envelope) && isRecord(envelope.error) ? envelope.error.message : "발급 API 응답 형식이 올바르지 않습니다.";
      const code = isRecord(envelope) && isRecord(envelope.error) ? envelope.error.code : null;
      return { success: false, canceled: false, code, error: `확인서 발급 거부: ${message}` };
    }
    const data = decodeHwpx(envelope.data.file_base64);
    const fileName = safeFileName(envelope.data.suggested_file_name, "구조안전확인서.hwpx", "hwpx");
    const selectedPath = await choosePath(fileName);
    if (!selectedPath) return { success: true, canceled: true };
    const outputPath = checkAdjustedPath(selectedPath, withExtension(selectedPath, "hwpx"));
    writeAtomic(outputPath, data);
    return { success: true, canceled: false, path: outputPath };
  } catch (error) {
    return { success: false, canceled: false, error: `확인서 저장 실패: ${error instanceof Error ? error.message : String(error)}` };
  }
}

function failure(error, prefix) {
  return { success: false, canceled: false, error: `${prefix}: ${error instanceof Error ? error.message : String(error)}` };
}

// 서명 설정 파일 경로. 백엔드에도 같은 경로를 환경변수로 넘긴다(main.cjs)
function settingsFilePath(app) {
  return path.join(app.getPath("userData"), SETTINGS_FILE_NAME);
}

function registerCertificateHandlers({
  app, BrowserWindow, dialog, ipcMain, appendLog, apiBaseUrl, certificateToken, getMainWindow, allowedOrigins,
}) {
  if (typeof getMainWindow !== "function" || !Array.isArray(allowedOrigins) || allowedOrigins.length === 0) {
    throw new Error("확인서 IPC 의 메인 창·앱 출처 설정이 없습니다(main 설정 오류).");
  }
  if (typeof certificateToken !== "string" || certificateToken.length < CERTIFICATE_TOKEN_BYTES) {
    throw new Error("확인서 발급 비밀값이 없습니다(main 설정 오류).");
  }
  const settingsPath = () => settingsFilePath(app);
  // 이번 실행에서 로고 대화상자로 고른 경로
  const chosenLogoPaths = new Set();
  const loadSettings = async () => {
    if (!fs.existsSync(settingsPath())) return null;
    let parsed;
    try {
      parsed = JSON.parse(await fs.promises.readFile(settingsPath(), "utf-8"));
    } catch (error) {
      throw new Error(`서명 설정 파일이 손상되었습니다. 「서명 설정」에서 다시 입력해 저장하십시오(${error instanceof Error ? error.message : String(error)}).`);
    }
    return validateSettings(parsed);
  };
  const ownerOf = (event) => BrowserWindow.fromWebContents(event.sender);

  const handle = (channel, prefix, handler) => {
    ipcMain.removeHandler(channel);
    ipcMain.handle(channel, async (event, payload) => {
      try {
        // 모든 확인서 IPC 공통: 등록된 메인 창 최상위 프레임의 앱 출처 문서만 처리한다(Codex 4차)
        checkTrustedSender(event, { getMainWindow, allowedOrigins });
        return await handler(event, payload);
      } catch (error) {
        appendLog(`${channel} error: ${error instanceof Error ? error.stack || error.message : String(error)}`);
        return failure(error, prefix);
      }
    });
  };

  handle("export-certificate-hwpx", "확인서 저장 실패", async (event, options = {}) => {
    const project = validateProject(options.project);
    const result = await issueCertificate({
      request: certificateApiRequest(project),
      postJson: async (body) => {
        const response = await fetch(`${apiBaseUrl()}/api/certificate/hwpx`, {
          method: "POST",
          headers: { "Content-Type": "application/json", [CERTIFICATE_TOKEN_HEADER]: certificateToken },
          body: JSON.stringify(body),
        });
        return response.json();
      },
      choosePath: async (fileName) => {
        const qaDirectory = process.env.KCC_STABLE_QA_CERTIFICATE_DIR;
        if (qaDirectory) {
          fs.mkdirSync(qaDirectory, { recursive: true });
          return path.join(qaDirectory, fileName);
        }
        const selection = await dialog.showSaveDialog(ownerOf(event), {
          title: "구조안전확인서 HWPX 저장",
          defaultPath: path.join(app.getPath("documents"), fileName),
          filters: [{ name: "한글 문서(HWPX)", extensions: ["hwpx"] }],
          properties: ["createDirectory", "showOverwriteConfirmation"],
        });
        return selection.canceled || !selection.filePath ? null : selection.filePath;
      },
    });
    if (!result.success) appendLog(`export-certificate-hwpx: ${result.error}`);
    return result;
  });

  handle("load-certificate-settings", "서명 설정 읽기 실패", async () => {
    const settings = await loadSettings();
    if (!settings) return { success: true, settings: null, logoPngBase64: null };
    const logoPngBase64 = settings.logoPath ? (await readPng(settings.logoPath)).toString("base64") : null;
    return { success: true, settings, logoPngBase64 };
  });

  handle("save-certificate-settings", "서명 설정 저장 실패", async (_event, value) => {
    const settings = validateSettings(value);
    // 기존 로고 경로를 다시 쓸 때만 현재 설정을 읽는다. 로고가 없거나 이번에 고른 로고면 읽지 않으므로
    // 손상된 설정 파일도 새 값으로 덮어 복구할 수 있다(Codex 3차 검수)
    const reuseCurrentLogo = settings.logoPath !== null && !chosenLogoPaths.has(settings.logoPath);
    const current = reuseCurrentLogo ? await loadSettings() : null;
    settings.logoPath = checkLogoPath(settings.logoPath, chosenLogoPaths, current ? current.logoPath : null);
    if (settings.logoPath) await readPng(settings.logoPath);
    fs.mkdirSync(path.dirname(settingsPath()), { recursive: true });
    writeAtomic(settingsPath(), JSON.stringify(settings, null, 2));
    return { success: true };
  });

  handle("choose-certificate-logo", "로고 선택 실패", async (event) => {
    const selection = await dialog.showOpenDialog(ownerOf(event), {
      title: "서명란 로고(PNG) 선택",
      filters: [{ name: "PNG 그림", extensions: ["png"] }],
      properties: ["openFile"],
    });
    if (selection.canceled || selection.filePaths.length === 0) return { success: true, canceled: true };
    await readPng(selection.filePaths[0]);
    chosenLogoPaths.add(selection.filePaths[0]);
    return { success: true, canceled: false, path: selection.filePaths[0] };
  });

  handle("save-certificate-project", "확인서 프로젝트 저장 실패", async (event, options = {}) => {
    const project = validateProject(options.project);
    // 대화상자를 열기 전에 저장할 바이트와 상한을 확인한다
    const data = projectFileBytes(project);
    const fileName = safeFileName(options.suggestedFileName, "구조안전확인서", PROJECT_EXTENSION);
    const selection = await dialog.showSaveDialog(ownerOf(event), {
      title: "확인서 프로젝트 저장",
      defaultPath: path.join(app.getPath("documents"), fileName),
      filters: [{ name: "확인서 프로젝트", extensions: [PROJECT_EXTENSION] }],
      properties: ["createDirectory", "showOverwriteConfirmation"],
    });
    if (selection.canceled || !selection.filePath) return { success: true, canceled: true };
    const outputPath = checkAdjustedPath(selection.filePath, withExtension(selection.filePath, PROJECT_EXTENSION, ".json"));
    writeAtomic(outputPath, data);
    return { success: true, canceled: false, path: outputPath };
  });

  handle("open-certificate-project", "확인서 프로젝트 열기 실패", async (event) => {
    const selection = await dialog.showOpenDialog(ownerOf(event), {
      title: "확인서 프로젝트 열기",
      filters: [{ name: "확인서 프로젝트", extensions: [PROJECT_EXTENSION] }],
      properties: ["openFile"],
    });
    if (selection.canceled || selection.filePaths.length === 0) return { success: true, canceled: true };
    const project = await readProjectFile(selection.filePaths[0]);
    return { success: true, canceled: false, path: selection.filePaths[0], project };
  });
}

module.exports = {
  apiBoolean,
  LOGO_MAX_BYTES,
  LOGO_MAX_SIDE_PX,
  PROJECT_FORMAT,
  PROJECT_MAX_BYTES,
  PROJECT_VERSION,
  certificateApiRequest,
  CERTIFICATE_TOKEN_HEADER,
  checkLogoPath,
  createCertificateToken,
  decodeHwpx,
  issueCertificate,
  projectFileBytes,
  readPng,
  readProjectFile,
  registerCertificateHandlers,
  safeFileName,
  settingsFilePath,
  validatePng,
  validateProject,
  validateSettings,
  withExtension,
  writeAtomic,
};
