/* Reel Studio front-end — vanilla JS, no build step. */
const state = {
  tab: 'dashboard',
  data: null,
  analytics: null,
  slots: null,
  filter: 'all',
  files: [],
  busy: false,
  editingId: null,
};

const TITLES = {
  dashboard: ['Dashboard', 'Bulk reels → captions, hashtags, best time, auto-publish.'],
  upload: ['Bulk Upload', 'Ek saath 50 reels daalo — caption, SEO aur time khud set ho jayega.'],
  queue: ['Queue', 'Har reel ka caption, hashtag, reach score aur schedule.'],
  analytics: ['Analytics', 'Predicted vs actual reach, best hours, top hashtags.'],
  settings: ['Settings', 'Instagram account, content defaults aur posting rules.'],
  guide: ['Growth Guide', 'Reach badhane ka playbook + Meta API setup steps.'],
};

const NICHE_LABEL = {};
const LANG_LABEL = { en: 'English', hinglish: 'Hinglish', hi: 'हिंदी' };

/* ── helpers ─────────────────────────────────────────────────────────── */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (n) => (n === null || n === undefined || n === '') ? '—' : Number(n).toLocaleString('en-IN');
const compact = (n) => {
  n = Number(n || 0);
  if (n >= 1e7) return (n / 1e7).toFixed(1) + 'Cr';
  if (n >= 1e5) return (n / 1e5).toFixed(1) + 'L';
  if (n >= 1e3) return (n / 1e3).toFixed(1) + 'K';
  return String(n);
};
const timeAgo = (ts) => {
  if (!ts) return '—';
  const s = Math.max(1, Math.floor(Date.now() / 1000 - ts));
  if (s < 60) return s + 's ago';
  if (s < 3600) return Math.floor(s / 60) + 'm ago';
  if (s < 86400) return Math.floor(s / 3600) + 'h ago';
  return Math.floor(s / 86400) + 'd ago';
};

function toast(msg, kind = 'ok') {
  const el = document.createElement('div');
  el.className = 'toast ' + (kind === 'ok' ? '' : kind);
  el.textContent = msg;
  $('#toasts').appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transform = 'translateX(20px)'; }, 3600);
  setTimeout(() => el.remove(), 4100);
}

async function api(path, opts = {}) {
  const init = { ...opts };
  if (init.body && !(init.body instanceof FormData)) {
    init.headers = { 'Content-Type': 'application/json', ...(init.headers || {}) };
    init.body = JSON.stringify(init.body);
  }
  const res = await fetch(path, init);
  let data = null;
  try { data = await res.json(); } catch (e) { data = null; }
  if (!res.ok) {
    const msg = (data && (data.error || data.detail)) || `HTTP ${res.status}`;
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
  }
  return data;
}

function ring(score) {
  const pct = Math.max(0, Math.min(100, score || 0));
  const r = 19, c = 2 * Math.PI * r;
  const color = pct >= 80 ? '#2ecc8f' : pct >= 60 ? '#fcaf45' : pct >= 40 ? '#f77737' : '#ff5c6c';
  return `<div class="ring" title="Reach score ${pct}/100">
    <svg width="46" height="46">
      <circle cx="23" cy="23" r="${r}" fill="none" stroke="rgba(255,255,255,.09)" stroke-width="4"/>
      <circle cx="23" cy="23" r="${r}" fill="none" stroke="${color}" stroke-width="4"
        stroke-linecap="round" stroke-dasharray="${c}" stroke-dashoffset="${c - (c * pct) / 100}"/>
    </svg><div class="num">${Math.round(pct)}</div></div>`;
}

function badge(status, label) {
  return `<span class="badge ${esc(status)}">${esc(label || status)}</span>`;
}

function nicheName(key) { return NICHE_LABEL[key] || key || 'general'; }

/* ── boot ───────────────────────────────────────────────────────────── */
async function boot() {
  try {
    const data = await api('/api/bootstrap');
    state.data = data;
    (data.niches || []).forEach((n) => { NICHE_LABEL[n.value] = n.emoji + ' ' + n.label; });
    render();
  } catch (err) {
    $('#view').innerHTML = `<div class="card"><div class="notice err">Load fail: ${esc(err.message)}</div></div>`;
  }
}

async function refresh() {
  state.data = await api('/api/bootstrap');
  render();
}

function renderTop() {
  const s = state.data?.stats || {};
  const mode = s.mode === 'live' ? 'LIVE' : 'DRY RUN';
  $('#modeBadge').className = 'mode-badge' + (s.mode === 'live' ? ' live' : '');
  $('#modeBadge').innerHTML = `<b>${mode}</b> mode<br><span style="font-size:10.5px">${s.mode === 'live' ? 'Instagram pe real publish hoga' : 'Simulated — token ke baad live'}</span>`;
  const acc = state.data?.settings?.ig_username;
  $('#topStats').innerHTML = `
    <div class="chip">${acc ? '✓ <b>@' + esc(acc) + '</b>' : '⚠ not connected'}</div>
    <div class="chip">Scheduled <b>${fmt(s.scheduled)}</b></div>
    <div class="chip">Avg score <b>${fmt(s.avg_score)}</b>/100</div>
    <div class="chip">Last 24h <b>${fmt(s.published_24h)}</b>/${fmt(s.daily_cap)}</div>
    <div class="chip">Followers <b>${compact(s.followers)}</b></div>`;
  $('#navQueueCount').textContent = fmt((s.scheduled || 0) + (s.ready || 0) + (s.draft || 0));
}

function render() {
  renderTop();
  const [title, sub] = TITLES[state.tab] || TITLES.dashboard;
  $('#pageTitle').textContent = title;
  $('#pageSub').textContent = sub;
  $$('.nav-item').forEach((b) => b.classList.toggle('active', b.dataset.tab === state.tab));
  const views = { dashboard: viewDashboard, upload: viewUpload, queue: viewQueue, analytics: viewAnalytics, settings: viewSettings, guide: viewGuide };
  $('#view').innerHTML = (views[state.tab] || viewDashboard)();
  if (state.tab === 'analytics') loadAnalytics();
  if (state.tab === 'dashboard') loadSlots();
  if (state.tab === 'upload') bindUpload();
  if (state.tab === 'settings') bindSettings();
}

