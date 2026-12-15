/* ==========================================================================
   Vydra — lógica da interface
   Comunicação: JS → Python via window.pywebview.api.*  |  Python → JS via window.__onEvent
   ========================================================================== */
'use strict';

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

const state = {
  settings: {},
  mode: 'video',
  jobs: new Map(),      // id -> job
  cards: new Map(),     // cardId -> card
  history: [],
  lastClip: '',
  openClipNext: false,
  suggestion: null,     // atalho escolhido abaixo do campo (video | audio | playlist | clip)
  info: {},
};
let cardSeq = 0;

const SB_CATS = {
  sponsor: 'Patrocínio', selfpromo: 'Autopromoção', interaction: 'Pedido de inscrição',
  intro: 'Intro', outro: 'Encerramento', preview: 'Prévia/recap', filler: 'Enrolação', music_offtopic: 'Música fora do tema',
};
const HEIGHT_LABEL = { 2160: '4K', 1440: '1440p', 1080: '1080p', 720: '720p', 480: '480p', 360: '360p', 240: '240p', 144: '144p' };
const AUDIO_KBPS_EST = { flac: 900, wav: 1411 };
// Sites de vídeo conhecidos: usados só para sugerir o link copiado na área de transferência.
const VIDEO_SITE_RE = /(https?:\/\/)?([\w-]+\.)*(youtube\.com|youtu\.be|youtube-nocookie\.com|tiktok\.com|facebook\.com|fb\.watch|instagram\.com|x\.com|twitter\.com|vimeo\.com|twitch\.tv|reddit\.com|redd\.it|dailymotion\.com|dai\.ly|soundcloud\.com|kwai\.com|threads\.net|pinterest\.com|pin\.it|bilibili\.com|rumble\.com|streamable\.com)\/\S+/i;
const URL_RE = /^(https?:\/\/)?([\w-]+\.)+[a-z]{2,}(\/\S*)?$/i;

/* ------------------------------------------------------------------ util */
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

