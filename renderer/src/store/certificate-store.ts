import { create } from "zustand";

import type { CertificateSettings } from "@/types/electron";
import {
  applyRowHeights,
  type CertificateInfoDraft,
  type CertificateRowDraft,
  type CertificateRowEvaluation,
  emptyCertificateInfo,
} from "@/lib/certificate";

// 구조안전확인서 화면 상태 (item 295). 보관은 프로젝트 파일(.kccc.json, 소유자 결정 Q4 A)로 한다
interface CertificateState {
  info: CertificateInfoDraft;
  rows: CertificateRowDraft[];
  runnerDraft: string;
  settings: CertificateSettings | null;
  logoPngBase64: string | null;
  message: string | null;
  // setMessage 마다 늘어나는 번호. 같은 문구가 다시 나와도 결과 자리를 새로 알린다(item 301 Codex 1차)
  messageSeq: number;
  // 열어 온 목록의 높이 산정 상태(산정 중·산정 실패). 저장·발급 결과 문구(message)와 따로 둔다.
  // 늦게 온 산정 응답이 더 최근 작업 결과를 지우지 않게 한다(item 301 Codex 2차)
  loadStatus: string | null;
  setLoadStatus: (status: string | null) => void;
  setInfo: (patch: Partial<CertificateInfoDraft>) => void;
  setRunnerDraft: (runner: string) => void;
  addRow: (row: CertificateRowDraft) => void;
  removeRow: (id: string) => void;
  moveRow: (id: string, offset: -1 | 1) => void;
  // 프로젝트 열기마다 늘어나는 번호. 지난 열기의 산정 응답(성공·실패)을 버리는 데 쓴다(Codex 6차)
  projectLoadId: number;
  // 프로젝트를 불러오고 이번 열기 번호를 돌려준다
  loadProject: (info: CertificateInfoDraft, rows: CertificateRowDraft[]) => number;
  isCurrentLoad: (loadId: number) => boolean;
  // 이번 열기의 산정 높이를 행 ID 로 넣는다(현재 순서 유지). 지난 열기 응답이면 바꾸지 않고 false
  applyRowHeights: (loadId: number, heights: Map<string, CertificateRowEvaluation>) => boolean;
  setSettings: (settings: CertificateSettings | null, logoPngBase64: string | null) => void;
  setMessage: (message: string | null) => void;
  reset: () => void;
}

export const useCertificateStore = create<CertificateState>((set, get) => ({
  info: emptyCertificateInfo,
  rows: [],
  runnerDraft: "",
  settings: null,
  logoPngBase64: null,
  message: null,
  messageSeq: 0,
  loadStatus: null,
  setLoadStatus: (loadStatus) => set({ loadStatus }),
  setInfo: (patch) => set((state) => ({ info: { ...state.info, ...patch } })),
  setRunnerDraft: (runnerDraft) => set({ runnerDraft }),
  addRow: (row) => set((state) => ({ rows: [...state.rows, row] })),
  removeRow: (id) => set((state) => ({ rows: state.rows.filter((row) => row.id !== id) })),
  moveRow: (id, offset) =>
    set((state) => {
      const index = state.rows.findIndex((row) => row.id === id);
      const target = index + offset;
      if (index < 0 || target < 0 || target >= state.rows.length) return state;
      const rows = [...state.rows];
      [rows[index], rows[target]] = [rows[target], rows[index]];
      return { rows };
    }),
  projectLoadId: 0,
  loadProject: (info, rows) => {
    const projectLoadId = get().projectLoadId + 1;
    set({ info, rows, projectLoadId });
    return projectLoadId;
  },
  isCurrentLoad: (loadId) => get().projectLoadId === loadId,
  applyRowHeights: (loadId, heights) => {
    if (get().projectLoadId !== loadId) return false;
    set((state) => ({ rows: applyRowHeights(state.rows, heights) }));
    return true;
  },
  setSettings: (settings, logoPngBase64) => set({ settings, logoPngBase64 }),
  setMessage: (message) => set((state) => ({ message, messageSeq: state.messageSeq + 1 })),
  reset: () => set((state) => ({ info: emptyCertificateInfo, rows: [], runnerDraft: "", message: null, loadStatus: null, projectLoadId: state.projectLoadId + 1 })),
}));