/* ── dashboard ──────────────────────────────────────────────────────── */
function viewDashboard() {
  const d = state.data;
  if (!d) return `<div class="loading"><div class="spinner"></div> Loading…</div>`;
  const s = d.stats;
  const upcoming = (s.upcoming || []).map((r, i) => `
    <div class="tl-item">
      <div class="tl-time">${esc(r.scheduled_label || '—')}</div>
      <div class="tl-main">
        <b>${esc(r.topic || r.filename)}</b>
        <span>${esc(nicheName(r.niche))} · score ${Math.round(r.score)} · ~${compact(r.predicted_reach)} reach</span>
      </div>
      <div style="margin-left:auto">${badge(r.status, r.status_label)}</div>
    </div>`).join('') || `<div class="empty"><div class="big">🗓️</div>Koi reel scheduled nahi hai.<br><span class="dim">Bulk upload karo, time khud lag jayega.</span></div>`;

  const feed = (d.activity || []).slice(0, 12).map((a) => `
    <div class="feed-row ${esc(a.level)}">
      <span class="ts">${timeAgo(a.ts)}</span>
      <span class="act"><b style="color:var(--text);font-weight:600">${esc(a.action)}</b> ${esc((a.detail || '').slice(0, 90))}</span>
    </div>`).join('') || '<div class="empty">Abhi koi activity nahi.</div>';

  const play = (d.playbook || []).slice(0, 3).map((p) => `
    <div class="play-card" style="padding:10px 0;border-bottom:1px solid var(--line)">
      <h4>${esc(p.title)}</h4><p>${esc(p.detail)}</p>
    </div>`).join('');

  const noReels = s.total === 0;

  return `
  <div class="grid stats">
    <div class="stat grad"><div class="label">Total reels</div><div class="value">${fmt(s.total)}</div>
      <div class="foot">${fmt(s.draft)} draft · ${fmt(s.ready)} ready</div></div>
    <div class="stat"><div class="label">Scheduled</div><div class="value">${fmt(s.scheduled)}</div>
      <div class="foot">${compact(s.predicted_reach)} predicted reach</div></div>
    <div class="stat"><div class="label">Published</div><div class="value">${fmt(s.published)}</div>
      <div class="foot">${compact(s.actual_reach)} actual reach</div></div>
    <div class="stat"><div class="label">Avg reach score</div><div class="value">${fmt(s.avg_score)}</div>
      <div class="foot">${s.avg_score >= 75 ? 'Strong — publish karo' : s.avg_score > 0 ? 'Improve tips neeche' : 'Upload se shuru karo'}</div></div>
  </div>

  ${noReels ? `<div class="card" style="text-align:center;padding:34px">
      <div style="font-size:34px;margin-bottom:8px">🎬</div>
      <h3 style="margin:0 0 6px">Shuru karo — reels upload karo</h3>
      <p class="muted" style="margin:0 0 16px;font-size:13px">Ek saath bahut saari reels daal do, baaki kaam app karega.</p>
      <div class="row" style="justify-content:center">
        <button class="btn primary" data-action="goto-upload">⬆ Bulk upload</button>
        <button class="btn" data-action="seed-demo">✨ Demo data se dekho</button>
      </div>
    </div>` : ''}

  <div class="grid two">
    <div class="card">
      <div class="card-head"><h3>Upcoming schedule</h3>
        <button class="btn sm" data-action="schedule-all">⚡ Auto-fix times</button></div>
      ${upcoming}
    </div>
    <div class="card">
      <div class="card-head"><h3>Best slots abhi</h3><span class="sub" id="slotTz">${esc(d.settings.timezone || 'Asia/Kolkata')}</span></div>
      <div id="slotBox" class="slot-pick"><div class="loading"><div class="spinner"></div></div></div>
      <div class="notice" style="margin-top:12px">Benchmark curves + niche shift + aapka own reach data — teeno se score nikalta hai.</div>
    </div>
  </div>

  <div class="grid two">
    <div class="card"><div class="card-head"><h3>Activity</h3><span class="sub">live log</span></div><div class="feed">${feed}</div></div>
    <div class="card"><div class="card-head"><h3>Reach playbook</h3>
      <button class="btn sm ghost" data-action="goto-guide">Sab dekho →</button></div>${play}</div>
  </div>`;
}

async function loadSlots() {
  const box = $('#slotBox');
  if (!box) return;
  try {
    const data = await api('/api/slots?count=5');
    state.slots = data.slots;
    box.innerHTML = data.slots.map((s) => `
      <div class="slot-pill" title="${esc((s.reasons || []).join(' · '))}">
        ${esc(s.label)}<small>${Math.round(s.score)}/100 · ${esc((s.reasons || [])[0] || 'benchmark')}</small>
      </div>`).join('') || '<div class="dim">Slots nahi mile — settings check karo.</div>';
  } catch (e) { box.innerHTML = `<div class="notice err">${esc(e.message)}</div>`; }
}

/* ── upload ─────────────────────────────────────────────────────────── */
function viewUpload() {
  const d = state.data;
  const s = d.settings;
  const nicheOpts = (d.niches || []).map((n) => `<option value="${n.value}" ${s.niche === n.value ? 'selected' : ''}>${esc(n.emoji + ' ' + n.label)}</option>`).join('');
  const langOpts = (d.languages || []).map((l) => `<option value="${l.value}" ${s.language === l.value ? 'selected' : ''}>${esc(l.label)}</option>`).join('');
  return `
  <div class="card">
    <div class="dropzone" id="dropzone">
      <div class="big">⬆</div>
      <h3>Reels drag & drop karo ya click karke choose karo</h3>
      <p>MP4 / MOV · 9:16 (1080×1920) · 5–90 sec · 100 MB tak · ek saath multiple files</p>
      <input type="file" id="fileInput" accept="video/mp4,video/quicktime,video/*" multiple hidden />
    </div>
    <div class="filelist" id="fileList"></div>
  </div>

  <div class="card">
    <div class="card-head"><h3>Content brief</h3><span class="sub">optional, but caption quality ke liye best</span></div>
    <div class="form-grid">
      <label class="field"><span>Niche</span>
        <select id="upNiche"><option value="">— default (${esc(nicheName(s.niche))}) —</option>${nicheOpts}</select></label>
      <label class="field"><span>Language</span>
        <select id="upLang"><option value="">— default (${esc(LANG_LABEL[s.language] || s.language)}) —</option>${langOpts}</select></label>
      <label class="field"><span>Topic / series (sab pe apply)</span>
        <input id="upTopic" placeholder="jaise: beginner home workout" /></label>
      <label class="field"><span>Brief (line by line)</span>
        <textarea id="upBrief" placeholder="Video me kya hai? Har point nayi line pe likho —&#10;Bina equipment 5 minute workout&#10;3 exercises: squats, pushups, plank&#10;Har exercise 40 sec"></textarea></label>
    </div>
    <div class="row" style="margin-top:14px">
      <label class="switch"><input type="checkbox" id="upAuto" checked> Upload ke baad caption + schedule auto</label>
      <div class="spacer"></div>
      <button class="btn primary" id="upBtn" data-action="do-upload">⬆ Upload & process</button>
    </div>
    <div id="uploadStatus" style="margin-top:12px"></div>
  </div>`;
}

function bindUpload() {
  const dz = $('#dropzone'), input = $('#fileInput');
  if (!dz) return;
  dz.addEventListener('click', () => input.click());
  input.addEventListener('change', () => addFiles([...input.files]));
  ['dragenter', 'dragover'].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add('drag'); }));
  ['dragleave', 'drop'].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove('drag'); }));
  dz.addEventListener('drop', (e) => addFiles([...e.dataTransfer.files]));
  renderFiles();
}

function addFiles(files) {
  const vids = files.filter((f) => /\.(mp4|mov|m4v|webm)$/i.test(f.name));
  if (vids.length !== files.length) toast(`${files.length - vids.length} non-video file skip ho gayi`, 'warn');
  state.files = [...state.files, ...vids];
  renderFiles();
}