function fmtDur(sec) {
  if (sec == null || isNaN(sec)) return '';
  sec = Math.round(sec);
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}` : `${m}:${String(s).padStart(2, '0')}`;
}
function fmtBytes(b) {
  if (!b && b !== 0) return '';
  const u = ['B', 'KB', 'MB', 'GB', 'TB']; let i = 0;
  while (b >= 1024 && i < u.length - 1) { b /= 1024; i++; }
  return `${b.toLocaleString('pt-BR', { maximumFractionDigits: b < 10 && i > 1 ? 1 : 0 })} ${u[i]}`;
}
const fmtSpeed = b => b ? `${fmtBytes(b)}/s` : '';
function fmtEta(s) {
  if (s == null) return '';
  if (s < 60) return `${Math.round(s)} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`;
  return `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`;
}
function fmtViews(n) {
  if (n == null) return '';
  const f = (v, u) => `${v.toLocaleString('pt-BR', { maximumFractionDigits: 1 })} ${u}`;
  if (n >= 1e9) return f(n / 1e9, 'bi de visualizações');
  if (n >= 1e6) return f(n / 1e6, 'mi de visualizações');
  if (n >= 1e3) return f(n / 1e3, 'mil visualizações');
  return `${n} visualizações`;
}
function fmtDate(d) {
  if (!d || d.length !== 8) return '';
  const dt = new Date(+d.slice(0, 4), +d.slice(4, 6) - 1, +d.slice(6, 8));
  return dt.toLocaleDateString('pt-BR', { day: 'numeric', month: 'short', year: 'numeric' });
}
function parseTime(s) {
  s = String(s || '').trim();
  if (!s) return null;
  if (!/^\d+(:\d{1,2}){0,2}(\.\d+)?$/.test(s)) return NaN;
  return s.split(':').reduce((acc, p) => acc * 60 + parseFloat(p), 0);
}
const plural = (n, a, b) => `${n.toLocaleString('pt-BR')} ${n === 1 ? a : b}`;

async function call(method, ...args) {
  const r = await window.pywebview.api[method](...args);
  if (r && r.ok === false) throw new Error(r.error || 'Erro');
  return r && 'data' in r ? r.data : r;
}

function toast(msg, kind = '') {
  const el = document.createElement('div');
  el.className = `toast ${kind}`;
  el.innerHTML = (kind === 'ok' ? icon('check') : kind === 'err' ? icon('alert') : '') + `<span>${esc(msg)}</span>`;
  $('#toasts').appendChild(el);
  setTimeout(() => { el.classList.add('out'); setTimeout(() => el.remove(), 300); }, 3200);
}

/* ------------------------------------------------------------------ tema */
function applyTheme() {
  const t = state.settings.theme || 'system';
  const dark = t === 'dark' || (t === 'system' && matchMedia('(prefers-color-scheme: dark)').matches);
  document.body.dataset.theme = dark ? 'dark' : 'light';
  $$('#themeSeg button').forEach(b => b.classList.toggle('active', b.dataset.themeOpt === t));
}
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', applyTheme);

/* ------------------------------------------------------------------ composer */
const input = $('#input');

function autoresize() {
  input.style.height = 'auto';
  input.style.height = Math.min(input.scrollHeight, 180) + 'px';
  $('#sendBtn').disabled = !input.value.trim();
}
input.addEventListener('input', autoresize);
input.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit(); }
});
input.addEventListener('paste', () => {
  const wasEmpty = !input.value.trim();
  setTimeout(() => {
    autoresize();
    const v = input.value.trim();
    // Colou um link único num campo vazio → analisa direto (o usuário só precisa colar).
    if (wasEmpty && v && !/\s/.test(v) && URL_RE.test(v)) submit();
  }, 0);
});
$('#composer').addEventListener('submit', e => { e.preventDefault(); submit(); });

function setMode(m) {
  state.mode = m;
  $$('#modeSeg button').forEach(b => b.classList.toggle('active', b.dataset.mode === m));
}
$$('#modeSeg button').forEach(b => b.addEventListener('click', () => {
  setMode(b.dataset.mode);
  // "Vídeo em MP4" / "Só o áudio em MP3" deixam de valer se o modo mudar
  const sg = state.suggestion;
  if ((sg === 'video' || sg === 'audio') && sg !== b.dataset.mode) selectSuggestion(null);
}));

/* Atalhos abaixo do campo: o escolhido fica destacado até o envio; clicar de novo desmarca. */
const SUGGEST_PLACEHOLDER = {
  video: 'Cole aqui o link do vídeo…',
  audio: 'Cole o link para extrair o áudio…',
  playlist: 'Cole o link da playlist…',
  clip: 'Cole o link do vídeo que você quer cortar…',
};
function markSuggestion(s) {
  state.suggestion = s;
  $$('#suggestions button').forEach(b => {
    const on = b.dataset.suggest === s;
    b.classList.toggle('active', on);
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
}
function selectSuggestion(s) {
  markSuggestion(s);
  state.openClipNext = s === 'clip';
  input.placeholder = SUGGEST_PLACEHOLDER[s] || SUGGEST_PLACEHOLDER.video;
}
$$('#suggestions button').forEach(b => b.addEventListener('click', () => {
  const s = b.dataset.suggest;
  if (state.suggestion === s) selectSuggestion(null);
  else {
    if (s === 'video' || s === 'audio') setMode(s);
    selectSuggestion(s);
  }
  input.focus();
}));

function submit() {
  const raw = input.value.trim();
  if (!raw) return;
  const links = raw.split(/\s+/).filter(Boolean);
  input.value = '';
  input.placeholder = 'Cole outro link…';
  markSuggestion(null);  // o corte pedido (openClipNext) continua valendo para este envio
  autoresize();
  hideClipChip();
  links.forEach(l => analyzeLink(l));
}

/* ------------------------------------------------------------------ área de transferência */
async function checkClipboard() {
  if (!state.settings.watch_clipboard || !window.pywebview) return;
  try {
    const txt = (await call('read_clipboard') || '').trim();
    const m = txt.match(VIDEO_SITE_RE);
    if (!m || txt.length > 500) return;
    const url = m[0];
    if (url === state.lastClip || input.value.trim()) return;
    state.lastClip = url;
    $('#clipText').textContent = `Colar link copiado: ${url.replace(/^https?:\/\/(www\.)?/, '')}`;
    $('#clipChip').classList.remove('hidden');
    $('#clipChip').onclick = () => { hideClipChip(); analyzeLink(url); };
  } catch { /* sem acesso à área de transferência */ }
}
function hideClipChip() { $('#clipChip').classList.add('hidden'); }
window.addEventListener('focus', checkClipboard);

/* ------------------------------------------------------------------ feed */
function leaveEmpty() { $('#main').classList.remove('is-empty'); }
function scrollToBottom() { const s = $('#scroll'); requestAnimationFrame(() => s.scrollTop = s.scrollHeight); }

function addUserMsg(text) {
  const el = document.createElement('div');
  el.className = 'msg-user';
  el.innerHTML = `<div class="bubble">${icon('link')}<span>${esc(text)}</span></div>`;
  $('#feed').appendChild(el);
}
function addBotMsg(html = '') {
  const el = document.createElement('div');
  el.className = 'msg-bot';
  el.innerHTML = `<div class="avatar">${icon('sparkle')}</div><div class="content">${html}</div>`;
  $('#feed').appendChild(el);
  return el.querySelector('.content');
}

async function analyzeLink(url, opts = {}) {
  leaveEmpty();
  if (!opts.silentUser) addUserMsg(url);
  const box = addBotMsg(`<div class="thinking"><span class="dots"><i></i><i></i><i></i></span><span class="shimmer">Analisando o link…</span></div>`);
  scrollToBottom();
  try {
    const data = await call('analyze', url);
    box.innerHTML = '';
    if (data.kind === 'playlist') renderPlaylistCard(box, data);
    else renderVideoCard(box, data);
  } catch (e) {
    box.innerHTML = `<div class="err-box">${icon('alert')}<span>${esc(e.message || e)}</span></div>`;
  }
  scrollToBottom();
}

/* ------------------------------------------------------------------ opções */
function defaultOpts() {
  const s = state.settings;
  return {
    mode: state.mode || s.default_mode || 'video',
    quality: s.default_video_quality || 'best',
    container: s.default_container || 'mp4',
    video_only: false,
    audio_format: s.default_audio_format || 'mp3',
    audio_quality: s.default_audio_quality || '320',
    subtitles: !!s.subtitles,
    subtitle_langs: s.subtitle_langs || 'pt,en',
    subtitle_auto: s.subtitle_auto !== false,
    subtitle_mode: s.subtitle_mode || 'embed',
    embed_thumbnail: s.embed_thumbnail !== false,
    embed_metadata: s.embed_metadata !== false,
    embed_chapters: s.embed_chapters !== false,
    sponsorblock: s.sponsorblock || 'off',
    sponsorblock_categories: [...(s.sponsorblock_categories || ['sponsor'])],
    clip_start: '', clip_end: '',
    number_playlist: true,
  };
}

function extrasCount(o) {
  let n = 0;
  if (o.clip_start || o.clip_end) n++;
  if (o.subtitles && o.mode === 'video') n++;
  if (o.sponsorblock !== 'off') n++;
  return n;
}

function optsHTML(card) {
  const o = card.opts, d = card.data, isPl = card.kind === 'playlist';
  const pill = (attr, val, label, cur, extra = '') =>
    `<button class="pill ${String(cur) === String(val) ? 'active' : ''}" data-set="${attr}" data-val="${esc(val)}">${label}${extra}</button>`;

  let rows = `<div class="opt-row"><span class="opt-label">Tipo</span>
    <div class="seg">
      <button data-set="mode" data-val="video" class="${o.mode === 'video' ? 'active' : ''}">${icon('video')}Vídeo</button>
      <button data-set="mode" data-val="audio" class="${o.mode === 'audio' ? 'active' : ''}">${icon('music')}Áudio</button>
    </div></div>`;

  if (o.mode === 'video') {
    const heights = isPl ? ['2160', '1440', '1080', '720', '480', '360'] : (d.heights || []);
    const best = pill('quality', 'best', 'Melhor', o.quality, !isPl && d.heights?.[0] ? ` <small>${HEIGHT_LABEL[d.heights[0]] || d.heights[0] + 'p'}</small>` : '');
    const qs = heights.map(h => pill('quality', h, HEIGHT_LABEL[h] || `${h}p`, o.quality,
      !isPl && d.sizes?.[h] ? ` <small>${fmtBytes(d.sizes[h])}</small>` : '')).join('');
    rows += `<div class="opt-row"><span class="opt-label">Qualidade</span><div class="pills">${best}${qs}</div></div>`;
    rows += `<div class="opt-row"><span class="opt-label">Formato</span><div class="pills">
      ${pill('container', 'mp4', 'MP4', o.container)}${pill('container', 'mkv', 'MKV', o.container)}</div>
      <label class="check"><input type="checkbox" data-check="video_only" ${o.video_only ? 'checked' : ''}> Sem áudio</label></div>`;
  } else {
    rows += `<div class="opt-row"><span class="opt-label">Formato</span><div class="pills">
      ${['mp3', 'm4a', 'opus', 'flac', 'wav'].map(f => pill('audio_format', f, f.toUpperCase(), o.audio_format)).join('')}</div></div>`;
    if (['mp3', 'm4a', 'opus'].includes(o.audio_format)) {
      rows += `<div class="opt-row"><span class="opt-label">Qualidade</span><div class="pills">
        ${['320', '256', '192', '128'].map(q => pill('audio_quality', q, `${q} kbps`, o.audio_quality)).join('')}</div></div>`;
    } else {
      rows += `<div class="opt-row"><span class="opt-label">Qualidade</span><span class="muted small">Sem perdas: converte o melhor áudio disponível.</span></div>`;
    }
  }

  const n = extrasCount(o);
  const durHint = !isPl && d.duration ? `<span class="muted small">duração ${fmtDur(d.duration)}</span>` : '';
  const subsHint = !isPl && d.subtitle_langs?.length
    ? `<span class="muted small">Disponíveis: ${esc(d.subtitle_langs.slice(0, 12).join(', '))}${d.subtitle_langs.length > 12 ? '…' : ''}${d.auto_subtitles ? ' + automáticas' : ''}</span>`
    : (!isPl ? `<span class="muted small">${d.auto_subtitles ? 'Só há legendas automáticas.' : 'Este vídeo não tem legendas.'}</span>` : '');
  const sbCats = Object.entries(SB_CATS).map(([k, v]) =>
    `<button class="pill ${o.sponsorblock_categories.includes(k) ? 'active' : ''}" data-toggle-cat="${k}">${v}</button>`).join('');

  rows += `
    <div><button class="more-toggle ${card.moreOpen ? 'open' : ''}" data-more>${icon('sliders')}Mais opções${n ? ` <span class="badge">${n}</span>` : ''}${icon('chevronDown')}</button></div>
    <div class="more ${card.moreOpen ? 'open' : ''}">
      <div class="grp">
        <h4>Cortar trecho</h4>
        <div class="inline">De <input class="time-in" data-text="clip_start" placeholder="0:00" value="${esc(o.clip_start)}">
          até <input class="time-in" data-text="clip_end" placeholder="fim" value="${esc(o.clip_end)}"> ${durHint}</div>
      </div>
      ${o.mode === 'video' ? `<div class="grp">
        <h4>Legendas</h4>
        <label class="check"><input type="checkbox" data-check="subtitles" ${o.subtitles ? 'checked' : ''}> Baixar legendas</label>
        ${o.subtitles ? `<div class="inline">Idiomas <input class="text-in" data-text="subtitle_langs" value="${esc(o.subtitle_langs)}" placeholder="pt,en">
          <select class="select" data-select="subtitle_mode">
            <option value="embed" ${o.subtitle_mode === 'embed' ? 'selected' : ''}>Embutir no vídeo</option>
            <option value="file" ${o.subtitle_mode === 'file' ? 'selected' : ''}>Arquivo .srt</option></select>
          <label class="check"><input type="checkbox" data-check="subtitle_auto" ${o.subtitle_auto ? 'checked' : ''}> Incluir automáticas</label></div>` : ''}
        ${subsHint}
      </div>` : ''}
      <div class="grp ${d.is_youtube === false ? 'hidden' : ''}">
        <h4>SponsorBlock</h4>
        <div class="inline"><select class="select" data-select="sponsorblock">
          <option value="off" ${o.sponsorblock === 'off' ? 'selected' : ''}>Desligado</option>
          <option value="remove" ${o.sponsorblock === 'remove' ? 'selected' : ''}>Remover segmentos</option>
          <option value="mark" ${o.sponsorblock === 'mark' ? 'selected' : ''}>Marcar como capítulos</option></select></div>
        ${o.sponsorblock !== 'off' ? `<div class="pills">${sbCats}</div>` : ''}
      </div>
      <div class="grp">
        <h4>Metadados</h4>
        <label class="check"><input type="checkbox" data-check="embed_thumbnail" ${o.embed_thumbnail ? 'checked' : ''} ${o.mode === 'audio' && o.audio_format === 'wav' ? 'disabled' : ''}> Incorporar capa${o.mode === 'audio' && o.audio_format === 'wav' ? ' (WAV não suporta)' : ''}</label>
        <label class="check"><input type="checkbox" data-check="embed_metadata" ${o.embed_metadata ? 'checked' : ''}> Título, artista e data</label>
        <label class="check"><input type="checkbox" data-check="embed_chapters" ${o.embed_chapters ? 'checked' : ''}> Capítulos</label>
        ${isPl ? `<label class="check"><input type="checkbox" data-check="number_playlist" ${o.number_playlist ? 'checked' : ''}> Numerar arquivos na ordem da playlist</label>` : ''}
      </div>
    </div>`;
  return rows;
}

function estimate(card) {
  const o = card.opts, d = card.data;
  if (card.kind === 'playlist') {
    const sel = selectedEntries(card);
    const dur = sel.reduce((a, e) => a + (e.duration || 0), 0);
    return `${plural(sel.length, 'vídeo selecionado', 'vídeos selecionados')}${dur ? ` · ${fmtDur(dur)}` : ''}`;
  }
  let size = null;
  if (o.mode === 'video') {
    const h = o.quality === 'best' ? d.heights?.[0] : (d.heights || []).find(x => +x <= +o.quality);
    size = d.sizes?.[h];
    if (size && o.video_only && d.audio_size) size -= d.audio_size;
  } else if (d.duration) {
    const kbps = AUDIO_KBPS_EST[o.audio_format] || +o.audio_quality || 192;
    size = d.duration * kbps * 1000 / 8;
  }
  const a = parseTime(o.clip_start) || 0, b = parseTime(o.clip_end);
  if (size && d.duration && (o.clip_start || o.clip_end) && !isNaN(a) && !isNaN(b ?? 0)) {
    const len = Math.max(0, (b ?? d.duration) - a);
    size = size * len / d.duration;
  }
  return size ? `Tamanho estimado ≈ ${fmtBytes(size)}` : '';
}

function bindOpts(card) {
  const root = card.el.querySelector('.opts');
  root.innerHTML = optsHTML(card);
  const rerender = () => { bindOpts(card); updateEstimate(card); };

  root.querySelectorAll('[data-set]').forEach(b => b.addEventListener('click', () => {
    card.opts[b.dataset.set] = b.dataset.val;
    rerender();
  }));
  root.querySelectorAll('[data-check]').forEach(c => c.addEventListener('change', () => {
    card.opts[c.dataset.check] = c.checked;
    rerender();
  }));
  root.querySelectorAll('[data-select]').forEach(s => s.addEventListener('change', () => {
    card.opts[s.dataset.select] = s.value;
    rerender();
  }));
  root.querySelectorAll('[data-text]').forEach(t => t.addEventListener('input', () => {
    card.opts[t.dataset.text] = t.value.trim();
    if (t.classList.contains('time-in')) t.classList.toggle('bad', Number.isNaN(parseTime(t.value)));
    updateEstimate(card);
    const more = root.querySelector('[data-more]');
    const n = extrasCount(card.opts);
    let badge = more.querySelector('.badge');
    if (n && !badge) {
      more.lastElementChild.insertAdjacentHTML('beforebegin', ' <span class="badge"></span>');
      badge = more.querySelector('.badge');
    }
    if (badge) { if (n) badge.textContent = n; else badge.remove(); }
  }));
  root.querySelectorAll('[data-toggle-cat]').forEach(b => b.addEventListener('click', () => {
    const k = b.dataset.toggleCat, list = card.opts.sponsorblock_categories;
    const i = list.indexOf(k);
    if (i >= 0) { if (list.length > 1) list.splice(i, 1); } else list.push(k);
    rerender();
  }));
  root.querySelector('[data-more]').addEventListener('click', () => {
    card.moreOpen = !card.moreOpen;
    rerender();
  });
}

function updateEstimate(card) {
  const est = card.el.querySelector('.est');
  if (est) est.textContent = estimate(card);
  const btn = card.el.querySelector('[data-download]');
  if (btn && card.kind === 'playlist') {
    const n = selectedEntries(card).length;
    btn.disabled = !n;
    btn.querySelector('span').textContent = n ? `Baixar ${plural(n, 'vídeo', 'vídeos')}` : 'Selecione vídeos';
  }
}

function validateOpts(o, duration) {
  const a = parseTime(o.clip_start), b = parseTime(o.clip_end);
  if (Number.isNaN(a) || Number.isNaN(b)) return 'Tempo do trecho inválido. Use mm:ss ou hh:mm:ss.';
  if (a != null && b != null && b <= a) return 'O fim do trecho precisa ser depois do início.';
  if (duration && a != null && a >= duration) return 'O início do trecho passa da duração do vídeo.';
  return null;
}

function newCard(kind, data, box) {
  const card = {
    id: ++cardSeq, kind, data, opts: defaultOpts(), jobIds: [], moreOpen: false,
    selected: new Set(), filter: '', el: null,
  };
  if (state.openClipNext && kind === 'video') { card.moreOpen = true; state.openClipNext = false; }
  if (data.is_youtube === false) card.opts.sponsorblock = 'off'; // SponsorBlock só existe para o YouTube
  // Qualidade padrão indisponível → usa a melhor que existir abaixo dela.
  if (kind === 'video' && card.opts.quality !== 'best' && data.heights?.length && !data.heights.includes(card.opts.quality)) {
    card.opts.quality = data.heights.find(h => +h <= +card.opts.quality) || 'best';
  }
  state.cards.set(card.id, card);
  return card;
}

/* ------------------------------------------------------------------ card de vídeo */
function renderVideoCard(box, d) {
  const card = newCard('video', d, box);
  const sub = [d.channel && `<b>${esc(d.channel)}</b>`, fmtViews(d.view_count), fmtDate(d.upload_date)].filter(Boolean).join(' · ');
  const tags = [
    d.is_youtube === false && d.site ? `<span class="tag">${icon('link').replace('class="ico"', 'class="ico" style="width:12px;height:12px"')}${esc(d.site)}</span>` : '',
    d.duration ? `<span class="tag">${fmtDur(d.duration)}</span>` : '',
    d.has_chapters ? '<span class="tag">Capítulos</span>' : '',
    d.subtitle_langs?.length ? '<span class="tag">Legendas</span>' : '',
    d.heights?.[0] ? `<span class="tag">até ${HEIGHT_LABEL[d.heights[0]] || d.heights[0] + 'p'}</span>` : '',
  ].join('');

  box.innerHTML = `
    <p class="msg-text">Encontrei este vídeo. Escolha o formato e clique em <strong>Baixar</strong>.</p>
    <div class="card" data-card="${card.id}">
      <div class="card-top">
        <div class="thumb">${d.thumbnail ? `<img src="${esc(d.thumbnail)}" alt="" loading="lazy">` : ''}
          ${d.is_live ? '<span class="live">AO VIVO</span>' : ''}${d.duration ? `<span class="dur">${fmtDur(d.duration)}</span>` : ''}</div>
        <div class="meta">
          <h3 title="${esc(d.title)}">${esc(d.title)}</h3>
          <div class="sub">${sub}</div>
          <div class="tags">${tags}</div>
        </div>
      </div>
      ${d.playlist_url ? `<div class="note">${icon('list')}<span>Este vídeo faz parte de uma playlist.</span><button data-open-pl>Ver playlist</button></div>` : ''}
      ${d.is_live ? `<div class="note">${icon('alert')}<span>Transmissão ao vivo: o download grava a partir de agora até você cancelar ou a live acabar.</span></div>` : ''}
      <div class="opts"></div>
      <div class="card-actions">
        <span class="est"></span>
        <button class="primary-btn" data-download>${icon('download')}<span>Baixar</span></button>
      </div>
      <div class="jobs hidden"></div>
    </div>`;
  card.el = box.querySelector('.card');
  bindOpts(card);
  updateEstimate(card);

  card.el.querySelector('[data-open-pl]')?.addEventListener('click', () => analyzeLink(d.playlist_url));
  card.el.querySelector('[data-download]').addEventListener('click', () => startDownload(card, [{
    url: d.url, id: d.id, title: d.title, thumbnail: d.thumbnail, channel: d.channel, duration: d.duration,
  }]));
}

/* ------------------------------------------------------------------ card de playlist */
function selectedEntries(card) {
  return card.data.entries.filter(e => card.selected.has(e.index) && !e.unavailable);
}

function renderPlaylistCard(box, d) {
  const card = newCard('playlist', d, box);
  d.entries.forEach(e => { if (!e.unavailable) card.selected.add(e.index); });
  const total = d.entries.reduce((a, e) => a + (e.duration || 0), 0);
  const unavailable = d.entries.filter(e => e.unavailable).length;

  box.innerHTML = `
    <p class="msg-text">Encontrei uma playlist com <strong>${plural(d.count, 'vídeo', 'vídeos')}</strong>.
      ${unavailable ? `${plural(unavailable, 'vídeo está indisponível', 'vídeos estão indisponíveis')} (privados ou removidos). ` : ''}Escolha quais baixar.</p>
    <div class="card" data-card="${card.id}">
      <div class="card-top">
        <div class="thumb">${d.thumbnail ? `<img src="${esc(d.thumbnail)}" alt="" loading="lazy">` : ''}
          <span class="dur">${icon('list').replace('class="ico"', 'class="ico" style="width:12px;height:12px;vertical-align:-2px"')} ${d.count}</span></div>
        <div class="meta">
          <h3 title="${esc(d.title)}">${esc(d.title)}</h3>
          <div class="sub">${[d.channel && `<b>${esc(d.channel)}</b>`, plural(d.count, 'vídeo', 'vídeos'), total ? fmtDur(total) : ''].filter(Boolean).join(' · ')}</div>
        </div>
      </div>
      <div class="pl-tools">
        <label class="row-check"><input type="checkbox" data-all> <span data-count></span></label>
        <input class="pl-filter" placeholder="Filtrar por título…" data-filter>
      </div>
      <div class="pl-list" data-list></div>
      <div class="opts"></div>
      <div class="card-actions">
        <span class="est"></span>
        <button class="primary-btn" data-download>${icon('download')}<span>Baixar</span></button>
      </div>
      <div class="jobs hidden"></div>
    </div>`;
  card.el = box.querySelector('.card');

  const list = card.el.querySelector('[data-list]');
  const renderList = () => {
    const f = card.filter.toLowerCase();
    list.innerHTML = d.entries.filter(e => !f || (e.title || '').toLowerCase().includes(f)).map(e => `
      <div class="pl-item ${e.unavailable ? 'off' : ''}" data-idx="${e.index}">
        <label class="row-check"><input type="checkbox" ${card.selected.has(e.index) ? 'checked' : ''} ${e.unavailable ? 'disabled' : ''}></label>
        <span class="idx">${e.index}</span>
        ${e.thumbnail && !e.unavailable ? `<img src="${esc(e.thumbnail)}" alt="" loading="lazy">` : '<img alt="">'}
        <span class="t">${esc(e.title)}${e.channel && e.channel !== d.channel ? `<small>${esc(e.channel)}</small>` : ''}</span>
        <span class="d">${fmtDur(e.duration)}</span>
      </div>`).join('');
    syncAll();
  };
  const syncAll = () => {
    const avail = d.entries.filter(e => !e.unavailable);
    const n = selectedEntries(card).length;
    const all = card.el.querySelector('[data-all]');
    all.checked = n === avail.length && n > 0;
    all.indeterminate = n > 0 && n < avail.length;
    card.el.querySelector('[data-count]').textContent = n === avail.length ? 'Todos selecionados' : `${n} de ${avail.length} selecionados`;
    updateEstimate(card);
  };
  list.addEventListener('click', e => {
    const row = e.target.closest('.pl-item');
    if (!row || row.classList.contains('off')) return;
    const idx = +row.dataset.idx;
    if (card.selected.has(idx)) card.selected.delete(idx); else card.selected.add(idx);
    row.querySelector('input').checked = card.selected.has(idx);
    if (e.target.tagName === 'INPUT') e.target.checked = card.selected.has(idx);
    syncAll();
  });
  card.el.querySelector('[data-all]').addEventListener('change', e => {
    const visible = new Set($$('.pl-item', list).map(r => +r.dataset.idx));
    d.entries.forEach(x => {
      if (x.unavailable || !visible.has(x.index)) return;
      if (e.target.checked) card.selected.add(x.index); else card.selected.delete(x.index);
    });
    renderList();
  });
  card.el.querySelector('[data-filter]').addEventListener('input', e => { card.filter = e.target.value; renderList(); });

  bindOpts(card);
  renderList();

  card.el.querySelector('[data-download]').addEventListener('click', () => {
    const items = selectedEntries(card).map(e => ({
      url: e.url, id: e.id, title: e.title, thumbnail: e.thumbnail, channel: e.channel || d.channel,
      duration: e.duration, playlist_title: d.title, playlist_index: e.index, playlist_count: d.count,
    }));
    startDownload(card, items);
  });
}

/* ------------------------------------------------------------------ download */
async function startDownload(card, items) {
  if (!items.length) return;
  const err = validateOpts(card.opts, card.kind === 'video' ? card.data.duration : null);
  if (err) { toast(err, 'err'); return; }
  const btn = card.el.querySelector('[data-download]');
  btn.disabled = true;
  try {
    const ids = await call('enqueue', items, card.opts);
    card.jobIds.push(...ids);
    card.el.querySelector('.opts').classList.add('hidden');
    card.el.querySelector('.card-actions').classList.add('hidden');
    card.el.querySelector('.pl-tools')?.classList.add('hidden');
    card.el.querySelector('[data-list]')?.classList.add('hidden');
    renderCardJobs(card);
  } catch (e) {
    toast(e.message || String(e), 'err');
  } finally {
    btn.disabled = false;
  }
}

function renderCardJobs(card) {
  const box = card.el.querySelector('.jobs');
  box.classList.remove('hidden');
  const many = card.jobIds.length > 1;
  box.innerHTML = `
    ${many ? `<div class="agg"><span data-agg-text></span><div class="bar"><i data-agg-bar></i></div></div>` : ''}
    <div class="${many ? 'pl-list' : ''}" data-joblist>${card.jobIds.map(id => state.jobs.get(id)).filter(Boolean).map(j => jobHTML(j, !many)).join('')}</div>
    <div class="card-actions">
      <button class="ghost-btn small" data-again>${icon('retry')}Baixar em outro formato</button>
      <span class="spacer"></span>
      <button class="ghost-btn small" data-folder>${icon('folder')}Abrir pasta</button>
    </div>`;
  box.querySelector('[data-again]').addEventListener('click', () => {
    card.el.querySelector('.opts').classList.remove('hidden');
    card.el.querySelector('.card-actions').classList.remove('hidden');
    card.el.querySelector('.pl-tools')?.classList.remove('hidden');
    card.el.querySelector('[data-list]')?.classList.remove('hidden');
    card.el.querySelector('.opts').scrollIntoView({ behavior: 'smooth', block: 'center' });
  });
  box.querySelector('[data-folder]').addEventListener('click', () => call('open_download_dir'));
  hydrateIcons(box);
  updateCardAgg(card);
}

function updateCardAgg(card) {
  if (card.jobIds.length < 2 || !card.el) return;
  const jobs = card.jobIds.map(id => state.jobs.get(id)).filter(Boolean);
  const done = jobs.filter(j => j.status === 'done' || j.status === 'skipped').length;
  const failed = jobs.filter(j => j.status === 'error').length;
  const pct = jobs.reduce((a, j) => a + (j.status === 'done' || j.status === 'skipped' ? 100 : (j.progress || 0)), 0) / (jobs.length || 1);
  const t = card.el.querySelector('[data-agg-text]');
  if (t) t.textContent = `${done} de ${jobs.length} concluídos${failed ? ` · ${failed} com erro` : ''}`;
  const b = card.el.querySelector('[data-agg-bar]');
  if (b) b.style.width = `${pct.toFixed(1)}%`;
}

const STATUS_TXT = { queued: 'Na fila', starting: 'Preparando…', paused: 'Pausado', canceled: 'Cancelado', error: 'Erro', done: 'Concluído', skipped: 'Já baixado' };

function jobHTML(j, single) {
  const pct = j.progress == null ? null : Math.max(0, Math.min(100, j.progress));
  const active = ['downloading', 'starting', 'processing'].includes(j.status);
  const indet = j.status === 'processing' || j.status === 'starting' || (j.status === 'downloading' && pct == null);
  const parts = [];
  if (j.status === 'downloading') {
    if (pct != null) parts.push(`${pct.toFixed(1)}%`);
    if (j.total) parts.push(`${fmtBytes(j.downloaded)} de ${fmtBytes(j.total)}`);
    else if (j.downloaded) parts.push(fmtBytes(j.downloaded));
    if (j.speed) parts.push(fmtSpeed(j.speed));
    if (j.eta != null) parts.push(`faltam ${fmtEta(j.eta)}`);
  } else if (j.status === 'done') {
    if (j.filesize) parts.push(fmtBytes(j.filesize));
    if (j.summary) parts.push(esc(j.summary));
  } else if (j.status === 'queued' || j.status === 'paused') {
    if (j.summary) parts.push(esc(j.summary));
  }
  const stage = j.stage || STATUS_TXT[j.status] || j.status;
  let acts = '';
  const b = (act, ic, title, cls = '') => `<button class="icon-btn ${cls}" data-act="${act}" data-id="${j.id}" title="${title}">${icon(ic)}</button>`;
  if (j.status === 'downloading' || j.status === 'starting') acts = b('pause', 'pause', 'Pausar') + b('cancel', 'x', 'Cancelar', 'danger');
  else if (j.status === 'processing') acts = b('cancel', 'x', 'Cancelar', 'danger');
  else if (j.status === 'queued') acts = b('cancel', 'x', 'Cancelar', 'danger');
  else if (j.status === 'paused') acts = b('resume', 'play', 'Continuar') + b('cancel', 'x', 'Cancelar', 'danger');
  else if (j.status === 'error' || j.status === 'canceled') acts = b('resume', 'retry', 'Tentar novamente') + b('remove', 'trash', 'Remover', 'danger');
  else if (j.status === 'done') acts = b('open', 'play', 'Abrir arquivo') + b('reveal', 'folder', 'Mostrar na pasta');
  else if (j.status === 'skipped') acts = b('remove', 'trash', 'Remover', 'danger');

  return `<div class="job ${j.status}" data-job="${j.id}">
    ${single ? '' : `<img class="j-thumb" src="${esc(j.thumbnail || '')}" alt="" loading="lazy">`}
    <div class="j-body">
      ${single ? '' : `<div class="j-title" title="${esc(j.title)}">${j.playlist_index ? `<span class="muted">${j.playlist_index}.</span> ` : ''}${esc(j.title)}</div>`}
      ${active || j.status === 'paused' ? `<div class="bar ${indet && active ? 'indet' : ''}"><i style="width:${pct ?? 0}%"></i></div>` : ''}
      <div class="j-line"><span class="st">${j.status === 'done' ? icon('check').replace('class="ico"', 'class="ico" style="width:13px;height:13px;vertical-align:-2px"') + ' ' : ''}${esc(stage)}${j.part && j.status === 'downloading' ? ` (${esc(j.part)})` : ''}</span>${parts.map(p => `<span>${p}</span>`).join('')}</div>
      ${j.error ? `<div class="j-err">${esc(j.error)}</div>` : ''}
      ${j.warning && j.status === 'done' ? `<div class="j-warn">${esc(j.warning)}</div>` : ''}
    </div>
    <div class="j-acts">${acts}</div>
  </div>`;
}

document.addEventListener('click', async e => {
  const b = e.target.closest('[data-act]');
  if (!b) return;
  const id = +b.dataset.id, j = state.jobs.get(id), act = b.dataset.act;
  try {
    if (act === 'open') await call('open_file', j?.filepath);
    else if (act === 'reveal') await call('reveal', j?.filepath);
    else await call(act, id);
  } catch (err) { toast(err.message, 'err'); }
});

function upsertJob(j) {
  state.jobs.set(j.id, j);
  $$(`[data-job="${j.id}"]`).forEach(el => {
    const single = !!el.closest('.card') && !el.closest('.pl-list');
    el.outerHTML = jobHTML(j, single);
  });
  // Job novo ainda sem elemento na fila → acrescenta
  if (!$(`#queueList [data-job="${j.id}"]`)) renderQueue();
  for (const card of state.cards.values()) {
    if (card.jobIds.includes(j.id)) {
      if (card.el && !card.el.querySelector(`[data-job="${j.id}"]`)) {
        card.el.querySelector('[data-joblist]')?.insertAdjacentHTML('beforeend', jobHTML(j, card.jobIds.length < 2));
      }
      updateCardAgg(card);
    }
  }
  updateQueueSummary();
}

