// 확인서 HWPX 저장·프로젝트 저장·열기 작업의 결과 문구 (item 301, Codex 1차)
// 모든 경로(성공·취소·API 거부·네트워크 오류·파일 쓰기 실패·IPC 거부·브리지 없음)가 문구 하나를 낸다.
// 패널은 이 문구를 저장 버튼 바로 아래 결과 자리에 넣는다. 조용히 끝나는 경로를 두지 않는다
import { loadProjectWithHeights, type ProjectOpenStore } from "./certificate-open";
import type { CertificateRowHeight, CertificateRowRequest } from "./api";
import { certificateConfirmMessage, type CertificateFieldWarning, parseCertificateProject } from "./certificate";
import type { CertificateSettings } from "@/types/electron";

type DesktopBridge = NonNullable<Window["kccBoard"]>;
export type CertificateActionBridge = Partial<Pick<DesktopBridge, "exportCertificateHwpx" | "saveCertificateProject" | "openCertificateProject">>;

export const certificateActionText = {
  exportCanceled: "HWPX 저장을 취소함.",
  exportDesktopOnly: "HWPX 저장은 데스크톱 앱에서만 가능함.",
  exportFailed: "HWPX 저장 실패",
  projectSaveCanceled: "프로젝트 저장을 취소함.",
  projectSaveDesktopOnly: "프로젝트 저장은 데스크톱 앱에서만 가능함.",
  projectSaveFailed: "프로젝트 저장 실패",
  projectOpenCanceled: "프로젝트 열기를 취소함.",
  projectOpenDesktopOnly: "프로젝트 열기는 데스크톱 앱에서만 가능함.",
  projectOpenFailed: "프로젝트 열기 실패",
} as const;