function renderFiles() {
  const list = $('#fileList');
  if (!list) return;
  list.innerHTML = state.files.map((f, i) => `
    <div class="filerow"><b>${esc(f.name)}</b>
      <span class="size">${(f.size / 1048576).toFixed(1)} MB</span>
      <button class="icon-btn" data-action="rm-file" data-idx="${i}">✕</button></div>`).join('');
}

async function doUpload() {
  if (!state.files.length) return toast('Pehle reels choose karo', 'warn');
  const btn = $('#upBtn');
  btn.disabled = true;
  btn.innerHTML = '<div class="spinner"></div> Uploading…';
  $('#uploadStatus').innerHTML = `<div class="notice">${state.files.length} file upload + caption generate ho raha hai…</div>`;
  const fd = new FormData();
  state.files.forEach((f) => fd.append('files', f));
  fd.append('niche', $('#upNiche').value);
  fd.append('language', $('#upLang').value);
  fd.append('topic', $('#upTopic').value);
  fd.append('brief', $('#upBrief').value);
  fd.append('auto_process', $('#upAuto').checked ? 'true' : 'false');
  try {
    const res = await api('/api/upload', { method: 'POST', body: fd });
    const rows = (res.results || []).map((r) => r.ok
      ? `<div class="notice ${r.spec_ok ? 'ok' : 'warn'}">✓ ${esc(r.filename)} · ${r.duration_s || '?'}s${(r.spec_notes || []).length ? ' — ' + esc((r.spec_notes || []).slice(0, 2).join(' | ')) : ''}</div>`
      : `<div class="notice err">✕ ${esc(r.filename)} — ${esc(r.error || 'fail')}</div>`).join('');
    $('#uploadStatus').innerHTML = `<div class="notice ok">${res.uploaded} reel add hue · ${res.skipped} skip</div>${rows}`;
    state.files = [];
    renderFiles();
    toast(`${res.uploaded} reels upload ho gaye`, 'ok');
    await refresh();
    state.tab = 'queue';
    render();
  } catch (err) {
    $('#uploadStatus').innerHTML = `<div class="notice err">${esc(err.message)}</div>`;
    toast(err.message, 'err');
  } finally {
    btn.disabled = false;
    btn.textContent = '⬆ Upload & process';
  }
}

/* ── queue ──────────────────────────────────────────────────────────── */
function viewQueue() {
  const d = state.data;
  if (!d) return `<div class="loading"><div class="spinner"></div> Loading…</div>`;
  let reels = d.reels || [];
  const counts = { all: reels.length };
  reels.forEach((r) => { counts[r.status] = (counts[r.status] || 0) + 1; });
  if (state.filter !== 'all') reels = reels.filter((r) => r.status === state.filter);
  const filters = ['all', 'draft', 'ready', 'scheduled', 'published', 'failed']
    .map((f) => `<button class="btn sm ${state.filter === f ? 'primary' : ''}" data-action="filter" data-filter="${f}">${f} ${counts[f] ? `<span class="dim">${counts[f]}</span>` : ''}</button>`).join('');

  const cards = reels.map(reelCard).join('') || `<div class="empty"><div class="big">📭</div>Is filter me kuch nahi hai.</div>`;

  return `
  <div class="card pad-sm">
    <div class="row">
      ${filters}
      <div class="spacer"></div>
      <button class="btn sm" data-action="generate-all">✨ Generate all</button>
      <button class="btn sm" data-action="schedule-all">⚡ Auto-schedule all</button>
      <a class="btn sm ghost" href="/api/export.csv">⤓ CSV</a>
    </div>
  </div>
  <div class="grid" style="gap:12px">${cards}</div>`;
}

function reelCard(r) {
  const hasVideo = !!r.media_url;
  const thumb = hasVideo
    ? `<div class="thumb" data-action="preview" data-id="${r.id}">
         <video src="${r.media_url}#t=0.15" muted playsinline preload="metadata"></video>
         <span class="dur">${r.duration_s || 0}s</span></div>`
    : `<div class="thumb"><div class="ph">${esc(nicheEmoji(r.niche))}</div><span class="dur">demo</span></div>`;

  const tags = (r.hashtags || []).slice(0, 14).map((t) => `<span class="tag">#${esc(t)}</span>`).join('');
  const cap = r.caption ? esc(r.caption) : '<span class="dim">Caption generate nahi hua — “✨ Generate” dabao.</span>';

  const warns = (r.warnings || []).slice(0, 2).map((w) => `<div class="notice err">⚠ ${esc(w)}</div>`).join('');
  const tips = (r.tips || []).slice(0, 2).map((w) => `<div class="notice warn">💡 ${esc(w)}</div>`).join('');

  const actions = [];
  if (['draft', 'ready', 'failed'].includes(r.status) || !r.caption) {
    actions.push(`<button class="btn sm" data-action="generate" data-id="${r.id}">✨ ${r.caption ? 'Rewrite' : 'Generate'}</button>`);
  }
  if (r.caption) actions.push(`<button class="btn sm" data-action="shuffle" data-id="${r.id}">🔀 Shuffle</button>`);
  if (r.status === 'scheduled') {
    actions.push(`<button class="btn sm" data-action="reschedule" data-id="${r.id}">🕒 Reschedule</button>`);
    actions.push(`<button class="btn sm ghost" data-action="unschedule" data-id="${r.id}">⏸ Unschedule</button>`);
    actions.push(`<button class="btn sm" data-action="publish" data-id="${r.id}">🚀 Publish now</button>`);
  } else if (r.status !== 'published' && r.status !== 'publishing') {
    actions.push(`<button class="btn sm" data-action="schedule" data-id="${r.id}">📅 Schedule</button>`);
  }
  if (r.status === 'published' && r.permalink) {
    actions.push(`<a class="btn sm ghost" href="${esc(r.permalink)}" target="_blank">🔗 Open</a>`);
  }
  if (r.status === 'failed') actions.push(`<button class="btn sm" data-action="reset" data-id="${r.id}">↻ Reset</button>`);
  actions.push(`<button class="btn sm ghost" data-action="edit" data-id="${r.id}">✏️ Edit</button>`);
  actions.push(`<button class="btn sm danger" data-action="delete" data-id="${r.id}">🗑</button>`);

  const breakdown = (r.breakdown || []).map((b) => `
    <div class="bar-row"><span>${esc(b.label.split(' ')[0])}</span>
      <div class="bar-track"><div class="bar-fill" style="width:${(b.score / b.max) * 100}%"></div></div>
      <span>${b.score}/${b.max}</span></div>`).join('');

  const metrics = r.metrics && r.metrics.reach ? `
    <div class="notice ok" style="display:flex;gap:14px;flex-wrap:wrap">
      <span>👁 reach <b>${compact(r.metrics.reach)}</b></span>
      <span>▶ plays <b>${compact(r.metrics.plays)}</b></span>
      <span>❤ <b>${compact(r.metrics.likes)}</b></span>
      <span>💬 <b>${compact(r.metrics.comments)}</b></span>
      <span>🔖 <b>${compact(r.metrics.saves)}</b></span>
      <span>↗ <b>${compact(r.metrics.shares)}</b></span>
      <span class="dim">${r.metrics.simulated ? 'simulated' : 'live API'}</span>
    </div>` : '';

  return `
  <div class="reel-card ${esc(r.status)}">
    <div>${thumb}<div style="margin-top:8px;text-align:center">${ring(r.score)}</div></div>
    <div class="reel-body">
      <div class="reel-top">
        <div style="min-width:0">
          <div class="reel-title">${esc(r.topic || r.filename)}</div>
          <div class="meta">
            <span>${esc(nicheName(r.niche))}</span>
            <span>· ${esc(LANG_LABEL[r.language] || 'default')}</span>
            ${r.duration_s ? `<span>· ${r.duration_s}s</span>` : ''}
            ${r.aspect ? `<span>· ${esc(r.aspect)}</span>` : ''}
            ${r.size_bytes ? `<span>· ${r.size_mb} MB</span>` : ''}
            ${r.scheduled_label ? `<span>· 🗓 ${esc(r.scheduled_label)}</span>` : ''}
          </div>
        </div>
        <div class="reel-side">${badge(r.status, r.status_label)}
          ${r.predicted_reach ? `<span class="dim" style="font-size:11px">~${compact(r.predicted_reach)} reach</span>` : ''}</div>
      </div>
      <div class="caption-box">${cap}</div>
      ${tags ? `<div class="hashtags">${tags}</div>` : ''}
      ${metrics}
      ${warns}${tips}
      ${r.slot_reason ? `<div class="dim" style="font-size:11.5px">⏱ ${esc(r.slot_reason)}</div>` : ''}
      ${r.last_error ? `<div class="notice err">${esc(r.last_error)}</div>` : ''}
      ${breakdown ? `<details><summary class="dim" style="font-size:11.5px;cursor:pointer">Score breakdown ${Math.round(r.score)}/100</summary><div class="bars" style="margin-top:8px">${breakdown}</div></details>` : ''}
      <div class="reel-actions">${actions.join('')}</div>
    </div>
  </div>`;
}

