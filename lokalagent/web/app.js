'use strict';
/* LokalAgent: Kern der Oberfläche (Hilfsfunktionen, Router, Chat). Die weiteren Seiten stehen in views.js.
   Inhalte werden nie als HTML eingefügt, sondern als DOM-Elemente gebaut. */

let S = null;                 // Zustand vom Server
const VIEWS = {};
let timers = [];
const $ = (id) => document.getElementById(id);
const every = (ms, fn) => { timers.push(setInterval(fn, ms)); };

function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  let value;
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') e.className = v;
    else if (k === 'value') value = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (['checked', 'disabled', 'selected', 'open'].includes(k)) e[k] = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  for (const c of kids.flat(Infinity)) if (c !== null && c !== undefined && c !== false) e.append(c.nodeType ? c : document.createTextNode(String(c)));
  if (value !== undefined) e.value = value;
  return e;
}

async function api(method, path, body) {
  const r = await fetch(path, {
    method, headers: { 'X-LokalAgent': '1', ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const data = (r.headers.get('content-type') || '').includes('json') ? await r.json() : await r.text();
  if (!r.ok) { const err = new Error((data && data.error) || t('Fehler {0}', r.status)); err.status = r.status; throw err; }
  return data;
}
const act = async (fn) => { try { return await fn(); } catch (e) { toast(e.message, true); } };

// Eigene Dialoge statt confirm()/prompt(): funktionieren auch in Programmfenstern, die Browser-Dialoge unterdrücken.
function dialog(build) {
  return new Promise((resolve) => {
    let back;
    const onKey = (e) => { if (e.key === 'Escape') close(null); };
    const close = (v) => { document.removeEventListener('keydown', onKey); back.remove(); resolve(v); };
    back = h('div', { class: 'modal-back', onclick: (e) => { if (e.target === back) close(null); } }, h('div', { class: 'modal', role: 'dialog' }, build(close)));
    document.addEventListener('keydown', onKey);
    document.body.append(back);
    const f = back.querySelector('input, .btn.primary'); if (f) f.focus();
  });
}
// Schloss in der Kopfzeile: der Chat enthält private Daten, Internetzugriffe werden deshalb geprüft (Feld private der API).
// Offen: Der Nutzer hat den Schutz für diesen Chat aufgehoben (Feld lifted). Klick oder Rechtsklick zeigt die Liste.
let LOCK = null;
function drawLock() {
  if (!LOCK) return;
  const c = typeof CH !== 'undefined' ? CH : null;
  LOCK.style.display = c && (c.private || c.lifted) ? '' : 'none';
  if (!c) return;
  LOCK.replaceChildren(icon(c.private ? 'lock' : 'lock_open'));
  LOCK.title = c.private ? t('Dieser Chat enthält private Daten. Internetzugriffe werden deshalb geprüft.')
    : t('Der Schutz ist für diesen Chat aufgehoben.');
  LOCK.setAttribute('aria-label', LOCK.title);
}

async function showPrivate() {
  const id = CH.id;
  const { items } = await api('GET', '/api/chats/' + id + '/private');
  const kinds = { read: t('Datei gelesen'), command: t('Befehl ausgeführt'), file: t('Datei angehängt'), image: t('Bilder angehängt'), page: t('Seite mit Anmeldung gelesen') };
  const on = items.some((i) => !i.lifted);
  const rows = items.map((i) => h('li', { class: i.lifted ? 'muted' : '' },
    h('div', {}, i.kind === 'image' ? t('Bilder: {0}', i.label) : i.label),
    h('div', { class: 'muted small' }, kinds[i.kind] + (i.from ? ' · ' + t('aus „{0}“', i.from) : '') + (i.lifted ? ' · ' + t('freigegeben') : ''))));
  const wanted = await dialog((close) => [
    h('h2', {}, t('Als privat eingestuft')),
    h('ul', { class: 'privlist' }, rows),
    h('p', { class: 'muted small' }, !S.local ? t('Ändern lässt sich das nur am Rechner selbst.')
      : on ? t('Aufheben gilt für alles bis jetzt. Liest der Agent wieder Privates, kommt das Schloss zurück.')
        : t('Der Schutz ist für diesen Chat aufgehoben.')),
    h('div', { class: 'row', style: 'justify-content:flex-end' }, h('button', { class: 'btn', onclick: () => close(null) }, t('Schließen')),
      S.local ? h('button', { class: 'btn primary', onclick: () => close(on ? 'lift' : 'restore') },
        on ? t('Schutz für diesen Chat aufheben') : t('Schutz wieder einschalten')) : null)]);
  if (!wanted) return;
  if (wanted === 'lift' && !(await ask(t('Schutz für diesen Chat aufheben?\n\nDie privaten Inhalte bleiben im Chat. Der Agent kann sie danach in eine Internetsuche übernehmen, ohne dass LokalAgent nachfragt.'), t('Aufheben')))) return;
  await api('POST', '/api/chats/' + id + '/private', { lifted: wanted === 'lift' });
  const c = await api('GET', '/api/chats/' + id);
  if (CH && CH.id === id) { CH.private = c.private; CH.lifted = c.lifted; drawLock(); }
}
async function ask(text, ok = t('Löschen'), danger = true) {
  return (await dialog((close) => [h('p', { style: 'white-space:pre-wrap;overflow-wrap:anywhere' }, text),
    h('div', { class: 'row', style: 'justify-content:flex-end' }, h('button', { class: 'btn', onclick: () => close(false) }, t('Abbrechen')),
      h('button', { class: 'btn primary' + (danger ? ' danger' : ''), onclick: () => close(true) }, ok))])) === true;
}
async function askText(label, value) {
  return dialog((close) => {
    const inp = h('input', { type: 'text', value: value || '' });
    inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') close(inp.value); });
    return [h('p', {}, label), inp, h('div', { class: 'row', style: 'justify-content:flex-end;margin-top:14px' },
      h('button', { class: 'btn', onclick: () => close(null) }, t('Abbrechen')), h('button', { class: 'btn primary', onclick: () => close(inp.value) }, t('OK')))];
  });
}

/* Die Download-Karte sitzt immer über dem Eingabefeld, auch wenn es mit dem Text wächst. Ohne Eingabefeld gilt der Abstand aus style.css. */
const dockRoom = new ResizeObserver(() => {
  const c = $('composer'), root = document.documentElement.style;
  if (c && c.offsetHeight) root.setProperty('--dockroom', Math.round(innerHeight - c.getBoundingClientRect().top + 8) + 'px');
  else root.removeProperty('--dockroom');
});

function toast(msg, err) {
  // Ein Klick schließt den Hinweis: Er liegt unten rechts und kann sonst Senden oder Stopp verdecken.
  const el = h('div', { class: 'toast' + (err ? ' err' : ''), title: t('Zum Schließen klicken'), onclick: () => el.remove() },
    h('span', {}, msg), h('span', { class: 'x', 'aria-hidden': 'true' }, '×'));
  $('toasts').append(el);
  setTimeout(() => el.remove(), err ? 8000 : 3500);
}
/* Windows- bzw. System-Benachrichtigung, nur wenn LokalAgent nicht im Vordergrund ist. Zeigt Chatname und Zustand, keine Inhalte.
   Unter Windows schickt LokalAgent die Meldung selbst (eigener Name, Klick holt das Fenster), sonst der Browser. */
const NOTIFY = { get on() {
  return localStorage.getItem('notify') === '1' && (localStorage.getItem('notifyNative') === '1' || ('Notification' in window && Notification.permission === 'granted'));
} };
async function notifyAway(kind, tag) {
  if (!NOTIFY.on || document.hasFocus() || !CH) return;
  const id = CH.id, title = CH.title || t('Neuer Chat'), state = kind === 'ask' ? t('Freigabe nötig') : t('Fertig');
  try {
    if ((await api('POST', '/api/notify', { state: kind, chat_id: id })).native) return;
  } catch (e) { /* zum Beispiel Fernzugriff: dann meldet sich der Browser */ }
  if (!('Notification' in window) || Notification.permission !== 'granted') return;
  try {
    const n = new Notification('LokalAgent', { body: title + ' · ' + state, tag, icon: '/icon.png', requireInteraction: true });
    setTimeout(() => n.close(), 25000);      // Chrome blendet sonst nach wenigen Sekunden aus: stehen lassen, aber nicht ewig
    n.onclick = () => { window.focus(); location.hash = '#/chat/' + id; n.close(); };
  } catch (e) { /* z. B. Mobilbrowser ohne diese Art der Benachrichtigung */ }
}
function fmtBytes(n) {
  if (!n) return '0';
  const u = ['Byte', 'KB', 'MB', 'GB', 'TB']; let i = 0;
  while (n >= 1024 && i < 4) { n /= 1024; i++; }
  return num((n >= 100 || i === 0 ? Math.round(n) : n.toFixed(1)).toString()) + ' ' + u[i];
}
const gb = (n) => num((n / 1073741824).toFixed(1)) + ' GB';
const loc = () => (I18N.lang === 'en' ? 'en-US' : 'de-DE');
const agentOf = (id) => S.config.agents.find((a) => a.id === id);
let _ft = null, _ftLang = null;
const fieldTip = (label) => {
  if (_ftLang !== I18N.lang) {
    _ftLang = I18N.lang;
    _ft = {
      [t('Name')]: t('So heißt der Eintrag in den Listen.'),
      [t('Symbol')]: t('Das Symbol erscheint neben dem Namen, damit du Agenten schnell unterscheidest.'),
      [t('Anbieter')]: t('Wo das Modell läuft: lokal auf diesem Rechner oder bei einem Online-Anbieter.'),
      [t('Modell (lokal)')]: t('Das Sprachmodell, das für diesen Agenten antwortet.'),
      [t('Modell')]: t('Das Sprachmodell, das für diesen Agenten antwortet.'),
      [t('Denken')]: t('Wie ausführlich das Modell vor der Antwort nachdenkt. Mehr Denken ist genauer, aber langsamer.'),
      [t('Temperatur')]: t('Wie frei das Modell formuliert. Niedrig ist sachlich und gleichbleibend, hoch ist kreativer.'),
      [t('Kontextgröße (Token)')]: t('Wie viel Text das Modell gleichzeitig im Blick behält. Mehr braucht mehr Speicher.'),
      [t('Max. Schritte je Auftrag')]: t('Nach so vielen Werkzeugaufrufen hält der Agent an und fragt nach, ob er weitermachen soll.'),
      [t('Arbeitsordner')]: t('Hier legt der Agent Dateien ab und liest sie, wenn du keinen anderen Pfad nennst.'),
      [t('Weitere freigegebene Ordner und Dateien (einer pro Zeile)')]: t('Zusätzlich zum Arbeitsordner darf der Agent auf diese Pfade zugreifen.'),
      [t('Erlaubte Adressen (eine pro Zeile, ohne Rückfrage)')]: t('Diese Webseiten öffnet der Browser ohne Rückfrage. Alles andere fragt vorher nach.'),
    };
  }
  return _ft[label] || '';
};
const field = (label, input, hint, tip) => {
  const tp = tip || fieldTip(label) || hint || '';
  return h('label', { class: 'f' }, h('span', tp ? { title: tp, class: 'tipd' } : {}, label), input, hint ? h('span', { class: 'muted small', style: 'font-weight:400' }, hint) : null);
};
const check = (label, checked, onchange) => h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: !!checked, onchange }), label);
async function refreshState() { S = await api('GET', '/api/state'); I18N.set(S.lang); return S; }

