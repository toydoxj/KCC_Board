"use client";
import { useEffect, useRef, useState } from "react";
import { ArrowDown, ArrowUp, Trash2 } from "lucide-react";

import { CertificateSettingsDialog } from "@/components/certificate-settings-dialog";
import { Button } from "@/components/ui/button";
import { Field, inputClassName } from "@/components/ui/field";
import { APP_VERSION } from "@/lib/app-info";
import { evaluateCertificateRows } from "@/lib/api";
import { loadProjectWithHeights } from "@/lib/certificate-open";
import {
  CERTIFICATE_TEXT_MAX_LENGTH,
  certificateConfirmMessage,
  certificateInfoRangeError,
  certificateMissingOverview,
  certificateMissingOverviewMessage,
  certificateMaxRows,
  certificateProjectFile,
  certificateReservationFields,
  emptyCertificateSettings,
  type ImportanceClass,
  importanceClassOptions,
  parseCertificateProject,
  certificateRowCells,
  rowsHaveNg,
  rowsHeightReady,
  roundNoMax,
  seismicZoneFactorMax,
  seismicZoneFactorMin,
  seismicZoneInputNotice,
  seismicZoneNotice,
  signatureComplete,
} from "@/lib/certificate";
import { useCertificateStore } from "@/store/certificate-store";

const modeLabels = { heightCheck: "높이 검토", maxHeight: "최대높이 산정", anchorHeight: "고정못 간격 산정" } as const;