/* ------------------------------------------------------------------ fila */
function renderQueue() {
  const list = $('#queueList');
  const jobs = [...state.jobs.values()];
  if (!jobs.length) {
    list.innerHTML = `<div class="q-empty">${icon('download')}<div>Nenhum download ainda.<br>Cole um link para começar.</div></div>`;
  } else {
    list.innerHTML = jobs.slice().reverse().map(j => jobHTML(j, false)).join('');
  }
  updateQueueSummary();
}
function updateQueueSummary() {
  const jobs = [...state.jobs.values()];
  const c = s => jobs.filter(j => s.includes(j.status)).length;
  const active = c(['downloading', 'processing', 'starting']), queued = c(['queued']), done = c(['done', 'skipped']), err = c(['error']);
  const bits = [];
  if (active) bits.push(`${active} baixando`);
  if (queued) bits.push(`${queued} na fila`);
  if (done) bits.push(`${done} concluído${done > 1 ? 's' : ''}`);
  if (err) bits.push(`${err} com erro`);
  $('#queueSummary').textContent = bits.join(' · ');
  const badge = $('#queueBadge');
  const pending = active + queued;
  badge.textContent = pending || jobs.length;
  badge.classList.toggle('hidden', !jobs.length);
  badge.classList.toggle('idle', !pending);
}
function toggleQueue(open) {
  const app = $('#app');
  const o = open ?? !app.classList.contains('q-open');
  app.classList.toggle('q-open', o);
  $('#queuePanel').setAttribute('aria-hidden', String(!o));
}
$('#queueBtn').addEventListener('click', () => toggleQueue());
$('#queueClose').addEventListener('click', () => toggleQueue(false));
$('#clearFinished').addEventListener('click', () => call('clear_finished'));
$('#folderBtn').addEventListener('click', () => call('open_download_dir'));

