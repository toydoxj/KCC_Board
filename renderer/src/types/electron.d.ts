export {};

// 구조안전확인서 서명 설정(사용자 데이터 폴더 certificate_settings.json, item 295)
export interface CertificateSettings {
  officeAddress1: string;
  officeAddress2: string;
  officePhone: string;
  engineerTitle: string;
  engineerName: string;
  logoPath: string | null;
}

interface IpcResult {
  success: boolean;
  canceled?: boolean;
  path?: string;
  error?: string;
}

declare global {
  interface Window {
    kccBoard?: {
      saveReportPdf(options: { suggestedFileName: string }): Promise<{
        success: boolean;
        canceled: boolean;
        path?: string;
        error?: string;
      }>;
      // Electron 메인 프로세스가 할당한 동적 포트의 API 주소 (2차 심사의견 E-3)
      getApiBaseUrl?(): Promise<string>;
      // 구조안전확인서 (item 295)
      // 발급 API 호출과 저장을 main 이 한 작업으로 한다(서명은 저장된 설정 값). 거부면 code·error
      exportCertificateHwpx?(options: { project: unknown }): Promise<IpcResult & { code?: string | null }>;
      loadCertificateSettings?(): Promise<IpcResult & { settings?: CertificateSettings | null; logoPngBase64?: string | null }>;
      saveCertificateSettings?(settings: CertificateSettings): Promise<IpcResult>;
      chooseCertificateLogo?(): Promise<IpcResult>;
      saveCertificateProject?(options: { suggestedFileName: string; project: unknown }): Promise<IpcResult>;
      openCertificateProject?(): Promise<IpcResult & { project?: unknown }>;
    };
  }
}