function nicheEmoji(niche) {
  const map = { fitness: '💪', food: '🍲', travel: '🏔️', fashion: '👗', beauty: '💄', business: '📈', finance: '💰', tech: '💻', education: '📚', motivation: '🔥', entertainment: '🎬', music: '🎵', photography: '📸', gaming: '🎮', realestate: '🏠', parenting: '👨‍👩‍👧', devotion: '🕉️', health: '🌿' };
  return map[niche] || '✨';
}

/* ── analytics ──────────────────────────────────────────────────────── */
function viewAnalytics() {
  const a = state.analytics;
  if (!a) return `<div class="loading"><div class="spinner"></div> Analytics load ho raha hai…</div>`;
  const t = a.totals;
  const maxBar = Math.max(1, ...a.timeline.map((d) => Math.max(d.predicted, d.actual)));
  const timeline = a.timeline.map((d) => `
    <div style="display:flex;flex-direction:column;justify-content:flex-end;gap:2px;flex:1;min-width:12px" title="${d.date} · predicted ${fmt(d.predicted)} · actual ${fmt(d.actual)}">
      <div style="height:${(d.predicted / maxBar) * 90}px;background:rgba(131,58,180,.45);border-radius:3px 3px 0 0"></div>
      <div style="height:${(d.actual / maxBar) * 90}px;background:var(--grad);border-radius:3px 3px 0 0"></div>
      <div style="font-size:9px;color:var(--dim);text-align:center;white-space:nowrap">${d.date.slice(5)}</div>
    </div>`).join('') || '<div class="empty">Publish hone ke baad data aayega.</div>';

  const maxHour = Math.max(1, ...a.best_hours.map((h) => h.avg_reach));
  const hours = a.best_hours.map((h) => `
    <div class="bar-row"><span>${String(h.hour).padStart(2, '0')}:00</span>
      <div class="bar-track"><div class="bar-fill" style="width:${(h.avg_reach / maxHour) * 100}%"></div></div>
      <span>${compact(h.avg_reach)}</span></div>`).join('') || '<div class="empty">Reach data nahi hua abhi.</div>';

  const tags = a.top_tags.map((t2) => `<tr><td>#${esc(t2.tag)}</td><td class="num">${t2.count}</td></tr>`).join('')
    || '<tr><td colspan="2" class="dim">Koi hashtag nahi</td></tr>';

  const buckets = Object.entries(a.score_buckets).map(([k, v]) => `
    <div class="bar-row"><span>${esc(k)}</span>
      <div class="bar-track"><div class="bar-fill" style="width:${(v / Math.max(1, ...Object.values(a.score_buckets))) * 100}%"></div></div>
      <span>${v}</span></div>`).join('');

  const top = a.top_reels.map((r) => `
    <tr><td><b>${esc(r.topic || r.filename)}</b><div class="dim" style="font-size:11px">${esc(r.scheduled_label || r.published_iso)}</div></td>
      <td class="num">${compact(r.metrics.reach)}</td>
      <td class="num">${compact(r.metrics.plays)}</td>
      <td class="num">${r.engagement_rate}%</td></tr>`).join('')
    || '<tr><td colspan="4" class="dim">Abhi koi published reel nahi</td></tr>';

  return `
  <div class="grid stats">
    <div class="stat grad"><div class="label">Actual reach</div><div class="value">${compact(t.actual_reach)}</div>
      <div class="foot">${fmt(t.with_metrics)} reels ka data</div></div>
    <div class="stat"><div class="label">Engagement rate</div><div class="value">${t.engagement_rate}%</div>
      <div class="foot">likes+comments+saves+shares / reach</div></div>
    <div class="stat"><div class="label">Avg score</div><div class="value">${t.avg_score}</div>
      <div class="foot">${fmt(t.reels)} reels</div></div>
    <div class="stat"><div class="label">Queued predicted</div><div class="value">${compact(t.predicted_reach_queued)}</div>
      <div class="foot">publish hone se pehle</div></div>
  </div>

  <div class="card">
    <div class="card-head"><h3>Predicted vs actual reach</h3><span class="sub">purple = predicted · gradient = actual</span></div>
    <div style="display:flex;align-items:flex-end;gap:6px;height:120px">${timeline}</div>
  </div>

  <div class="grid two">
    <div class="card"><div class="card-head"><h3>Best hours (aapka data)</h3></div><div class="bars">${hours}</div></div>
    <div class="card"><div class="card-head"><h3>Score distribution</h3></div><div class="bars">${buckets}</div></div>
  </div>

  <div class="grid two">
    <div class="card"><div class="card-head"><h3>Top hashtags</h3><span class="sub">kitni baar use hue</span></div>
      <div class="scroll-x"><table><thead><tr><th>Tag</th><th>Count</th></tr></thead><tbody>${tags}</tbody></table></div></div>
    <div class="card"><div class="card-head"><h3>Top performing reels</h3></div>
      <div class="scroll-x"><table><thead><tr><th>Reel</th><th>Reach</th><th>Plays</th><th>ER</th></tr></thead><tbody>${top}</tbody></table></div></div>
  </div>`;
}

async function loadAnalytics() {
  try {
    state.analytics = await api('/api/analytics');
    if (state.tab === 'analytics') { $('#view').innerHTML = viewAnalytics(); }
  } catch (e) { toast(e.message, 'err'); }
}