/* ------------------------------------------------------------------ histórico */
async function loadHistory() {
  try {
    state.history = await call('history', $('#histSearch').value.trim());
  } catch { state.history = []; }
  renderHistory();
}
function renderHistory() {
  const list = $('#historyList');
  if (!state.history.length) {
    list.innerHTML = `<div class="sb-empty">${$('#histSearch').value ? 'Nada encontrado.' : 'Seus downloads aparecem aqui.'}</div>`;
    return;
  }
  const now = new Date(); const today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime() / 1000;
  const group = t => t >= today ? 'Hoje' : t >= today - 86400 ? 'Ontem' : t >= today - 7 * 86400 ? 'Últimos 7 dias'
    : t >= today - 30 * 86400 ? 'Últimos 30 dias' : 'Mais antigos';
  let last = '', html = '';
  for (const h of state.history) {
    const g = group(h.created_at);
    if (g !== last) { html += `<div class="sb-group">${g}</div>`; last = g; }
    html += `<div class="h-item" data-hid="${h.id}" title="${esc(h.title)}" role="button" tabindex="0">
      <span class="h-ico">${icon(h.mode === 'audio' ? 'music' : 'video')}</span>
      <span class="h-title">${esc(h.title)}</span>
      <button class="h-del" data-hdel="${h.id}" title="Remover do histórico">${icon('trash')}</button></div>`;
  }
  list.innerHTML = html;
}
let histTimer;
$('#histSearch').addEventListener('input', () => { clearTimeout(histTimer); histTimer = setTimeout(loadHistory, 200); });
$('#historyList').addEventListener('click', async e => {
  const del = e.target.closest('[data-hdel]');
  if (del) {
    e.stopPropagation();
    await call('history_delete', +del.dataset.hdel);
    loadHistory();
    return;
  }
  const it = e.target.closest('[data-hid]');
  if (!it) return;
  const h = state.history.find(x => x.id === +it.dataset.hid);
  if (h) showHistoryEntry(h);
  $$('.h-item').forEach(x => x.classList.toggle('active', x === it));
});