function errorDetail(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

// IPC 가 돌려준 오류 문구는 main 이 작업명을 앞에 붙인다. 문구가 없으면 작업명만 쓴다
function failureText(prefix: string, error: string | undefined): string {
  return error && error.trim() ? error : `${prefix}.`;
}

export async function exportHwpxAction(options: {
  bridge: CertificateActionBridge | undefined;
  project: unknown;
  warnings: CertificateFieldWarning[];
  confirm: (message: string) => boolean;
}): Promise<string> {
  const { bridge, project, warnings, confirm } = options;
  if (warnings.length > 0 && !confirm(certificateConfirmMessage(warnings))) return certificateActionText.exportCanceled;
  if (!bridge?.exportCertificateHwpx) return certificateActionText.exportDesktopOnly;
  try {
    // 발급(행 재계산·발급 조건 검사)과 저장은 main 이 한 작업으로 한다
    const saved = await bridge.exportCertificateHwpx({ project });
    if (!saved.success) return failureText(certificateActionText.exportFailed, saved.error);
    if (saved.canceled) return certificateActionText.exportCanceled;
    return `확인서 저장 완료: ${saved.path ?? "선택한 경로"}`;
  } catch (error: unknown) {
    return `${certificateActionText.exportFailed}: ${errorDetail(error)}`;
  }
}

export async function saveProjectAction(options: {
  bridge: CertificateActionBridge | undefined;
  suggestedFileName: string;
  project: unknown;
}): Promise<string> {
  const { bridge, suggestedFileName, project } = options;
  if (!bridge?.saveCertificateProject) return certificateActionText.projectSaveDesktopOnly;
  try {
    const response = await bridge.saveCertificateProject({ suggestedFileName, project });
    if (!response.success) return failureText(certificateActionText.projectSaveFailed, response.error);
    if (response.canceled) return certificateActionText.projectSaveCanceled;
    return `프로젝트 저장 완료: ${response.path ?? "선택한 경로"}`;
  } catch (error: unknown) {
    return `${certificateActionText.projectSaveFailed}: ${errorDetail(error)}`;
  }
}

// 열기는 산정 흐름(loadProjectWithHeights)이 이어서 문구를 낸다. 그 앞 단계의 결과만 여기서 낸다.
// 프로젝트를 불러오면 바로 끝나고, 높이 산정은 돌려준 Promise 로 이어진다(산정이 늦어도 버튼을 묶지 않음)
export async function openProjectAction(options: {
  bridge: CertificateActionBridge | undefined;
  store: ProjectOpenStore;
  evaluate: (rows: CertificateRowRequest[]) => Promise<CertificateRowHeight[]>;
}): Promise<{ heights: Promise<void> } | null> {
  const { bridge, store, evaluate } = options;
  if (!bridge?.openCertificateProject) {
    store.setMessage(certificateActionText.projectOpenDesktopOnly);
    return null;
  }
  let response: Awaited<ReturnType<NonNullable<CertificateActionBridge["openCertificateProject"]>>>;
  try {
    response = await bridge.openCertificateProject();
  } catch (error: unknown) {
    store.setMessage(`${certificateActionText.projectOpenFailed}: ${errorDetail(error)}`);
    return null;
  }
  if (!response.success) {
    store.setMessage(failureText(certificateActionText.projectOpenFailed, response.error));
    return null;
  }
  if (response.canceled) {
    store.setMessage(certificateActionText.projectOpenCanceled);
    return null;
  }
  let project: ReturnType<typeof parseCertificateProject>;
  try {
    project = parseCertificateProject(response.project);
  } catch (error: unknown) {
    store.setMessage(`${certificateActionText.projectOpenFailed}: ${errorDetail(error)}`);
    return null;
  }
  return { heights: loadProjectWithHeights(store, project, response.path ?? "", evaluate) };
}

// 결과 문구 자리로 포커스를 옮길지 정한다(Codex 1차).
// - 작업을 시작한 적이 없으면(앱 시작 때 설정 읽기 오류 등) 옮기지 않는다
// - 작업을 시작한 요소에 포커스가 그대로 있거나, 포커스가 어디에도 없으면(body) 옮긴다
// - 늦은 응답 사이에 사용자가 다른 입력으로 옮겼으면 그 자리를 지킨다
export function shouldFocusResult(active: unknown, origin: unknown, body: unknown, attempted: boolean): boolean {
  if (!attempted) return false;
  if (active === null || active === undefined || active === body) return true;
  return origin !== null && origin !== undefined && active === origin;
}

// 열기·저장·HWPX 작업을 한 번에 하나만 돌린다. 진행 중 클릭은 무시하고 false 를 돌려준다(연속 클릭 방지, Codex 1차).
// 작업이 예외로 끝나도 onError 로 문구를 남기고 진행 상태를 푼다
export type CertificateBusyAction = "hwpx" | "save" | "open";

export function createActionGuard(hooks: {
  onBegin: (action: CertificateBusyAction) => void;
  onEnd: () => void;
  onError: (text: string) => void;
}) {
  let current: CertificateBusyAction | null = null;
  return {
    get busy() {
      return current;
    },
    async run(action: CertificateBusyAction, work: () => Promise<void>): Promise<boolean> {
      if (current !== null) return false;
      current = action;
      hooks.onBegin(action);
      try {
        await work();
      } catch (error: unknown) {
        hooks.onError(`작업 실패: ${errorDetail(error)}`);
      } finally {
        current = null;
        hooks.onEnd();
      }
      return true;
    },
  };
}

// 앱 시작 때 서명 설정 읽기. 결과는 서명 설정 자리(setSettings·setSettingsError)에만 쓰고
// 작업 결과 문구(message)는 건드리지 않는다. 늦게 와도 최근 저장·발급 결과를 덮지 않는다(item 301 Codex 3차)
export async function loadSettingsAction(options: {
  bridge: Partial<Pick<DesktopBridge, "loadCertificateSettings">> | undefined;
  isCancelled: () => boolean;
  setSettings: (settings: CertificateSettings | null, logoPngBase64: string | null) => void;
  setSettingsError: (text: string | null) => void;
}): Promise<void> {
  const { bridge, isCancelled, setSettings, setSettingsError } = options;
  if (!bridge?.loadCertificateSettings) return;
  try {
    const response = await bridge.loadCertificateSettings();
    if (isCancelled()) return;
    if (response.success) {
      setSettings(response.settings ?? null, response.logoPngBase64 ?? null);
      setSettingsError(null);
    } else {
      setSettingsError(failureText("서명 설정 읽기 실패", response.error));
    }
  } catch (error: unknown) {
    if (!isCancelled()) setSettingsError(`서명 설정 읽기 실패: ${errorDetail(error)}`);
  }
}
