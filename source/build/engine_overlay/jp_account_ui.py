
_HTML = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>계정 관리</title>
<style>
:root {
  --bg: #0c1220;
  --panel: #141e33;
  --panel2: #1a2742;
  --border: #2a3c63;
  --text: #eef3ff;
  --muted: #93a6cc;
  --accent: #4c9aff;
  --accent2: #2f6fe4;
  --gold: #f5c451;
  --ok: #38c976;
  --danger: #e55353;
}
* { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "Malgun Gothic", "Apple SD Gothic Neo", sans-serif;
  font-size: 14px;
  line-height: 1.45;
}
@media (min-width: 600px) { html { zoom: 1.35; } }
@media (min-width: 840px) { html { zoom: 1.6; } }
.header {
  position: sticky; top: 0; z-index: 20;
  display: flex; align-items: center; justify-content: space-between;
  padding: 12px 14px;
  background: rgba(12, 18, 32, 0.96);
  border-bottom: 1px solid var(--border);
  backdrop-filter: blur(8px);
}
.header h1 { margin: 0; font-size: 17px; font-weight: 700; letter-spacing: -0.2px; }
.header-sub { font-size: 11px; color: var(--muted); }
.btn {
  display: inline-flex; align-items: center; justify-content: center;
  gap: 5px;
  padding: 8px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--panel2);
  color: var(--text);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}
