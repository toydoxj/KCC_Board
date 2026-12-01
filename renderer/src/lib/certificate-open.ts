// 확인서 프로젝트 열기 뒤 목록 높이 산정 흐름 (item 295, Codex 5·6차)
// - 높이는 발급과 같은 규칙(Q17)으로 백엔드가 산정한다. 산정 전에는 「산정 중」, 저장 버튼 꺼짐
// - 응답은 요청 당시 행 ID 로 대응시켜 남은 행에 넣고 현재 순서를 지킨다(산정 중 이동·삭제 허용)
// - 그사이 새 프로젝트를 열었으면 이전 요청의 성공·실패 메시지와 높이는 버린다
// - 열기 결과는 message(작업 결과)에 한 번만 쓰고, 산정 중·산정 실패는 loadStatus 에 따로 쓴다.
//   산정 응답이 늦게 와도 그사이 낸 저장·발급 결과 문구를 지우지 않는다(item 301 Codex 2차)
// - 빈 목록은 산정 요청 없이 정상 열기로 둔다(발급의 0행 차단은 백엔드가 유지)
import type { CertificateRowHeight, CertificateRowRequest } from "./api";
import {
  type CertificateInfoDraft,
  type CertificateRowDraft,
  type CertificateRowEvaluation,
  certificateRowRequests,
  heightsByRowId,
} from "./certificate";

export interface ProjectOpenStore {
  loadProject: (info: CertificateInfoDraft, rows: CertificateRowDraft[]) => number;
  isCurrentLoad: (loadId: number) => boolean;
  applyRowHeights: (loadId: number, heights: Map<string, CertificateRowEvaluation>) => boolean;
  setMessage: (message: string | null) => void;
  setLoadStatus: (status: string | null) => void;
}

export const loadStatusText = {
  pending: "목록 높이 산정 중.",
  failed: (detail: string) => `목록 높이 산정 실패: ${detail}. 프로젝트를 다시 여십시오.`,
} as const;

export async function loadProjectWithHeights(
  store: ProjectOpenStore,
  project: { info: CertificateInfoDraft; rows: CertificateRowDraft[] },
  filePath: string,
  evaluate: (rows: CertificateRowRequest[]) => Promise<CertificateRowHeight[]>,
): Promise<void> {
  const loadId = store.loadProject(project.info, project.rows);
  store.setMessage(`프로젝트 열기 완료: ${filePath}`);
  if (project.rows.length === 0) {
    store.setLoadStatus(null);
    return;
  }
  store.setLoadStatus(loadStatusText.pending);
  try {
    const heights = heightsByRowId(project.rows, await evaluate(certificateRowRequests(project.rows)));
    if (store.applyRowHeights(loadId, heights)) store.setLoadStatus(null);
  } catch (error: unknown) {
    if (!store.isCurrentLoad(loadId)) return;
    store.setLoadStatus(loadStatusText.failed(error instanceof Error ? error.message : String(error)));
  }
}
