// 앱 화면 출처 확인·창 이동 제한 (item 295, Codex 4차 검수)
// - 배포본 화면 출처는 kcc-board://kcc-board 하나다. 개발 출처(next dev)는 개발 모드에서만 허용한다
// - 확인서 IPC 는 등록된 메인 창의 최상위 프레임이 앱 출처 문서일 때만 처리한다
// - 메인 창은 앱 출처 밖으로 이동하거나 새 창을 열 수 없다(preload 브리지를 외부 문서가 쓰지 못하게)

const PACKAGED_APP_ORIGIN = "kcc-board://kcc-board";
const DEV_APP_ORIGINS = ["http://127.0.0.1:3000"];

function appOrigins(isPackaged) {
  return isPackaged ? [PACKAGED_APP_ORIGIN] : [...DEV_APP_ORIGINS];
}

// URL 의 출처(scheme://host[:port]). Node URL.origin 은 비표준 스킴(kcc-board:)에 "null" 을 돌려주므로 직접 만든다
function urlOrigin(value) {
  let parsed;
  try {
    parsed = new URL(String(value));
  } catch {
    return null;
  }
  if (!parsed.host) return null;
  return `${parsed.protocol}//${parsed.host}`;
}

function isAppUrl(value, allowedOrigins) {
  const origin = urlOrigin(value);
  return origin !== null && allowedOrigins.includes(origin);
}

// IPC 호출이 등록된 메인 창 최상위 프레임의 앱 출처 문서에서 왔는지 확인한다. 아니면 예외
function checkTrustedSender(event, { getMainWindow, allowedOrigins }) {
  const mainWindow = getMainWindow();
  if (!mainWindow || mainWindow.isDestroyed() || event.sender !== mainWindow.webContents) {
    throw new Error("등록된 메인 창이 아닌 곳에서 온 요청입니다.");
  }
  const frame = event.senderFrame;
  if (!frame || frame.parent !== null) throw new Error("메인 창 최상위 문서가 아닌 곳에서 온 요청입니다.");
  if (!isAppUrl(frame.url, allowedOrigins)) throw new Error(`앱 화면이 아닌 출처에서 온 요청입니다: ${urlOrigin(frame.url) ?? "알 수 없음"}`);
}

// 창이 앱 출처 밖으로 이동·되돌림(redirect)하거나 새 창을 여는 것을 막는다
function restrictNavigation(webContents, allowedOrigins, appendLog) {
  const block = (event, url) => {
    if (isAppUrl(url, allowedOrigins)) return;
    event.preventDefault();
    appendLog(`blocked navigation: ${urlOrigin(url) ?? "invalid url"}`);
  };
  webContents.on("will-navigate", block);
  webContents.on("will-redirect", block);
  webContents.setWindowOpenHandler(({ url }) => {
    appendLog(`blocked window.open: ${urlOrigin(url) ?? "invalid url"}`);
    return { action: "deny" };
  });
}

module.exports = {
  DEV_APP_ORIGINS,
  PACKAGED_APP_ORIGIN,
  appOrigins,
  checkTrustedSender,
  isAppUrl,
  restrictNavigation,
  urlOrigin,
};
