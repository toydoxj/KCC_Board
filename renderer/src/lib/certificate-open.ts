// 확인서 프로젝트 열기 뒤 목록 높이 산정 흐름 (item 295, Codex 5·6차)
// - 높이는 발급과 같은 규칙(Q17)으로 백엔드가 산정한다. 산정 전에는 「산정 중」, 저장 버튼 꺼짐
// - 응답은 요청 당시 행 ID 로 대응시켜 남은 행에 넣고 현재 순서를 지킨다(산정 중 이동·삭제 허용)
// - 그사이 새 프로젝트를 열었으면 이전 요청의 성공·실패 메시지와 높이는 버린다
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
}

export async function loadProjectWithHeights(
  store: ProjectOpenStore,
  project: { info: CertificateInfoDraft; rows: CertificateRowDraft[] },
  filePath: string,
  evaluate: (rows: CertificateRowRequest[]) => Promise<CertificateRowHeight[]>,
): Promise<void> {
  const loadId = store.loadProject(project.info, project.rows);
  const done = `프로젝트 열기 완료: ${filePath}`;
  if (project.rows.length === 0) {
    store.setMessage(done);
    return;
  }
  store.setMessage(`${done}. 목록 높이 산정 중`);
  try {
    const heights = heightsByRowId(project.rows, await evaluate(certificateRowRequests(project.rows)));
    if (store.applyRowHeights(loadId, heights)) store.setMessage(done);
  } catch (error: unknown) {
    if (!store.isCurrentLoad(loadId)) return;
    store.setMessage(`목록 높이 산정 실패: ${error instanceof Error ? error.message : String(error)}. 프로젝트를 다시 여십시오.`);
  }
}
