"use client";
import { useEffect, useRef, useState } from "react";
import { ArrowDown, ArrowUp, Trash2 } from "lucide-react";

import { CertificateSettingsDialog } from "@/components/certificate-settings-dialog";
import { Button } from "@/components/ui/button";
import { Field, inputClassName } from "@/components/ui/field";
import { APP_VERSION } from "@/lib/app-info";
import { evaluateCertificateRows } from "@/lib/api";
import {
  type CertificateBusyAction,
  createActionGuard,
  exportHwpxAction,
  loadSettingsAction,
  openProjectAction,
  saveProjectAction,
  shouldFocusResult,
} from "@/lib/certificate-actions";
import {
  CERTIFICATE_TEXT_MAX_LENGTH,
  certificateExportBlockers,
  certificateMaxRows,
  certificateProjectFile,
  certificateReservationFields,
  emptyCertificateSettings,
  type ImportanceClass,
  importanceClassOptions,
  certificateRowCells,
  roundNoMax,
  seismicZoneFactorMax,
  seismicZoneFactorMin,
  seismicZoneInputNotice,
  seismicZoneNotice,
} from "@/lib/certificate";
import { useCertificateStore } from "@/store/certificate-store";

type BusyAction = CertificateBusyAction | null;

const modeLabels = { heightCheck: "높이 검토", maxHeight: "최대높이 산정", anchorHeight: "고정못 간격 산정" } as const;