/* ── settings ───────────────────────────────────────────────────────── */
function viewSettings() {
  const s = state.data.settings;
  const nicheOpts = (state.data.niches || []).map((n) => `<option value="${n.value}" ${s.niche === n.value ? 'selected' : ''}>${esc(n.emoji + ' ' + n.label)}</option>`).join('');
  return `
  <div class="card">
    <div class="card-head"><h3>Instagram connection</h3><span class="sub">official Graph API — Business account</span></div>
    ${s.ig_username ? `<div class="notice ok" style="margin-bottom:12px">✓ Connected: <b>@${esc(s.ig_username)}</b>
        · id ${esc(s.ig_user_id)}${s.ig_account_type ? ' · ' + esc(s.ig_account_type) : ''}
        · ${compact(s.followers)} followers</div>`
      : `<div class="notice warn" style="margin-bottom:12px">Abhi connect nahi hai — token paste karke
        “Auto-detect” dabao. Tab tak app <b>dry run</b> me simulate karega.</div>`}
    <div class="form-grid">
      <label class="field" style="grid-column:1/-1"><span>Access token ${s.access_token_set ? '<span class="notice ok" style="padding:1px 6px">saved</span>' : ''}</span>
        <input id="setToken" value="${esc(s.access_token)}" placeholder="IGQVJ… (Instagram login) ya EAAJ… (Facebook login)" /></label>
    </div>
    <div class="row" style="margin-top:12px">
      <button class="btn primary" data-action="auto-connect">🔍 Auto-detect account</button>
      <button class="btn" data-action="test-conn">🔌 Test connection</button>
      <button class="btn" data-action="live-check">✅ Live publish checklist</button>
    </div>
    <div id="connResult" style="margin-top:12px"></div>
    <details style="margin-top:14px">
      <summary class="dim" style="cursor:pointer;font-size:12px">Manual fields (advanced)</summary>
      <div class="form-grid" style="margin-top:10px">
        <label class="field"><span>Instagram Business account ID</span>
          <input id="setIgId" value="${esc(s.ig_user_id)}" placeholder="17841400000000000" /></label>
        <label class="field"><span>API version</span><input id="setApiVer" value="${esc(s.api_version)}" /></label>
        <label class="field"><span>Followers (reach estimate)</span>
          <input id="setFollowers" type="number" min="0" value="${esc(s.followers)}" /></label>
        <label class="field"><span>Public media base URL</span>
          <input id="setPublicUrl" value="${esc(s.public_media_base_url)}" placeholder="https://cdn.mysite.com" /></label>
        <label class="field"><span>Publish mode</span>
          <select id="setMode">
            <option value="dry_run" ${s.publish_mode === 'dry_run' ? 'selected' : ''}>Dry run (simulate, safe)</option>
            <option value="live" ${s.publish_mode === 'live' ? 'selected' : ''}>Live (real Instagram publish)</option>
          </select></label>
      </div>
    </details>
  </div>

  <div class="card">
    <div class="card-head"><h3>Content defaults</h3><span class="sub">har reel pe apply hote hain</span></div>
    <div class="form-grid">
      <label class="field"><span>Niche</span><select id="setNiche">${nicheOpts}</select></label>
      <label class="field"><span>Language</span>
        <select id="setLang">
          <option value="hinglish" ${s.language === 'hinglish' ? 'selected' : ''}>Hinglish</option>
          <option value="en" ${s.language === 'en' ? 'selected' : ''}>English</option>
          <option value="hi" ${s.language === 'hi' ? 'selected' : ''}>हिंदी</option>
        </select></label>
      <label class="field"><span>Tone</span>
        <select id="setTone">
          ${['friendly', 'bold', 'professional', 'funny', 'inspirational'].map((t) => `<option value="${t}" ${s.tone === t ? 'selected' : ''}>${t}</option>`).join('')}
        </select></label>
      <label class="field"><span>Brand name / hashtag</span>
        <input id="setBrand" value="${esc(s.brand_name)}" placeholder="MyBrand" /></label>
      <label class="field"><span>CTA (save/share/comment)</span>
        <input id="setCta" value="${esc(s.cta_template)}" /></label>
      <label class="field"><span>Hashtags per reel</span>
        <input id="setTagCount" type="number" min="3" max="30" value="${esc(s.hashtag_count)}" /></label>
      <label class="field"><span>Hashtag strategy</span>
        <select id="setTagStrategy">
          ${['broad', 'balanced', 'niche'].map((v) => `<option value="${v}" ${s.hashtag_strategy === v ? 'selected' : ''}>${v === 'broad' ? 'Broad reach (risky)' : v === 'balanced' ? 'Balanced (recommended)' : 'Niche first (rank fast)'}</option>`).join('')}
        </select></label>
      <label class="field"><span>Emoji level</span>
        <select id="setEmoji">
          ${['none', 'low', 'medium', 'high'].map((v) => `<option value="${v}" ${s.emoji_level === v ? 'selected' : ''}>${v}</option>`).join('')}
        </select></label>
      <label class="field"><span>Location / city</span>
        <input id="setLocation" value="${esc(s.location)}" placeholder="India / Delhi / Mumbai" /></label>
    </div>
    <div class="row" style="margin-top:12px">
      <label class="switch"><input type="checkbox" id="setAutoNiche" ${s.auto_detect_niche ? 'checked' : ''}> Niche auto-detect (topic/brief se)</label>
    </div>
  </div>

  <div class="card">
    <div class="card-head"><h3>Scheduling rules</h3><span class="sub">awesome reach ke liye caps</span></div>
    <div class="form-grid">
      <label class="field"><span>Timezone</span><input id="setTz" value="${esc(s.timezone)}" /></label>
      <label class="field"><span>Posts per day (max)</span><input id="setCap" type="number" min="1" max="10" value="${esc(s.daily_cap)}" /></label>
      <label class="field"><span>Min gap (minutes)</span><input id="setGap" type="number" min="15" value="${esc(s.min_gap_minutes)}" /></label>
      <label class="field"><span>Posting days</span><input id="setDays" value="${esc(s.posting_days)}" placeholder="Mon,Tue,Wed" /></label>
      <label class="field"><span>Avoid hours (comma)</span><input id="setAvoid" value="${esc(s.avoid_hours)}" placeholder="1,2,3" /></label>
    </div>
    <div class="row" style="margin-top:12px">
      <label class="switch"><input type="checkbox" id="setLateNight" ${s.allow_late_night ? 'checked' : ''}> Late-night slots allow (12–6 am low competition)</label>
      <label class="switch"><input type="checkbox" id="setShareFeed" ${s.share_to_feed ? 'checked' : ''}> share_to_feed (Reels feed me bhi)</label>
      <label class="switch"><input type="checkbox" id="setAutoSched" ${s.auto_schedule_on_upload ? 'checked' : ''}> Upload pe auto-schedule</label>
    </div>
  </div>

  <div class="card">
    <div class="card-head"><h3>AI captions (optional)</h3><span class="sub">template engine default hai, LLM se upgrade</span></div>
    <div class="row" style="margin-bottom:12px">
      <label class="switch"><input type="checkbox" id="setLlmOn" ${s.llm_enabled ? 'checked' : ''}> LLM captions use karo</label>
    </div>
    <div class="form-grid">
      <label class="field"><span>Base URL</span><input id="setLlmUrl" value="${esc(s.llm_base_url)}" /></label>
      <label class="field"><span>Model</span><input id="setLlmModel" value="${esc(s.llm_model)}" /></label>
      <label class="field"><span>API key ${s.llm_api_key_set ? '<span class="notice ok" style="padding:1px 6px">saved</span>' : ''}</span>
        <input id="setLlmKey" value="${esc(s.llm_api_key)}" placeholder="sk-…" /></label>
    </div>
  </div>

  <div class="row">
    <button class="btn primary" data-action="save-settings">💾 Save settings</button>
    <div class="spacer"></div>
    <button class="btn" data-action="seed-demo">✨ Demo data</button>
    <button class="btn danger" data-action="clear-demo">Demo clear</button>
    <button class="btn danger" data-action="clear-all">Sab data delete</button>
  </div>`;
}

