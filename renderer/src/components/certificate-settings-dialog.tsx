"use client";
import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Field, inputClassName } from "@/components/ui/field";
import { CERTIFICATE_TEXT_MAX_LENGTH } from "@/lib/certificate";
import type { CertificateSettings } from "@/types/electron";

// 구조안전확인서 서명란 설정 (item 295). 사용자 데이터 폴더 certificate_settings.json 에만 저장한다(소유자 결정 Q2·Q3 A).
const fields: ReadonlyArray<readonly [keyof Omit<CertificateSettings, "logoPath">, string]> = [
  ["officeAddress1", "사무소 주소 1줄"],
  ["officeAddress2", "사무소 주소 2줄"],
  ["officePhone", "전화"],
  ["engineerTitle", "직함"],
  ["engineerName", "성명"],
];

export function CertificateSettingsDialog({
  initial,
  onClose,
  onSaved,
}: {
  initial: CertificateSettings;
  onClose: () => void;
  onSaved: (settings: CertificateSettings, logoPngBase64: string | null) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [draft, setDraft] = useState<CertificateSettings>(initial);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    const d = dialog.current;
    if (d && !d.open) d.showModal();
    return () => d?.close();
  }, []);

  async function chooseLogo() {
    setError(null);
    const response = await window.kccBoard?.chooseCertificateLogo?.();
    if (!response) {
      setError("로고 선택은 데스크톱 앱에서만 가능함.");
      return;
    }
    if (!response.success) setError(response.error ?? "로고를 선택하지 못함.");
    else if (!response.canceled && response.path) setDraft((value) => ({ ...value, logoPath: response.path ?? null }));
  }

  async function save() {
    setError(null);
    const bridge = window.kccBoard;
    if (!bridge?.saveCertificateSettings || !bridge.loadCertificateSettings) {
      setError("서명 설정 저장은 데스크톱 앱에서만 가능함.");
      return;
    }
    setSaving(true);
    try {
      const saved = await bridge.saveCertificateSettings(draft);
      if (!saved.success) throw new Error(saved.error ?? "서명 설정을 저장하지 못함.");
      const loaded = await bridge.loadCertificateSettings();
      if (!loaded.success || !loaded.settings) throw new Error(loaded.error ?? "저장한 서명 설정을 읽지 못함.");
      onSaved(loaded.settings, loaded.logoPngBase64 ?? null);
    } catch (cause: unknown) {
      setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      setSaving(false);
    }
  }

  const title = "확인서 서명란 설정";
  return (
    <dialog ref={dialog} className="stud-gallery-dialog certificate-settings-dialog" aria-label={title} onCancel={onClose}>
      <div className="gallery-content">
        <header>
          <h2>{title}</h2>
          <button type="button" onClick={onClose} aria-label="닫기">
            <X size={28} />
          </button>
        </header>
        <p className="gallery-intro">이 PC 의 사용자 설정에만 저장함. 확인서 서명란에 입력한 글 그대로 인쇄됨.</p>
        <div className="grid gap-3 sm:grid-cols-2">
          {fields.map(([name, label]) => (
            <Field key={name} label={label}>
              <input
                className={inputClassName}
                aria-label={label}
                maxLength={CERTIFICATE_TEXT_MAX_LENGTH[name]}
                value={draft[name]}
                onChange={(event) => setDraft((value) => ({ ...value, [name]: event.target.value }))}
              />
            </Field>
          ))}
          <div className="grid gap-1.5 text-sm">
            <span className="font-medium text-foreground">로고 그림(PNG)</span>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm break-all">{draft.logoPath ?? "없음(로고 칸 비움)"}</span>
              <Button type="button" variant="secondary" onClick={chooseLogo}>선택</Button>
              {draft.logoPath ? <Button type="button" variant="ghost" onClick={() => setDraft((value) => ({ ...value, logoPath: null }))}>지우기</Button> : null}
            </div>
          </div>
        </div>
        {error ? <p className="input-warning mt-3" role="alert">{error}</p> : null}
        <div className="mt-4 flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>취소</Button>
          <Button type="button" disabled={saving} onClick={save}>{saving ? "저장 중" : "저장"}</Button>
        </div>
      </div>
    </dialog>
  );
}