function showHistoryEntry(h) {
  leaveEmpty();
  const box = addBotMsg('');
  const when = new Date(h.created_at * 1000).toLocaleString('pt-BR', { dateStyle: 'medium', timeStyle: 'short' });
  box.innerHTML = `
    <p class="msg-text">Baixado em <strong>${esc(when)}</strong>.</p>
    <div class="card">
      <div class="card-top">
        <div class="thumb">${h.thumbnail ? `<img src="${esc(h.thumbnail)}" alt="">` : ''}${h.duration ? `<span class="dur">${fmtDur(h.duration)}</span>` : ''}</div>
        <div class="meta">
          <h3>${esc(h.title)}</h3>
          <div class="sub">${[h.channel && `<b>${esc(h.channel)}</b>`, h.options?.summary && esc(h.options.summary), h.filesize && fmtBytes(h.filesize)].filter(Boolean).join(' · ')}</div>
          ${h.filepath ? `<div class="sub" style="word-break:break-all">${icon('file').replace('class="ico"', 'class="ico" style="width:13px;height:13px;vertical-align:-2px"')} ${esc(h.filepath)}</div>` : ''}
        </div>
      </div>
      <div class="card-actions">
        <button class="ghost-btn small" data-h="open">${icon('play')}Abrir</button>
        <button class="ghost-btn small" data-h="reveal">${icon('folder')}Mostrar na pasta</button>
        <span class="spacer"></span>
        <button class="ghost-btn small" data-h="again">${icon('retry')}Baixar novamente</button>
      </div>
    </div>`;
  box.querySelector('[data-h="open"]').onclick = () => call('open_file', h.filepath).catch(e => toast(e.message, 'err'));
  box.querySelector('[data-h="reveal"]').onclick = () => call('reveal', h.filepath);
  box.querySelector('[data-h="again"]').onclick = () => analyzeLink(h.url);
  scrollToBottom();
}