function bindSettings() { /* inputs are read on save */ }

function collectSettings() {
  return {
    ig_user_id: $('#setIgId').value.trim(),
    access_token: $('#setToken').value.trim(),
    api_version: $('#setApiVer').value.trim(),
    publish_mode: $('#setMode').value,
    followers: Number($('#setFollowers').value || 0),
    public_media_base_url: $('#setPublicUrl').value.trim(),
    niche: $('#setNiche').value,
    language: $('#setLang').value,
    tone: $('#setTone').value,
    brand_name: $('#setBrand').value.trim(),
    cta_template: $('#setCta').value,
    hashtag_count: Number($('#setTagCount').value || 12),
    hashtag_strategy: $('#setTagStrategy').value,
    emoji_level: $('#setEmoji').value,
    location: $('#setLocation').value,
    auto_detect_niche: $('#setAutoNiche').checked,
    timezone: $('#setTz').value.trim(),
    daily_cap: Number($('#setCap').value || 3),
    min_gap_minutes: Number($('#setGap').value || 180),
    posting_days: $('#setDays').value,
    avoid_hours: $('#setAvoid').value,
    allow_late_night: $('#setLateNight').checked,
    share_to_feed: $('#setShareFeed').checked,
    auto_schedule_on_upload: $('#setAutoSched').checked,
    llm_enabled: $('#setLlmOn').checked,
    llm_base_url: $('#setLlmUrl').value.trim(),
    llm_model: $('#setLlmModel').value.trim(),
    llm_api_key: $('#setLlmKey').value.trim(),
  };
}

/* ── guide ──────────────────────────────────────────────────────────── */
function viewGuide() {
  const d = state.data;
  const play = (d.playbook || []).map((p) => `
    <div class="card play-card">
      <h4>${esc(p.title)}</h4><p>${esc(p.detail)}</p>
      <div class="tagline">${(p.tags || []).map((t) => `<span>${esc(t)}</span>`).join('')}</div>
    </div>`).join('');
  const bench = (d.benchmarks || []).map((b) => `
    <tr><td><b>${esc(b.study)}</b><div class="dim" style="font-size:11px">${esc(b.sample)}</div></td>
      <td>${esc(b.finding)}</td></tr>`).join('');
  return `
  <div class="grid three">${play}</div>

  <div class="card">
    <div class="card-head"><h3>Publish kaise hota hai?</h3><span class="sub">3 cheezein chahiye</span></div>
    <ol class="steps">
      <li><b>Access token + IG business account id.</b> App aapke account me login nahi karta — Meta ka official API use karta hai,
        aur token hi wo permission hai jo aap dete ho (60 din tak valid, kabhi bhi revoke kar sakte ho).</li>
      <li><b>Video ka public URL.</b> Posting time aate hi app Meta ko URL bhejta hai → Meta khud video download karke
        <code>container</code> banata hai → status <code>FINISHED</code> hone pe <code>media_publish</code> se reel live ho jaati hai.</li>
      <li><b>Insights.</b> Publish ke baad app <code>/insights</code> se reach, plays, saves, shares wapas laata hai aur Analytics me dikhata hai.</li>
    </ol>
    <div class="notice warn" style="margin-top:12px">Settings me token paste karke <b>“🔍 Auto-detect account”</b> dabao —
      app khud IG business id, username, followers aur 24h quota nikaal lega. Manual id dhoondhne ki zaroorat nahi.</div>
    <div class="notice err" style="margin-top:8px">Is preview sandbox se Meta ke server reachable nahi hain (outbound block).
      Token test aur real publish apne laptop pe <code>./run.sh</code> se ya deployed server pe karo — code wahi rahega.</div>
  </div>

  <div class="card">
    <div class="card-head"><h3>Meta API setup (10 minute)</h3><span class="sub">live publish ke liye</span></div>
    <ol class="steps">
      <li><b>Instagram account ko Business/Creator se Business banao.</b> Settings → Account type → Switch to professional → Business. Creator account se API publish <b>nahi</b> hota.</li>
      <li><b>developers.facebook.com</b> pe app banao → “Other” → “Business” type. Isse Instagram Graph API milta hai.</li>
      <li>App me <b>Instagram</b> product add karo, apna business account connect karo. Product me <code>instagram_business_content_publish</code> permission add karo (app review ke bina sirf apne account pe kaam karega — testing ke liye kaafi hai).</li>
      <li><b>Access token</b> generate karo: Graph API Explorer me apna app select karke permissions do → token copy. Long-lived token 60 din chalta hai, isliye expiry calendar me daal lo.</li>
      <li><b>IG user id</b> lao: <code>GET /me/accounts</code> → page id → <code>GET /{page-id}?fields=instagram_business_account</code>. Jo id mile wahi “Instagram Business account ID” hai.</li>
      <li>Video <b>public URL</b> pe host karo (S3 / Cloudinary / apna domain) ya is app ko public host pe deploy karke <code>PUBLIC_MEDIA_BASE_URL</code> set karo. Meta ke server video khud download karte hain, direct file upload API nahi hai.</li>
      <li>Settings me ID + token daalo, mode <b>Live</b> karo, “Test connection” dabao. Phir 1 reel “Publish now” karke verify karo.</li>
      <li><b>Limit yaad rakho:</b> 24 ghante me 100 API posts (app khud cap lagata hai), container 24h me expire hota hai, reels 9:16 · 5–90s · H.264/AAC · ≤100 MB.</li>
    </ol>
    <div class="notice" style="margin-top:14px">Yeh app Meta ke official API se publish karta hai — ToS safe, account ban ka risk nahi. Koi bhi “unofficial” private-API automation long term me account suspend karwati hai.</div>
  </div>

  <div class="card">
    <div class="card-head"><h3>Timing benchmarks</h3><span class="sub">jinke base pe slots bante hain</span></div>
    <div class="scroll-x"><table><thead><tr><th>Source</th><th>Finding</th></tr></thead><tbody>${bench}</tbody></table></div>
    <div class="notice warn" style="margin-top:12px">Har account ka peak alag hota hai — 2 hafte alag-alag slots test karo, phir Analytics ke “Best hours” se confirm karo.</div>
  </div>`;
}