/* ---------- Markdown (ohne innerHTML) ---------- */
function inline(src) {
  const out = [];
  const re = /(`[^`\n]+`)|(\*\*[^*\n]+\*\*)|(\[[^\]\n]+\]\(https?:\/\/[^)\s]+\))|(https?:\/\/[^\s<)\]]+)|(\*[^*\n]+\*)/g;
  let last = 0, m;
  const text = (s) => s.split('\n').forEach((p, i) => { if (i) out.push(h('br')); if (p) out.push(p); });
  while ((m = re.exec(src))) {
    text(src.slice(last, m.index));
    const s = m[0];
    if (m[1]) out.push(h('code', {}, s.slice(1, -1)));
    else if (m[2]) out.push(h('strong', {}, s.slice(2, -2)));
    else if (m[3]) { const mm = s.match(/^\[([^\]]+)\]\((.+)\)$/);
      if (/^(https?:\/\/|mailto:)/i.test(mm[2].trim())) out.push(h('a', { href: mm[2].trim(), target: '_blank', rel: 'noopener noreferrer' }, mm[1]));
      else out.push(mm[1] + ' (' + mm[2] + ')'); }       // keine javascript:- oder data:-Links aus Modellausgaben
    else if (m[4]) out.push(h('a', { href: s, target: '_blank', rel: 'noopener noreferrer' }, s));
    else out.push(h('em', {}, s.slice(1, -1)));
    last = m.index + s.length;
  }
  text(src.slice(last));
  return out;
}
// Listen mit Verschachtelung: eingerückte Punkte landen als Unterliste im vorigen Punkt.
const LI_RE = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
const indentOf = (l) => l.match(/^\s*/)[0].replace(/\t/g, '    ').length;
function parseList(L, i, indent) {
  const first = L[i].match(LI_RE), ol = /\d/.test(first[2]);
  const list = h(ol ? 'ol' : 'ul');
  if (ol && parseInt(first[2], 10) > 1) list.start = parseInt(first[2], 10);
  while (i < L.length) {
    if (!L[i].trim() && i + 1 < L.length && LI_RE.test(L[i + 1]) && indentOf(L[i + 1]) >= indent) { i++; continue; }   // Leerzeile zwischen Punkten
    const m = L[i].match(LI_RE);
    if (!m) break;
    const ind = indentOf(L[i]);
    if (ind < indent) break;
    if (ind > indent) {
      const r = parseList(L, i, ind);
      (list.lastElementChild || list).append(r.node); i = r.i; continue;
    }
    if (/\d/.test(m[2]) !== ol) break;
    list.append(h('li', {}, inline(m[3]))); i++;
  }
  return { node: list, i };
}
function md(src) {
  const root = h('div', { class: 'md' });
  const L = (src || '').replace(/\r\n/g, '\n').split('\n');
  let i = 0, para = [];
  const flush = () => { if (para.length) { root.append(h('p', {}, inline(para.join('\n')))); para = []; } };
  const isLi = (l) => /^\s*([-*]|\d+[.)])\s+/.test(l);
  const cells = (l) => l.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());
  while (i < L.length) {
    const l = L[i], fence = l.match(/^```([\w+-]*)\s*$/);
    if (fence) {
      flush(); const code = []; i++;
      while (i < L.length && !/^```\s*$/.test(L[i])) code.push(L[i++]);
      i++;
      const txt = code.join('\n');
      root.append(h('pre', {}, h('button', { class: 'btn small copy', onclick: (ev) => { navigator.clipboard && navigator.clipboard.writeText(txt); ev.target.textContent = t('Kopiert'); } }, t('Kopieren')), h('code', {}, txt)));
      continue;
    }
    const hd = l.match(/^(#{1,4})\s+(.*)$/);
    if (hd) { flush(); root.append(h('h' + (hd[1].length + 1), {}, inline(hd[2]))); i++; continue; }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(l)) { flush(); root.append(h('hr')); i++; continue; }
    if (isLi(l)) {
      flush();
      const r = parseList(L, i, indentOf(l));
      root.append(r.node); i = r.i; continue;
    }
    if (/^\s*\|.*\|\s*$/.test(l) && i + 1 < L.length && /^\s*\|[\s:|-]+\|\s*$/.test(L[i + 1])) {
      flush(); const head = cells(l); i += 2; const body = [];
      while (i < L.length && /^\s*\|.*\|\s*$/.test(L[i])) body.push(cells(L[i++]));
      root.append(h('table', {}, h('tr', {}, head.map((c) => h('th', {}, inline(c)))), body.map((r) => h('tr', {}, r.map((c) => h('td', {}, inline(c)))))));
      continue;
    }
    if (!l.trim()) { flush(); i++; continue; }
    para.push(l); i++;
  }
  flush();
  return root;
}

/* ---------- Router ---------- */
// Symbole als feste SVG-Pfade (keine fremden Inhalte, daher sicher per innerHTML)
const ICONS = {
  chat: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  agents: '<rect x="4" y="8" width="16" height="12" rx="3"/><path d="M12 8V4M9 13h.01M15 13h.01M9 17h6"/>',
  skills: '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>',
  models: '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5"/><path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/>',
  web: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3.2 3 14.8 0 18M12 3c-3 3.2-3 14.8 0 18"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
  terminal: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 10l3 2-3 2M12 15h5"/>',
  file: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 13h6M9 17h6"/>',
  search: '<circle cx="11" cy="11" r="6"/><path d="M20 20l-4.5-4.5"/>',
  history: '<path d="M4 12a8 8 0 1 0 3-6.2M4 4v4h4"/><path d="M12 8v4l3 2"/>',
  chevron: '<path d="M6 9l6 6 6-6"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="M4 18l5-5 4 4 3-3 4 4"/>',
  shield: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
  gauge: '<path d="M4 17a8 8 0 1 1 16 0"/><path d="M12 17l4-5"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  monitor: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
  toolbox: '<rect x="3" y="8" width="18" height="12" rx="2"/><path d="M9 8V6a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2M3 13h18"/>',
  prompt: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><path d="M8 8h8M8 12h5"/>',
  phone: '<rect x="7" y="2" width="10" height="20" rx="2"/><path d="M11 18h2"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  lock_open: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 7.7-1.5"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 1-1 1.7M12 17h.01"/>',
  settings: '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
};
function icon(name) {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('class', 'ic'); s.innerHTML = ICONS[name]; return s;
}
const navItems = () => [['chat', t('Chat')], ['agents', t('Agenten')], ['skills', t('Skills')], ['models', t('Modelle')], ['web', t('Websuche')], ['settings', t('Einstellungen')]];
const llamaTxt = () => ({ ready: t('Modell bereit'), loading: t('Modell lädt …'), error: t('Fehler im Modellserver'), extern: t('Externer Server auf dem Port'), stopped: t('Modellserver aus (startet bei Bedarf)') });
function applyTheme() {
  const th = localStorage.getItem('theme');
  if (th === 'light' || th === 'dark') document.documentElement.dataset.theme = th; else document.documentElement.removeAttribute('data-theme');
  if (typeof applyIcon === 'function') applyIcon();
}
/* Symbol passend zum Design: dunkle Kachel im dunklen, grüne Kachel im hellen Design (nur Seitenleiste). Tab- und Taskleistensymbol bleiben immer hell. */
function isDark() {
  const th = document.documentElement.dataset.theme;
  return th ? th === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
}
function applyIcon() {
  const src = '/icon-' + (isDark() ? 'dark' : 'light') + '.png?v=3';
  document.querySelectorAll('#rail .brand img').forEach((i) => { i.src = src; });
  const l = document.querySelector('link[rel=icon]'); if (l) l.href = '/icon-light.png?v=3';      // Tab und Taskleiste immer mit dem hellen Symbol
}
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', applyIcon);
applyTheme(); applyIcon();
/* Akzentfarbe
: frei wählbar, wird im Browser gemerkt. Abgeleitet werden die dunklere Variante, der helle Hintergrund und die Schriftfarbe darauf. */
function applyAccent() {
  const c = localStorage.getItem('accent') || '', st = document.documentElement.style;
  ['--accent', '--accent-strong', '--accent-weak', '--on-accent'].forEach((k) => st.removeProperty(k));
  if (!/^#[0-9a-f]{6}$/i.test(c)) return;
  const n = parseInt(c.slice(1), 16), lum = (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255;
  st.setProperty('--accent', c);
  st.setProperty('--accent-strong', 'color-mix(in srgb, ' + c + ' 85%, #000)');
  st.setProperty('--accent-weak', 'color-mix(in srgb, ' + c + ' 16%, transparent)');
  st.setProperty('--on-accent', lum > 0.5 ? '#111111' : '#ffffff');
}
applyAccent();
/* Leisten ein- und ausklappen: Die linke Leiste zeigt wahlweise nur Symbole oder auch die Namen, die Chatliste lässt sich ausblenden. */
const LAYOUT = { get wide() { return localStorage.getItem('railwide') === '1'; }, get hideside() { return localStorage.getItem('hideside') === '1'; } };
function applyLayout() {
  $('app').classList.toggle('railwide', LAYOUT.wide);
  $('app').classList.toggle('hideside', LAYOUT.hideside);
}
function toggleRail() { localStorage.setItem('railwide', LAYOUT.wide ? '0' : '1'); applyLayout(); renderRail(location.hash.replace(/^#\/?/, '').split('/')[0] || 'chat'); }
function toggleSide() {
  if (window.matchMedia('(max-width: 800px)').matches) { $('side').classList.toggle('open'); return; }
  localStorage.setItem('hideside', LAYOUT.hideside ? '0' : '1'); applyLayout();
}
function renderRail(cur) {
  const st = S.llama.state;
  $('rail').replaceChildren(
    h('div', { class: 'brand' }, h('img', { src: '/icon-' + (isDark() ? 'dark' : 'light') + '.png?v=3', alt: 'LokalAgent' })),
    ...navItems().map(([k, name]) => h('a', { class: k === cur ? 'on' : '', href: '#/' + k, title: LAYOUT.wide ? '' : name }, icon(k), h('span', { class: 'lbl' }, name),
      (k === 'settings' && S.update && S.update.available && !S.update.ignored) ? h('span', { class: 'updot', title: t('Neue Version {0} verfügbar', S.update.latest) }) : null)),
    h('div', { class: 'grow' }),
    h('button', { class: 'railtoggle', title: LAYOUT.wide ? t('Leiste einklappen') : t('Leiste mit Beschriftung ausklappen'), onclick: toggleRail }, LAYOUT.wide ? '«' : '»'),
    h('div', { class: 'foot' }, h('span', { id: 'llama-pill', class: 'dot ' + st, title: llamaTxt()[st] || st }), h('span', { class: 'lbl' }, llamaTxt()[st] || st)),
  );
}

/* Downloads: gemeinsamer Stand für die Leiste am unteren Rand und die Modellseite (Geschwindigkeit und Restzeit aus Messpunkten) */
const JOBS = {
  list: [], samples: {},
  record(js) {
    const now = Date.now() / 1000;
    this.list = js;
    for (const j of js) {
      if (j.state !== 'running') { delete this.samples[j.id]; continue; }
      const a = this.samples[j.id] || (this.samples[j.id] = []);
      if (!a.length || now - a[a.length - 1][0] >= 1.5) a.push([now, j.done]);
      while (a.length && now - a[0][0] > 40) a.shift();
    }
  },
  speed(j) {
    const a = this.samples[j.id];
    if (!a || a.length < 2) return 0;
    const [t0, d0] = a[0], [t1, d1] = a[a.length - 1];
    return t1 > t0 ? Math.max(0, (d1 - d0) / (t1 - t0)) : 0;
  },
  summary() {
    const run = this.list.filter((j) => j.state === 'running');
    const done = run.reduce((s, j) => s + j.done, 0), total = run.reduce((s, j) => s + j.total, 0);
    const speed = run.reduce((s, j) => s + this.speed(j), 0);
    return { n: run.length, done, total, speed, pct: total ? Math.floor(100 * done / total) : 0, eta: speed > 0 && total ? (total - done) / speed : 0 };
  },
};
function fmtEta(sec) {
  const m = Math.round(sec / 60);
  if (m < 1) return t('unter 1 min');
  if (m < 90) return m + ' min';
  const h2 = Math.floor(m / 60);
  return h2 + ' h ' + (m % 60) + ' min';
}
function jobRate(j) {
  const sp = JOBS.speed(j);
  if (!sp) return '';
  return ' · ' + fmtBytes(sp) + '/s' + (j.total ? ' · ' + t('noch ca. {0}', fmtEta((j.total - j.done) / sp)) : '');
}
(function dock() {
  let prevRun = new Set(), el = null;
  const draw = () => {
    const s = JOBS.summary();
    const onModels = location.hash === '#/models' || location.hash === '#/models/';
    if (!s.n || onModels) { if (el) { el.remove(); el = null; } return; }
    const one = JOBS.list.filter((j) => j.state === 'running');
    const label = s.n === 1 ? one[0].title.replace(/^[^:]+:\s*/, '') : t('{0} Downloads', s.n);
    const stats = (s.total ? fmtBytes(s.done) + ' / ' + fmtBytes(s.total) + ' · ' + s.pct + ' %' : fmtBytes(s.done)) + (s.speed ? ' · ' + fmtBytes(s.speed) + '/s' : '') + (s.eta ? ' · ' + t('noch ca. {0}', fmtEta(s.eta)) : '') + (one.some((j) => j.checking) ? ' · ' + t('Prüfsumme wird geprüft …') : '');
    const node = h('a', { id: 'dock', class: 'dock', href: '#/models', title: t('Zu den Downloads') },
      h('div', { class: 'dtop' }, h('b', {}, '⬇ ' + label)), h('div', { class: 'small muted' }, stats),
      h('div', { class: 'bar' }, h('i', { style: 'width:' + (s.total ? s.pct : 3) + '%' })));
    if (el) el.replaceWith(node); else document.body.append(node);
    el = node;
  };
  const tick = async () => {
    try {
      const r = await fetch('/api/jobs', { headers: { 'X-LokalAgent': '1' } });
      if (!r.ok) return;
      const js = (await r.json()).jobs || [];
      JOBS.record(js);
      const now = new Set(js.filter((j) => j.state === 'running').map((j) => j.id));
      for (const j of js) if (prevRun.has(j.id) && j.state === 'done') toast(t('Download fertig: {0}', j.title));
      prevRun = now;
      draw();
    } catch (e) { /* Server gerade nicht erreichbar */ }
  };
  window.addEventListener('hashchange', draw);
  setTimeout(tick, 1500); setInterval(tick, 3000);
})();

/* Sofort sichtbare Hinweise beim Darüberfahren (statt der trägen Browser-Hinweise): nimmt das title-Attribut jedes Elements */
(function tooltips() {
  let tip = null, timer = null, cur = null;
  const hide = () => {
    clearTimeout(timer);
    if (tip) { tip.remove(); tip = null; }
    if (cur) { if (cur._t != null && !cur.getAttribute('title')) cur.setAttribute('title', cur._t); cur = null; }
  };
  document.addEventListener('mouseover', (ev) => {
    const el = ev.target.closest && ev.target.closest('[title]');
    if (!el || el === cur) return;
    hide();
    const txt = el.getAttribute('title');
    if (!txt) return;
    el._t = txt; if (!el.getAttribute('aria-label')) el.setAttribute('aria-label', txt);
    el.removeAttribute('title'); cur = el;
    timer = setTimeout(() => {
      tip = h('div', { class: 'tip' }, txt); document.body.append(tip);
      const r = el.getBoundingClientRect(), w = tip.offsetWidth, ht = tip.offsetHeight;
      let x = Math.max(8, Math.min(window.innerWidth - w - 8, r.left + r.width / 2 - w / 2));
      let y = r.bottom + 8; if (y + ht > window.innerHeight - 8) y = Math.max(8, r.top - ht - 8);
      tip.style.left = x + 'px'; tip.style.top = y + 'px';
    }, 180);
  });
  document.addEventListener('mouseout', (ev) => { if (cur && !cur.contains(ev.relatedTarget)) hide(); });
  document.addEventListener('mousedown', hide);
  window.addEventListener('scroll', hide, true);
})();
async function pollPill() {
  try {
    const st = await api('GET', '/api/local/status'); S.llama = st;
    const p = $('llama-pill'); if (!p) return;
    p.className = 'dot ' + st.state; p.title = llamaTxt()[st.state] || st.state;
  } catch (e) { /* Server weg */ }
}
async function render() {
  timers.forEach(clearInterval); timers = [];
  closeStream();
  const [name0, arg] = location.hash.replace(/^#\/?/, '').split('/');
  const name = VIEWS[name0] ? name0 : 'chat';
  $('app').classList.toggle('noside', name !== 'chat');
  applyLayout();
  renderRail(name);
  const main = $('main'); main.replaceChildren();
  try { await VIEWS[name](main, arg); } catch (e) { main.append(h('div', { class: 'pad' }, h('div', { class: 'errbox' }, e.message))); }
  if (!sessionStorage.getItem('moved')) { document.querySelectorAll('.moved').forEach((x) => x.remove()); main.prepend(movedNotice()); }
}
/* Letzte Version: Das Projekt geht unter neuem Namen weiter. Der Hinweis lässt sich bis zum nächsten Start schließen. */
function movedNotice() {
  const box = h('div', { class: 'warnbox moved' }, h('b', {}, t('LokalAgent heißt jetzt Lacuna Agent.')), ' ',
    t('Diese Version ist die letzte unter dem alten Namen. Verbesserungen für die Sicherheit gibt es nur noch dort, steige deshalb bald um. Deine Agenten, Chats und Schlüssel bleiben erhalten.'), ' ',
    h('a', { href: 'https://github.com/Odnar-Lab/lacuna-agent/releases/latest', target: '_blank', rel: 'noopener noreferrer' }, t('Lacuna Agent herunterladen')), ' ',
    h('button', { class: 'btn small', onclick: () => { sessionStorage.setItem('moved', '1'); box.remove(); } }, t('Schließen')));
  return box;
}
window.addEventListener('hashchange', render);
window.addEventListener('load', async () => {
  try { await refreshState(); } catch (e) { $('main').replaceChildren(h('div', { class: 'pad' }, h('div', { class: 'errbox' }, e.message))); return; }
  $('main').replaceChildren(h('p', { class: 'muted pad' }, t('Lade …')));
  await render();
  setInterval(pollPill, 5000);
  // Meldet dem Programm, dass das Fenster noch offen ist (nur am Rechner selbst wirksam).
  const beat = () => fetch('/api/ping?ui=1').catch(() => {});
  beat(); setInterval(beat, 5000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) beat(); });
});

/* ---------- Chat ---------- */
let CH = null, stream = null, live = null;
let BUSY = false, flushHook = null;
const QUEUE = [];      // Nachrichten, die während einer laufenden Antwort eingereiht wurden: { text, att }
const BASE_TITLE = document.title;
function closeStream() { if (stream) { stream.close(); stream = null; } if (live) { live.done = true; clearInterval(live.timer); } live = null; }

async function newChat(agentId) {
  const last = localStorage.getItem('agent');
  const aid = agentId || (agentOf(last) ? last : S.config.agents[0].id);       // sonst der Agent des zuletzt geöffneten Chats
  localStorage.setItem('agent', aid);
  // Ein noch leerer Chat dieses Agenten wird wiederverwendet, damit keine Reihe leerer Chats entsteht.
  const { chats } = await api('GET', '/api/chats');
  const empty = chats.find((c) => c.agent_id === aid && !c.count && !c.group);
  if (empty) { if (location.hash === '#/chat/' + empty.id) { toast(t('Dieser Chat ist noch leer.')); return; } location.hash = '#/chat/' + empty.id; return; }
  const c = await api('POST', '/api/chats', { agent_id: aid });
  location.hash = '#/chat/' + c.id;
}

const SIDE = { filter: '' };
function fmtWhen(ts) {
  const d = new Date(ts * 1000), now = new Date();
  if (d.toDateString() === now.toDateString()) return d.toLocaleTimeString(loc(), { hour: '2-digit', minute: '2-digit' });
  return d.toLocaleDateString(loc(), { day: '2-digit', month: '2-digit' });
}
// Chatliste: Projekte, Ordner und darunter die Agenten mit ihren Chats. Ordner und Agenten klappen nach unten auf.
// Das Archiv eines Projekts klappt dagegen nach rechts auf: Gearbeitet wird im Projektchat, das Archiv schlägt man nur nach.
// Auswahl wie in Dateiverwaltungen: Strg+Klick, Umschalt+Klick, Rechtsklick für das Menü, Entf löscht, Esc hebt auf.
const SIDE_SEL = { ids: new Set(), anchor: null, chats: [], groups: [], cur: null, draw: null, fly: null };     // fly: offenes Projektarchiv

function closeFly() { SIDE_SEL.fly = null; const f = document.querySelector('.flyout'); if (f) f.remove(); document.querySelectorAll('#side .flybtn.open').forEach((b) => b.classList.remove('open')); }
window.addEventListener('hashchange', closeFly);

async function renderSide(cur) {
  const { chats, groups } = await api('GET', '/api/chats');
  SIDE_SEL.chats = chats; SIDE_SEL.groups = groups; SIDE_SEL.cur = cur;
  for (const id of SIDE_SEL.ids) if (!chats.some((c) => c.id === id)) SIDE_SEL.ids.delete(id);
  const collapsed = JSON.parse(localStorage.getItem('collapsed') || '{}');
  const expanded = JSON.parse(localStorage.getItem('expanded') || '{}');       // Projektarchive sind erst einmal zugeklappt
  const known = new Set(S.config.agents.map((a) => a.id));
  const inGroup = new Set(groups.map((g) => g.id));
  const free = chats.filter((c) => !inGroup.has(c.group));
  const agents = S.config.agents.map((a) => ({ a, chats: free.filter((c) => c.agent_id === a.id) }));
  agents.sort((x, y) => ((y.chats[0] || {}).updated || 0) - ((x.chats[0] || {}).updated || 0));   // zuletzt genutzte Agenten zuerst
  const orphans = free.filter((c) => !known.has(c.agent_id));
  if (orphans.length) agents.push({ a: { id: '', emoji: '❔', name: t('Ohne Agent') }, chats: orphans });
  const list = h('div', { class: 'list' });
  list.addEventListener('contextmenu', (ev) => {
    if (ev.target.closest('.chatitem, .agrp')) return;
    ev.preventDefault();
    ctxMenu(ev, [[t('Neuer Ordner …'), () => newFolder([])], S.local ? [t('Neues Projekt …'), () => newProject([])] : null]);
  });
  const open = (id) => { $('side').classList.remove('open'); if (location.hash === '#/chat/' + id) draw(); else location.hash = '#/chat/' + id; };

  // Eine Zeile für einen Chat; cls bestimmt die Einrückung.
  const row = (c, cls) => {
    const el = h('div', { class: 'chatitem sub ' + cls + (c.id === cur ? ' on' : '') + (SIDE_SEL.ids.has(c.id) ? ' sel' : ''), 'data-cid': c.id },
      cls === 'arch' ? h('span', { class: 'ai', title: t('Abgeschlossen: nur lesen und durchsuchen') }, icon('history')) : null,
      h('span', { class: 't' }, c.title || t('Chat')), h('span', { class: 'tm' }, fmtWhen(c.updated)),
      h('button', { class: 'x', title: t('Löschen'), onclick: (ev) => { ev.stopPropagation(); deleteChats([c.id]); } }, '✕'));
    el.addEventListener('click', (ev) => pick(ev, c.id, open));
    el.addEventListener('contextmenu', (ev) => {
      ev.preventDefault();
      if (!SIDE_SEL.ids.has(c.id)) { SIDE_SEL.ids.clear(); SIDE_SEL.ids.add(c.id); SIDE_SEL.anchor = c.id; draw(); }
      chatMenu(ev);
    });
    return el;
  };
  const toggle = (store_, key, name) => { store_[key] = !store_[key]; localStorage.setItem(name, JSON.stringify(store_)); draw(); };
  const groupMenu = (g) => (ev) => {
    ev.preventDefault();
    ctxMenu(ev, [[t('Umbenennen'), () => renameGroup(g)],
      [g.kind === 'project' ? t('Projekt auflösen') : t('Ordner auflösen'), () => dissolveGroup(g)]]);
  };

  const draw = () => {
    const q = SIDE.filter.trim().toLowerCase();
    const hit = (c) => !q || (c.title || '').toLowerCase().includes(q);
    const rows = [];
    const projects = groups.filter((g) => g.kind === 'project');
    if (projects.length) rows.push(h('div', { class: 'slabel' }, t('Projekte')));
    for (const g of projects) {
      const main = chats.find((c) => c.id === g.chat);
      const old = chats.filter((c) => c.group === g.id && c.id !== g.chat);
      const found = old.filter(hit);
      if (q && !found.length && !g.name.toLowerCase().includes(q)) continue;
      const here = g.chat === cur || old.some((c) => c.id === cur);
      rows.push(h('div', { class: 'agrp project' + (here ? ' on' : ''), title: t('Projektchat öffnen'), oncontextmenu: groupMenu(g),
        onclick: () => { if (main) { SIDE_SEL.ids.clear(); closeFly(); open(main.id); } } },
        h('span', { class: 'em' }, icon('toolbox')), h('span', { class: 't' }, g.name),
        h('button', { class: 'flybtn' + (SIDE_SEL.fly === g.id ? ' open' : ''), 'data-gid': g.id, title: t('Archiv: frühere Chats nachschlagen'),
          onclick: (ev) => { ev.stopPropagation(); SIDE_SEL.fly = SIDE_SEL.fly === g.id ? null : g.id; draw(); } },
          q && found.length ? t('{0} Treffer', found.length) : (old.length || ''), ' ▸')));
    }
    const folders = groups.filter((g) => g.kind === 'folder');
    if (folders.length) rows.push(h('div', { class: 'slabel' }, t('Ordner')));
    for (const g of folders) {
      const all = chats.filter((c) => c.group === g.id);
      const mine = all.filter(hit);
      if (q && !mine.length) continue;
      const isOpen = q ? true : !!expanded[g.id];
      rows.push(h('div', { class: 'agrp', oncontextmenu: groupMenu(g), onclick: () => toggle(expanded, g.id, 'expanded') },
        h('span', { class: 'chev' }, isOpen ? '▾' : '▸'), h('span', { class: 'em' }, icon('folder')), h('span', { class: 't' }, g.name), h('span', { class: 'cnt' }, all.length || '')));
      if (isOpen) {
        if (!mine.length) rows.push(h('div', { class: 'chatitem sub empty-sub muted small' }, t('Leer: Chats per Rechtsklick hierher verschieben')));
        for (const c of mine) rows.push(row(c, ''));
      }
    }
    if (groups.length && agents.length) rows.push(h('div', { class: 'slabel' }, t('Chats')));
    for (const g of agents) {
      const mine = g.chats.filter(hit);
      if (q && !mine.length) continue;
      const key = g.a.id || 'none';
      const isOpen = q ? true : !collapsed[key];
      rows.push(h('div', { class: 'agrp', onclick: () => toggle(collapsed, key, 'collapsed') },
        h('span', { class: 'chev' }, isOpen ? '▾' : '▸'), h('span', { class: 'em' }, g.a.emoji), h('span', { class: 't' }, g.a.name),
        g.a.id ? h('button', { class: 'plus', title: t('Neuer Chat mit {0}', g.a.name), onclick: (ev) => { ev.stopPropagation(); act(() => newChat(g.a.id)); } }, '+') : null));
      if (isOpen) {
        if (!mine.length) rows.push(h('div', { class: 'chatitem sub empty-sub muted small', onclick: () => act(() => newChat(g.a.id)) }, t('Noch keine Chats · neu starten')));
        for (const c of mine) rows.push(row(c, ''));
      }
    }
    list.replaceChildren(...(rows.length ? rows : [h('p', { class: 'muted small pad' }, q ? t('Keine Treffer.') : t('Noch keine Agenten.'))]));
    drawFly(hit);
    selbar.style.display = SIDE_SEL.ids.size > 1 ? '' : 'none';
    selbar.textContent = t('{0} Chats ausgewählt · Rechtsklick für Aktionen', SIDE_SEL.ids.size);
  };
  // Das Archiv als eigenes Feld rechts neben der Projektzeile
  const drawFly = (hit) => {
    const before = document.querySelector('.flyout'); if (before) before.remove();
    const g = groups.find((x) => x.id === SIDE_SEL.fly && x.kind === 'project');
    if (!g) return;
    const old = chats.filter((c) => c.group === g.id && c.id !== g.chat).filter(hit);
    const fly = h('div', { class: 'flyout' },
      h('div', { class: 'fhead' }, h('b', {}, t('Archiv von „{0}“', g.name)), h('button', { class: 'x', title: t('Schließen'), onclick: closeFly }, '✕')),
      h('p', { class: 'muted small' }, t('Abgeschlossen: nur lesen und durchsuchen')),
      old.length ? old.map((c) => row(c, 'arch')) : h('p', { class: 'muted small' }, t('Noch keine früheren Chats')));
    document.body.append(fly);
    requestAnimationFrame(() => {                                        // erst jetzt steht die Liste und die Größe fest
      const btn = document.querySelector('#side .flybtn[data-gid="' + g.id + '"]');
      if (!btn) return closeFly();
      const at = btn.closest('.agrp').getBoundingClientRect(), side = $('side').getBoundingClientRect(), box = fly.getBoundingClientRect();
      const beside = side.right + box.width + 8 <= innerWidth;          // am Handy füllt die Liste den Schirm: dann darunter
      fly.style.left = (beside ? side.right + 6 : Math.max(8, innerWidth - box.width - 8)) + 'px';
      fly.style.top = Math.max(8, Math.min(beside ? at.top : at.bottom + 4, innerHeight - box.height - 8)) + 'px';
      fly.style.visibility = 'visible';
    });
  };
  SIDE_SEL.draw = draw;
  const selbar = h('div', { class: 'selbar small', style: 'display:none' });
  const search = h('input', { type: 'text', placeholder: t('Chats suchen …'), value: SIDE.filter });
  search.addEventListener('input', () => { SIDE.filter = search.value; draw(); });
  draw();
  $('side').replaceChildren(h('div', { class: 'top' }, h('button', { class: 'btn primary', onclick: () => act(() => newChat()) }, t('+ Neuer Chat')), search), list, selbar);
}

function pick(ev, id, open) {
  const sel = SIDE_SEL.ids;
  if (ev.ctrlKey || ev.metaKey) {
    sel.has(id) ? sel.delete(id) : sel.add(id);
    SIDE_SEL.anchor = id;
  } else if (ev.shiftKey) {
    const order = Array.from(document.querySelectorAll('#side [data-cid], .flyout [data-cid]')).map((e) => e.getAttribute('data-cid'));
    let from = order.indexOf(SIDE_SEL.anchor || SIDE_SEL.cur);
    if (from < 0) from = order.indexOf(id);
    const to = order.indexOf(id);
    sel.clear();
    for (const x of order.slice(Math.min(from, to), Math.max(from, to) + 1)) sel.add(x);
  } else if (sel.size && matchMedia('(hover: none)').matches) {      // am Handy: nach „Auswählen“ tippt man weitere an
    sel.has(id) ? sel.delete(id) : sel.add(id);
  } else {
    sel.clear(); SIDE_SEL.anchor = id;
    open(id);
    return;
  }
  SIDE_SEL.draw();
}

// Menü am Mauszeiger. items: [Text, Aktion, Klasse] oder eine Zeichenkette als Zwischenüberschrift.
function ctxMenu(ev, items) {
  closeCtx();
  const menu = h('div', { class: 'ctxmenu', role: 'menu' }, items.filter(Boolean).map((it) => (typeof it === 'string'
    ? h('div', { class: 'head' }, it)
    : h('button', { class: it[2] || '', role: 'menuitem', onclick: () => { closeCtx(); act(it[1]); } }, it[0]))));
  document.body.append(menu);
  const box = menu.getBoundingClientRect();
  menu.style.left = Math.max(4, Math.min(ev.clientX, innerWidth - box.width - 8)) + 'px';
  menu.style.top = Math.max(4, Math.min(ev.clientY, innerHeight - box.height - 8)) + 'px';
}
function closeCtx() { const m = document.querySelector('.ctxmenu'); if (m) { m.remove(); return true; } return false; }
document.addEventListener('pointerdown', (ev) => {
  if (!ev.target.closest('.ctxmenu')) closeCtx();
  if (SIDE_SEL.fly && !ev.target.closest('.flyout, .ctxmenu, .modal-back, .flybtn')) closeFly();
});
document.addEventListener('keydown', (ev) => {
  if (ev.key === 'Escape' && closeCtx()) return;
  if (ev.key === 'Escape' && SIDE_SEL.fly && !document.querySelector('.modal-back')) { closeFly(); SIDE_SEL.ids.clear(); SIDE_SEL.draw(); return; }
  if (document.querySelector('.modal-back') || ev.target.closest('input, textarea, select') || !SIDE_SEL.ids.size || !location.hash.startsWith('#/chat')) return;
  if (ev.key === 'Delete') { ev.preventDefault(); deleteChats(Array.from(SIDE_SEL.ids)); }
  else if (ev.key === 'Escape') { SIDE_SEL.ids.clear(); SIDE_SEL.draw(); }
});

function chatMenu(ev) {
  const ids = Array.from(SIDE_SEL.ids);
  const picked = SIDE_SEL.chats.filter((c) => ids.includes(c.id));
  const groups = SIDE_SEL.groups;
  const projectChats = new Set(groups.map((g) => g.chat).filter(Boolean));
  const movable = picked.every((c) => !projectChats.has(c.id));
  const groupOfChat = (c) => groups.find((g) => g.id === c.group);
  const inFolder = picked.some((c) => (groupOfChat(c) || {}).kind === 'folder');
  const inProject = movable && picked.some((c) => (groupOfChat(c) || {}).kind === 'project');
  const folders = groups.filter((g) => g.kind === 'folder');
  const projects = groups.filter((g) => g.kind === 'project');
  const move = (gid) => async () => {
    const g = groups.find((x) => x.id === gid);
    const main = g && g.kind === 'project' ? SIDE_SEL.chats.find((c) => c.id === g.chat) : null;
    if (main && !(await okOnline(main.agent_id, ids))) return;
    await api('POST', '/api/chats/move', { ids, group: gid }); afterChange();
  };
  ctxMenu(ev, [
    ids.length > 1 ? t('{0} Chats ausgewählt', ids.length) : null,
    ids.length === 1 ? [t('Umbenennen'), () => renameChat(picked[0])] : null,
    movable ? t('In Ordner verschieben') : null,
    ...(movable ? folders.filter((g) => picked.some((c) => c.group !== g.id)).map((g) => [g.name, move(g.id), 'ind']) : []),
    movable ? [t('Neuer Ordner …'), () => newFolder(ids), 'ind'] : null,
    inFolder ? [t('Aus dem Ordner nehmen'), move('')] : null,
    movable ? t('Projekt') : null,
    ...(movable ? projects.filter((g) => picked.some((c) => c.group !== g.id)).map((g) => [t('Zu „{0}“ hinzufügen', g.name), move(g.id), 'ind']) : []),
    movable && S.local ? [t('Neues Projekt daraus …'), () => newProject(ids), 'ind'] : null,
    inProject ? [t('Aus dem Projekt nehmen'), move('')] : null,
    matchMedia('(hover: none)').matches ? [t('Auswählen'), () => SIDE_SEL.draw()] : null,
    [t('Löschen'), () => deleteChats(ids), 'bad'],
  ]);
}

// Nach Änderungen an Ordnern, Projekten oder Chats: Liste und, falls betroffen, den offenen Chat neu zeigen.
function afterChange() { SIDE_SEL.ids.clear(); render(); }

async function deleteChats(ids) {
  const picked = SIDE_SEL.chats.filter((c) => ids.includes(c.id));
  let text = ids.length === 1 ? t('Chat „{0}“ löschen?', picked[0].title || t('Chat')) : t('{0} Chats endgültig löschen?', ids.length);
  const gone = SIDE_SEL.groups.filter((g) => ids.includes(g.chat)).map((g) => g.name);
  if (gone.length) text += '\n\n' + t('Darunter ist der Projektchat von „{0}“. Das Projekt wird aufgelöst, die früheren Chats und der Arbeitsordner bleiben erhalten.', gone.join('“, „'));
  if (!(await ask(text))) return;
  await act(async () => {
    await api('POST', '/api/chats/delete', { ids });
    if (ids.includes(SIDE_SEL.cur)) location.hash = '#/chat';
    afterChange();
  });
}
async function renameChat(c) {
  const nt = await askText(t('Titel des Chats'), c.title);
  if (nt && nt.trim()) { await api('PUT', '/api/chats/' + c.id, { title: nt }); afterChange(); }
}
async function renameGroup(g) {
  const nt = await askText(t('Name'), g.name);
  if (nt && nt.trim()) { await api('PUT', '/api/groups/' + g.id, { name: nt }); afterChange(); }
}
async function dissolveGroup(g) {
  const text = g.kind === 'project'
    ? t('Projekt „{0}“ auflösen? Es wird kein Chat gelöscht. Projektchat und frühere Chats stehen danach wieder einzeln in der Liste, der Arbeitsordner bleibt.', g.name)
    : t('Ordner „{0}“ auflösen? Die Chats darin bleiben erhalten.', g.name);
  if (await ask(text, t('Auflösen'), false)) { await api('DELETE', '/api/groups/' + g.id); afterChange(); }
}
async function newFolder(ids) {
  const name = await askText(t('Name des Ordners'), '');
  if (name && name.trim()) {
    const g = await api('POST', '/api/groups', { kind: 'folder', name, ids });
    const open = JSON.parse(localStorage.getItem('expanded') || '{}'); open[g.id] = true; localStorage.setItem('expanded', JSON.stringify(open));
    afterChange();
  }
}
// Archivchats gehen als Kurzfassung an das Modell des Projektchats. Liegt es im Internet, fragt LokalAgent vorher.
async function okOnline(agentId, ids) {
  const provOf = (aid) => S.config.providers.find((p) => p.id === (agentOf(aid) || {}).provider);
  const prov = provOf(agentId);
  if (!prov || !prov.online) return true;
  const local = SIDE_SEL.chats.filter((c) => ids.includes(c.id) && !(provOf(c.agent_id) || {}).online).length;
  if (ids.length && !local) return true;
  const what = ids.length ? t('{0} bisher lokale Chats gehen dann als Kurzfassung und Ausschnitte an „{1}“.', local, prov.name)
    : t('Was du später in dieses Projekt legst, geht als Kurzfassung und Ausschnitte an „{0}“.', prov.name);
  return ask(t('Dieses Projekt arbeitet mit einem Online-Anbieter.') + '\n\n' + what, t('Fortfahren'), false);
}
async function newProject(ids) {
  const first = SIDE_SEL.chats.find((c) => ids.includes(c.id));
  const d = await dialog((close) => {
    const name = h('input', { type: 'text' });
    const agent = h('select', { value: (first && agentOf(first.agent_id) ? first.agent_id : (localStorage.getItem('agent') || S.config.agents[0].id)) },
      S.config.agents.map((a) => h('option', { value: a.id }, a.emoji + ' ' + a.name)));
    const path = h('input', { type: 'text', placeholder: t('Leer lassen: neuer Ordner „Arbeitsordner - Projekt Name“') });
    const browse = h('button', { class: 'btn', onclick: () => act(async () => { const r = await api('POST', '/api/pick-folder', {}); if (r.path) path.value = r.path; }) }, t('Auswählen …'));
    const ok = () => close({ name: name.value, agent_id: agent.value, workspace: path.value });
    name.addEventListener('keydown', (e) => { if (e.key === 'Enter') ok(); });
    return [h('h2', {}, t('Neues Projekt')),
      ids.length ? h('p', { class: 'muted small' }, t('{0} Chats werden zum Archiv des Projekts: lesbar und durchsuchbar, aber abgeschlossen. Du kannst sie jederzeit wieder herausnehmen.', ids.length)) : null,
      h('div', { class: 'stack' }, field(t('Name'), name), field(t('Agent'), agent),
        field(t('Arbeitsordner'), h('div', { class: 'row', style: 'flex-wrap:nowrap' }, path, browse))),
      h('div', { class: 'row', style: 'justify-content:flex-end;margin-top:14px' },
        h('button', { class: 'btn', onclick: () => close(null) }, t('Abbrechen')), h('button', { class: 'btn primary', onclick: ok }, t('Anlegen')))];
  });
  if (!d || !d.name.trim()) return;
  if (!(await okOnline(d.agent_id, ids))) return;
  const g = await api('POST', '/api/groups', { kind: 'project', ids, ...d });
  SIDE_SEL.ids.clear();
  if (location.hash === '#/chat/' + g.chat) render(); else location.hash = '#/chat/' + g.chat;
}

// Zeigt, was der Projektchat über die früheren Chats weiß.
async function showKnowledge(g) {
  const r = await api('GET', '/api/groups/' + g.id + '/knowledge');
  await dialog((close) => [h('h2', {}, t('Projektwissen')),
    h('p', {}, t('Das bekommt der Projektchat bei jeder Frage mit: von jedem früheren Chat eine Kurzfassung. Einzelheiten kann er im Chat selbst nachschlagen.')),
    h('div', { class: 'knowledge' }, r.chats.length
      ? r.chats.map((c) => h('details', { open: true }, h('summary', {}, c.title || t('Chat'), c.done ? null : h('span', { class: 'muted small' }, ' · ' + t('noch nicht zusammengefasst'))), md(c.brief || t('(leer)'))))
      : h('p', { class: 'muted' }, t('Noch keine früheren Chats.'))),
    h('div', { class: 'row', style: 'justify-content:flex-end;margin-top:14px' }, h('button', { class: 'btn primary', onclick: () => close(true) }, t('OK')))]);
}

VIEWS.chat = async (main, id) => {
  if (!id) {                      // Beim Öffnen direkt den zuletzt benutzten Chat zeigen, keinen neuen anlegen
    const { chats } = await api('GET', '/api/chats');
    if (chats.length) { location.replace('#/chat/' + chats[0].id); return; }
  }
  await renderSide(id);
  if (!id) {
    main.append(h('div', { class: 'empty' }, h('div', { class: 'big' }, '💬'), h('h1', {}, 'LokalAgent'),
      h('p', {}, t('Wähle links einen Chat oder starte einen neuen mit einem Agenten.')),
      h('button', { class: 'btn primary', onclick: () => act(() => newChat()) }, t('Neuer Chat'))));
    return;
  }
  CH = await api('GET', '/api/chats/' + id);
  const ag = agentOf(CH.agent_id);
  if (!ag) throw new Error(t('Der Agent dieses Chats existiert nicht mehr.'));
  localStorage.setItem('agent', ag.id);
  const prov = S.config.providers.find((p) => p.id === ag.provider);
  const modelName = ag.model ? ag.model.split(/[\\/]/).pop() : t('(kein Modell)');
  const meter = h('button', { class: 'btn small', id: 'meter', title: t('Woraus besteht der Kontext?'), onclick: toggleCtx }, t('Kontext …'));
  CTX.info = null; CTX.open = false;
  const group = SIDE_SEL.groups.find((g) => g.id === CH.group);
  const project = group && group.kind === 'project' ? group : null;
  const isMain = !!project && project.chat === CH.id;
  const msgs = h('div', { class: 'msgs', id: 'msgs' });
  const ta = h('textarea', { id: 'input', rows: 1, placeholder: t('Nachricht eingeben …') });
  const sendBtn = h('button', { class: 'btn primary', id: 'sendbtn' }, t('Senden'));
  // ----- Anhänge: Knopf, Einfügen mit Strg+V, Ziehen und Ablegen
  const ATT = [];       // { kind: 'image', url, name } oder { kind: 'file', name, text }
  const tray = h('div', { class: 'tray', style: 'display:none' });
  const pathNote = h('div', { class: 'muted small', style: 'display:none;max-width:840px;margin:0 auto 8px;padding-left:6px' }, t('Die Datei wird nicht kopiert. Genau diese Datei wird für den Agenten freigegeben und steht danach in seinen Einstellungen unter „Weitere freigegebene Ordner“.'));
  const fileIn = h('input', { type: 'file', multiple: true, style: 'display:none', accept: 'image/*,.txt,.md,.csv,.tsv,.json,.xml,.yaml,.yml,.toml,.ini,.log,.py,.js,.ts,.html,.css,.sql,.sh,.ps1,.bat,.c,.cpp,.h,.java,.cs,.go,.rs,.tex,.bib,.rtf' });
  const attBtn = h('button', { class: 'btn attach', title: t('Datei oder Bild anhängen (auch mit Strg+V einfügen oder hierher ziehen)'), onclick: () => pickFiles() }, (() => {
    const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('class', 'clip'); s.setAttribute('aria-hidden', 'true');
    s.innerHTML = '<path d="M21.4 11.1l-9.2 9.2a6 6 0 0 1-8.5-8.5l9.2-9.2a4 4 0 0 1 5.7 5.7l-9.2 9.2a2 2 0 0 1-2.8-2.8l8.5-8.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>';
    return s;
  })());
  const drawTray = () => {
    tray.replaceChildren(...ATT.map((a, i) => h('div', { class: 'att' },
      a.kind === 'image' ? h('img', { src: a.url, alt: a.name }) : h('span', { class: 'chip', title: a.path || a.name }, '📄 ' + a.name),
      h('button', { class: 'x', title: t('Entfernen'), onclick: () => { ATT.splice(i, 1); drawTray(); } }, '✕'))));
    tray.style.display = ATT.length ? '' : 'none';
    pathNote.style.display = ATT.some((a) => a.kind === 'path') ? '' : 'none';
  };
  // Am Rechner selbst: Auswahlfenster des Systems. Die Datei wird nicht kopiert, nur ihr Pfad für den Agenten freigegeben.
  const pickFiles = async () => {
    if (!S.local) return fileIn.click();
    try {
      const r = await api('POST', '/api/pick-files', {});
      for (const f of r.files) if (!ATT.some((a) => a.path === f.path)) ATT.push({ kind: 'path', path: f.path, name: f.name });
      drawTray();
    } catch (e) {
      if (e.status === 501) fileIn.click(); else toast(e.message, true);
    }
  };
  const addFiles = async (list) => {
    for (const f of Array.from(list)) {
      try {
        if (f.type.startsWith('image/')) {
          if (ATT.filter((a) => a.kind === 'image').length >= 6) { toast(t('Höchstens 6 Bilder je Nachricht.'), true); continue; }
          ATT.push({ kind: 'image', url: await shrinkImage(f), name: f.name || t('Bild') });
        } else {
          if (ATT.filter((a) => a.kind === 'file').length >= 8) { toast(t('Höchstens 8 Dateien je Nachricht.'), true); continue; }
          if (f.size > 400000) { toast(t('{0} ist zu groß (höchstens 400 KB Text).', f.name), true); continue; }
          const text = await f.text();
          if (text.includes('\u0000') || text.includes('���')) { toast(t('{0} ist keine Textdatei. Gelesen werden Text, Code und Bilder (PDF und Office-Dateien noch nicht).', f.name), true); continue; }
          ATT.push({ kind: 'file', name: f.name, text });
        }
      } catch (e) { toast(t('{0}: {1}', f.name || t('Datei'), e.message), true); }
    }
    drawTray();
    if (ATT.some((a) => a.kind === 'image') && !ag.vision) toast(t('Hinweis: Dieser Agent hat kein Bildverständnis eingestellt. Einschalten unter Agenten → Bildverständnis.'), true);
  };
  fileIn.addEventListener('change', () => { addFiles(fileIn.files); fileIn.value = ''; });
  ta.addEventListener('paste', (ev) => {
    const files = Array.from((ev.clipboardData && ev.clipboardData.files) || []);
    if (files.length) { ev.preventDefault(); addFiles(files); }
  });
  const dropZone = () => document.getElementById('composer');
  const sugg = h('div', { class: 'suggest', style: 'display:none' });
  const status = h('div', { class: 'status', id: 'status' });
  const permCls = S.perm_classes.find((p) => p.id === ag.permission);
  main.append(
    h('div', { class: 'chathead' },
      h('button', { class: 'btn small menu-btn', title: t('Chatliste ein- oder ausblenden'), onclick: toggleSide }, '☰'),
      h('span', { style: 'font-size:22px' }, ag.emoji), h('b', {}, ag.name),
      h('span', { class: 'badge p' + ag.permission, title: permCls.text }, t('Klasse {0} · {1}', ag.permission, permCls.name)),
      LOCK = h('button', { class: 'badge lock', style: 'display:none', onclick: () => act(showPrivate),
        oncontextmenu: (ev) => { ev.preventDefault(); act(showPrivate); } }),
      h('span', { class: 'muted small' }, (prov ? prov.name : '?') + ' · ' + modelName),
      project ? h('span', { class: 'badge', title: isMain ? t('Arbeitsordner: {0}', project.workspace) : t('Abgeschlossen') }, isMain ? t('Projekt „{0}“', project.name) : t('Archiv von „{0}“', project.name)) : null,
      isMain ? h('button', { class: 'btn small', title: t('Ansehen, was der Projektchat über die früheren Chats weiß'), onclick: () => act(() => showKnowledge(project)) }, icon('history'), ' ', t('Projektwissen')) : null,
      h('span', { class: 'grow' }), (ag.tools || []).some((n) => n.startsWith('browser_')) ? h('button', { class: 'btn small', title: t('Browser-Ansicht ein- oder ausblenden'), onclick: () => (BV.panel && BV.panel.style.display !== 'none' ? BV.hide() : BV.show(ag.id)) }, icon('monitor')) : null, meter,
      h('button', { class: 'btn small', title: t('Titel ändern'), onclick: () => act(async () => { const nt = await askText(t('Titel des Chats'), CH.title); if (nt && nt.trim()) { await api('PUT', '/api/chats/' + CH.id, { title: nt }); CH.title = nt; renderSide(CH.id); } }) }, icon('edit')),
      h('button', { class: 'btn small', title: t('Diesen Ablauf als wiederverwendbaren Skill speichern'), onclick: () => {
        if (ag.permission < 2) return toast(t('Zum Speichern braucht der Agent Rechteklasse 2 oder 3.'), true);
        ta.value = t('Fasse den bisherigen Ablauf dieses Chats als wiederverwendbaren Skill zusammen: kurzer Name, Beschreibung in einem Satz (wann man sie nutzt) und nummerierte Schritte. Speichere sie mit save_skill.');
        send();
      } }, skillIcon(), ' ', t('Als Skill speichern'))),
    msgs,
    h('div', { class: 'composer', id: 'composer' }, sugg, status, tray, pathNote, h('div', { class: 'box' }, attBtn, ta, sendBtn), fileIn));

  // Archivchat eines Projekts: alles lesbar, aber statt des Eingabefelds steht der Weg zum Projektchat.
  if (CH.archived && project) {
    $('composer').classList.add('archived');
    $('composer').append(h('div', { class: 'arch' },
      h('p', {}, t('Dieser Chat gehört zum Projekt „{0}“ und ist abgeschlossen. Sein Inhalt steht dem Projektchat zusammengefasst und durchsuchbar zur Verfügung.', project.name)),
      h('div', { class: 'row', style: 'justify-content:center' },
        h('button', { class: 'btn primary', onclick: () => { location.hash = '#/chat/' + project.chat; } }, t('Zum Projektchat')),
        h('button', { class: 'btn', onclick: () => act(async () => { await api('POST', '/api/chats/move', { ids: [CH.id], group: '' }); afterChange(); }) }, t('Aus dem Projekt nehmen')))));
  }

  // Leerer Chat: Begrüßung und Auswahl der eigenen Skills. Die Auswahl füllt nur das Eingabefeld, gesendet wird erst mit Enter.
  const emptyChat = () => {
    const fill = (text) => { ta.value = text; ta.dispatchEvent(new Event('input')); ta.focus(); const i = text.indexOf('…'); if (i >= 0) ta.setSelectionRange(i, i + 1); else ta.setSelectionRange(text.length, text.length); };
    const skills = (S.skills || []).slice().sort((a, b) => (a.name || a.slug).localeCompare(b.name || b.slug));
    // Eigenes Dropdown, damit die Liste immer nach unten aufgeht (ein natives Select öffnet bei wenig Platz nach oben).
    const list = h('div', { class: 'skmenu', role: 'listbox', hidden: true }, skills.map((s) => h('button', { class: 'skopt', role: 'option', title: s.description || '', onclick: () => { close(); fill('/' + s.slug + ' '); } }, s.name || ('/' + s.slug))));
    const btn = h('button', { class: 'skpick', 'aria-haspopup': 'listbox', 'aria-expanded': 'false', onclick: (ev) => { ev.stopPropagation(); list.hidden ? open() : close(); } }, h('span', {}, t('Skill wählen …')), icon('chevron'));
    const onDoc = (ev) => { if (!list.contains(ev.target)) close(); };
    const open = () => { list.hidden = false; btn.setAttribute('aria-expanded', 'true'); setTimeout(() => document.addEventListener('click', onDoc), 0); };
    const close = () => { list.hidden = true; btn.setAttribute('aria-expanded', 'false'); document.removeEventListener('click', onDoc); };
    const pickSkill = h('div', { class: 'skdd' }, btn, list);
    const old = isMain ? SIDE_SEL.chats.filter((c) => c.group === project.id && c.id !== CH.id).length : 0;
    return h('div', { class: 'empty' }, h('div', { class: 'big' }, ag.emoji), h('div', { class: 'who' }, isMain ? project.name : ag.name), h('p', {}, t('Womit kann ich helfen?')),
      isMain ? h('p', { class: 'muted small' }, t('Frühere Chats im Projekt: {0}. Arbeitsordner: {1}', old, project.workspace)) : null,
      skills.length ? h('div', { class: 'skl' }, pickSkill) : null);
  };
  const showMsgs = () => {
    msgs.replaceChildren();
    if (!CH.messages.length && !CH.run_id) msgs.append(emptyChat());
    renderMessages(msgs, CH.messages, CH.summary);
    msgs.scrollTop = msgs.scrollHeight;
  };
  showMsgs(); drawLock();
  api('GET', '/api/chats/' + id + '/context').then(setMeter).catch(() => { /* Anzeige ist optional */ });

  // Während eine Antwort läuft: Mit Text im Feld wird die Nachricht eingereiht (und danach gesendet), ohne Text stoppt der Knopf.
  const hasInput = () => !!ta.value.trim() || ATT.length > 0;
  const setBusy = (b) => {
    BUSY = b;
    sendBtn.textContent = b ? (hasInput() ? t('Einreihen') : t('Stopp')) : t('Senden'); sendBtn.classList.toggle('danger', b && !hasInput()); ta.disabled = false;
    const hd = main.querySelector('.chathead'); if (hd) hd.classList.toggle('busy', b);   // Laufbalken oben
  };
  const qnote = h('div', { class: 'qnote small', style: 'display:none' });
  const drawQueue = () => {
    qnote.style.display = QUEUE.length ? '' : 'none';
    qnote.replaceChildren(h('span', {}, t('Eingereiht ({0}): wird nach der laufenden Antwort gesendet.', QUEUE.length)), ' ',
      h('span', { class: 'muted' }, QUEUE.map((q) => q.text).filter(Boolean).join(' · ').slice(0, 120)), ' ',
      h('button', { class: 'btn small', onclick: () => { QUEUE.length = 0; drawQueue(); } }, t('Verwerfen')));
  };
  $('composer').insertBefore(qnote, tray);
  dockRoom.observe($('composer'));      // meldet auch, wenn das Feld beim Seitenwechsel verschwindet
  async function stopRun() {
    if (!live) return;
    sendBtn.textContent = t('Stoppt …'); sendBtn.disabled = true; setTimeout(() => { sendBtn.disabled = false; }, 4000);
    await act(() => api('POST', '/api/runs/' + live.runId + '/stop', {}));
  }
  async function send() {
    if (live) {
      if (!hasInput()) return stopRun();
      QUEUE.push({ text: ta.value.trim(), att: ATT.splice(0) }); drawTray(); drawQueue();
      ta.value = ''; ta.style.height = ''; sugg.style.display = 'none'; setBusy(true);
      return;
    }
    const text = ta.value.trim(); if (!text && !ATT.length) return;
    const sent = ATT.splice(0); drawTray();
    ta.value = ''; ta.style.height = ''; sugg.style.display = 'none';
    await doSend(text, sent);
  }
  flushHook = () => {
    if (!QUEUE.length || live) return;
    const q = QUEUE.splice(0); drawQueue();
    doSend(q.map((x) => x.text).filter(Boolean).join('\n\n'), q.flatMap((x) => x.att));
  };
  async function doSend(text, sent) {
    await act(async () => {
      const r = await api('POST', '/api/chats/' + CH.id + '/send', { text, images: sent.filter((a) => a.kind === 'image').map((a) => a.url),
        files: sent.filter((a) => a.kind === 'file').map((a) => ({ name: a.name, text: a.text })), paths: sent.filter((a) => a.kind === 'path').map((a) => a.path) });
      if (msgs.querySelector('.empty')) msgs.replaceChildren();
      const bub = { content: text || t('Siehe Anhang.'), localImages: sent.filter((a) => a.kind === 'image').map((a) => a.url), files: sent.filter((a) => a.kind !== 'image').map((a) => a.name) };
      CH.messages.push({ role: 'user', content: bub.content });
      msgs.append(userBubble(bub));
      setBusy(true); attach(r.run_id, msgs, status, meter, setBusy, ag);
    });
  }
  sendBtn.addEventListener('click', send);
  const dz = dropZone();
  dz.addEventListener('dragover', (ev) => { if (ev.dataTransfer && Array.from(ev.dataTransfer.types).includes('Files')) { ev.preventDefault(); dz.classList.add('drop'); } });
  dz.addEventListener('dragleave', () => dz.classList.remove('drop'));
  dz.addEventListener('drop', (ev) => { ev.preventDefault(); dz.classList.remove('drop'); if (ev.dataTransfer.files.length) addFiles(ev.dataTransfer.files); });
  ta.addEventListener('input', () => {
    ta.style.height = 'auto'; ta.style.height = Math.min(200, ta.scrollHeight) + 'px';
    const m = ta.value.match(/^\/([a-z0-9-]*)$/);
    const list = m ? S.skills.filter((s) => s.slug.startsWith(m[1])) : [];
    sugg.replaceChildren(...list.slice(0, 8).map((s, i) => h('div', { class: i ? '' : 'on', onclick: () => { ta.value = '/' + s.slug + ' '; sugg.style.display = 'none'; ta.focus(); } }, h('b', {}, '/' + s.slug), ' ', h('span', { class: 'muted' }, s.description))));
    sugg.style.display = list.length ? '' : 'none';
  });
  ta.addEventListener('input', () => { if (BUSY) setBusy(true); });      // Beschriftung: „Stopp“ oder „Einreihen“
  ta.addEventListener('keydown', (ev) => {
    const empty = !hasInput();
    // Offene Freigabe und leeres Feld: Enter erlaubt, Esc lehnt ab (ohne zur Maus greifen zu müssen)
    if (live && live.approval && empty && (ev.key === 'Enter' || ev.key === 'Escape') && !ev.isComposing) {
      ev.preventDefault(); ev.key === 'Enter' ? live.approval.allow() : live.approval.deny(); return;
    }
    if (ev.key === 'Escape' && live && empty) { ev.preventDefault(); stopRun(); return; }
    if (ev.key === 'Tab' && sugg.style.display !== 'none') { ev.preventDefault(); sugg.firstChild.click(); }
    else if (ev.key === 'Enter' && !ev.shiftKey && !ev.isComposing) {
      ev.preventDefault();
      if (sugg.style.display !== 'none') sugg.firstChild.click();
      else if (live && empty) return;       // Enter stoppt nie: dafür gibt es den Knopf oder Esc
      else send();
    }
  });
  QUEUE.length = 0;
  if (CH.run_id) { setBusy(true); attach(CH.run_id, msgs, status, meter, setBusy, ag); }
  ta.focus();
};

/* Skill-Piktogramm (eigene Zeichnung): schlichter Funke aus einer Linie. Die Farbe kommt vom Text und passt sich dem Design an. */
function skillIcon() {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('class', 'sk'); s.setAttribute('aria-hidden', 'true');
  s.innerHTML = '<path d="M12 3l2 7 7 2-7 2-2 7-2-7-7-2 7-2z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>';
  return h('span', { class: 'skill-ico' }, s);
}

/* Vom Agenten gezeigte Dateien: Bilder als Vorschau (Klick: groß), andere Dateien zum Herunterladen */
function mediaBox(media) {
  const url = (it) => '/api/chats/' + CH.id + '/media/' + it.id + (it.kind === 'file' ? '?n=' + encodeURIComponent(it.name) : '');
  return h('div', { class: 'media' }, media.map((it) => it.kind === 'image'
    ? h('figure', {}, h('img', { src: url(it), class: 'mimg', alt: it.name, onclick: () => lightbox(url(it)) }), h('figcaption', { class: 'small muted' }, it.caption || it.name))
    : h('a', { class: 'chip mfile', href: url(it), download: it.name }, '📄 ' + it.name + ' (' + (it.size > 1048576 ? (it.size / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(it.size / 1024)) + ' KB') + ') ⬇')));
}

function lightbox(src) {
  const box = h('div', { class: 'lightbox', onclick: () => box.remove() }, h('img', { src }));
  document.body.append(box);
}
function userBubble(m) {
  const imgs = (m.localImages || (m.images || []).map((n) => '/api/chats/' + CH.id + '/img/' + n));
  const att = imgs.length || (m.files || []).length ? h('div', { class: 'atts' },
    imgs.map((s) => h('img', { src: s, class: 'thumb', onclick: () => lightbox(s) })),
    (m.files || []).map((n) => h('span', { class: 'chip' }, '📄 ' + n))) : null;
  return h('div', { class: 'msg user' }, h('div', { class: 'bubble' }, att, m.display || m.content));
}

/* Bild verkleinern: längste Seite höchstens 1600 Pixel, als JPEG. So bleiben Screenshots klein und passen in den Kontext. */
async function shrinkImage(file) {
  // Als Data-URL einlesen: Die Inhaltsrichtlinie erlaubt nur 'self' und data:, keine blob:-Adressen.
  const url = await new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = () => rej(new Error(t('Datei nicht lesbar'))); r.readAsDataURL(file); });
  try {
    const img = await new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = () => rej(new Error(t('Bild nicht lesbar'))); i.src = url; });
    const k = Math.min(1, 1600 / Math.max(img.naturalWidth, img.naturalHeight));
    const c = document.createElement('canvas'); c.width = Math.max(1, Math.round(img.naturalWidth * k)); c.height = Math.max(1, Math.round(img.naturalHeight * k));
    const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); g.drawImage(img, 0, 0, c.width, c.height);
    const out = c.toDataURL('image/jpeg', 0.85);
    if (out.length > 5500000) throw new Error(t('Bild zu groß'));
    return out;
  } catch (e) { throw e; }
}

function toolSummary(name, args) {
  const tl = S.tools.find((x) => x.name === name);
  const first = Object.values(args || {})[0];
  return (tl ? tl.label : name) + (first !== undefined ? ': ' + String(first).slice(0, 100) : '');
}
function toolDetail(name, a) {
  if (name === 'run_command' || name === 'run_powershell') return a.command || '';
  if (name === 'write_file') return (a.path || '') + '\n' + String(a.content || '').slice(0, 1500);
  if (name === 'edit_file') return '- ' + String(a.old || '').slice(0, 700) + '\n+ ' + String(a.new || '').slice(0, 700);
  return '';
}
const stateTxt = () => ({ wait: t('wartet'), ask: t('wartet auf Freigabe'), run: t('läuft …'), ok: t('fertig'), err: t('Fehler'), deny: t('abgelehnt'), abort: t('abgebrochen') });
function toolCard(name, args, summary, detail, purpose) {
  const st = h('span', { class: 'st muted' }, stateTxt().wait);
  const head = h('div', { class: 'th' }, h('span', { class: 'tic' }, icon({ read_file: 'file', list_dir: 'folder', search_files: 'search', write_file: 'edit', edit_file: 'edit', run_command: 'terminal', run_powershell: 'terminal', web_search: 'web', web_fetch: 'web', use_skill: 'skills', save_skill: 'skills', search_history: 'history', show_file: 'image', view_file: 'image' }[name] || (name.startsWith('browser_') ? 'monitor' : 'toolbox'))), h('span', { class: 's' }, summary || toolSummary(name, args)), st);
  const el = h('div', { class: 'tool' }, head);
  if (purpose) el.append(h('div', { class: 'purpose' }, h('b', {}, t('Zweck: ')), purpose));
  const det = detail || toolDetail(name, args);
  if (det) el.append(h('pre', {}, det));
  const card = {
    el,
    set(state) { el.classList.remove('run', 'ok', 'err', 'deny', 'ask'); if (state !== 'wait') el.classList.add(state === 'abort' ? 'deny' : state); st.textContent = stateTxt()[state]; },
    result(ok, text, media) {
      el.querySelector('.ap') && el.querySelector('.ap').remove();
      if (media && media.length) el.append(mediaBox(media));
      const denied = text.startsWith(t('Der Nutzer hat die Ausführung abgelehnt.').replace(/\.$/, '')) || /^Der Nutzer hat die Ausführung abgelehnt/.test(text);
      const aborted = text === t('Abgebrochen.') || text === 'Abgebrochen.';
      card.set(ok ? 'ok' : aborted ? 'abort' : denied ? 'deny' : 'err');
      el.append(h('details', {}, h('summary', { class: 'small muted', style: 'padding:4px 10px;cursor:pointer' }, t('Ergebnis')), h('pre', {}, text)));
    },
    undo(id) {
      if (!id || !CH) return;
      const cid = CH.id;
      const btn = h('button', { class: 'btn small undo', title: t('Die Datei auf den Stand vor diesem Auftrag zurücksetzen') }, t('Rückgängig'));
      btn.addEventListener('click', () => act(async () => {
        let r = await api('POST', '/api/chats/' + cid + '/undo', { id });
        if (r.changed) {
          if (!(await ask(r.message + ' ' + t('Trotzdem auf den Stand vor dem Auftrag zurücksetzen? Die späteren Änderungen gehen verloren.')))) return;
          r = await api('POST', '/api/chats/' + cid + '/undo', { id, force: true });
        }
        btn.disabled = true; btn.textContent = t('Zurückgesetzt');
        toast(t('Wiederhergestellt: {0}', r.path));
      }));
      el.append(h('div', { class: 'undorow' }, btn));
    },
  };
  return card;
}
function assistantBlock(m) {
  const ag = (typeof CH !== 'undefined' && CH && agentOf(CH.agent_id)) || null;
  const el = h('div', { class: 'msg assistant' }, h('div', { class: 'who' }, h('span', { class: 'av' }, ag ? ag.emoji : '🤖'), ag ? ag.name : t('Agent')));
  const think = h('details', { class: 'think', style: 'display:none' }, h('summary', {}, t('Gedanken')), h('div'));
  const body = h('div', { class: 'bubble' });
  el.append(think, body);
  const api_ = {
    el, body,
    setThink(s) { think.style.display = s ? '' : 'none'; think.lastChild.textContent = s; },
    // Inkrementell: Fertige Absätze (bis zur letzten Leerzeile außerhalb eines Codeblocks) werden nur einmal umgewandelt,
    // beim Streamen wird nur der offene Rest neu gezeichnet. Sonst wüchse der Aufwand mit jeder Zeichenfolge quadratisch.
    setText(s) {
      s = s || '';
      if (!s) { const o = body.querySelector('.md'); if (o) o.remove(); st = { text: '', cut: 0, root: null, nodes: 0 }; return; }
      if (s === st.text) return;
      if (!s.startsWith(st.text.slice(0, st.cut)) || !st.root || !st.root.isConnected) {      // kein Anhängen: ganz neu
        const o = body.querySelector('.md'); if (o) o.remove();
        st = { text: '', cut: 0, root: h('div', { class: 'md' }), nodes: 0 }; body.prepend(st.root);
      }
      let cut = st.cut, pos = st.cut;
      const re = /\n\s*\n/g; re.lastIndex = cut;
      let mm, fences = (s.slice(0, cut).match(/^```/gm) || []).length;
      while ((mm = re.exec(s))) {
        const end = mm.index + mm[0].length;
        fences += (s.slice(pos, end).match(/^```/gm) || []).length;
        pos = end;
        if (fences % 2 === 0) cut = end;       // nur außerhalb eines Codeblocks trennen
      }
      if (cut > st.cut) {
        const part = md(s.slice(st.cut, cut));
        while (st.root.childNodes.length > st.nodes) st.root.lastChild.remove();
        st.root.append(...Array.from(part.childNodes)); st.nodes = st.root.childNodes.length; st.cut = cut;
      }
      while (st.root.childNodes.length > st.nodes) st.root.lastChild.remove();
      const tail = md(s.slice(st.cut));
      st.root.append(...Array.from(tail.childNodes));
      st.text = s;
    },
  };
  let st = { text: '', cut: 0, root: null, nodes: 0 };
  if (m) { api_.setThink(m.reasoning || ''); api_.setText(m.content || ''); }
  return api_;
}
const CTX = { info: null, open: false };
const ctxParts = () => ({
  system: [t('Systemprompt'), '#6366f1'], skills: [t('Skill-Liste'), '#a855f7'], tools: [t('Werkzeugbeschreibungen'), '#f59e0b'],
  summary: [t('Zusammenfassung früherer Runden'), '#14b8a6'], user: [t('Deine Nachrichten'), '#00b96b'],
  assistant: [t('Antworten des Agenten'), '#3b82f6'], tool: [t('Werkzeugergebnisse'), '#ef4444'],
});
const fmtN = (n) => Math.round(n).toLocaleString(loc());
function setMeter(info) {
  CTX.info = info;
  const m = $('meter'); if (!m || !info) return;
  const pct = Math.min(100, Math.round(100 * info.used / info.limit));
  m.textContent = t('Kontext {0} %', pct);
  m.style.color = pct >= 80 ? 'var(--warn)' : '';
  if (CTX.open) drawCtx();
}
function toggleCtx() { CTX.open = !CTX.open; if (CTX.open) drawCtx(); else { const p = $('ctxpop'); if (p) p.remove(); } }
function drawCtx() {
  const old = $('ctxpop'); if (old) old.remove();
  const info = CTX.info; if (!info) return;
  const pct = (n) => (100 * n / info.limit);
  const CP = ctxParts();
  const rows = Object.keys(CP).filter((k) => info.parts[k] > 0);
  const free = Math.max(0, info.limit - info.used);
  const sum = CH && CH.summary && CH.summary.text ? CH.summary : null;
  $('main').append(h('div', { class: 'ctxpop', id: 'ctxpop' },
    h('div', { class: 'row sp' }, h('b', {}, t('Kontext')), h('button', { class: 'btn small', onclick: toggleCtx }, '✕')),
    h('div', { class: 'small muted' }, t('{0} von {1} Token belegt ({2} %)', fmtN(info.used), fmtN(info.limit), Math.round(pct(info.used)))),
    h('div', { class: 'ctxbar' }, rows.map((k) => h('i', { title: CP[k][0], style: 'width:' + pct(info.parts[k]) + '%;background:' + CP[k][1] }))),
    rows.map((k) => h('div', { class: 'ctxrow' }, h('span', { class: 'sw', style: 'background:' + CP[k][1] }), CP[k][0],
      h('span', { class: 'n' }, fmtN(info.parts[k]) + ' · ' + num(pct(info.parts[k]).toFixed(1)) + ' %'))),
    h('div', { class: 'ctxrow' }, h('span', { class: 'sw', style: 'background:var(--panel2);border:1px solid var(--line)' }), t('Frei'),
      h('span', { class: 'n' }, fmtN(free) + ' · ' + num(pct(free).toFixed(1)) + ' %')),
    h('p', { class: 'muted small', style: 'margin:10px 0 0' }, t('Schätzwerte (etwa 3 Zeichen je Token). Ab 65 % fasst der Agent ältere Runden automatisch zusammen. Sie bleiben im Chat und sind für ihn über „Verlauf durchsuchen“ abrufbar.') +
      (sum ? ' ' + t('Zusammengefasst sind bisher die Nachrichten #0 bis #{0}.', Math.max(0, sum.upto - 1)) : ''))));
}
function summaryNote(s) {
  return h('details', { class: 'sumnote' },
    h('summary', {}, t('🗂 Ab hier gilt für den Agenten nur noch die Zusammenfassung der Nachrichten davor (#0 bis #{0})', Math.max(0, s.upto - 1))),
    md(s.text));
}
function renderMessages(container, messages, summary) {
  const cards = {};
  let idx = -1;
  for (const m of messages) {
    idx++;
    if (summary && summary.text && summary.upto === idx && idx > 0) container.append(summaryNote(summary));
    if (m.role === 'user') container.append(userBubble(m));
    else if (m.role === 'assistant') {
      const b = assistantBlock(m);
      for (const tc of m.tool_calls || []) {
        let args = {}; try { args = JSON.parse(tc.function.arguments || '{}'); } catch (e) { /* ungültig */ }
        const c = toolCard(tc.function.name, args); cards[tc.id] = c; b.el.append(c.el);
      }
      if (m.content || m.reasoning || (m.tool_calls || []).length) container.append(b.el);
    } else if (m.role === 'tool' && cards[m.tool_call_id]) { cards[m.tool_call_id].result(m.ok !== false, m.content, m.media); cards[m.tool_call_id].undo(m.undo); delete cards[m.tool_call_id]; }
    else if (m.role === 'error') container.append(errorBlock(m.content));
  }
  // Aufrufe ohne Ergebnis (Lauf wurde unterbrochen): nicht ewig „wartet“ anzeigen. Beim laufenden Lauf bleibt es, bis das Ergebnis kommt.
  if (!(typeof CH !== 'undefined' && CH && CH.run_id)) for (const id in cards) cards[id].set('abort');
}
function errorBlock(text) {
  return h('div', { class: 'msg' }, h('div', { class: 'errbox' }, text, ' ',
    h('button', { class: 'btn small', style: 'margin-left:8px', onclick: () => { const ta = $('input'); if (ta && !BUSY) { ta.value = t('weiter'); ta.dispatchEvent(new Event('input')); $('sendbtn').click(); } } }, t('Erneut versuchen'))));
}

function attach(runId, msgs, status, meter, setBusy, ag) {
  closeStream();
  live = { runId, last: -1, cards: {}, cur: null, buf: '', think: '', raf: 0, done: false, retries: 0 };
  const L = live;
  const stick = () => msgs.scrollHeight - msgs.scrollTop - msgs.clientHeight < 120;
  const scroll = () => { msgs.scrollTop = msgs.scrollHeight; };
  const paint = () => { L.raf = 0; L.lt = Date.now(); if (L.cur) { L.cur.setText(L.buf); L.cur.setThink(L.think); } if (L.follow) scroll(); };
  const sched = () => { if (!L.raf) L.raf = setTimeout(paint, Math.max(0, 80 - (Date.now() - (L.lt || 0)))); };      // höchstens etwa 12 Zeichnungen je Sekunde
  const block = () => { if (!L.cur) { L.cur = assistantBlock(); msgs.append(L.cur.el); } return L.cur; };

  // Aktivitätsanzeige: drehendes Symbol, Beschreibung und Zeit seit der letzten Meldung.
  // Zusätzlich: springende Punkte direkt im Gespräch, dort wo die Antwort erscheint.
  L.work = h('div', { class: 'msg working' }, h('span', { class: 'dots' }, h('i'), h('i'), h('i')), h('span', { class: 'wt' }));
  msgs.append(L.work);
  const drawAct = () => {
    const s = Math.round((Date.now() - L.actT) / 1000);
    let slow = s >= 5 && !L.actIdle ? ' · ' + t('seit {0} s keine neue Ausgabe', s) : '';
    // Ab einer Minute zusätzlich der Stand des ganzen Auftrags
    const total = L.runT + Math.round((Date.now() - L.runAt) / 1000);
    if (total >= 60) {
      const max = ag && Number(ag.max_steps) || 30;
      slow += ' · ' + t('{0} min', Math.floor(total / 60)) + ' · ' + t('Schritt {0} von {1}', L.step, max)
        + (L.searches ? ' · ' + t('Websuchen: {0}', L.searches) : '') + (L.files.size ? ' · ' + t('Dateien: {0}', L.files.size) : '');
    }
    // Die Anzeige steht nur noch einmal im Gespräch (Punkte plus Text), nicht zusätzlich über dem Eingabefeld.
    L.work.classList.toggle('idle', !!L.actIdle);
    L.work.lastChild.textContent = L.actTxt + slow;
  };
  const setAct = (txt, idle) => {
    L.actT = Date.now();
    if (L.actTxt === txt && L.actIdle === !!idle) return;
    L.actTxt = txt; L.actIdle = !!idle; drawAct();
  };
  Object.assign(L, { runT: 0, runAt: Date.now(), step: 0, searches: 0, files: new Set() });
  setAct(t('Agent arbeitet …'));
  L.timer = setInterval(drawAct, 1000);

  const onEvent = (e) => {
    L.follow = stick();
    if (e.t !== undefined) { L.runT = e.t; L.runAt = Date.now(); }
    if (e.type === 'assistant_start') L.step++;
    if (e.type === 'tool_call') {
      if (e.name === 'web_search') L.searches++;
      if (['read_file', 'write_file', 'edit_file'].includes(e.name) && e.args && e.args.path) L.files.add(e.args.path);
    }
    switch (e.type) {
      // Nur ein Hinweis über dem Eingabefeld: kein Fenster, keine Freigabe, der Lauf geht weiter
      case 'loop_hint': {
        status.replaceChildren(h('span', {}, '⚠ ' + e.text),
          h('button', { class: 'btn small', onclick: () => act(async () => { await api('POST', '/api/runs/' + L.runId + '/answer'); }) }, t('Jetzt antworten lassen')),
          h('button', { class: 'btn small', onclick: () => status.replaceChildren() }, t('Ausblenden')));
        break;
      }
      case 'answer_now': status.replaceChildren(h('span', {}, t('Er sucht nicht weiter und antwortet jetzt.'))); break;
      case 'status': setAct(e.text || t('Agent arbeitet …')); break;
      case 'ctx': setMeter({ used: e.used, limit: e.limit, parts: e.parts }); break;
      case 'summary': CH.summary = { text: e.text, upto: e.upto }; toast(t('Frühere Runden wurden zusammengefasst und ausgelagert. Der Agent kann sie nachschlagen.')); break;
      case 'assistant_start': L.cur = null; L.buf = ''; L.think = ''; block(); setAct(t('Modell liest die Anfrage …')); break;
      case 'reasoning': L.think += e.text; block(); setAct(t('Agent denkt nach …')); sched(); break;
      case 'delta': L.buf += e.text; block(); setAct(t('Agent schreibt …')); sched(); break;
      case 'tool_call': { if (String(e.name).startsWith('browser_') && CH && typeof BV !== 'undefined') BV.show(CH.agent_id); const c = toolCard(e.name, e.args, e.summary, e.detail, e.purpose); L.cards[e.call_id] = c; block().el.append(c.el); setAct(t('Agent bereitet ein Werkzeug vor …')); break; }
      case 'approval': {
        const c = L.cards[e.call_id]; if (!c) break;
        c.set('ask'); setAct(t('Wartet auf deine Freigabe'), true);
        const decide = (allow, always) => act(async () => { L.approval = null; document.title = BASE_TITLE; await api('POST', '/api/runs/' + L.runId + '/approve', { call_id: e.call_id, allow, always }); const ap = c.el.querySelector('.ap'); if (ap) ap.remove(); });
        L.approval = { allow: () => decide(true, false), deny: () => decide(false, false) };      // Enter / Esc bei leerem Eingabefeld
        document.title = '⏸ ' + t('Freigabe nötig') + ' · ' + BASE_TITLE;
        notifyAway('ask', e.call_id);
        if (document.hidden) { try { c.el.scrollIntoView({ block: 'nearest' }); } catch (_) { /* egal */ } }
        c.el.append(h('div', { class: 'ap' },
          h('span', { class: 'small' }, e.reason ? t('Achtung ({0}): ', e.reason) : t('Freigabe nötig: '), h('b', {}, e.summary)),
          h('span', { class: 'muted small' }, t('Enter = erlauben, Esc = ablehnen (bei leerem Eingabefeld)')),
          h('button', { class: 'btn small primary', onclick: () => decide(true, false) }, t('Erlauben')),
          e.reason ? null : h('button', { class: 'btn small', onclick: () => decide(true, true), title: t('Dieses Werkzeug in diesem Chat künftig ohne Rückfrage erlauben') }, t('Immer erlauben (dieser Chat)')),
          h('button', { class: 'btn small danger', onclick: () => decide(false, false) }, t('Ablehnen'))));
        break;
      }
      case 'tool_running': L.cards[e.call_id] && L.cards[e.call_id].set('run'); setAct(t('Werkzeug läuft …')); break;
      case 'tool_result': if (L.cards[e.call_id]) { L.cards[e.call_id].result(e.ok, e.text, e.media); L.cards[e.call_id].undo(e.undo); } setAct(t('Agent wertet das Ergebnis aus …')); break;
      case 'error': msgs.append(errorBlock(e.text)); break;
      case 'done': break;
    }
    if (!L.done && msgs.lastChild !== L.work) msgs.append(L.work);
    if (L.follow) scroll();
  };
  const open = (from) => {
    const es = new EventSource('/api/runs/' + runId + '/events?from=' + from); stream = es;
    es.onmessage = async (ev) => {
      const e = JSON.parse(ev.data); L.last = e.i; onEvent(e);
      if (e.type === 'done') {
        notifyAway('done', runId);
        es.close(); L.done = true; clearInterval(L.timer); status.replaceChildren(); L.work.remove(); document.title = BASE_TITLE;
        if (live === L) {
          live = null; setBusy(false);
          const id = CH.id;
          const c = await api('GET', '/api/chats/' + id).catch(() => null);
          if (c && CH && CH.id === id) { CH = c; drawLock(); msgs.replaceChildren(); renderMessages(msgs, CH.messages, CH.summary); msgs.scrollTop = msgs.scrollHeight; renderSide(id); }
          if (flushHook) flushHook();      // eingereihte Nachrichten jetzt senden
        }
      }
    };
    es.onerror = () => { es.close(); if (!L.done && L.retries++ < 20) setTimeout(() => { if (!L.done && live === L) open(L.last + 1); }, 1500); };
  };
  open(0);
}