// 비구조요소 구조안전확인서 패널 (item 295, 소유자 결정 Q15 A)
// 행 추가는 결과 영역 「확인서 목록에 추가」 버튼(page.tsx)이 한다. 발급 조건 최종 검사는 백엔드가 한다.
export function CertificatePanel({ canAdd, onAdd }: { canAdd: boolean; onAdd: () => void }) {
  const store = useCertificateStore();
  const { info, rows, settings, message } = store;
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const messageRef = useRef<HTMLParagraphElement>(null);
  const desktop = typeof window !== "undefined" && Boolean(window.kccBoard?.exportCertificateHwpx);

  useEffect(() => {
    let cancelled = false;
    window.kccBoard?.loadCertificateSettings?.().then((response) => {
      if (cancelled) return;
      if (response.success) store.setSettings(response.settings ?? null, response.logoPngBase64 ?? null);
      else store.setMessage(response.error ?? "서명 설정을 읽지 못함.");
    });
    return () => {
      cancelled = true;
    };
    // 처음 한 번만 읽는다
  }, []);

  // 발급·저장·열기 결과 문구가 바뀌면 버튼 아래 문구 자리를 화면 안으로 옮기고 포커스한다(item 301: 화면 밖 문구로 실패가 안 보이던 문제)
  useEffect(() => {
    const target = messageRef.current;
    if (!message || !target) return;
    target.scrollIntoView?.({ block: "nearest" });
    target.focus({ preventScroll: true });
  }, [message]);

  const signatureReady = signatureComplete(settings);
  const zoneNotice = rows.length > 0 ? seismicZoneNotice(rows[0].check.seismic.S, info.seismicZoneFactor) : null;
  const rangeError = certificateInfoRangeError(info);
  const heightsReady = rowsHeightReady(rows);
  const hasNg = rowsHaveNg(rows);
  const missingOverviewMessage = certificateMissingOverviewMessage(certificateMissingOverview(info));
  const zoneInputNotice = seismicZoneInputNotice(info.seismicZoneFactor);
  // 개요 빈 칸은 백엔드도 거부한다(MISSING_FIELD). 화면에서 먼저 버튼을 끈다(이중 방어, item 301)
  const canExport = desktop && signatureReady && missingOverviewMessage === null && heightsReady && !hasNg && rangeError === null && rows.length > 0 && rows.length <= certificateMaxRows && !busy;

  async function saveHwpx() {
    if (!settings) return;
    const warnings = certificateReservationFields(info, rows, settings);
    if (warnings.length > 0 && !window.confirm(certificateConfirmMessage(warnings))) return;
    setBusy(true);
    store.setMessage(null);
    try {
      // 발급(행 재계산·발급 조건 검사)과 저장은 main 이 한 작업으로 한다
      const saved = await window.kccBoard?.exportCertificateHwpx?.({ project: certificateProjectFile(info, rows, APP_VERSION) });
      if (!saved) throw new Error("HWPX 저장은 데스크톱 앱에서만 가능함.");
      if (!saved.success) throw new Error(saved.error ?? "HWPX 를 저장하지 못함.");
      if (!saved.canceled) store.setMessage(`확인서 저장 완료: ${saved.path ?? "선택한 경로"}`);
    } catch (error: unknown) {
      store.setMessage(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  async function saveProject() {
    const response = await window.kccBoard?.saveCertificateProject?.({
      suggestedFileName: `구조안전확인서_${info.projectName || "프로젝트"}_${info.roundNo}차`,
      project: certificateProjectFile(info, rows, APP_VERSION),
    });
    if (!response) store.setMessage("프로젝트 저장은 데스크톱 앱에서만 가능함.");
    else if (!response.success) store.setMessage(response.error ?? "프로젝트를 저장하지 못함.");
    else if (!response.canceled) store.setMessage(`프로젝트 저장 완료: ${response.path ?? ""}`);
  }

  async function openProject() {
    const response = await window.kccBoard?.openCertificateProject?.();
    if (!response) {
      store.setMessage("프로젝트 열기는 데스크톱 앱에서만 가능함.");
      return;
    }
    if (!response.success) {
      store.setMessage(response.error ?? "프로젝트를 열지 못함.");
      return;
    }
    if (response.canceled) return;
    let project: ReturnType<typeof parseCertificateProject>;
    try {
      project = parseCertificateProject(response.project);
    } catch (error: unknown) {
      store.setMessage(error instanceof Error ? error.message : String(error));
      return;
    }
    await loadProjectWithHeights(store, project, response.path ?? "", evaluateCertificateRows);
  }

  return (
    <section id="certificate-panel" className="rounded-md border border-border bg-white p-5 shadow-panel" data-certificate-panel>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-base font-semibold">구조안전확인서</h2>
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="secondary" onClick={openProject}>프로젝트 열기</Button>
          <Button type="button" variant="secondary" onClick={saveProject}>프로젝트 저장</Button>
          <Button type="button" variant="secondary" onClick={() => setSettingsOpen(true)}>서명 설정</Button>
          <Button type="button" disabled={!canExport} onClick={saveHwpx} title="구조안전확인서 HWPX 저장">
            {busy ? "HWPX 저장 중" : "HWPX 저장"}
          </Button>
        </div>
      </div>
      {/* 저장 차단 안내와 발급·저장 결과 문구를 버튼 바로 아래 한 자리에 모은다(item 301) */}
      <div data-certificate-status>
        {!signatureReady ? <p className="input-warning mb-3" role="status" data-certificate-blocker="signature">서명 설정(주소·전화·직함·성명)을 입력해야 HWPX 를 저장할 수 있음.</p> : null}
        {missingOverviewMessage ? <p className="input-warning mb-3" role="status" data-certificate-blocker="overview">{missingOverviewMessage}</p> : null}
        {rangeError ? <p className="input-warning mb-3" role="status" data-certificate-blocker="range">{rangeError}</p> : null}
        {hasNg ? <p className="input-warning mb-3" role="status" data-certificate-blocker="ng">N.G 행이 있어 HWPX 를 저장할 수 없음. 해당 행을 삭제하거나 입력을 고쳐 다시 추가함.</p> : null}
        {message ? (
          <p ref={messageRef} tabIndex={-1} className="mb-3 rounded-md border border-border bg-muted px-3 py-2 text-sm outline-none" role="status" aria-live="polite" data-certificate-message>
            {message}
          </p>
        ) : null}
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
        <Button type="button" variant="secondary" disabled={!canAdd} onClick={onAdd}>확인서 목록에 추가</Button>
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
            store.setMessage("서명 설정 저장 완료");
            setSettingsOpen(false);
          }}
        />
      ) : null}
    </section>
  );
}