/* ── actions ────────────────────────────────────────────────────────── */
async function act(action, el) {
  const id = Number(el.dataset.id || 0);
  try {
    if (action === 'goto-upload') { state.tab = 'upload'; render(); return; }
    if (action === 'goto-guide') { state.tab = 'guide'; render(); return; }
    if (action === 'filter') { state.filter = el.dataset.filter; render(); return; }
    if (action === 'rm-file') { state.files.splice(Number(el.dataset.idx), 1); renderFiles(); return; }
    if (action === 'do-upload') { await doUpload(); return; }

    if (action === 'generate' || action === 'shuffle') {
      el.disabled = true; el.innerHTML = '<div class="spinner"></div>';
      const res = await api(`/api/reels/${id}/generate`, { method: 'POST', body: { seed: Math.floor(Math.random() * 1e9) } });
      toast(`Reel #${id} ready · score ${Math.round(res.score)}`, 'ok');
      await refresh(); return;
    }
    if (action === 'generate-all') {
      toast('Bulk generate chalu…', 'ok');
      const res = await api('/api/generate-all', { method: 'POST', body: {} });
      toast(`${res.count} reels generate + schedule ho gaye`, 'ok');
      await refresh(); return;
    }
    if (action === 'schedule' || action === 'reschedule') {
      const res = await api(`/api/reels/${id}/schedule`, { method: 'POST', body: {} });
      toast(`Scheduled: ${res.scheduled_label}`, 'ok');
      await refresh(); return;
    }
    if (action === 'schedule-all') {
      const data = await api('/api/slots?count=50');
      const reels = (state.data.reels || []).filter((r) => ['draft', 'ready', 'failed'].includes(r.status) || !r.scheduled_at);
      let i = 0;
      for (const r of reels) {
        const slot = data.slots[i % Math.max(1, data.slots.length)];
        if (!slot) break;
        await api(`/api/reels/${r.id}/schedule`, { method: 'POST', body: { ts: slot.ts } });
        i++;
      }
      toast(i ? `${i} reels schedule ho gaye` : 'Koi reel pending nahi tha', 'ok');
      await refresh(); return;
    }
    if (action === 'unschedule') {
      await api(`/api/reels/${id}/unschedule`, { method: 'POST' });
      toast('Unscheduled', 'ok'); await refresh(); return;
    }
    if (action === 'publish') {
      el.disabled = true; el.innerHTML = '<div class="spinner"></div>';
      const res = await api(`/api/reels/${id}/publish-now`, { method: 'POST' });
      toast(res.status === 'published' ? 'Publish ho gaya 🎉' : `Status: ${res.status}`, res.status === 'published' ? 'ok' : 'warn');
      await refresh(); return;
    }
    if (action === 'reset') {
      await api(`/api/reels/${id}/reset`, { method: 'POST' });
      toast('Reset ho gaya'); await refresh(); return;
    }
    if (action === 'delete') {
      if (!confirm('Ye reel delete karni hai? (file bhi hat jayegi)')) return;
      await api(`/api/reels/${id}`, { method: 'DELETE' });
      toast('Delete ho gaya'); await refresh(); return;
    }
    if (action === 'edit') { openEdit(id); return; }
    if (action === 'preview') {
      const r = (state.data.reels || []).find((x) => x.id === id);
      if (!r) return;
      if (!r.media_url) return toast('Demo reel — koi video file nahi', 'warn');
      UI.openModal('Preview', `<video src="${r.media_url}" controls autoplay playsinline style="width:100%;border-radius:12px;max-height:60vh;background:#000"></video>`,
        `<button class="btn" onclick="UI.closeModal()">Band karo</button>`);
      return;
    }
    if (action === 'test-url') {
      const url = ($('#edVideoUrl').value || '').trim();
      const out = $('#urlResult');
      out.textContent = 'checking…';
      const r = await api('/api/check-url', { method: 'POST', body: { url } });
      out.textContent = (r.ok ? '✓ ' : '✕ ') + (r.detail || '') + (r.status ? ` (${r.status} ${r.content_type || ''})` : '');
      out.style.color = r.ok ? 'var(--green)' : '#ff8b96';
      return;
    }
    if (action === 'save-settings') {
      await api('/api/settings', { method: 'PUT', body: collectSettings() });
      await refresh();
      toast('Settings save ho gayi', 'ok');
      return;
    }
    if (action === 'auto-connect') {
      const token = ($('#setToken').value || '').trim();
      const box = $('#connResult');
      if (!token || token.startsWith('…')) return toast('Naya access token paste karo', 'warn');
      box.innerHTML = '<div class="loading"><div class="spinner"></div> Token check + account dhoondh rahe hain…</div>';
      try {
        const res = await api('/api/settings/connect', { method: 'POST', body: { access_token: token } });
        const a = res.account;
        box.innerHTML = `<div class="notice ok">✓ @${esc(a.username)} connect ho gaya (id ${esc(a.ig_user_id)}) · ${fmt(a.followers)} followers
          ${res.limit ? ` · 24h quota ${res.limit.usage}/${res.limit.total}` : ''}</div>
          ${a.account_type && /CREATOR/i.test(a.account_type) ? '<div class="notice err">Ye Creator account hai — API publish ke liye Business me switch karo.</div>' : ''}
          ${a.warning ? `<div class="notice warn">${esc(a.warning)}</div>` : ''}`;
        await refresh();
        toast('Account connect ho gaya 🎉', 'ok');
      } catch (e) {
        box.innerHTML = `<div class="notice err">✕ ${esc(e.message)}</div>`;
      }
      return;
    }
    if (action === 'live-check') {
      const box = $('#connResult');
      box.innerHTML = '<div class="loading"><div class="spinner"></div> Checklist ban raha hai…</div>';
      const r = await api('/api/live-check');
      box.innerHTML = `
        <div class="notice ${r.ready ? 'ok' : 'err'}">${r.ready
          ? '✓ Live publish ke liye sab ready hai — mode Live karke publish karo.'
          : `${r.blockers} blocker mila — neeche fix dekho.`}</div>
        <div class="bars" style="margin-top:10px">
          ${r.checks.map((c) => `<div class="notice ${c.ok ? 'ok' : (c.critical ? 'err' : 'warn')}" style="margin-bottom:6px">
            ${c.ok ? '✓' : (c.critical ? '✕' : '!')} <b>${esc(c.label)}</b>
            ${c.detail ? `<div class="dim" style="font-size:11.5px">${esc(c.detail)}</div>` : ''}
            ${!c.ok && c.fix ? `<div style="font-size:11.5px;margin-top:3px">→ ${esc(c.fix)}</div>` : ''}
          </div>`).join('')}
        </div>`;
      return;
    }
    if (action === 'test-conn') {
      const box = $('#connResult');
      box.innerHTML = '<div class="loading"><div class="spinner"></div> Testing…</div>';
      await api('/api/settings', { method: 'PUT', body: collectSettings() });
      try {
        const res = await api('/api/settings/test', { method: 'POST' });
        box.innerHTML = `<div class="notice ok">✓ Connected: @${esc(res.account.username)} · ${fmt(res.account.followers_count)} followers · ${fmt(res.account.media_count)} media${res.limit ? ` · limit ${res.limit.usage}/${res.limit.total}` : ''}</div>`;
        await refresh();
      } catch (e) {
        box.innerHTML = `<div class="notice err">✕ ${esc(e.message)}</div>`;
      }
      return;
    }
    if (action === 'seed-demo') {
      el.disabled = true; el.innerHTML = '<div class="spinner"></div>';
      await api('/api/demo', { method: 'POST' });
      toast('Demo data ready', 'ok'); await refresh(); return;
    }
    if (action === 'clear-demo') {
      if (!confirm('Demo reels delete karein?')) return;
      await api('/api/demo', { method: 'DELETE' }); toast('Demo clear'); await refresh(); return;
    }
    if (action === 'clear-all') {
      if (!confirm('SAB data (reels + files) delete ho jayega. Pakka?')) return;
      await api('/api/all', { method: 'DELETE' }); toast('Sab clear ho gaya'); await refresh(); return;
    }
  } catch (err) {
    toast(err.message, 'err');
  }
}