/* ------------------------------------------------------------------ barra lateral / novo */
$('#sidebarClose').addEventListener('click', () => $('#app').classList.add('sb-collapsed'));
$('#sidebarOpen').addEventListener('click', () => $('#app').classList.remove('sb-collapsed'));
$('#newBtn').addEventListener('click', () => {
  $('#feed').innerHTML = '';
  for (const [id, c] of state.cards) if (!c.el?.isConnected) state.cards.delete(id);
  $('#main').classList.add('is-empty');
  $$('.h-item').forEach(x => x.classList.remove('active'));
  selectSuggestion(null);
  input.focus();
});

/* ------------------------------------------------------------------ configurações */
const SETTING_KEYS = ['download_dir', 'filename_template', 'subfolder_playlist', 'subfolder_channel', 'concurrent', 'rate_limit',
  'use_archive', 'notify', 'watch_clipboard', 'default_mode', 'default_video_quality', 'default_container', 'default_audio_format',
  'default_audio_quality', 'embed_thumbnail', 'embed_metadata', 'embed_chapters', 'subtitles', 'subtitle_langs', 'subtitle_mode',
  'subtitle_auto', 'sponsorblock', 'auto_check_updates', 'auto_update_engine'];

function fillSettings() {
  const s = state.settings;
  for (const k of SETTING_KEYS) {
    const el = $(`#s_${k}`);
    if (!el) continue;
    if (el.type === 'checkbox') el.checked = !!s[k];
    else el.value = s[k] ?? '';
  }
  $('#s_sponsorblock_categories').innerHTML = Object.entries(SB_CATS).map(([k, v]) =>
    `<button class="pill ${(s.sponsorblock_categories || []).includes(k) ? 'active' : ''}" data-sbcat="${k}">${v}</button>`).join('');
  applyTheme();
  renderEngineInfo();
  renderAppUpdate();
}

