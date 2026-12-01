const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("kccBoard", {
  saveReportPdf: (options) => ipcRenderer.invoke("save-report-pdf", options),
  // 동적 포트 API 주소 (2차 심사의견 E-3)
  getApiBaseUrl: () => ipcRenderer.invoke("get-api-base-url"),
  // 구조안전확인서 (item 295)
  exportCertificateHwpx: (options) => ipcRenderer.invoke("export-certificate-hwpx", options),
  loadCertificateSettings: () => ipcRenderer.invoke("load-certificate-settings"),
  saveCertificateSettings: (settings) => ipcRenderer.invoke("save-certificate-settings", settings),
  chooseCertificateLogo: () => ipcRenderer.invoke("choose-certificate-logo"),
  saveCertificateProject: (options) => ipcRenderer.invoke("save-certificate-project", options),
  openCertificateProject: () => ipcRenderer.invoke("open-certificate-project"),
});