/* ── edit modal ─────────────────────────────────────────────────────── */
async function openEdit(id) {
  const r = (state.data.reels || []).find((x) => x.id === id);
  if (!r) return;
  state.editingId = id;
  const nicheOpts = (state.data.niches || []).map((n) => `<option value="${n.value}" ${r.niche === n.value ? 'selected' : ''}>${esc(n.emoji + ' ' + n.label)}</option>`).join('');
  const slots = await api('/api/slots?count=5').catch(() => ({ slots: [] }));
  const slotBtns = (slots.slots || []).map((s) => `<div class="slot-pill" data-slot="${s.ts}">${esc(s.label)}<small>${Math.round(s.score)}/100</small></div>`).join('');

  UI.openModal(`Edit reel #${id}`, `
    <div class="form-grid">
      <label class="field"><span>Topic</span><input id="edTopic" value="${esc(r.topic)}" /></label>
      <label class="field"><span>Niche</span><select id="edNiche">${nicheOpts}</select></label>
      <label class="field"><span>Language</span>
        <select id="edLang">
          ${['hinglish', 'en', 'hi'].map((l) => `<option value="${l}" ${r.language === l ? 'selected' : ''}>${LANG_LABEL[l]}</option>`).join('')}
        </select></label>
      <label class="field"><span>Audio name</span><input id="edAudio" value="${esc(r.audio_name)}" placeholder="original audio" /></label>
      <label class="field" style="grid-column:1/-1"><span>Brief</span><textarea id="edBrief">${esc(r.brief)}</textarea></label>
      <label class="field" style="grid-column:1/-1"><span>Caption</span><textarea id="edCaption" style="min-height:150px">${esc(r.caption)}</textarea></label>
      <label class="field" style="grid-column:1/-1"><span>Hashtags</span><input id="edTags" value="${esc((r.hashtags || []).map((t) => '#' + t).join(' '))}" /></label>
      <label class="field" style="grid-column:1/-1"><span>Collaborators (comma-separated usernames)</span><input id="edCollab" value="${esc(r.collaborators)}" /></label>
      <label class="field" style="grid-column:1/-1"><span>Public video URL (live publish ke liye — S3/Cloudinary/CDN)</span>
        <div class="row" style="flex-wrap:nowrap"><input id="edVideoUrl" value="${esc(r.video_url)}" placeholder="https://cdn.example.com/reel.mp4" style="flex:1" />
        <button class="btn sm" data-action="test-url">Test</button></div>
        <span class="dim" style="font-size:11px" id="urlResult">${r.media_url ? 'Local file: ' + esc(r.media_url) + ' (Meta ise reach nahi kar sakta)' : ''}</span></label>
    </div>
    <div class="sep"></div>
    <div><div class="muted" style="font-size:12px;margin-bottom:8px">Best slots (click to set)</div>
      <div class="slot-pick" id="edSlots">${slotBtns || '<span class="dim">Koi slot nahi</span>'}</div></div>`,
    `<button class="btn ghost" onclick="UI.closeModal()">Cancel</button>
     <button class="btn primary" data-modal-action="save">💾 Save & rescore</button>`);
  $('#edSlots')?.addEventListener('click', (e) => {
    const p = e.target.closest('[data-slot]');
    if (p) { $$('#edSlots .slot-pill').forEach((x) => x.classList.remove('primary')); p.classList.add('primary'); state.pendingSlot = Number(p.dataset.slot); }
  });
  $('#modalFoot').dataset.id = id;
}

async function saveEdit() {
  const id = Number($('#modalFoot').dataset.id || state.editingId);
  const patch = {
    topic: $('#edTopic').value,
    niche: $('#edNiche').value,
    language: $('#edLang').value,
    audio_name: $('#edAudio').value,
    brief: $('#edBrief').value,
    caption: $('#edCaption').value,
    collaborators: $('#edCollab').value,
    video_url: $('#edVideoUrl').value.trim(),
  };
  await api(`/api/reels/${id}`, { method: 'PATCH', body: patch });
  if (state.pendingSlot) {
    await api(`/api/reels/${id}/schedule`, { method: 'POST', body: { ts: state.pendingSlot } });
    state.pendingSlot = null;
  }
  UI.closeModal();
  toast('Save ho gaya, score update hua', 'ok');
  await refresh();
}

/* ── UI glue ────────────────────────────────────────────────────────── */
const UI = {
  openModal(title, body, foot) {
    $('#modalTitle').textContent = title;
    $('#modalBody').innerHTML = body;
    $('#modalFoot').innerHTML = foot;
    $('#modal').classList.remove('hidden');
  },
  closeModal() { $('#modal').classList.add('hidden'); state.pendingSlot = null; },
};

window.UI = UI;

document.addEventListener('click', (e) => {
  if (e.target.closest('#menuBtn')) { $('.sidebar').classList.toggle('open'); return; }
  const nav = e.target.closest('.nav-item');
  if (nav) { state.tab = nav.dataset.tab; $('.sidebar').classList.remove('open'); render(); return; }
  const modalBtn = e.target.closest('[data-modal-action]');
  if (modalBtn) {
    if (modalBtn.dataset.modalAction === 'save') saveEdit().catch((err) => toast(err.message, 'err'));
    return;
  }
  const btn = e.target.closest('[data-action]');
  if (!btn) return;
  if (btn.classList.contains('nav-item')) return;
  e.preventDefault();
  act(btn.dataset.action, btn);
});

$('#modal').addEventListener('click', (e) => { if (e.target.id === 'modal') UI.closeModal(); });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') UI.closeModal(); });

// hover to preview a reel thumbnail
document.addEventListener('mouseover', (e) => {
  const v = e.target.closest('.thumb video');
  if (v && v.paused) v.play().catch(() => {});
});
document.addEventListener('mouseout', (e) => {
  const v = e.target.closest('.thumb video');
  if (v) { v.pause(); v.currentTime = 0.15; }
});

boot();
setInterval(async () => {
  try {
    const h = await api('/api/health');
    if (state.data) { state.data.scheduler = h.scheduler; }
    if (state.tab === 'dashboard') {
      const d = await api('/api/bootstrap');
      const changed = JSON.stringify(d.stats) !== JSON.stringify(state.data?.stats);
      state.data = d;
      if (changed) render();
    }
  } catch (err) { /* ignore polling errors */ }
}, 15000);