async function saveSetting(values) {
  try {
    state.settings = await call('save_settings', values);
  } catch (e) { toast(e.message, 'err'); }
}

for (const k of SETTING_KEYS) {
  const el = $(`#s_${k}`);
  if (!el || el.readOnly) continue;
  const ev = el.tagName === 'SELECT' || el.type === 'checkbox' ? 'change' : 'change';
  el.addEventListener(ev, () => {
    let v = el.type === 'checkbox' ? el.checked : el.value;
    if (k === 'concurrent') v = +v;
    saveSetting({ [k]: v }).then(() => { if (k === 'default_mode') setMode(state.settings.default_mode); });
  });
}
$('#s_sponsorblock_categories').addEventListener('click', e => {
  const b = e.target.closest('[data-sbcat]');
  if (!b) return;
  const list = [...(state.settings.sponsorblock_categories || [])];
  const i = list.indexOf(b.dataset.sbcat);
  if (i >= 0) { if (list.length > 1) list.splice(i, 1); } else list.push(b.dataset.sbcat);
  saveSetting({ sponsorblock_categories: list }).then(fillSettings);
});
$$('#themeSeg button').forEach(b => b.addEventListener('click', () => {
  saveSetting({ theme: b.dataset.themeOpt }).then(applyTheme);
}));
$('#chooseDir').addEventListener('click', async () => {
  const dir = await call('choose_folder');
  if (dir) { await saveSetting({ download_dir: dir }); fillSettings(); }
});
$('#clearArchive').addEventListener('click', async () => { await call('clear_archive'); toast('Registro de baixados limpo.', 'ok'); });
$('#openLogs').addEventListener('click', () => call('open_logs'));
$('#resetSettings').addEventListener('click', async () => {
  state.settings = await call('reset_settings');
  fillSettings(); setMode(state.settings.default_mode);
  toast('Configurações restauradas.', 'ok');
});

function selectTab(name) {
  $$('#settingsTabs button').forEach(x => x.classList.toggle('active', x.dataset.tab === name));
  $$('.tab-panels section').forEach(p => p.classList.toggle('active', p.dataset.panel === name));
}
$$('#settingsTabs button').forEach(b => b.addEventListener('click', () => selectTab(b.dataset.tab)));
function openSettings() { fillSettings(); $('#settingsModal').classList.remove('hidden'); }
function closeSettings() { $('#settingsModal').classList.add('hidden'); }
$('#settingsBtn').addEventListener('click', openSettings);
$('#settingsModal').addEventListener('click', e => { if (e.target.id === 'settingsModal' || e.target.closest('[data-close]')) closeSettings(); });
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') { closeSettings(); toggleQueue(false); }
  if (e.ctrlKey && e.key === ',') { e.preventDefault(); openSettings(); }
  if (e.ctrlKey && e.key.toLowerCase() === 'j') { e.preventDefault(); toggleQueue(); }
  if (e.ctrlKey && e.key.toLowerCase() === 'n') { e.preventDefault(); $('#newBtn').click(); }
});

function renderEngineInfo() {
  const i = state.info;
  $('#engineInfo').innerHTML = `
    <dt>yt-dlp</dt><dd>${esc(i.version || '?')} <span class="muted">(${esc(i.engine_source || '')})</span>${i.engine_pending ? `<br><span class="ok-txt" style="word-break: normal">${esc(i.engine_pending)} já baixado: vale na próxima abertura</span>` : ''}</dd>
    <dt>FFmpeg</dt><dd>${i.ffmpeg ? `<span class="ok-txt">encontrado</span> <span class="muted">${esc(i.ffmpeg)}</span>` : '<span class="err-txt">não encontrado: juntar vídeo e áudio e converter não vai funcionar</span>'}</dd>
    <dt>Runtime JavaScript</dt><dd>${i.js_runtime ? `<span class="ok-txt">${esc(i.js_runtime)}</span>` : '<span class="err-txt">nenhum (instale o Deno para liberar todos os formatos)</span>'}</dd>
    <dt>Pasta de dados</dt><dd class="muted">${esc(i.data_dir || '')}</dd>`;
}
$('#checkUpdate').addEventListener('click', async () => {
  const st = $('#updateStatus'), btn = $('#checkUpdate');
  btn.disabled = true; st.textContent = 'Verificando…';
  try {
    const r = await call('check_update');
    if (!r.update_available) {
      st.innerHTML = r.pending
        ? `<span class="ok-txt">A versão ${esc(r.pending)} já foi baixada.</span> Ela passa a valer na próxima vez que você abrir o Vydra.`
        : `<span class="ok-txt">Você já está na versão mais recente (${esc(r.current)}).</span>`;
      return;
    }
    st.innerHTML = `Nova versão disponível: <strong>${esc(r.latest)}</strong> (atual ${esc(r.current)}). <button class="ghost-btn small outline" id="doUpdate">Atualizar agora</button>`;
    $('#doUpdate').onclick = async () => {
      st.textContent = 'Baixando a nova versão…';
      try {
        const u = await call('update_engine');
        st.innerHTML = `<span class="ok-txt">Motor ${esc(u.installed)} baixado.</span> Feche e abra o Vydra para usar a nova versão.`;
        state.info.engine_pending = u.installed; renderEngineInfo();
      } catch (e) { st.innerHTML = `<span class="err-txt">${esc(e.message)}</span>`; }
    };
  } catch (e) {
    st.innerHTML = `<span class="err-txt">${esc(e.message)}</span>`;
  } finally { btn.disabled = false; }
});
$('#resetEngine').addEventListener('click', async () => {
  await call('reset_engine');
  $('#updateStatus').textContent = 'Pronto. Na próxima abertura o app usa o motor embutido.';
  state.info.engine_pending = null; renderEngineInfo();
});