// 비구조요소 구조안전확인서 패널 (item 295, 소유자 결정 Q15 A)
// 행 추가는 결과 영역 「확인서 목록에 추가」 버튼(page.tsx)이 한다. 발급 조건 최종 검사는 백엔드가 한다.
export function CertificatePanel({ canAdd, onAdd }: { canAdd: boolean; onAdd: () => void }) {
  const store = useCertificateStore();
  const { info, rows, settings, message, messageSeq, loadStatus } = store;
  const [settingsOpen, setSettingsOpen] = useState(false);
  // 앱 시작 때 서명 설정 읽기 오류. 작업 결과 문구와 따로 두어 늦게 와도 최근 저장 결과를 덮지 않는다(item 301 Codex 3차)
  const [settingsLoadError, setSettingsLoadError] = useState<string | null>(null);
  // 진행 중인 작업. 진행 중에는 열기·저장·HWPX 버튼을 모두 꺼서 연속 클릭으로 결과가 엇갈리지 않게 한다
  const [busy, setBusy] = useState<BusyAction>(null);
  const messageRef = useRef<HTMLParagraphElement>(null);
  // 마지막으로 작업을 시작한 요소. 결과가 늦게 오면 포커스를 옮길지 이것으로 정한다(Codex 1차)
  const attemptRef = useRef<{ origin: Element | null } | null>(null);
  const desktop = typeof window !== "undefined" && Boolean(window.kccBoard?.exportCertificateHwpx);

  useEffect(() => {
    let cancelled = false;
    void loadSettingsAction({
      bridge: window.kccBoard,
      isCancelled: () => cancelled,
      setSettings: store.setSettings,
      setSettingsError: setSettingsLoadError,
    });
    return () => {
      cancelled = true;
    };
    // 처음 한 번만 읽는다
  }, []);

  // 결과 문구가 나올 때마다(같은 문구 반복 포함) 결과 자리를 화면 안으로 옮기고 포커스한다(item 301).
  // 늦은 응답 사이에 사용자가 다른 입력으로 옮겼으면 포커스·스크롤을 하지 않는다(Codex 1차)
  useEffect(() => {
    const target = messageRef.current;
    if (!message || !target) return;
    const attempt = attemptRef.current;
    if (!shouldFocusResult(document.activeElement, attempt?.origin ?? null, document.body, attempt !== null)) return;
    target.scrollIntoView?.({ block: "nearest" });
    target.focus({ preventScroll: true });
    // 이 작업의 결과를 알렸으므로 같은 시작 요소로 다시 판정하도록 시작 요소를 결과 자리로 바꾼다
    attemptRef.current = { origin: target };
  }, [message, messageSeq]);

  function beginAttempt() {
    attemptRef.current = { origin: document.activeElement };
  }

  const zoneNotice = rows.length > 0 ? seismicZoneNotice(rows[0].check.seismic.S, info.seismicZoneFactor) : null;
  const zoneInputNotice = seismicZoneInputNotice(info.seismicZoneFactor);
  // 개요 빈 칸·0행·높이 미산정·공통 조건 불일치 등은 백엔드도 거부한다. 화면에서 먼저 버튼을 끈다(이중 방어, item 301)
  const blockers = certificateExportBlockers(info, rows, settings);
  const canExport = desktop && blockers.length === 0 && busy === null;

  // 같은 렌더 안의 두 번째 클릭도 막도록 진행 상태는 렌더 밖 guard 가 가진다
  const guardRef = useRef<ReturnType<typeof createActionGuard> | null>(null);
  guardRef.current ??= createActionGuard({
    onBegin: (action) => {
      beginAttempt();
      setBusy(action);
    },
    onEnd: () => setBusy(null),
    onError: (text) => useCertificateStore.getState().setMessage(text),
  });
  const run = (action: CertificateBusyAction, work: () => Promise<void>) => guardRef.current?.run(action, work);

  function saveHwpx() {
    return run("hwpx", async () => {
      store.setMessage(await exportHwpxAction({
        bridge: window.kccBoard,
        project: certificateProjectFile(info, rows, APP_VERSION),
        warnings: certificateReservationFields(info, rows, settings ?? emptyCertificateSettings),
        confirm: (text) => window.confirm(text),
      }));
    });
  }

  function saveProject() {
    return run("save", async () => {
      store.setMessage(await saveProjectAction({
        bridge: window.kccBoard,
        suggestedFileName: `구조안전확인서_${info.projectName || "프로젝트"}_${info.roundNo}차`,
        project: certificateProjectFile(info, rows, APP_VERSION),
      }));
    });
  }

  function openProject() {
    return run("open", async () => {
      // 높이 산정 결과 문구는 산정 흐름이 따로 낸다(실패도 문구로 남김)
      await openProjectAction({ bridge: window.kccBoard, store, evaluate: evaluateCertificateRows });
    });
  }

  return (
    <section id="certificate-panel" className="rounded-md border border-border bg-white p-5 shadow-panel" data-certificate-panel>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-base font-semibold">구조안전확인서</h2>
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="secondary" disabled={busy !== null} onClick={openProject}>{busy === "open" ? "프로젝트 여는 중" : "프로젝트 열기"}</Button>
          <Button type="button" variant="secondary" disabled={busy !== null} onClick={saveProject}>{busy === "save" ? "프로젝트 저장 중" : "프로젝트 저장"}</Button>
          <Button type="button" variant="secondary" onClick={() => setSettingsOpen(true)}>서명 설정</Button>
          <Button type="button" disabled={!canExport} onClick={saveHwpx} title="구조안전확인서 HWPX 저장">
            {busy === "hwpx" ? "HWPX 저장 중" : "HWPX 저장"}
          </Button>
        </div>
      </div>
      {/* 저장 차단 사유와 발급·저장·열기 결과 문구를 버튼 바로 아래 한 자리에 모은다(item 301).
          결과 자리(aria-live)는 늘 붙어 있고, 결과마다 key 를 바꿔 같은 문구도 다시 알린다(Codex 1차) */}
      <div data-certificate-status>
        {settingsLoadError ? <p className="input-warning mb-3" role="status" data-certificate-settings-status>{settingsLoadError}</p> : null}
        {blockers.map((blocker) => (
          <p key={`${blocker.key}-${blocker.text}`} className="input-warning mb-3" role="status" data-certificate-blocker={blocker.key}>{blocker.text}</p>
        ))}
        {/* 목록 높이 산정 상태는 작업 결과와 따로 둔다. 포커스를 옮기지 않고 읽기만 알린다(Codex 2차) */}
        <div aria-live="polite" data-certificate-load-status>
          {loadStatus ? <p className="input-warning mb-3">{loadStatus}</p> : null}
        </div>
        <div aria-live="polite" data-certificate-result>
          {message ? (
            <p key={messageSeq} ref={messageRef} tabIndex={-1} className="mb-3 rounded-md border border-border bg-muted px-3 py-2 text-sm outline-none" data-certificate-message>
              {message}
            </p>
          ) : null}
        </div>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="공사명"><input className={inputClassName} aria-label="공사명" maxLength={CERTIFICATE_TEXT_MAX_LENGTH.projectName} value={info.projectName} onChange={(e) => store.setInfo({ projectName: e.target.value })} /></Field>
        <Field label="위치"><input className={inputClassName} aria-label="위치" maxLength={CERTIFICATE_TEXT_MAX_LENGTH.projectLocation} value={info.projectLocation} onChange={(e) => store.setInfo({ projectLocation: e.target.value })} /></Field>
        <Field label="구조형식"><input className={inputClassName} aria-label="구조형식" maxLength={CERTIFICATE_TEXT_MAX_LENGTH.structureType} value={info.structureType} onChange={(e) => store.setInfo({ structureType: e.target.value })} /></Field>
        <Field label="중요도분류">
          <select className={inputClassName} aria-label="중요도분류" value={info.importanceClass} onChange={(e) => store.setInfo({ importanceClass: e.target.value as ImportanceClass })}>
            {importanceClassOptions.map((option) => <option key={option} value={option}>중요도 ({option})</option>)}
          </select>
        </Field>
        <Field label="차수"><input className={inputClassName} aria-label="차수" type="number" min={1} max={roundNoMax} step={1} value={info.roundNo} onChange={(e) => store.setInfo({ roundNo: Math.min(roundNoMax, Math.max(1, Math.trunc(Number(e.target.value) || 1))) })} /></Field>
        <Field label="지진구역계수 Z" help="KDS 41 17 00:2022 3.1(1) — 지진구역 I 0.11, II 0.07">
          <input className={inputClassName} aria-label="지진구역계수 Z" aria-invalid={zoneInputNotice !== null} type="number" step="0.01" min={seismicZoneFactorMin} max={seismicZoneFactorMax} value={info.seismicZoneFactor} onChange={(e) => store.setInfo({ seismicZoneFactor: Number(e.target.value) })} />
          {zoneInputNotice ? <span className="text-xs font-medium text-destructive" role="status" data-zone-input-notice>{zoneInputNotice}</span> : null}
        </Field>
      </div>
      {zoneNotice ? <p className="helper mt-2" role="status">{zoneNotice}</p> : null}
      <div className="mt-4 flex flex-wrap items-end gap-2">
        <Field label="추가할 행의 러너 규격">
          <input className={inputClassName} aria-label="러너 규격" maxLength={CERTIFICATE_TEXT_MAX_LENGTH.runner} placeholder="예: 77x40x0.8" value={store.runnerDraft} onChange={(e) => store.setRunnerDraft(e.target.value)} />
        </Field>
        <Button type="button" variant="secondary" disabled={!canAdd} onClick={() => { beginAttempt(); onAdd(); }}>확인서 목록에 추가</Button>
      </div>
      <div className="mt-4 overflow-x-auto">
        <table className="summary-table w-full text-sm" data-certificate-rows>
          <thead>
            <tr><th>#</th><th>STUD</th><th>간격</th><th>높이</th><th>러너</th><th>고정못 간격</th><th>계산 모드</th><th>판정</th><th aria-label="행 조작" /></tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr><td colSpan={9} className="text-center text-muted-foreground">목록이 비어 있음. 계산 뒤 「확인서 목록에 추가」를 누름.</td></tr>
            ) : rows.map((row, index) => {
              // 발급본 결과표와 같은 서식(정수 mm)·재계산 판정(Codex 7차)
              const cells = certificateRowCells(row);
              return (
              <tr key={row.id} data-row-verdict={cells.verdict}>
                <td>{index + 1}</td>
                <td>{cells.stud}</td>
                <td>{cells.spacing}</td>
                <td>{cells.height}</td>
                <td>{cells.runner}</td>
                <td>{cells.anchorSpacing}</td>
                <td>{modeLabels[row.calculationMode]}</td>
                <td className={cells.verdict === "N.G" ? "font-semibold text-red-700" : undefined}>{cells.verdict}</td>
                <td className="whitespace-nowrap">
                  <button type="button" aria-label={`${index + 1}행 위로`} disabled={index === 0} onClick={() => store.moveRow(row.id, -1)}><ArrowUp size={16} /></button>
                  <button type="button" aria-label={`${index + 1}행 아래로`} disabled={index === rows.length - 1} onClick={() => store.moveRow(row.id, 1)}><ArrowDown size={16} /></button>
                  <button type="button" aria-label={`${index + 1}행 삭제`} onClick={() => store.removeRow(row.id)}><Trash2 size={16} /></button>
                </td>
              </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="helper mt-2">1장에 {certificateMaxRows}행까지 넣음. 저장할 때 행마다 다시 계산하며 N.G 행이 있으면 저장하지 않음.</p>
      {settingsOpen ? (
        <CertificateSettingsDialog
          initial={settings ?? emptyCertificateSettings}
          onClose={() => setSettingsOpen(false)}
          onSaved={(saved, logo) => {
            store.setSettings(saved, logo);
            setSettingsLoadError(null);
            beginAttempt();
            store.setMessage("서명 설정 저장 완료");
            setSettingsOpen(false);
          }}
        />
      ) : null}
    </section>
  );
}