.btn:active { transform: scale(0.97); }
.btn-primary { background: var(--accent2); border-color: var(--accent); color: #fff; }
.btn-ok { background: #1e6b43; border-color: var(--ok); color: #fff; }
.btn-danger { background: #5c1f24; border-color: var(--danger); color: #ffd9d9; }
.btn-sm { padding: 6px 10px; font-size: 12px; border-radius: 6px; }
.tabs {
  display: flex; gap: 6px; padding: 10px 12px 0;
  border-bottom: 1px solid var(--border);
  background: var(--bg);
}
.tab {
  flex: 1; text-align: center;
  padding: 10px 6px;
  border-radius: 8px 8px 0 0;
  font-weight: 700; font-size: 13px;
  color: var(--muted);
  cursor: pointer;
  border: 1px solid transparent;
  border-bottom: none;
}
.tab.active {
  background: var(--panel);
  color: var(--text);
  border-color: var(--border);
}
.wrap { padding: 12px; max-width: 720px; margin: 0 auto; padding-bottom: 48px; }
.toolbar { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
.card {
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 12px 14px;
  margin-bottom: 10px;
}
.card.is-active {
  border-color: var(--gold);
  box-shadow: 0 0 0 1px rgba(245, 196, 81, 0.25);
}
.card-top { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; }
.card-title { font-size: 15px; font-weight: 700; word-break: break-word; }
.badge {
  display: inline-block; padding: 2px 7px; border-radius: 999px;
  font-size: 11px; font-weight: 700; white-space: nowrap;
}
.badge-active { background: rgba(245, 196, 81, 0.18); color: var(--gold); border: 1px solid rgba(245, 196, 81, 0.5); }
.badge-muted { background: var(--panel2); color: var(--muted); border: 1px solid var(--border); }
.stats {
  display: flex; flex-wrap: wrap; gap: 6px 14px;
  margin-top: 6px; font-size: 12px; color: var(--muted);
}
.stats b { color: var(--text); font-weight: 600; }
.actions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.field { margin-bottom: 10px; }
.field label { display: block; font-size: 12px; color: var(--muted); margin-bottom: 4px; font-weight: 600; }
.field input {
  width: 100%; padding: 9px 10px;
  border-radius: 8px; border: 1px solid var(--border);
  background: #0a0f1c; color: var(--text);
  font-size: 14px;
}
.empty { text-align: center; padding: 28px 12px; color: var(--muted); }
.toast {
  position: fixed; left: 50%; bottom: 18px; transform: translateX(-50%);
  background: #1b2844; border: 1px solid var(--accent); color: #fff;
  padding: 10px 16px; border-radius: 10px; font-size: 13px; font-weight: 600;
  z-index: 90; max-width: 90%; text-align: center;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45);
  display: none;
}
.toast.err { background: #4a191f; border-color: var(--danger); }
.modal-bg {
  position: fixed; inset: 0; background: rgba(5, 8, 16, 0.78);
  z-index: 80; display: none; align-items: center; justify-content: center; padding: 16px;
}
.modal {
  width: 100%; max-width: 400px;
  background: var(--panel); border: 1px solid var(--border);
  border-radius: 14px; padding: 16px;
}
.modal h2 { margin: 0 0 8px; font-size: 16px; }
.modal p { margin: 0 0 12px; color: var(--muted); font-size: 13px; }
.pair-box {
  margin-top: 10px; padding: 14px; border-radius: 10px;
  background: #0a0f1c; border: 1px solid var(--accent); text-align: center;
}
.pair-code {
  font-size: 28px; font-weight: 800; letter-spacing: 6px;
  font-family: monospace; color: var(--gold); margin: 4px 0;
}
.pair-timer { font-size: 12px; color: var(--accent); font-weight: 700; }
.pair-hint { font-size: 12px; color: var(--muted); margin-top: 6px; }
details.adv {
  margin-top: 10px; padding-top: 8px; border-top: 1px solid var(--border);
}
details.adv summary {
  cursor: pointer; font-size: 12px; color: var(--muted); font-weight: 600;
}
.pick { display: flex; align-items: flex-start; gap: 8px; padding: 6px 0; cursor: pointer; }
.pick input { width: 18px; height: 18px; margin: 1px 0 0; flex: none; accent-color: var(--accent); }
.pick span { font-size: 13px; word-break: break-word; }
.pick-sub { font-size: 12px; color: var(--muted); }
.hidden { display: none !important; }
.busy-line { display: flex; align-items: center; gap: 10px; margin-top: 10px; color: var(--muted, #9aa4b2); font-size: 13px; }
.spinner { width: 18px; height: 18px; border: 3px solid rgba(255,255,255,0.18); border-top-color: #4f8cff;
  border-radius: 50%; animation: spin 0.8s linear infinite; flex: none; }
@keyframes spin { to { transform: rotate(360deg); } }
.btn:disabled { opacity: 0.5; pointer-events: none; }
</style>
</head>
<body>
<div class="header">
  <div>
    <h1>계정 관리</h1>
    <div class="header-sub">멀티 슬롯 · 백업 복원 · 클라우드 동기화</div>
  </div>
  <button class="btn btn-sm" onclick="closeManager()">닫기</button>
</div>

<div class="tabs">
  <div class="tab active" data-tab="accounts" onclick="setTab('accounts')">계정 목록</div>
  <div class="tab" data-tab="backups" onclick="setTab('backups')">자동 백업</div>
  <div class="tab" data-tab="equip" onclick="setTab('equip')">장비 복구</div>
  <div class="tab" data-tab="sync" onclick="setTab('sync')">클라우드 동기화</div>
</div>

<div class="wrap">
  <div id="tab-accounts">
    <div class="toolbar">
      <button class="btn btn-primary" onclick="createSlot()">+ 새 슬롯 만들기</button>
      <button class="btn" onclick="triggerImport()">파일 가져오기 (JSON)</button>
    </div>
    <div id="accounts-list"></div>
  </div>

  <div id="tab-equip" class="hidden">
    <div class="card">
      <div class="card-top" style="margin-bottom:6px;">
        <div class="card-title">장비 복구</div>
      </div>
      <div style="font-size:12px;color:var(--muted);">
        v0.2.3 데이터팩 사고로 사라진 강화 장비와 장착 칸을 기기 안 기록(자동 백업 · 강화 요청 기록)에서 찾아 되살립니다.
        먼저 「기록에서 찾기」로 목록을 확인한 뒤, 되살릴 항목만 골라 복구하세요. 선택하지 않은 항목은 다음에 다시 찾을 수 있습니다.
        복구 전 세이브는 자동 백업에 보관됩니다.
      </div>
      <div class="actions" style="margin-top:8px;">
        <button class="btn btn-primary" id="equip-restore-find" onclick="equipRestorePreview()">기록에서 찾기</button>
        <button class="btn btn-ok hidden" id="equip-restore-apply" onclick="equipRestoreApply()">선택한 것 복구</button>
      </div>
      <div id="equip-restore-busy" class="busy-line hidden"><div class="spinner"></div><span id="equip-restore-busy-text">기록을 확인하는 중입니다...</span></div>
      <div id="equip-restore-result" class="hidden" style="margin-top:10px;padding-top:10px;border-top:1px solid var(--border);"></div>
    </div>
  </div>

  <div id="tab-backups" class="hidden">
    <div class="card">
      <div style="font-size:12px;color:var(--muted);">
        새 게임 실행이나 계정 전환 시 자동으로 저장된 백업입니다. 복원하면 새 슬롯으로 등록되며 바로 전환됩니다.
      </div>
      <div style="margin-top:8px;">
        <button class="btn btn-sm" onclick="clearSuspend()">미션 재개 초기화 (무한 튕김 복구)</button>
      </div>
    </div>
    <div class="card">
      <div class="card-top" style="margin-bottom:6px;">
        <div class="card-title">오류 보고</div>
      </div>
      <label style="display:flex;align-items:center;gap:8px;font-size:13px;cursor:pointer;">
        <input id="crash-report-chk" type="checkbox" onchange="toggleCrashReport(this.checked)" style="width:18px;height:18px;accent-color:var(--accent);">
        <span>오류 로그 자동 보고</span>
      </label>
      <div style="font-size:12px;color:var(--muted);margin-top:6px;">
        세이브·계정 정보는 전송하지 않으며, 크래시 위치 코드만 전송합니다.
      </div>
    </div>
    <div id="backups-list"></div>
  </div>

  <div id="tab-sync" class="hidden">
    <div class="card">
      <div class="card-top" style="margin-bottom:8px;">
        <div class="card-title">동기화 설정</div>
        <span id="sync-badge" class="badge badge-muted">미연결</span>
      </div>

      <div id="sync-connected-box" class="hidden">
        <div id="sync-info" class="stats" style="margin-bottom:8px;"></div>
        <label style="display:flex;align-items:center;gap:8px;margin-bottom:10px;font-size:13px;cursor:pointer;">
          <input id="sync-auto-chk" type="checkbox" onchange="syncToggleAuto(this.checked)" style="width:18px;height:18px;accent-color:var(--accent);">
          <span>자동 동기화 (앱 시작 시 불러오기 · 가챠/클리어/홈/종료 시 자동 업로드)</span>
        </label>
        <div class="actions">
          <button class="btn btn-primary" onclick="syncCreatePairCode()">6자리 연결 코드 발급 (10분)</button>
          <button class="btn btn-sm" onclick="syncConfigure('disconnect')">연결 해제</button>
        </div>
        <div id="pair-code-box" class="pair-box hidden">
          <div style="font-size:12px;color:var(--muted);">새 기기 연결 코드</div>
          <div id="pair-code-val" class="pair-code">000 000</div>
          <div id="pair-code-timer" class="pair-timer">남은 시간 10:00</div>
          <div class="pair-hint">다른 기기에서 이 6자리 코드와 동일한 PIN을 입력하세요 (1회용 · 10분 유효)</div>
        </div>
        <details class="adv">
          <summary>원본 동기화 키 보기</summary>
          <div id="sync-raw-key" class="stats" style="margin-top:6px;"></div>
        </details>
      </div>

      <div id="sync-setup-box">
        <div class="field">
          <label>PIN (4자 이상 · 클라이언트 암호화 비밀번호)</label>
          <input id="sync-pin" type="password" placeholder="분실 시 복구 불가, 꼭 기억하세요">
        </div>
        <div class="field">
          <label>기기 별칭 (선택)</label>
          <input id="sync-device" type="text" placeholder="예: 태블릿 / 아이폰">
        </div>

        <div class="actions" style="margin-bottom:12px;">
          <button class="btn btn-primary" onclick="syncConfigure('register')">동기화 새로 시작</button>
        </div>

        <div style="padding-top:10px;border-top:1px solid var(--border);">
          <div class="field">
            <label>다른 기기에서 받은 6자리 연결 코드</label>
            <input id="sync-pair-code" type="tel" inputmode="numeric" maxlength="7" placeholder="6자리 숫자 (예: 482917)">
          </div>
          <div class="actions">
            <button class="btn btn-ok" onclick="syncClaimPairCode()">6자리 코드로 연결</button>
          </div>
        </div>

        <details class="adv">
          <summary>고급 설정 (서버 주소 · 기존 동기화 키 직접 입력)</summary>
          <div style="margin-top:10px;">
            <div class="field">
              <label>동기화 서버 주소</label>
              <input id="sync-url" type="url" placeholder="https://ffbekr.gilsek.me">
            </div>
            <div class="field">
              <label>동기화 키 (직접 연결 시 입력)</label>
              <input id="sync-key" type="text" placeholder="EXV-XXXX-XXXX-XXXX">
            </div>
            <div class="actions">
              <button class="btn btn-sm" onclick="syncConfigure('connect')">기존 키로 연결</button>
            </div>
          </div>
        </details>
      </div>
    </div>

    <div id="sync-remote-box" class="hidden">
      <div class="toolbar">
        <button class="btn btn-primary" onclick="syncPush('active')">현재 계정 업로드</button>
        <button class="btn" onclick="syncPush('all')">전체 슬롯 업로드</button>
        <button class="btn" onclick="syncRefreshRemote()">원격 목록 새로고침</button>
      </div>
      <div id="remote-list"></div>
    </div>
  </div>
</div>

<div id="toast" class="toast"></div>

<div id="restart-modal" class="modal-bg">
  <div class="modal">
    <h2 id="restart-title">계정 전환 완료</h2>
    <p id="restart-msg">선택한 계정으로 세이브를 교체했습니다. 게임에 반영하려면 앱을 종료한 뒤 다시 실행해 주세요.</p>
    <div class="actions" style="justify-content:flex-end;">
      <button class="btn" onclick="hideRestartModal()">계속 관리</button>
      <button class="btn btn-primary" onclick="restartApp()">게임 종료 (재실행)</button>
    </div>
  </div>
</div>

<script>
let state = { accounts: [], backups: [], sync: {}, remoteSlots: [] };
let activeTab = 'accounts';
let reqSeq = 0;
const pendingReqs = {};

window.__exvResolve = function(reqId, jsonStr) {
  const entry = pendingReqs[reqId];
  if (!entry) return;
  delete pendingReqs[reqId];
  try {
    entry.resolve(typeof jsonStr === 'string' ? JSON.parse(jsonStr) : jsonStr);
  } catch (e) {
    entry.reject(e);
  }
};

window.__exvOnImport = async function(contentStr) {
  if (!contentStr) return;
  try {
    toast('가져오는 중...');
    const res = await callNative({ op: 'import', content: contentStr });
    if (!res.ok) throw new Error(res.error || '가져오기 실패');
    applyState(res);
    toast('계정을 새 슬롯으로 가져왔습니다.');
  } catch (e) {
    toast(e.message || String(e), true);
  }
};

function callNative(payload) {
  const reqId = 'r' + (++reqSeq);
  const jsonStr = JSON.stringify(payload);
  return new Promise((resolve, reject) => {
    pendingReqs[reqId] = { resolve, reject };
    if (window.ExvAccount && typeof window.ExvAccount.call === 'function') {
      window.ExvAccount.call(reqId, jsonStr);
    } else if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.ExvAccount) {
      window.webkit.messageHandlers.ExvAccount.postMessage({ type: 'call', reqId: reqId, payload: jsonStr });
    } else {
      delete pendingReqs[reqId];
      reject(new Error('네이티브 브리지를 찾을 수 없습니다.'));
    }
  });
}

function closeManager() {
  if (window.ExvAccount && window.ExvAccount.close) window.ExvAccount.close();
  else if (window.webkit?.messageHandlers?.ExvAccount) window.webkit.messageHandlers.ExvAccount.postMessage({ type: 'close' });
}

function restartApp() {
  if (window.ExvAccount && window.ExvAccount.restartApp) window.ExvAccount.restartApp();
  else if (window.webkit?.messageHandlers?.ExvAccount) window.webkit.messageHandlers.ExvAccount.postMessage({ type: 'restartApp' });
}

function triggerImport() {
  if (window.ExvAccount && window.ExvAccount.importFile) window.ExvAccount.importFile();
  else if (window.webkit?.messageHandlers?.ExvAccount) window.webkit.messageHandlers.ExvAccount.postMessage({ type: 'importFile' });
}

function triggerExport(filename, content) {
  if (window.ExvAccount && window.ExvAccount.exportFile) window.ExvAccount.exportFile(filename, content);
  else if (window.webkit?.messageHandlers?.ExvAccount) window.webkit.messageHandlers.ExvAccount.postMessage({ type: 'exportFile', filename, content });
}

let toastTimer = null;
function toast(msg, isErr) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = 'toast' + (isErr ? ' err' : '');
  el.style.display = 'block';
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.style.display = 'none'; }, 3200);
}

function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function fmtDate(iso) {
  if (!iso) return '-';
  return iso.replace('T', ' ').replace('Z', '');
}

function setTab(name) {
  activeTab = name;
  document.querySelectorAll('.tab').forEach(el => el.classList.toggle('active', el.dataset.tab === name));
  ['accounts', 'backups', 'equip', 'sync'].forEach(t => {
    document.getElementById('tab-' + t).classList.toggle('hidden', t !== name);
  });
  if (name === 'sync' && state.sync && state.sync.configured) {
    syncRefreshRemote();
  }
}

function applyState(res) {
  if (res.accounts) state.accounts = res.accounts;
  if (res.backups) state.backups = res.backups;
  if (res.sync) state.sync = res.sync;
  if (res.remote_slots) state.remoteSlots = res.remote_slots;
  render();
}

function render() {
  const accList = document.getElementById('accounts-list');
  if (!state.accounts.length) {
    accList.innerHTML = '<div class="empty">등록된 계정이 없습니다.</div>';
  } else {
    accList.innerHTML = state.accounts.map(a => `
      <div class="card ${a.active ? 'is-active' : ''}">
        <div class="card-top">
          <div>
            <div class="card-title">${esc(a.label)}</div>
            <div class="stats">
              <span>닉네임: <b>${esc(a.handle_name)}</b></span>
              <span>Rank <b>${a.rank}</b></span>
              <span>라피스 <b>${Number(a.lapis || 0).toLocaleString()}</b></span>
              <span>유닛 <b>${a.unit_count}</b></span>
            </div>
            <div class="stats">
              <span>ID: <b>${esc(a.user_id || '-')}</b></span>
              <span>수정: ${esc(fmtDate(a.updated_at))}</span>
            </div>
          </div>
          <span class="badge ${a.active ? 'badge-active' : 'badge-muted'}">${a.active ? '현재 사용중' : '대기'}</span>
        </div>
        <div class="actions">
          ${a.active ? '' : `<button class="btn btn-sm btn-primary" data-action="switch" data-id="${esc(a.id)}">전환</button>`}
          <button class="btn btn-sm" data-action="clone" data-id="${esc(a.id)}">복제</button>
          <button class="btn btn-sm" data-action="rename" data-id="${esc(a.id)}" data-label="${esc(a.label)}">이름변경</button>
          <button class="btn btn-sm" data-action="export" data-id="${esc(a.id)}">내보내기</button>
          ${state.sync?.configured ? `<button class="btn btn-sm btn-ok" data-action="syncPush" data-id="${esc(a.id)}">업로드</button>` : ''}
          ${a.active ? '' : `<button class="btn btn-sm btn-danger" data-action="delete" data-id="${esc(a.id)}">삭제</button>`}
        </div>
      </div>
    `).join('');
  }

  const bakList = document.getElementById('backups-list');
  if (!state.backups.length) {
    bakList.innerHTML = '<div class="empty">자동 백업 파일이 없습니다.</div>';
  } else {
    bakList.innerHTML = state.backups.map(b => `
      <div class="card">
        <div class="card-top">
          <div>
            <div class="card-title">${esc(b.handle_name)} (Rank ${b.rank})</div>
            <div class="stats">
              <span>라피스 <b>${Number(b.lapis || 0).toLocaleString()}</b></span>
              <span>유닛 <b>${b.unit_count}</b></span>
              <span>시각: ${esc(fmtDate(b.mtime))}</span>
            </div>
            <div class="stats"><span>파일: ${esc(b.filename)}</span></div>
          </div>
        </div>
        <div class="actions">
          <button class="btn btn-sm btn-primary" data-action="restoreBackup" data-file="${esc(b.filename)}">복원 & 전환</button>
          <button class="btn btn-sm btn-danger" data-action="deleteBackup" data-file="${esc(b.filename)}">삭제</button>
        </div>
      </div>
    `).join('');
  }

  const s = state.sync || {};
  document.getElementById('sync-url').value = s.server_url || 'https://ffbekr.gilsek.me';
  if (s.sync_key) document.getElementById('sync-key').value = s.sync_key;
  if (s.device_name) document.getElementById('sync-device').value = s.device_name;
  const badge = document.getElementById('sync-badge');
  badge.textContent = s.configured ? '연결됨' : '미연결';
  badge.className = 'badge ' + (s.configured ? 'badge-active' : 'badge-muted');
  document.getElementById('sync-connected-box').classList.toggle('hidden', !s.configured);
  document.getElementById('sync-setup-box').classList.toggle('hidden', !!s.configured);
  document.getElementById('sync-auto-chk').checked = s.auto_sync !== false;
  const crashChk = document.getElementById('crash-report-chk');
  if (crashChk) crashChk.checked = s.crash_report !== false;
  if (s.configured) {
    document.getElementById('sync-info').innerHTML =
      `<span>기기: <b>${esc(s.device_name || '-')}</b></span><span>최근 동기화: ${esc(fmtDate(s.last_sync_at))}</span>`;
    document.getElementById('sync-raw-key').innerHTML =
      `<span>동기화 키: <b>${esc(s.sync_key)}</b></span>`;
  } else {
    document.getElementById('sync-info').innerHTML = '';
    document.getElementById('sync-raw-key').innerHTML = '';
    clearPairBox();
  }
  document.getElementById('sync-remote-box').classList.toggle('hidden', !s.configured);

  const remList = document.getElementById('remote-list');
  if (s.configured) {
    if (!state.remoteSlots.length) {
      remList.innerHTML = '<div class="empty">원격 서버에 저장된 계정이 없습니다. 위 버튼으로 업로드해 보세요.</div>';
    } else {
      remList.innerHTML = state.remoteSlots.map(r => `
        <div class="card">
          <div class="card-top">
            <div>
              <div class="card-title">${esc(r.label)}</div>
              <div class="stats">
                <span>닉네임: <b>${esc(r.handle_name || '-')}</b></span>
                <span>Rank <b>${Number(r.rank) || 1}</b></span>
                <span>라피스 <b>${Number(r.lapis || 0).toLocaleString()}</b></span>
                <span>유닛 <b>${Number(r.unit_count) || 0}</b></span>
              </div>
              <div class="stats">
                <span>기기: ${esc(r.device_name || '-')}</span>
                <span>업로드: ${esc(fmtDate(r.updated_at))}</span>
                <span>크기: ${(Number(r.size_bytes || 0) / 1024).toFixed(1)} KB</span>
              </div>
            </div>
          </div>
          <div class="actions">
            <button class="btn btn-sm btn-primary" data-action="syncPull" data-slot="${esc(r.slot_id)}">다운로드</button>
            <button class="btn btn-sm btn-danger" data-action="syncDeleteRemote" data-slot="${esc(r.slot_id)}">원격 삭제</button>
          </div>
        </div>
      `).join('');
    }
  }
}

function showRestartModal(msg, title) {
  document.getElementById('restart-title').textContent = title || '계정 전환 완료';
  document.getElementById('restart-msg').textContent = msg;
  document.getElementById('restart-modal').style.display = 'flex';
}
function hideRestartModal() {
  document.getElementById('restart-modal').style.display = 'none';
}

async function refreshList() {
  const res = await callNative({ op: 'list' });
  if (!res.ok) throw new Error(res.error || '목록 로드 실패');
  applyState(res);
}

let equipOffer = { customs: [], slots: [] };

function equipItems() {
  return Array.from(document.querySelectorAll('.equip-item'));
}

function equipRow(key, label, sub, checked, customKey) {
  const link = customKey ? ` data-custom="${esc(customKey)}"` : '';
  const note = sub ? `<div class="pick-sub">${esc(sub)}</div>` : '';
  return `<label class="pick"><input type="checkbox" class="equip-item" data-key="${esc(key)}"${link}`
    + `${checked ? ' checked' : ''} onchange="equipToggle(this)"><span>${esc(label)}${note}</span></label>`;
}

// While a scan or restore runs: spinner on, both buttons off, so nobody taps twice into a 10 s scan.
function equipBusy(on, text) {
  const box = document.getElementById('equip-restore-busy');
  if (text) document.getElementById('equip-restore-busy-text').textContent = text;
  box.classList.toggle('hidden', !on);
  ['equip-restore-find', 'equip-restore-apply'].forEach(id => {
    const b = document.getElementById(id);
    if (b) b.disabled = !!on;
  });
  // Let the spinner paint before the bridge call, in case the native side holds the JS thread.
  return on ? new Promise(r => setTimeout(r, 50)) : Promise.resolve();
}

async function equipRestorePreview() {
  await equipBusy(true, '기록을 확인하는 중입니다... (최대 10초 정도 걸릴 수 있어요)');
  try {
    const res = await callNative({ op: 'equip_restore_preview' });
    if (!res.ok) throw new Error(res.error || res.message || '기록을 읽지 못했습니다.');
    renderEquipSelection(res);
    toast(res.message || (equipOffer.customs.length + equipOffer.slots.length
      ? '되돌릴 수 있는 항목을 찾았습니다.' : '복구할 장비를 찾지 못했습니다.'));
  } catch (e) { toast(e.message || String(e), true); }
  finally { equipBusy(false); }
}

async function equipRestoreApply() {
  const keys = equipItems().filter(c => c.checked).map(c => c.dataset.key).filter(Boolean);
  if (!keys.length) { toast('복구할 항목을 선택해 주세요.', true); return; }
  if (!confirm('선택한 ' + keys.length + '개 항목을 복구할까요?\n복구 전 세이브는 자동 백업에 보관됩니다.')) return;
  await equipBusy(true, '복구하는 중입니다...');
  try {
    const res = await callNative({ op: 'equip_restore', keys });
    if (!res.ok) {
      // The failed pass still carries the rows and the reason: show them, then say it did not apply.
      renderEquipResult(res);
      throw new Error(res.error || res.message || '복구에 실패했습니다.');
    }
    renderEquipResult(res);
    if (res.changed) {
      showRestartModal(res.message || '복구를 적용했습니다. 게임에 반영하려면 앱을 재실행해 주세요.', '장비 복구 완료');
    } else {
      toast(res.message || '선택한 항목을 복구하지 못했습니다.');
    }
  } catch (e) { toast(e.message || String(e), true); }
  finally { equipBusy(false); }
}

function equipToggle(el) {
  const key = el.dataset.key || '';
  const linked = el.dataset.custom || '';
  if (linked) {
    // A slot rides with the definition it wears; untick the definition only when no other slot needs it.
    const def = equipItems().find(c => c.dataset.key === linked);
    if (def) {
      def.checked = el.checked || equipItems().some(c => c !== el && c.checked && c.dataset.custom === linked);
    }
  } else if (key.indexOf('custom:') === 0 && !el.checked) {
    if (equipItems().some(c => c.checked && c.dataset.custom === key)) {
      el.checked = true;
      toast('이 정의를 쓰는 장착 칸이 선택되어 있어 함께 복구합니다.');
    }
  }
  equipSyncApply();
}

function equipToggleAll(btn) {
  const boxes = equipItems();
  const all = boxes.every(c => c.checked);
  boxes.forEach(c => { c.checked = !all; });
  btn.textContent = all ? '전체 선택' : '전체 해제';
  equipSyncApply();
}

function equipSyncApply() {
  const boxes = equipItems();
  const picked = boxes.filter(c => c.checked).length;
  const btn = document.getElementById('equip-restore-apply');
  btn.textContent = picked ? '선택한 것 복구 (' + picked + ')' : '선택한 것 복구';
  btn.classList.toggle('hidden', !boxes.length);
  const all = document.getElementById('equip-select-all');
  if (all) all.textContent = boxes.length && picked === boxes.length ? '전체 해제' : '전체 선택';
}

function renderEquipSelection(res) {
  const box = document.getElementById('equip-restore-result');
  const customs = res.restored_customs || [];
  const slots = res.restored_slots || [];
  equipOffer = { customs, slots };
  const offered = customs.length + slots.length;
  const parts = [];
  if (offered) {
    parts.push('<div class="card-top" style="margin-bottom:4px;">'
      + `<div class="card-title" style="font-size:14px;">되돌릴 수 있는 항목 ${offered}개</div>`
      + '<button id="equip-select-all" class="btn btn-sm" onclick="equipToggleAll(this)">전체 해제</button></div>');
  } else {
    parts.push(`<div class="stats" style="margin-top:6px;"><span>${esc(res.message || '복구할 항목이 없습니다.')}</span></div>`);
  }
  if (customs.length) {
    parts.push(`<div class="stats" style="margin-top:8px;"><span><b>강화 장비 정의 ${customs.length}개</b></span></div>`);
    parts.push(customs.map(c => equipRow(
      c.key,
      `${c.base_name} (개체 ${c.cid})`,
      (c.abilities || []).length ? c.abilities.join(', ') : '어빌리티 없음',
      true, '')).join(''));
  }
  if (slots.length) {
    const defKeys = new Set(customs.map(c => c.key));
    parts.push(`<div class="stats" style="margin-top:8px;"><span><b>장착 칸 ${slots.length}개</b></span></div>`);
    parts.push(slots.map(s => {
      const link = s.custom && defKeys.has('custom:' + s.item_id) ? 'custom:' + s.item_id : '';
      const sub = link ? '장착 칸 · 강화 장비 정의도 함께 복구됩니다' : '장착 칸';
      return equipRow(s.key, `${s.unit_name} — ${s.field_label} ${s.slot}칸: ${s.item_name}` +
        (s.custom ? ' (강화)' : ''), sub, true, link);
    }).join(''));
  }
  parts.push(equipNotes(res));
  box.innerHTML = parts.join('');
  box.classList.remove('hidden');
  equipSyncApply();
}

function equipNotes(res) {
  const parts = [];
  if ((res.pending || []).length) {
    parts.push(`<div class="stats" style="margin-top:10px;"><span><b>보류 ${res.pending.length}건</b> — 지금은 복구할 수 없습니다.</span></div>`);
    parts.push(res.pending.slice(0, 12).map(p =>
      `<div class="stats"><span>· ${esc(p.cid || '기록')} — ${esc(p.reason || '사유 미상')}</span></div>`
    ).join(''));
  }
  if ((res.undefined || []).length) {
    parts.push(`<div class="stats" style="margin-top:10px;"><span><b>정의를 찾지 못한 칸 ${res.undefined.length}건</b></span></div>`);
    parts.push(res.undefined.slice(0, 12).map(u =>
      `<div class="stats"><span>· ${esc(u.unit_name)} — ${esc(u.field_label)} ${esc(u.slot)}칸 (개체 ${esc(u.id)}) — 기록 없음</span></div>`
    ).join(''));
  }
  return parts.join('');
}

function renderEquipResult(res) {
  const box = document.getElementById('equip-restore-result');
  const customs = res.restored_customs || [];
  const slots = res.restored_slots || [];
  const parts = ['<div class="card-title" style="font-size:14px;">복구 결과</div>'];
  if (customs.length) {
    parts.push(`<div class="stats" style="margin-top:8px;"><span><b>강화 장비 정의 ${customs.length}개 복구</b></span></div>`);
    parts.push(customs.map(c =>
      `<div class="stats"><span>· ${esc(c.base_name)} (개체 ${esc(c.cid)})${(c.abilities || []).length ? ' — ' + (c.abilities || []).map(esc).join(', ') : ''}</span></div>`
    ).join(''));
  }
  if (slots.length) {
    parts.push(`<div class="stats" style="margin-top:8px;"><span><b>장착 칸 ${slots.length}개 복구</b></span></div>`);
    parts.push(slots.map(s =>
      `<div class="stats"><span>· ${esc(s.unit_name)} — ${esc(s.field_label)} ${esc(s.slot)}칸: ${esc(s.item_name)}${s.custom ? ' (강화)' : ''}</span></div>`
    ).join(''));
  }
  if (!customs.length && !slots.length) {
    parts.push(`<div class="stats" style="margin-top:8px;"><span>${esc(res.message || '복구한 항목이 없습니다.')}</span></div>`);
  }
  if ((res.skipped || []).length) {
    parts.push(`<div class="stats" style="margin-top:10px;"><span><b>건너뛴 항목 ${res.skipped.length}건</b></span></div>`);
    parts.push(res.skipped.slice(0, 12).map(k =>
      `<div class="stats"><span>· ${esc(k.key || '?')} — ${esc(k.reason || '사유 미상')}</span></div>`
    ).join(''));
  }
  parts.push(equipNotes(res));
  if (res.backup) parts.push(`<div class="stats" style="margin-top:10px;"><span>복구 전 백업: ${esc(res.backup)}</span></div>`);
  box.innerHTML = parts.join('');
  box.classList.remove('hidden');
  document.getElementById('equip-restore-apply').classList.add('hidden');
}

async function createSlot() {
  const label = prompt('새 계정 슬롯 이름을 입력하세요:', '');
  if (label === null) return;
  try {
    const res = await callNative({ op: 'create', label });
    if (!res.ok) throw new Error(res.error);
    applyState(res);
    toast('새 슬롯을 만들었습니다.');
  } catch (e) { toast(e.message, true); }
}

async function cloneSlot(id) {
  const label = prompt('복제할 슬롯 이름을 입력하세요 (비우면 자동):', '');
  if (label === null) return;
  try {
    const res = await callNative({ op: 'clone', id, label });
    if (!res.ok) throw new Error(res.error);
    applyState(res);
    toast('슬롯을 복제했습니다.');
  } catch (e) { toast(e.message, true); }
}

async function renameSlot(id, curLabel) {
  const label = prompt('새 이름을 입력하세요:', curLabel);
  if (!label) return;
  try {
    const res = await callNative({ op: 'rename', id, label });
    if (!res.ok) throw new Error(res.error);
    applyState(res);
    toast('이름을 변경했습니다.');
  } catch (e) { toast(e.message, true); }
}

async function switchSlot(id) {
  if (!confirm('이 계정으로 전환할까요? 현재 계정은 자동 저장됩니다.')) return;
  try {
    const res = await callNative({ op: 'switch', id });
    if (!res.ok) throw new Error(res.error);
    applyState(res);
    showRestartModal(`「${res.switched_to || ''}」 계정으로 전환했습니다. 게임에 반영하려면 앱을 종료한 뒤 다시 실행해 주세요.`);
  } catch (e) { toast(e.message, true); }
}

async function restoreBackup(filename) {
  if (!confirm('이 백업을 새 슬롯으로 복원하고 전환할까요?')) return;
  try {
    const res = await callNative({ op: 'switch', backup_file: filename });
    if (!res.ok) throw new Error(res.error);
    applyState(res);
    showRestartModal('백업에서 계정을 복원했습니다. 게임에 반영하려면 앱을 종료한 뒤 다시 실행해 주세요.');
  } catch (e) { toast(e.message, true); }
}

async function deleteSlot(id) {
  if (!confirm('이 계정 슬롯을 삭제할까요? 되돌릴 수 없습니다.')) return;
  try {
    const res = await callNative({ op: 'delete', id });
    if (!res.ok) throw new Error(res.error);
    applyState(res);
    toast('슬롯을 삭제했습니다.');
  } catch (e) { toast(e.message, true); }
}

async function deleteBackup(filename) {
  if (!confirm('이 백업 파일을 삭제할까요?')) return;
  try {
    const res = await callNative({ op: 'delete', backup_file: filename });
    if (!res.ok) throw new Error(res.error);
    applyState(res);
    toast('백업을 삭제했습니다.');
  } catch (e) { toast(e.message, true); }
}

async function clearSuspend() {
  if (!confirm('진행 중이던 미션 재개 데이터만 초기화할까요? (세이브는 유지됩니다)')) return;
  try {
    const res = await callNative({ op: 'clear_suspend' });
    if (!res.ok) throw new Error(res.error);
    toast(`미션 재개 파일 ${res.removed || 0}개를 초기화했습니다.` + (res.pending ? ' 다음 실행 때 한 번 더 정리됩니다.' : ''));
  } catch (e) { toast(e.message, true); }
}

async function exportSlot(id) {
  try {
    const res = await callNative({ op: 'export', id });
    if (!res.ok) throw new Error(res.error);
    triggerExport(res.filename, res.content);
    toast('내보내기 창을 열었습니다.');
  } catch (e) { toast(e.message, true); }
}

let pairTimer = null;

function clearPairBox() {
  if (pairTimer) {
    clearInterval(pairTimer);
    pairTimer = null;
  }
  const box = document.getElementById('pair-code-box');
  if (box) box.classList.add('hidden');
}

function startPairCountdown(expiresAtIso) {
  if (pairTimer) clearInterval(pairTimer);
  const timerEl = document.getElementById('pair-code-timer');
  const expMs = Date.parse(expiresAtIso);
  function tick() {
    const remSec = Math.max(0, Math.floor((expMs - Date.now()) / 1000));
    const mm = String(Math.floor(remSec / 60)).padStart(2, '0');
    const ss = String(remSec % 60).padStart(2, '0');
    timerEl.textContent = remSec > 0 ? `남은 시간 ${mm}:${ss}` : '만료됨 — 새 코드를 발급해 주세요';
    if (remSec <= 0 && pairTimer) {
      clearInterval(pairTimer);
      pairTimer = null;
    }
  }
  tick();
  pairTimer = setInterval(tick, 1000);
}

async function syncCreatePairCode() {
  try {
    toast('6자리 연결 코드 발급 중...');
    const res = await callNative({ op: 'sync_pair_create' });
    if (!res.ok) throw new Error(res.error);
    const code = String(res.code || '');
    document.getElementById('pair-code-val').textContent = code.slice(0, 3) + ' ' + code.slice(3);
    document.getElementById('pair-code-box').classList.remove('hidden');
    startPairCountdown(res.expires_at);
    toast('10분 유효 연결 코드가 발급되었습니다.');
  } catch (e) { toast(e.message, true); }
}

async function syncClaimPairCode() {
  try {
    const server_url = document.getElementById('sync-url').value.trim();
    const code = document.getElementById('sync-pair-code').value.replace(/\D/g, '');
    const pin = document.getElementById('sync-pin').value.trim();
    const device_name = document.getElementById('sync-device').value.trim();
    if (code.length !== 6) {
      return toast('6자리 숫자 연결 코드를 입력해 주세요.', true);
    }
    if (pin.length < 4) {
      return toast('PIN은 4자 이상 입력해 주세요.', true);
    }
    toast('연결 코드 확인 중...');
    const res = await callNative({ op: 'sync_pair_claim', server_url, code, pin, device_name });
    if (!res.ok) throw new Error(res.error);
    document.getElementById('sync-pair-code').value = '';
    applyState(res);
    toast('6자리 코드로 동기화 연결을 완료했습니다.');
    await syncRefreshRemote();
  } catch (e) { toast(e.message, true); }
}

async function syncConfigure(mode) {
  try {
    const server_url = document.getElementById('sync-url').value.trim();
    const sync_key = document.getElementById('sync-key').value.trim();
    const pin = document.getElementById('sync-pin').value.trim();
    const device_name = document.getElementById('sync-device').value.trim();
    if (mode !== 'disconnect' && pin.length < 4) {
      return toast('PIN은 4자 이상 입력해 주세요.', true);
    }
    if (mode === 'connect' && !sync_key) {
      return toast('연결할 동기화 키를 입력해 주세요.', true);
    }
    toast('서버와 통신 중...');
    const res = await callNative({ op: 'sync_configure', mode, server_url, sync_key, pin, device_name });
    if (!res.ok) throw new Error(res.error);
    applyState(res);
    if (mode === 'disconnect') {
      state.remoteSlots = [];
      clearPairBox();
      render();
      toast('동기화 연결을 해제했습니다.');
    } else {
      toast(mode === 'register' ? '동기화를 시작했습니다.' : '동기화 서버에 연결했습니다.');
      await syncRefreshRemote();
    }
  } catch (e) { toast(e.message, true); }
}

async function syncToggleAuto(enabled) {
  try {
    const res = await callNative({ op: 'sync_set_auto', enabled: !!enabled });
    if (!res.ok) throw new Error(res.error);
    applyState(res);
    toast(enabled ? '자동 동기화를 켰습니다.' : '자동 동기화를 껐습니다.');
  } catch (e) { toast(e.message, true); }
}

async function toggleCrashReport(enabled) {
  try {
    const res = await callNative({ op: 'sync_set_crash_report', enabled: !!enabled });
    if (!res.ok) throw new Error(res.error);
    applyState(res);
    toast(enabled ? '오류 로그 자동 보고를 켰습니다.' : '오류 로그 자동 보고를 껐습니다.');
  } catch (e) { toast(e.message, true); }
}

async function syncRefreshRemote() {
  try {
    const res = await callNative({ op: 'sync_list_remote' });
    if (!res.ok) throw new Error(res.error);
    state.remoteSlots = res.slots || [];
    if (res.sync) state.sync = res.sync;
    render();
  } catch (e) { toast(e.message, true); }
}

async function syncPush(target) {
  try {
    toast('암호화 후 업로드 중...');
    const active = state.accounts.find(a => a.active);
    const id = target === 'active' ? (active ? active.id : '') : target;
    const res = await callNative({ op: 'sync_push', id });
    if (!res.ok) throw new Error(res.error);
    applyState(res);
    toast('클라우드 업로드 완료!');
  } catch (e) { toast(e.message, true); }
}

async function syncPull(slot_id) {
  if (!confirm('서버의 세이브를 내려받을까요? 같은 슬롯이 있으면 덮어씁니다(기존 데이터는 자동 백업).')) return;
  try {
    toast('다운로드 및 복호화 중...');
    const res = await callNative({ op: 'sync_pull', slot_id });
    if (!res.ok) throw new Error(res.error);
    applyState(res);
    if (res.restart_required) {
      showRestartModal('현재 사용 중인 계정이 서버 데이터로 갱신되었습니다. 게임에 반영하려면 재실행해 주세요.');
    } else {
      toast('원격 계정을 로컬 슬롯으로 받았습니다.');
    }
  } catch (e) { toast(e.message, true); }
}

async function syncDeleteRemote(slot_id) {
  if (!confirm('클라우드에서 이 슬롯을 삭제할까요?')) return;
  try {
    const res = await callNative({ op: 'sync_delete_remote', slot_id });
    if (!res.ok) throw new Error(res.error);
    applyState(res);
    toast('원격 슬롯을 삭제했습니다.');
  } catch (e) { toast(e.message, true); }
}

document.addEventListener('click', (ev) => {
  const btn = ev.target && ev.target.closest ? ev.target.closest('button[data-action]') : null;
  if (!btn) return;
  const act = btn.dataset.action;
  if (act === 'switch') switchSlot(btn.dataset.id);
  else if (act === 'clone') cloneSlot(btn.dataset.id);
  else if (act === 'rename') renameSlot(btn.dataset.id, btn.dataset.label || '');
  else if (act === 'export') exportSlot(btn.dataset.id);
  else if (act === 'syncPush') syncPush(btn.dataset.id);
  else if (act === 'delete') deleteSlot(btn.dataset.id);
  else if (act === 'restoreBackup') restoreBackup(btn.dataset.file);
  else if (act === 'deleteBackup') deleteBackup(btn.dataset.file);
  else if (act === 'syncPull') syncPull(btn.dataset.slot);
  else if (act === 'syncDeleteRemote') syncDeleteRemote(btn.dataset.slot);
});

refreshList().catch(e => toast(e.message || String(e), true));
</script>
</body>
</html>
"""


def render_html() -> str:
    return _HTML