/* ------------------------------------------------------------------ atualização do Vydra */
// state.appUpdate: resultado da última verificação | state.updating: download/instalação em curso
function renderAppUpdate() {
  const u = state.appUpdate, cur = state.info.app_version || '?';
  $('#appUpdateInfo').innerHTML = `
    <dt>Versão instalada</dt><dd>${esc(cur)}</dd>
    <dt>Última versão</dt><dd>${u ? esc(u.latest || '?') : '<span class="muted">ainda não verificada</span>'}</dd>`;
  if (state.updating) return;
  const st = $('#appUpdateStatus');
  if (!u) { st.innerHTML = ''; return; }
  if (!u.update_available) {
    st.innerHTML = /^\d+\.\d+\.\d+$/.test(cur)
      ? `<span class="ok-txt">Você já está na versão mais recente.</span>`
      : `<span class="muted">Versão de desenvolvimento: a atualização automática só funciona no app baixado pelas Releases.</span>`;
    return;
  }
  // u.size já é o tamanho real a baixar (parcial ou pacote inteiro)
  const size = u.size ? ` <span class="muted">(${fmtBytes(u.size)})</span>` : '';
  st.innerHTML = `<div>Nova versão disponível: <strong>${esc(u.latest)}</strong>${size}</div>
    ${u.notes ? `<pre class="upd-notes">${esc(u.notes)}</pre>` : ''}
    ${u.blocker
      ? `<span class="err-txt">${esc(u.blocker)}</span><div class="row gap"><button class="ghost-btn small outline" id="openRelease">Abrir página da versão</button></div>`
      : `<div class="row gap"><button class="primary-btn" id="installAppUpdate">Baixar e instalar</button></div>`}`;
  const open = $('#openRelease');
  if (open) open.onclick = () => call('open_releases_page', u.page);
  const inst = $('#installAppUpdate');
  if (inst) inst.onclick = installAppUpdate;
}

function showUpdateBanner() {
  const u = state.appUpdate;
  const show = !!(u && u.update_available && !state.bannerDismissed);
  if (show) $('#updateBannerText').textContent = `Nova versão do Vydra disponível: ${u.latest}`;
  $('#updateBanner').classList.toggle('hidden', !show);
}

async function checkAppUpdate(silent = false) {
  const btn = $('#checkAppUpdate'), st = $('#appUpdateStatus');
  if (state.updating) return;
  if (!silent) { btn.disabled = true; st.textContent = 'Verificando…'; }
  try {
    state.appUpdate = await call('check_app_update');
    renderAppUpdate();
    showUpdateBanner();
  } catch (e) {
    if (!silent) st.innerHTML = `<span class="err-txt">${esc(e.message)}</span>`;
  } finally { btn.disabled = false; }
}

async function installAppUpdate() {
  const u = state.appUpdate, st = $('#appUpdateStatus');
  state.updating = true;
  $('#checkAppUpdate').disabled = true;
  $('#updateBanner').classList.add('hidden');
  st.innerHTML = `<div id="updText">Baixando a versão ${esc(u.latest)}…</div><div class="bar"><i id="updBar"></i></div>`;
  try {
    const r = await call('download_app_update');
    $('#updText').textContent = 'Reiniciando o Vydra para concluir a atualização…';
    $('#updBar').parentElement.classList.add('indet');
    await call('install_app_update', r.version);
  } catch (e) {
    state.updating = false;
    $('#checkAppUpdate').disabled = false;
    renderAppUpdate();
    st.insertAdjacentHTML('afterbegin', `<span class="err-txt">${esc(e.message)}</span>`);
  }
}

function onAppUpdateProgress(p) {
  const text = $('#updText'), bar = $('#updBar');
  if (!text || !bar) return;
  if (p.stage === 'extract') {
    text.textContent = 'Preparando os arquivos…';
    bar.parentElement.classList.add('indet');
    return;
  }
  const pct = p.total ? Math.round(p.done / p.total * 100) : 0;
  bar.style.width = `${pct}%`;
  text.textContent = `Baixando… ${pct}% (${fmtBytes(p.done)}${p.total ? ` de ${fmtBytes(p.total)}` : ''})`;
}

$('#checkAppUpdate').addEventListener('click', () => checkAppUpdate());
$('#updateBannerGo').addEventListener('click', () => { openSettings(); selectTab('updates'); });
$('#updateBannerClose').addEventListener('click', () => { state.bannerDismissed = true; showUpdateBanner(); });

/* Motor yt-dlp: verificação automática (no máximo 1x por dia, controlado no Python). */
async function autoUpdateEngine() {
  try {
    const r = await call('auto_update_engine');
    if (!r) return;
    state.info.engine_pending = r.installed;
    renderEngineInfo();
    toast(`Motor de download atualizado (${r.installed}). Ele passa a valer na próxima vez que você abrir o Vydra.`, 'ok');
  } catch (e) { /* silencioso: tenta de novo amanhã */ }
}

/* ------------------------------------------------------------------ eventos do Python */
window.__onEvent = (name, p) => {
  switch (name) {
    case 'job': upsertJob(p); break;
    case 'job_removed':
      state.jobs.delete(p.id);
      $$(`[data-job="${p.id}"]`).forEach(el => el.remove());
      for (const c of state.cards.values()) { c.jobIds = c.jobIds.filter(x => x !== p.id); updateCardAgg(c); }
      if (!state.jobs.size) renderQueue();
      updateQueueSummary();
      break;
    case 'queue_idle': toast(p.message, p.failed ? 'err' : 'ok'); break;
    case 'history_changed': loadHistory(); break;
    case 'app_update': onAppUpdateProgress(p); break;
  }
};

/* ------------------------------------------------------------------ início */
function greeting() {
  const h = new Date().getHours();
  const g = h < 5 ? 'Boa noite' : h < 12 ? 'Bom dia' : h < 18 ? 'Boa tarde' : 'Boa noite';
  $('#greeting').innerHTML = `<span class="spark">${icon('sparkle')}</span>${g}! O que vamos baixar?`;
}

async function init() {
  try {
    const s = await call('get_state');
    state.settings = s.settings;
    state.info = s;
    $('#versionLabel').textContent = `Vydra ${s.app_version}`;
    $('#versionLabel').title = `Motor yt-dlp ${s.version} (${s.engine_source})`;
    setMode(s.settings.default_mode || 'video');
    applyTheme();
    (s.jobs || []).forEach(j => state.jobs.set(j.id, j));
    renderQueue();
    loadHistory();
    if (!s.ffmpeg) toast('FFmpeg não encontrado: algumas conversões não vão funcionar.', 'err');
    setTimeout(checkClipboard, 400);
    const ur = s.update_result;
    if (ur && ur.ok) toast(`Vydra atualizado para a versão ${ur.version}.`, 'ok');
    else if (ur) toast(`A atualização falhou e a versão anterior foi mantida: ${ur.message}`, 'err');
    if (s.settings.auto_check_updates) setTimeout(() => checkAppUpdate(true), 2500);
    if (s.settings.auto_update_engine) setTimeout(autoUpdateEngine, 4000);
  } catch (e) {
    toast(`Falha ao iniciar: ${e.message}`, 'err');
  }
}

// Thumbnail que não carrega (links expirados de alguns sites) → esconde em vez de mostrar ícone quebrado.
document.addEventListener('error', e => {
  if (e.target.tagName === 'IMG') e.target.style.visibility = 'hidden';
}, true);

hydrateIcons();
greeting();
renderQueue();
input.focus();
if (window.pywebview && window.pywebview.api) init();
else window.addEventListener('pywebviewready', init);
