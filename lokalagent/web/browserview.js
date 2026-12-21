'use strict';
/* Live-Ansicht des Agenten-Browsers innerhalb von LokalAgent.
   Der Browser läuft ohne eigenes Fenster; hier erscheint sein Bild. Mausklicks, Scrollen und Tastatur gehen an die Seite,
   so meldet sich der Nutzer selbst an (Passwörter sieht der Agent nie). Das Schließen des Panels versteckt nur die Ansicht:
   Browser, Anmeldungen und LokalAgent laufen weiter. */

const BV = {
  aid: null, panel: null, img: null, info: null, ph: null, key: '', timer: null, busy: false, chain: Promise.resolve(), wheel: 0, wheelT: null, size: null,

  show(aid) {
    if (!aid) return;
    if (BV.aid !== aid) { BV.key = ''; if (BV.img) BV.img.removeAttribute('src'); }
    BV.aid = aid;
    if (!BV.panel) BV.build();
    BV.panel.style.display = 'flex'; document.body.classList.add('bv-open');
    BV.poll();
    clearInterval(BV.timer);
    BV.timer = setInterval(BV.poll, 800);
  },

  hide() {
    if (BV.panel) BV.panel.style.display = 'none';
    document.body.classList.remove('bv-open');
    clearInterval(BV.timer); BV.timer = null;
  },

  build() {
    BV.info = h('span', { class: 'bv-url' }, '');
    BV.ph = h('div', { class: 'bv-ph' });
    BV.img = h('img', { class: 'bv-img', draggable: 'false', alt: '' });
    BV.view = h('div', { class: 'bv-view', tabindex: '0' }, BV.img, BV.ph);
    BV.panel = h('div', { class: 'bv', role: 'dialog' },
      h('div', { class: 'bv-head' },
        h('b', {}, '🖥️ ' + t('Browser')), BV.info,
        h('button', { class: 'btn small', title: t('Browser beenden (Anmeldungen bleiben im Profil gespeichert, sofern die Seite sie dauerhaft speichert)'), onclick: BV.stopBrowser }, t('Beenden')),
        h('button', { class: 'btn small', title: t('Ansicht schließen. Der Browser und LokalAgent laufen weiter.'), onclick: BV.hide }, '✕ ' + t('Schließen'))),
      BV.view,
      h('div', { class: 'bv-foot muted small' }, S.local ? t('Klicke ins Bild und tippe zum Anmelden. Das Schließen dieser Ansicht beendet weder den Browser noch LokalAgent.') : t('Ansicht und Scrollen (Wischen): Klicken, Tippen und Anmelden sind nur am Rechner selbst möglich. Das Schließen beendet weder den Browser noch LokalAgent.')));
    document.body.append(BV.panel);
    const pos = (ev) => {
      const r = BV.img.getBoundingClientRect(), s = BV.size || { w: r.width, h: r.height };
      return { x: Math.round((ev.clientX - r.left) * s.w / r.width), y: Math.round((ev.clientY - r.top) * s.h / r.height) };
    };
    BV.img.addEventListener('click', (ev) => { BV.view.focus(); BV.send({ kind: 'click', ...pos(ev), count: Math.min(3, ev.detail || 1) }); });
    BV.img.addEventListener('contextmenu', (ev) => { ev.preventDefault(); BV.send({ kind: 'click', ...pos(ev), button: 'right' }); });
    BV.view.addEventListener('wheel', (ev) => {
      ev.preventDefault();
      const p = pos(ev); BV.wheel += ev.deltaY;
      clearTimeout(BV.wheelT);
      BV.wheelT = setTimeout(() => { const dy = BV.wheel; BV.wheel = 0; BV.send({ kind: 'wheel', ...p, dy }); }, 60);
    }, { passive: false });
    // Berührung (Handy): Wischen scrollt die Seite, auch aus der Ferne
    let tp = null;
    BV.view.addEventListener('touchstart', (ev) => { if (ev.touches.length === 1) tp = { y: ev.touches[0].clientY, x: ev.touches[0].clientX, t: ev.touches[0] }; }, { passive: true });
    BV.view.addEventListener('touchmove', (ev) => {
      if (!tp || ev.touches.length !== 1) return;
      ev.preventDefault();
      const tt = ev.touches[0], dy = tp.y - tt.clientY;
      if (Math.abs(dy) < 14) return;
      const p = pos({ clientX: tt.clientX, clientY: tt.clientY });
      tp.y = tt.clientY; BV.wheel += dy * 2;
      clearTimeout(BV.wheelT);
      BV.wheelT = setTimeout(() => { const d = BV.wheel; BV.wheel = 0; BV.send({ kind: 'wheel', ...p, dy: d }); }, 80);
    }, { passive: false });
    BV.view.addEventListener('keydown', (ev) => {
      if (ev.isComposing) return;
      const k = ev.key;
      if (k === 'Control' || k === 'Shift' || k === 'Alt' || k === 'Meta' || k === 'AltGraph' || k === 'Dead') return;
      if ((ev.ctrlKey || ev.metaKey) && !ev.altKey && k.toLowerCase() === 'v') return;      // Einfügen: Ereignis „paste“
      ev.preventDefault();
      if (k.length === 1 && (!(ev.ctrlKey || ev.metaKey) || ev.altKey)) { BV.send({ kind: 'text', text: k }); return; }
      const mod = (ev.ctrlKey ? 'Control+' : '') + (ev.metaKey ? 'Meta+' : '') + (ev.altKey ? 'Alt+' : '') + (ev.shiftKey && k.length > 1 ? 'Shift+' : '');
      BV.send({ kind: 'key', key: mod + (k === ' ' ? 'Space' : k) });
    });
    BV.view.addEventListener('paste', (ev) => {
      ev.preventDefault();
      const txt = (ev.clipboardData || window.clipboardData).getData('text');
      if (txt) BV.send({ kind: 'text', text: txt, paste: true });
    });
  },

  send(ev) {
    // Eingaben der Reihe nach abschicken; danach gleich ein neues Bild holen.
    BV.chain = BV.chain.then(() => api('POST', '/api/agents/' + BV.aid + '/browser/input', ev)).catch((e) => {
      if (e && e.message) BV.note(e.message);
    }).then(() => setTimeout(BV.poll, 200));
  },

  note(msg) { BV.ph.textContent = msg; BV.ph.style.display = 'flex'; },

  async stopBrowser() {
    if (!(await ask(t('Den Browser dieses Agenten beenden? Seiten und Sitzungs-Anmeldungen gehen verloren.'), t('Beenden')))) return;
    await act(() => api('POST', '/api/agents/' + BV.aid + '/browser/stop', {}));
    BV.key = ''; BV.poll();
  },

  async poll() {
    if (!BV.aid || BV.busy || document.hidden || !BV.panel || BV.panel.style.display === 'none') return;
    BV.busy = true;
    try {
      const vw = BV.view ? Math.round(BV.view.clientWidth) : 0, vh = BV.view ? Math.round(BV.view.clientHeight) : 0;
      const r = await api('GET', '/api/agents/' + BV.aid + '/browser/shot?k=' + encodeURIComponent(BV.key) + '&w=' + vw + '&h=' + vh);
      if (!r.open) {
        BV.img.style.visibility = 'hidden'; BV.info.textContent = '';
        BV.ph.replaceChildren(h('div', {}, t('Der Browser ist nicht geöffnet.')),
          S.local ? h('button', { class: 'btn primary', onclick: () => act(async () => { await api('POST', '/api/agents/' + BV.aid + '/browser/open', {}); BV.poll(); }) }, t('Browser öffnen')) : h('div', { class: 'small' }, t('Der Browser startet, sobald der Agent ihn braucht.')));
        BV.ph.style.display = 'flex';
      } else if (r.error) {
        BV.note(r.error);
      } else if (!r.busy) {
        BV.ph.style.display = 'none'; BV.img.style.visibility = 'visible';
        BV.size = { w: r.w, h: r.h }; BV.info.textContent = (r.title ? r.title + ' · ' : '') + r.url;
        if (r.img) { BV.img.src = r.img; BV.key = r.key; }
      }
    } catch (e) { /* Server kurz nicht erreichbar: beim nächsten Takt erneut */ }
    BV.busy = false;
  },
};
