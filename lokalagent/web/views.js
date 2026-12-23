'use strict';
/* LokalAgent: Seiten für Agenten, Fähigkeiten, Modelle, Websuche und Einstellungen. */

/* Aufklappbarer Teil: Symbol, Titel mit Beschreibung, rechts die aktuelle Einstellung in Kurzform */
function asec(key, ic, title, desc, summary, kids) {
  const d = h('details', { class: 'asec', open: !!OPEN_PANELS['ag:' + key] },
    h('summary', { title: desc }, h('span', { class: 'aic' }, icon(ic)), h('span', { class: 'atx' }, h('b', {}, title), h('span', { class: 'adesc' }, desc)),
      summary ? h('span', { class: 'asum' }, summary) : null), h('div', { class: 'abody' }, kids));
  d.addEventListener('toggle', () => { OPEN_PANELS['ag:' + key] = d.open; });
  return d;
}
const pageHead = (title, sub) => [h('h1', {}, title), h('p', { class: 'sub' }, sub)];
const reload = async () => { await refreshState(); await render(); };

/* ================= Agenten ================= */
async function delAgent(a) {
  if (!(await ask(t('Agent „{0}“ löschen? Seine Chats bleiben erhalten und erscheinen dann unter „Ohne Agent“.', a.name)))) return;
  await act(async () => {
    await api('DELETE', '/api/agents/' + a.id); await refreshState(); toast(t('Agent gelöscht'));
    if (location.hash !== '#/agents') location.hash = '#/agents'; else await render();
  });
}
const EMOJIS = ('🤖 🧑‍💼 👩‍💻 🧑‍🔬 🧑‍🏫 🧑‍🔧 🦾 🧠 💡 🔧 🛠️ 📊 📈 📁 📝 📚 🔍 🌐 📧 📅 ✅ 🎯 🚀 ⚡ 🔥 🌟 🦊 🐱 🐶 🦉 🐼 🦁 🐙 🦄 🐝 🌱 🍀 🌍 🏠 💼 🧾 🧮 🔒 🔑 🛰️ 🎨 🎵 🎮 🧩 ⚙️ 🖥️ 💬 🗂️ 🧪 🔬 🩺 ⚖️ 🏗️ ✈️ 🚗 🏆 💎 🎓 🕵️ 🧙 🥷 👨‍🍳 🦸 🧑‍🚀').split(' ');
function emojiField(value) {
  const input = h('input', { type: 'text', id: 'f-emoji', value, style: 'flex:1' });
  const pop = h('div', { class: 'emojipop', style: 'display:none' },
    EMOJIS.map((e) => h('button', { type: 'button', onclick: (ev) => { ev.preventDefault(); input.value = e; pop.style.display = 'none'; } }, e)));
  const btn = h('button', { class: 'btn', type: 'button', onclick: (ev) => { ev.preventDefault(); pop.style.display = pop.style.display === 'none' ? '' : 'none'; } }, t('Auswählen'));
  return h('div', { style: 'position:relative' }, h('div', { class: 'row', style: 'flex-wrap:nowrap;gap:6px' }, input, btn), pop);
}
/* Was darf der Agent? Eingeschaltete Fähigkeiten stehen farbig, ausgeschaltete durchgestrichen und blass (auch die, die Klasse 1 sperrt). */
function abilityBadges(a) {
  const list = a.tools === null || a.tools === undefined ? null : a.tools;
  const has = (...names) => (list === null ? !names[0].startsWith('browser_') : names.some((n) => list.includes(n)));
  const items = [
    ['web', t('Websuche'), has('web_search', 'web_fetch'), false],
    ['monitor', t('Browser'), has('browser_open'), true],
    ['terminal', t('Befehle'), has('run_command'), true],
    ['edit', t('Schreiben'), has('write_file', 'edit_file'), true]];
  return items.map(([ic, name, on, needsWrite]) => {
    const blocked = on && needsWrite && a.permission < 2;
    const state = blocked ? t('{0}: eingeschaltet, aber durch Rechteklasse 1 gesperrt', name) : on ? t('{0}: an', name) : t('{0}: aus', name);
    return h('span', { class: 'badge ab ' + (on && !blocked ? 'on' : 'off'), title: state, 'aria-label': state }, icon(ic));
  });
}
VIEWS.agents = async (main, id) => {
  const page = h('div', { class: 'page' }); main.append(page);
  page.append(...pageHead(t('Agenten'), t('Ein Agent hat einen Namen, ein Modell und eine Rechteklasse. Hier legst du fest, was er darf.')));
  const lm = (await api('GET', '/api/local/models')).models;
  const provName = (a) => (S.config.providers.find((p) => p.id === a.provider) || { name: '?' }).name;
  page.append(h('div', { class: 'grid', style: 'margin-bottom:20px' },
    S.config.agents.map((a) => h('div', { class: 'card agentcard' + (a.id === id ? ' on' : ''), style: 'margin:0', onclick: () => { location.hash = '#/agents/' + a.id; } },
      h('div', { class: 'em' }, a.emoji), h('b', {}, a.name),
      h('span', { class: 'muted small' }, provName(a) + (a.model ? ' · ' + a.model.split(/[\\/]/).pop() : '')),
      h('button', { class: 'cardx', title: t('Agent löschen'), onclick: (ev) => { ev.stopPropagation(); delAgent(a); } }, icon('trash')),
      h('div', { class: 'row', style: 'gap:6px' }, h('span', { class: 'badge p' + a.permission, title: (S.perm_classes.find((p) => p.id === a.permission) || {}).text || '' }, t('Klasse {0}', a.permission)),
        ...abilityBadges(a)))),
    h('div', { class: 'card agentcard', style: 'margin:0;place-content:center;text-align:center', onclick: () => act(async () => {
      const a = await api('POST', '/api/agents', { name: t('Neuer Agent'), provider: 'lokal' }); await refreshState(); location.hash = '#/agents/' + a.id; }) }, h('b', {}, t('+ Neuer Agent')))));
  const a = S.config.agents.find((x) => x.id === id);
  if (!a) return;

  const provSel = h('select', { value: a.provider }, S.config.providers.map((p) => h('option', { value: p.id }, (p.online ? '☁ ' : '') + p.name)));
  const modelBox = h('div'), warnBox = h('div'), visHint = h('span', { class: 'muted small', style: 'display:block' });
  // ----- Bildverständnis: Haken und Meldung richten sich danach, ob beim gewählten Modell die Bild-Datei liegt
  const visCb = h('input', { type: 'checkbox', id: 'f-vision', checked: !!a.vision });
  const mmBox = h('div', { class: 'mmbox', style: 'display:none' });
  let mmRun = 0;
  const checkVision = async (model, changed) => {
    const run = ++mmRun;
    mmBox.style.display = 'none'; mmBox.replaceChildren(); visCb.disabled = false; visHint.style.display = 'block';
    if (!model) return;
    const r = await api('GET', '/api/local/mmproj?model=' + encodeURIComponent(model)).catch(() => null);
    if (!r || run !== mmRun) return;
    const show = (text, ...buttons) => {
      mmBox.replaceChildren(h('span', {}, text), buttons.length ? h('div', { class: 'row', style: 'margin-top:8px' }, buttons) : '');
      mmBox.style.display = ''; visHint.style.display = 'none';      // die Meldung sagt es genauer
    };
    const later = h('button', { class: 'btn small', onclick: () => { mmBox.style.display = 'none'; } }, t('Nicht jetzt'));
    const linkBtn = (url) => h('button', { class: 'btn small', onclick: () => show(t('Adresse zum Kopieren:') + ' ' + url) }, t('Link anzeigen'));
    if (r.state === 'present') { if (changed) visCb.checked = true; return; }
    if (r.state === 'none') { visCb.checked = false; visCb.disabled = true; show(t('Dieses Modell sieht keine Bilder.')); return; }
    if (!S.local) return;
    if (r.state === 'download') {
      show(t('Dieses Modell könnte Bilder verstehen, die Bild-Datei fehlt.'),
        h('button', { class: 'btn small primary', onclick: () => act(async () => { await api('POST', '/api/local/mmproj/get', { model }); show(t('Die Bild-Datei wird geladen. Den Fortschritt zeigt die Karte unten rechts.')); }) }, t('Herunterladen ({0})', gb(r.size))),
        linkBtn(r.url), later);
    } else if (r.state === 'maybe') {
      show(t('Dieses Modell könnte Bilder verstehen, die Bild-Datei fehlt. Welche passt, ist nicht eindeutig.'), r.url ? linkBtn(r.url) : null, later);
    } else if (r.url) {
      show(t('Ob dieses Modell Bilder versteht, ist nicht bekannt.'), linkBtn(r.url), later);
    }
  };
  const drawModel = () => {
    const p = S.config.providers.find((x) => x.id === provSel.value);
    modelBox.replaceChildren(); warnBox.replaceChildren();
    if (p.online) warnBox.append(h('div', { class: 'warnbox' }, t('⚠ Dieser Agent sendet alle Nachrichten, Dateiinhalte und Werkzeugergebnisse an „{0}“ (Internet). Dort können Kosten entstehen, und die Daten verlassen deinen Rechner.', p.name)));
    const lmSel = p.type === 'llama' ? lm.find((m) => m.id === a.model) : null;
    visHint.textContent = p.type === 'llama'
      ? (lmSel ? (lmSel.mmproj ? t('Lokal braucht das Modell eine mmproj-Datei (Bild-Projektor) im selben Ordner: gefunden, sie wird dann automatisch mitgeladen.') : t('Lokal braucht das Modell eine mmproj-Datei (Bild-Projektor) im selben Ordner: bei diesem Modell wurde keine gefunden.')) : t('Lokal braucht das Modell eine mmproj-Datei (Bild-Projektor) im selben Ordner.'))
      : t('Nur einschalten, wenn das gewählte Modell Bilder versteht (zum Beispiel GPT-4o, Claude, Gemini). Sonst meldet der Anbieter einen Fehler.');
    if (p.type === 'llama') modelBox.append(field(t('Modell (lokal)'), h('select', { id: 'f-model', value: a.model }, h('option', { value: '' }, t('– bitte wählen –')),
      lm.map((m) => h('option', { value: m.id }, m.name + ' (' + gb(m.size) + ')'))), lm.length ? t('Wird beim ersten Gebrauch automatisch gestartet.') : t('Noch kein Modell gefunden. Unter „Modelle“ eines herunterladen.')));
    else modelBox.append(field(t('Modell'), h('input', { type: 'text', id: 'f-model', list: 'dl-models', value: a.model }), t('Die Liste lässt sich unter „Modelle → Online“ laden.')),
      h('datalist', { id: 'dl-models' }, p.models.map((m) => h('option', { value: m }))));
    const pickModel = p.type === 'llama' ? modelBox.querySelector('select') : null;
    if (pickModel) pickModel.addEventListener('change', () => checkVision(pickModel.value, true));
    checkVision(p.type === 'llama' ? a.model : '', false);
  };
  provSel.addEventListener('change', () => { a.model = ''; drawModel(); });
  drawModel();
  const v = (n, val, type = 'text', extra = {}) => h('input', { type, id: 'f-' + n, value: val ?? '', ...extra });
  const permBox = h('div', { class: 'perm' }, S.perm_classes.map((c) => h('label', { title: c.text },
    h('input', { type: 'radio', name: 'perm', value: c.id, checked: c.id === a.permission }), h('b', {}, c.id + ' · ' + c.name), h('span', { class: 'muted small' }, c.text))));
  const toolBoxes = [];
  const riskBox = h('div', { class: 'warnbox', style: 'display:none' }, t('⚠ Dieser Agent kann ohne Rückfrage Befehle ausführen und ins Internet. Er könnte Daten nach außen senden.'));
  const TOOLTIP = {
    read_file: t('Liest Textdateien aus den freigegebenen Ordnern.'), list_dir: t('Zeigt, welche Dateien und Ordner in einem Ordner liegen.'),
    search_files: t('Durchsucht Textdateien nach einem Suchbegriff.'), show_file: t('Zeigt Bilder und Dokumente direkt im Chat an.'), view_file: t('Der Agent sieht sein Ergebnis als Bild (HTML, PDF, Bild). Braucht Bildverständnis.'),
    use_skill: t('Lädt gespeicherte Skills (Arbeitsabläufe), wenn einer zur Aufgabe passt.'), search_history: t('Durchsucht den ganzen Chatverlauf, auch bereits zusammengefasste Runden.'),
    write_file: t('Legt Dateien an oder überschreibt sie.'), edit_file: t('Ändert gezielt eine Stelle in einer vorhandenen Datei.'),
    save_skill: t('Speichert einen Ablauf als wiederverwendbaren Skill.'),
    run_command: t('Führt Befehle in der Konsole des Rechners aus. Das mächtigste Werkzeug: In Klasse 2 braucht jeder Befehl deine Freigabe.') };
  const kinds = { read: t('Lesen'), write: t('Schreiben'), exec: t('Befehle') };
  const NETHINT = { web_search: t('Darf im Internet suchen. Die Suchbegriffe gehen an den Suchanbieter (siehe „Websuche“).'), web_fetch: t('Darf einzelne Webseiten abrufen und lesen.') };
  const netBox = h('div', { style: 'display:grid;gap:10px;border:1px solid var(--line);border-radius:12px;padding:12px 14px' },
    S.tools.filter((tl) => tl.kind === 'net').map((tl) => {
      const cb = h('input', { type: 'checkbox', checked: a.tools === null || a.tools.includes(tl.name) }); toolBoxes.push([tl.name, cb]);
      return h('label', { class: 'chk', style: 'align-items:flex-start', title: NETHINT[tl.name] || '' }, cb, h('span', {}, h('b', {}, tl.label), h('span', { class: 'muted small', style: 'display:block' }, NETHINT[tl.name] || '')));
    }));
  const toolsBox = h('div', {}, Object.entries(kinds).map(([k, lab]) => h('div', { style: 'margin-bottom:8px' }, h('div', { class: 'small muted', style: 'font-weight:600' }, lab),
    h('div', { class: 'tools' }, S.tools.filter((tl) => tl.kind === k).map((tl) => {
      const cb = h('input', { type: 'checkbox', checked: a.tools === null || a.tools.includes(tl.name) }); toolBoxes.push([tl.name, cb]);
      return h('label', { class: 'chk', title: TOOLTIP[tl.name] || '' }, cb, tl.label);
    })))));
  // ----- Schutz vor Datenabfluss: erlaubte Adressen für Chats mit privaten Daten, Schalter mit Warnung
  const netAllow = h('textarea', { id: 'f-net-allow', rows: 3, style: 'min-height:0', placeholder: t('Eine Adresse pro Zeile') }, (a.net_allow || []).join('\n'));
  const guardOn = h('input', { type: 'checkbox', id: 'f-net-guard', checked: a.net_guard !== false });
  const guardWarn = h('div', { class: 'warnbox', style: 'display:none' }, t('⚠ Der Schutz vor Datenabfluss ist abgeschaltet. Der Agent darf auch nach dem Lesen privater Dateien ohne Rückfrage beliebige Suchanfragen und Adressen ins Internet schicken. Ein manipuliertes Modell oder eine Webseite mit versteckten Anweisungen könnte so Daten nach außen geben.'));
  let guardConfirmed = false;
  const drawGuard = () => { guardWarn.style.display = guardOn.checked ? 'none' : ''; };
  guardOn.addEventListener('change', async () => {
    if (!guardOn.checked && a.net_guard !== false) {
      if (await ask(t('Ohne diesen Schutz kann dieser Agent nach dem Lesen deiner Dateien ohne Rückfrage Daten ins Internet senden, falls ein Text im Chat ihn dazu verleitet. Schalte das nur aus, wenn du dem Agenten und allen Quellen, die er liest, vollständig vertraust.'), t('Ich verstehe das Risiko, Schutz ausschalten'))) guardConfirmed = true;
      else guardOn.checked = true;
    }
    drawGuard();
  });
  drawGuard();
  netBox.append(
    h('label', { class: 'chk', style: 'align-items:flex-start' }, guardOn, h('span', {}, h('b', {}, t('Schutz vor Datenabfluss')),
      h('span', { class: 'muted small', style: 'display:block' }, t('Hat der Agent Dateien gelesen oder Befehle ausgeführt (der Chat enthält dann private Daten), fragt er bei auffälligen Suchanfragen und unbekannten Adressen nach. In reinen Recherche-Chats fragt er nie.')))),
    guardWarn,
    field(t('Erlaubte Internetadressen für Chats mit privaten Daten (eine pro Zeile)'), netAllow, t('Was hier steht, darf der Agent auch in Chats mit privaten Daten abrufen, solange die Adresse schlicht ist (ohne Abfrageparameter, kurz). In Rechteklasse 1 fragt jede Adresse außerhalb der Liste nach. Für Einsteiger leer lassen.')));
  // ----- Browser (eigenes Profil je Agent): ein Schalter für alle Browser-Werkzeuge, erlaubte Adressen, Anmelden
  const brTools = S.tools.filter((tl) => tl.kind === 'browser');
  const brOn = h('input', { type: 'checkbox', id: 'f-br-on', checked: brTools.some((tl) => a.tools && a.tools.includes(tl.name)) });
  // Warnung nur in den Einstellungen: Klasse 3 mit Befehlen und zugleich Internet oder Browser
  const drawRisk = () => {
    const on = (n) => { const b = toolBoxes.find(([k]) => k === n); return !!(b && b[1].checked); };
    const perm3 = (document.querySelector('input[name=perm]:checked') || {}).value === '3';
    riskBox.style.display = perm3 && on('run_command') && (on('web_search') || on('web_fetch') || brOn.checked) ? '' : 'none';
  };
  permBox.addEventListener('change', drawRisk);
  toolBoxes.forEach(([, c]) => c.addEventListener('change', drawRisk));
  brOn.addEventListener('change', drawRisk);
  drawRisk();
  const brAllow = h('textarea', { id: 'f-br-allow', rows: 3, style: 'min-height:0', placeholder: t('Eine Adresse pro Zeile') }, (a.browser_allow || []).join('\n'));
  const brState = h('div', { class: 'small muted' }), brBtns = h('div', { class: 'row', style: 'gap:8px;flex-wrap:wrap;margin-top:8px' });
  const drawBr = async () => {
    let st; try { st = await api('GET', '/api/browser/status'); } catch (e) { brState.textContent = e.message; return; }
    brBtns.replaceChildren();
    if (!st.installed) {
      brState.textContent = t('Playwright ist nicht installiert. Es steuert deinen vorhandenen Edge oder Chrome, ein eigener Browser wird nicht heruntergeladen.');
      brBtns.append(h('button', { class: 'btn small', onclick: () => act(async () => { toast(t('Installiere Playwright …')); await api('POST', '/api/browser/install', {}); toast(t('Playwright ist installiert.')); drawBr(); }) }, t('Playwright installieren (pip)')));
      return;
    }
    if (!st.channel) {
      brState.textContent = st.hint;
      brBtns.append(h('button', { class: 'btn small', onclick: () => drawBr() }, t('Erneut prüfen')));
      return;
    }
    brState.textContent = t('Playwright ist installiert. Browser: {0}.', st.channel === 'msedge' ? 'Microsoft Edge' : st.channel === 'chrome' ? 'Google Chrome' : st.channel);
    brBtns.append(
      h('button', { class: 'btn small', onclick: () => act(async () => { await api('POST', '/api/agents/' + a.id + '/browser/login', {}); BV.show(a.id); toast(t('Browser geöffnet. Melde dich in der Ansicht an und lass den Browser laufen.')); }) }, t('Zum Anmelden öffnen')),
      h('button', { class: 'btn small danger', onclick: async () => { if (await ask(t('Das Browserprofil dieses Agenten löschen? Alle gespeicherten Anmeldungen gehen verloren.'))) act(async () => { await api('POST', '/api/agents/' + a.id + '/browser/reset', {}); toast(t('Browserprofil gelöscht.')); }); } }, t('Profil zurücksetzen')));
  };
  drawBr();
  const brBox = h('div', { style: 'display:grid;gap:10px;border:1px solid var(--line);border-radius:12px;padding:12px 14px' },
    h('label', { class: 'chk', style: 'align-items:flex-start', title: t('Schaltet alle Browser-Werkzeuge dieses Agenten ein oder aus.') }, brOn, h('span', {}, h('b', {}, t('Browser-Werkzeuge einschalten')),
      h('span', { class: 'muted small', style: 'display:block' }, t('Der Agent bekommt einen eigenen Browser mit eigenem Profil: Seiten öffnen, lesen, klicken und eingeben. Nur in Rechteklasse 2 und 3. In Klasse 2 fragt jeder Klick und jede Eingabe nach.')))),
    field(t('Erlaubte Adressen (eine pro Zeile, ohne Rückfrage)'), brAllow, t('Rechnername ohne https://, Unteradressen sind eingeschlossen. Alles andere fragt vor dem Öffnen nach. Seitenwechsel auf nicht erlaubte Adressen werden blockiert. Für eine Anmeldung über einen anderen Server (zum Beispiel SSO) muss auch dieser Server in der Liste stehen.')),
    brState, brBtns);
  const save = () => act(async () => {
    const names = toolBoxes.filter(([, c]) => c.checked).map(([n]) => n);
    if (brOn.checked) names.push(...brTools.map((tl) => tl.name));
    const tRaw = $('f-temp').value.trim().replace(',', '.');
    if (tRaw !== '' && !(Number(tRaw) >= 0 && Number(tRaw) <= 2)) throw new Error(t('Die Temperatur muss zwischen 0 und 2 liegen (zum Beispiel 0,7) oder leer sein.'));
    const saved = await api('PUT', '/api/agents/' + a.id, {
      name: $('f-name').value, emoji: $('f-emoji').value, provider: provSel.value, model: $('f-model').value,
      permission: +document.querySelector('input[name=perm]:checked').value, thinking: $('f-thinking').value,
      temperature: tRaw, vision: $('f-vision').checked, context: $('f-context').value, max_steps: $('f-steps').value,
      auto_summary: document.getElementById('f-auto') ? document.getElementById('f-auto').checked : true,
      workspace: $('f-ws').value, extra_dirs: $('f-extra').value.split('\n'), tools: names, browser_allow: brAllow.value.split('\n'),
      net_allow: netAllow.value.split('\n'), net_guard: guardOn.checked, net_guard_confirm: guardConfirmed || undefined,
      system_prompt: $('f-prompt').value });
    if ((saved.temperature ?? '') !== (tRaw === '' ? '' : Number(tRaw))) throw new Error(t('Die Temperatur wurde nicht gespeichert (Server meldet {0}).', saved.temperature ?? t('leer')));
    toast(saved.temperature != null ? t('Gespeichert (Temperatur {0})', num(saved.temperature)) : t('Gespeichert')); await reload();
  });
  // Gliederung in aufklappbare Teile: oben steht die Zusammenfassung, Details erst nach dem Aufklappen
  const permName = ((S.perm_classes.find((x) => x.id === a.permission) || {}).name) || '';
  const behSum = t('Max. Schritte je Auftrag') + ': ' + (a.max_steps || '');
  const netSum = S.tools.filter((tl) => tl.kind === 'net' && (a.tools === null || a.tools.includes(tl.name))).map((tl) => tl.label).join(', ') || t('aus');
  const netSumWarn = a.net_guard === false ? ' · ⚠ ' + t('Schutz vor Datenabfluss aus') : '';
  const plain = S.tools.filter((tl) => ['read', 'write', 'exec'].includes(tl.kind));
  const toolSum = plain.filter((tl) => a.tools === null || a.tools.includes(tl.name)).length + ' / ' + plain.length;
  const sec = (key, icon, title, desc, summary, ...kids) => asec(key, icon, title, desc, summary, kids);
  page.append(h('div', { class: 'card' },
    h('div', { class: 'row sp' }, h('h2', {}, a.emoji + ' ' + t('{0} bearbeiten', a.name)),
      h('button', { class: 'btn small', title: t('Schließen'), onclick: () => { location.hash = '#/agents'; } }, t('✕ Schließen'))),
    h('div', { class: 'grid2' }, field(t('Name'), v('name', a.name)), field(t('Symbol'), emojiField(a.emoji)), field(t('Anbieter'), provSel), modelBox), warnBox,
    sec('perm', 'shield', t('Rechteklasse'), t('Legt fest, was der Agent ohne Rückfrage tun darf.'), permName, permBox,
      riskBox,
      h('p', { class: 'muted small' }, t('Bei Fernzugriff wird Klasse 3 wie Klasse 2 behandelt, solange das in den Einstellungen so gewählt ist.'))),
    sec('beh', 'gauge', t('Verhalten'), t('Denktiefe, Temperatur, Kontextgröße und Schrittgrenze.'), behSum,
    h('div', { class: 'grid2' },
      field(t('Denken'), h('select', { id: 'f-thinking', value: a.thinking }, [['off', t('Aus (schnell)')], ['low', t('Wenig')], ['default', t('Normal')], ['high', t('Viel')]].map(([k, lab]) => h('option', { value: k }, lab)))),
      field(t('Temperatur'), v('temp', a.temperature, 'number', { step: '0.05', min: '0', max: '2', placeholder: t('Standard des Modells (bei lokalen Modellen 0,7)') })),
      field(t('Kontextgröße (Token)'), v('context', a.context, 'number', { min: '2048' }), t('Bei lokalen Modellen gilt der Wert aus den Modell-Einstellungen.')),
      field(t('Max. Schritte je Auftrag'), v('steps', a.max_steps, 'number', { min: '1', max: '200' }))),
    h('label', { class: 'chk', title: t('Nur einschalten, wenn das Modell Bilder versteht.'), style: 'margin-top:12px;align-items:flex-start' }, visCb,
      h('span', {}, h('b', {}, t('Bildverständnis')), h('span', { class: 'muted small', style: 'display:block' }, t('Angehängte Bilder und eingefügte Screenshots werden an das Modell gesendet.')), visHint)), mmBox,
    h('label', { class: 'chk', title: t('Spart Platz im Kontext: Ältere Runden werden kurz zusammengefasst und bleiben im Chat durchsuchbar.'), style: 'margin-top:12px' }, h('input', { type: 'checkbox', id: 'f-auto', checked: a.auto_summary !== false }),
      t('Bei vollem Kontext ältere Runden automatisch zusammenfassen und auslagern (bleiben im Chat durchsuchbar)'))),
    sec('files', 'folder', t('Dateizugriff'), t('Auf welche Ordner und Dateien der Agent zugreifen darf.'), a.workspace || t('Standard-Arbeitsordner'),
    h('div', { class: 'grid2' }, field(t('Arbeitsordner'), v('ws', a.workspace, 'text', { placeholder: t('Standard: Benutzerordner\\LokalAgent\\Arbeitsordner') })),
      field(t('Weitere freigegebene Ordner und Dateien (einer pro Zeile)'), h('textarea', { id: 'f-extra', rows: 3, style: 'min-height:0' }, a.extra_dirs.join('\n')), t('Hier erscheinen auch Dateien, die du im Chat mit der Büroklammer anhängst. Zeile löschen, um die Freigabe zu entziehen.'))),
    h('p', { class: 'muted small' }, t('In Klasse 1 und 2 sind Dateizugriffe auf diese Ordner begrenzt. Klasse 3 darf überall hin, Systempfade fragen aber nach.'))),
    sec('net', 'web', t('Internet'), t('Ob der Agent im Web suchen und Seiten abrufen darf.'), netSum + netSumWarn, netBox),
    sec('br', 'monitor', t('Browser'), t('Eigener Browser mit eigenem Profil für Seiten, auf denen man klicken und sich anmelden muss.'), brOn.checked ? t('an') : t('aus'), brBox),
    sec('tools', 'toolbox', t('Weitere Werkzeuge'), t('Einzelne Werkzeuge zum Lesen, Schreiben und für Befehle ein- oder ausschalten.'), toolSum, toolsBox),
    sec('prompt', 'prompt', t('Systemprompt'), t('Die Grundanweisung, die der Agent in jedem Chat bekommt.'), (a.system_prompt || '').replace(/\s+/g, ' ').slice(0, 70),
      h('textarea', { id: 'f-prompt', rows: 6 }, a.system_prompt)),
    h('div', { class: 'row', style: 'margin-top:16px' },
      h('button', { class: 'btn primary', onclick: save }, t('Speichern')),
      h('button', { class: 'btn', onclick: () => act(() => newChat(a.id)) }, t('Chat starten')),
      h('button', { class: 'btn', onclick: () => { location.hash = '#/agents'; } }, t('Schließen')),
      h('span', { class: 'grow', style: 'flex:1' }),
      h('button', { class: 'btn danger', onclick: () => delAgent(a) }, t('Agent löschen')))));
};

/* ================= Skills ================= */
VIEWS.skills = async (main, slug) => {
  const page = h('div', { class: 'page' }); main.append(page);
  page.append(...pageHead(t('Skills'), t('Gespeicherte Arbeitsabläufe. Im Chat startest du sie mit /name. Agenten laden sie auch selbst, wenn eine passt.')));
  const list = (await api('GET', '/api/skills')).skills; S.skills = list;
  const cur = slug && slug !== 'neu' ? await api('GET', '/api/skills/' + slug).catch(() => null) : null;
  const skillBox = h('div', { class: slug ? '' : 'skgrid' });
  const drawSkills = (q = '') => {
    const f = q.trim().toLowerCase();
    const sel = list.filter((s) => !f || (s.name + ' ' + s.slug + ' ' + (s.description || '')).toLowerCase().includes(f));
    skillBox.replaceChildren(...(sel.length ? sel.map((s) => h('div', { class: 'chatitem sk' + (s.slug === slug ? ' on' : ''), title: s.description || '', onclick: () => { location.hash = '#/skills/' + s.slug; } },
      h('span', {}, skillIcon()), h('span', { class: 't' }, s.name, s.description ? h('span', { class: 'muted small sdesc' }, s.description) : null))) : [h('p', { class: 'muted small' }, list.length ? t('Keine Treffer.') : t('Noch keine Skills. Lege einen an oder lass einen Agenten nach getaner Arbeit „Als Skill speichern“.'))]));
  };
  drawSkills();
  const left = h('div', { style: slug ? 'min-width:220px;max-width:300px;flex:0 0 280px' : 'flex:1 1 100%' },
    h('div', { class: 'row', style: 'margin-bottom:10px' },
      h('button', { class: 'btn primary', onclick: () => { location.hash = '#/skills/neu'; } }, t('+ Neu')),
      h('label', { class: 'btn' }, t('Importieren'), h('input', { type: 'file', accept: '.md,text/markdown,text/plain', style: 'display:none', onchange: (ev) => {
        const f = ev.target.files[0]; if (!f) return;
        const rd = new FileReader(); rd.onload = () => act(async () => { const s = await api('POST', '/api/skills/import', { text: String(rd.result) }); toast(t('Importiert: {0}', s.name)); await refreshState(); location.hash = '#/skills/' + s.slug; }); rd.readAsText(f); } }))),
    list.length > 5 ? h('input', { type: 'text', class: 'skq', placeholder: t('Skills suchen …'), style: 'margin-bottom:8px', oninput: (ev) => drawSkills(ev.target.value) }) : null,
    skillBox);
  const right = h('div', { style: 'flex:1;min-width:280px' });
  if (slug) {
    right.append(h('div', { class: 'card' },
      h('div', { class: 'row', style: 'justify-content:flex-end;margin-bottom:6px' }, h('button', { class: 'btn small', onclick: () => { location.hash = '#/skills'; } }, t('✕ Schließen'))),
      field(t('Name'), h('input', { type: 'text', id: 's-name', value: cur ? cur.name : '' })),
      h('div', { style: 'height:10px' }),
      field(t('Wann nutzen? (eine Zeile, sieht der Agent immer)'), h('input', { type: 'text', id: 's-desc', value: cur ? cur.description : '' })),
      h('div', { style: 'height:10px' }),
      field(t('Anleitung (Markdown, Schritte für den Agenten)'), h('textarea', { id: 's-body', rows: 16 }, cur ? cur.body : '')),
      h('div', { class: 'row', style: 'margin-top:12px' },
        h('button', { class: 'btn primary', onclick: () => act(async () => {
          const s = await api('POST', '/api/skills', { name: $('s-name').value, description: $('s-desc').value, body: $('s-body').value, slug: cur ? cur.slug : '' });
          toast(t('Gespeichert')); await refreshState(); location.hash = '#/skills/' + s.slug; if (cur) render(); }) }, t('Speichern')),
        h('button', { class: 'btn', onclick: () => { location.hash = '#/skills'; } }, t('Schließen')),
        cur ? h('a', { class: 'btn', href: '/api/skills/' + cur.slug + '/export', download: '' }, t('Exportieren')) : null,
        cur ? h('span', { class: 'muted small' }, t('Aufruf: /{0}', cur.slug)) : null,
        h('span', { style: 'flex:1' }),
        cur ? h('button', { class: 'btn danger', onclick: async () => { if (await ask(t('Skill „{0}“ löschen?', cur.name))) act(async () => { await api('DELETE', '/api/skills/' + cur.slug); await refreshState(); location.hash = '#/skills'; }); } }, t('Löschen')) : null)));
  } else right.append(h('p', { class: 'muted small' }, t('Wähle einen Skill oder lege einen neuen an. Die Dateien liegen im offenen SKILL.md-Format und lassen sich teilen.')));
  page.append(h('div', { class: 'row', style: 'align-items:flex-start;flex-wrap:' + (slug ? 'nowrap' : 'wrap') }, left, slug ? right : null));
  if (!slug) page.append(right);
};

/* ================= Modelle ================= */
VIEWS.models = async (main, tab) => {
  const page = h('div', { class: 'page' }); main.append(page);
  page.append(...pageHead(t('Modelle'), t('Lokale Modelle über llama.cpp und Online-Anbieter an einem Ort.')),
    h('div', { class: 'tabs' }, [['', t('Lokal')], ['online', t('Online')]].map(([k, lab]) => h('a', { class: (tab || '') === k ? 'on' : '', onclick: () => { location.hash = '#/models' + (k ? '/' + k : ''); } }, lab))));
  if (tab === 'online') return onlineTab(page);
  return localTab(page);
};

const kfmt = (n) => (n >= 1024 ? Math.round(n / 1024) + 'k' : String(n));

/* Eignung des Geräts für brauchbare Agenten-Modelle (Richtwerte, keine Messung) */
function hwRating(hw) {
  const G = 2 ** 30, ram = hw.ram.total / G, vram = hw.gpu ? hw.gpu.total / G : 0, apple = !!hw.apple;
  let key;
  if (ram < 14) key = 'weak';
  else if (apple) key = ram >= 56 ? 'top' : ram >= 28 ? 'good' : 'basic';
  else if (ram >= 28 && vram >= 7) key = (vram >= 15 || ram >= 56) ? 'top' : 'good';
  else if (ram >= 28) key = 'ok';
  else key = 'basic';
  const T = {
    weak: [t('Sehr schwache Hardware'), 'bad', t('Mit weniger als 16 GB Arbeitsspeicher laufen nur sehr kleine Modelle (bis etwa 4 Milliarden Parameter). Sie antworten schwach und machen bei Agentenaufgaben viele Fehler. Für sinnvolle Arbeit mit einem Agenten reicht das Gerät nicht. Nutze besser einen Online-Anbieter oder rüste auf.')],
    basic: [t('Einfache Hardware'), 'warn', t('Es laufen kleine Modelle (bis etwa 8 Milliarden Parameter) mit etwa 5 bis 10 Token/s. Für einfache Aufgaben reicht das, bei schwierigeren Abläufen sind die Ergebnisse oft unzuverlässig. Plane Aufträge zum Laufenlassen über Nacht ein.')],
    ok: [t('Brauchbar, aber langsam'), 'warn', t('Viel Arbeitsspeicher, aber keine passende Grafikkarte. Sparsame Modelle mit vielen Experten (30 Milliarden Parameter, davon wenige aktiv) laufen auf dem Prozessor meist mit 5 bis 12 Token/s. Die Qualität ist gut, das Tempo eher für Aufträge im Hintergrund.')],
    good: [t('Gut geeignet'), 'ok', t('Modelle der Klasse „30 Milliarden Parameter mit wenigen aktiven Experten“ laufen mit 15 bis 30 Token/s und liefern für Agentenaufgaben brauchbare Qualität.')],
    top: [t('Sehr gut geeignet'), 'ok', t('Auch große Modelle laufen flüssig. Du kannst Qualität vor Tempo wählen und trotzdem im Dialog arbeiten.')],
  }[key];
  return { key, label: T[0], cls: T[1], text: T[2], alert: key === 'weak' || key === 'basic' };
}
async function localTab(page) {
  optPrev = null; for (const k of Object.keys(OPT_UI)) delete OPT_UI[k];
  const data = await api('GET', '/api/local/models');
  S.hw = await api('GET', '/api/hw');
  const { gpu, ram, cpu, power, apple } = S.hw;
  const OS = S.hw.os;
  const rating = hwRating(S.hw);
  const devSum = (gpu ? gpu.name : apple ? apple : t('Keine NVIDIA-Karte erkannt')) + ' · ' + t('{0} Arbeitsspeicher', gb(ram.total)) + ' · ' + t('{0} frei für Modelle', gb(Math.max(0, data.disk.models)));
  const devCard = h('details', { class: 'card', open: OPEN_PANELS.dev ?? rating.alert }, h('summary', { class: 'sum' }, h('b', { style: 'font-size:16px' }, t('Dieses Gerät')), h('span', { class: 'badge ' + (rating.cls === 'ok' ? 'good' : rating.cls === 'bad' ? 'bad' : 'warn'), style: 'margin-left:10px' }, rating.label), h('span', { class: 'muted small', style: 'margin-left:10px' }, devSum)),
    h('div', { class: 'hwbox ' + rating.cls }, h('b', {}, t('Eignung für Agenten: {0}', rating.label)), h('div', {}, rating.text),
      h('div', { class: 'small muted', style: 'margin-top:6px' }, t('Richtwert für 15 bis 20 Token/s mit einem brauchbaren Modell: mindestens 32 GB Arbeitsspeicher und eine Grafikkarte mit 8 GB Videospeicher oder ein Mac mit Apple-Chip und 32 GB. Das sind Schätzwerte, genaue Zahlen liefert „Automatisch optimieren“ am Modell.'))),
    h('details', { class: 'hwtempo' }, h('summary', {}, t('Was bedeutet das Tempo? Qualität geht vor')),
      h('div', { class: 'small' },
        h('ul', {},
          h('li', {}, h('b', {}, t('Ab 15 Token/s:')), ' ', t('flüssig wie Lesetempo, gut für den Dialog.')),
          h('li', {}, h('b', {}, t('8 bis 15 Token/s:')), ' ', t('gut nutzbar, bei langen Antworten wartest du etwas.')),
          h('li', {}, h('b', {}, t('Unter 8 Token/s:')), ' ', t('für Aufträge im Hintergrund. Starte sie und mach etwas anderes.')),
          h('li', {}, h('b', {}, t('Unter 3 Token/s:')), ' ', t('nur sinnvoll für Nachtläufe.'))),
        h('p', {}, t('Ein größeres, langsameres Modell macht bei Agentenaufgaben deutlich weniger Fehler als ein kleines schnelles. Es lohnt sich, auf Qualität zu setzen und dafür zu warten.')),
        h('p', {}, t('Aufgaben mit vielen Schritten wie Belege auslesen, Dateien vergleichen oder recherchieren eignen sich gut für die Nacht. Schon bei 5 Token/s schafft ein Agent in 8 Stunden rund 140 000 Token, das sind einige hundert Arbeitsschritte. Lass den Rechner dafür am Netzteil und stelle den Ruhezustand ab.')))),
    h('div', { class: 'grid2', style: 'margin-top:12px' },
      h('div', {}, h('b', {}, t('Grafikkarte')),
        h('div', {}, gpu ? gpu.name : apple ? t('{0} (GPU mit Metal)', apple) : t('Keine NVIDIA-Karte erkannt')),
        gpu ? h('div', { class: 'muted small' }, t('{0} frei von {1}', gb(gpu.free), gb(gpu.total)))
          : apple ? h('div', { class: 'muted small' }, t('Teilt sich den Arbeitsspeicher mit dem Prozessor. Optimierung nicht verfügbar, die Voreinstellung nutzt die GPU voll.'))
          : h('div', { class: 'muted small' }, t('Betrieb nur mit dem Prozessor, Optimierung nicht verfügbar'))),
      h('div', {}, h('b', {}, t('Arbeitsspeicher')), h('div', {}, t('{0} frei von {1}', gb(ram.free), gb(ram.total)))),
      h('div', {}, h('b', {}, t('Prozessor')), h('div', {}, cpu.name), h('div', { class: 'muted small' }, t('{0} schnelle Kerne, {1} Threads insgesamt', cpu.perf, cpu.logical))),
      h('div', {}, h('b', {}, t('Strom')), h('div', {}, power.ac === false ? t('⚠ Akkubetrieb') : power.battery == null ? t('✓ Stromnetz (kein Akku)') : t('✓ Netzteil')),
        power.battery == null ? null : h('div', { class: 'muted small' }, t('Messungen nur am Original-Netzteil, nicht am USB-C-Dock'))),
      h('div', {}, h('b', {}, t('Speicherplatz')),
        h('div', { class: data.disk.models >= 0 && data.disk.models < 5e9 ? 'err' : '' }, t('{0} frei für Modelle', gb(Math.max(0, data.disk.models)))),
        h('div', { class: 'muted small' }, data.download_dir),
        data.disk.app !== data.disk.models ? h('div', { class: 'muted small' }, t('{0} frei für llama.cpp ({1})', gb(Math.max(0, data.disk.app)), data.disk.app_dir)) : null)));
  devCard.addEventListener('toggle', () => { OPEN_PANELS.dev = devCard.open; });

  // Empfehlungen passend zur Hardware (Download nur auf Klick)
  let recCard = null;
  const rec = await api('GET', '/api/recommend').catch(() => null);
  if (rec) {
    const FIT = { gut: ['ready', t('schnell')], geht: ['loading', t('läuft gut')], langsam: ['error', t('langsam')], zu_gross: ['stopped', t('zu groß')] };
    const getModel = (e) => act(async () => {
      const r = await api('POST', '/api/recommend/get', { repo: e.repo });
      toast(t('Download gestartet: {0} ({1})', r.file, fmtBytes(r.size))); pollJobs();
    });
    const first = !data.models.length;
    if (OPEN_PANELS.rec === undefined) OPEN_PANELS.rec = first;       // beim ersten Start offen, sonst eingeklappt
    const recBody = h('div', { style: 'margin-top:10px' },
      h('p', { class: 'muted small' }, [
        first ? t('Es ist noch kein lokales Modell vorhanden, ohne eines kann kein Agent denken.') : '',
        rec.mode === 'gpu' ? t('Die Auswahl richtet sich nach dem Grafikspeicher und dem Arbeitsspeicher.') : rec.mode === 'apple' ? t('Die Auswahl richtet sich nach dem gemeinsamen Speicher deines Macs.') : t('Die Auswahl richtet sich nach dem Arbeitsspeicher (keine NVIDIA-Karte erkannt, es rechnet der Prozessor).'),
        rec.live ? t('Die Liste stammt von den aktuell beliebten Modellen auf Hugging Face.') : t('Hugging Face war nicht erreichbar, es gilt eine feste Ersatzliste.'),
        t('Gezeigt werden die besten {0} für dieses Gerät, bereits installierte sind markiert.', rec.items.length),
        t('Mit „Herunterladen“ wird bei Bedarf auch llama.cpp installiert. Es wird nichts ohne deinen Klick geladen.')].filter(Boolean).join(' ')),
      rec.have_best_match ? h('div', { class: 'okbox' }, t('Du nutzt bereits das stärkste Modell, das auf diesem Rechner brauchbar läuft.')) : null,
      rec.low_ram ? h('div', { class: 'warnbox' }, t('⚠ Weniger als 6 GB Arbeitsspeicher: Lokale Modelle laufen hier nur sehr eingeschränkt. Ein Online-Anbieter ist wahrscheinlich die bessere Wahl.')) : null,
      h('table', {}, rec.items.filter((e) => e.fit !== 'zu_gross').map((e) => h('tr', {},
        h('td', {}, h('b', {}, e.name), e.recommended ? h('span', { class: 'badge', style: 'margin-left:6px' }, t('Empfehlung')) : null, e.installed ? h('span', { class: 'badge', style: 'margin-left:6px' }, t('✓ installiert')) : null, e.vision ? h('span', { class: 'badge', style: 'margin-left:6px' }, t('Bilder')) : null,
          h('div', { class: 'muted small' }, e.text + ' ' + e.why)),
        h('td', { class: 'nw' }, h('span', { class: 'pill ' + FIT[e.fit][0] }, FIT[e.fit][1])),
        h('td', { class: 'muted nw' }, '≈ ' + gb(e.size)),
        h('td', {}, h('button', { class: 'btn small recbtn' + (e.recommended ? ' primary' : ''), 'data-repo': e.repo, 'data-label': e.installed ? t('Erneut laden') : t('Herunterladen'), onclick: () => getModel(e) }, e.installed ? t('Erneut laden') : t('Herunterladen')))))));
    recCard = h('details', { class: 'card' + (first ? ' firstrun' : ''), open: OPEN_PANELS.rec },
      h('summary', { class: 'sum' }, h('b', { style: 'font-size:16px' }, first ? t('Erste Einrichtung: ein Modell auswählen') : t('Empfohlene Modelle für dieses Gerät')),
        h('span', { class: 'muted small', style: 'margin-left:10px' }, t('passend zu Grafikspeicher und Arbeitsspeicher'))), recBody);
    recCard.addEventListener('toggle', () => { OPEN_PANELS.rec = recCard.open; });
  }

  // llama.cpp
  const L = data.status;
  const inp = (id, val, ph) => h('input', { type: 'text', id, value: val, placeholder: ph || '' });
  const llamaBody = h('div', { style: 'margin-top:20px;padding-top:16px;border-top:1px solid var(--line)' },
    h('div', { class: 'row', style: 'margin-bottom:6px' }, h('b', {}, t('Installation von llama.cpp')), h('span', { class: 'pill ' + (L.exe ? 'ready' : 'error') }, L.exe ? t('gefunden') : t('fehlt'))),
    h('p', { class: 'muted small' }, L.exe || t('llama-server wurde nicht gefunden. Mit „Installieren“ lädt LokalAgent das passende Paket von github.com/ggml-org/llama.cpp (Prüfsumme wird kontrolliert).')),
    h('div', { class: 'row' },
      h('select', { id: 'bk', style: 'width:auto' }, (OS === 'macos' ? [['auto', t('Automatisch (Metal)')]]
        : [['auto', t('Automatisch (passend zur Grafikkarte)')], [OS === 'linux' ? 'cuda-12.8' : 'cuda-12.4', t('NVIDIA CUDA')], ['vulkan', t('Vulkan (AMD, Intel, NVIDIA)')], ['cpu', t('Nur Prozessor')]]).map(([k, lab]) => h('option', { value: k }, lab))),
      h('button', { class: 'btn', onclick: () => act(async () => { await api('POST', '/api/llama/install', { backend: $('bk').value }); toast(t('Download gestartet')); pollJobs(); }) }, L.exe ? t('Neu installieren') : t('Installieren'))),
    h('details', { style: 'margin-top:12px' }, h('summary', { class: 'small muted', style: 'cursor:pointer' }, t('Pfade und Server-Einstellungen')),
      h('div', { class: 'grid2', style: 'margin-top:10px' },
        field(t('Pfad zu llama-server{0} (leer = automatisch)', OS === 'windows' ? '.exe' : ''), inp('c-exe', store_exe())), field(t('Port des lokalen Servers'), h('input', { type: 'number', id: 'c-port', value: L.port })),
        field(t('Modell nach Leerlauf freigeben (Sekunden, 0 = nie)'), h('input', { type: 'number', id: 'c-idle', value: S.config.llama.idle_seconds })),
        field(t('Download-Ordner für Modelle'), inp('c-dl', S.config.llama.download_dir, data.download_dir)),
        field(t('Weitere Modellordner (einer pro Zeile)'), h('textarea', { id: 'c-dirs', rows: 3, style: 'min-height:0' }, S.config.llama.models_dirs.join('\n')), t('Modelle aus LM Studio werden automatisch gefunden.'))),
      h('button', { class: 'btn', style: 'margin-top:10px', onclick: () => act(async () => {
        await api('PUT', '/api/local/settings', { server_exe: $('c-exe').value, port: $('c-port').value, idle_seconds: $('c-idle').value, download_dir: $('c-dl').value, models_dirs: $('c-dirs').value.split('\n') });
        toast(t('Gespeichert')); await reload(); }) }, t('Speichern'))));

  // Server
  const srvInfo = h('span', { id: 'srv-info', class: 'muted small' });
  const srvLog = h('pre', { class: 'log', id: 'srv-log', style: 'display:none' });
  const srvCard = h('details', { class: 'card' + (L.exe ? '' : ' firstrun'), open: !L.exe || OPEN_PANELS.srv || (S.llama && S.llama.state === 'error') },
    h('summary', { class: 'sum' }, h('b', { style: 'font-size:16px' }, t('Lokaler Modellserver')), h('span', { id: 'srv-pill', class: 'pill', style: 'margin-left:10px' }),
      h('span', { class: 'pill ' + (L.exe ? 'ready' : 'error'), style: 'margin-left:6px' }, L.exe ? t('llama.cpp gefunden') : t('llama.cpp fehlt')),
      h('span', { class: 'muted small', style: 'margin-left:10px' }, t('Programm, das die Modelle ausführt'))),
    h('div', { style: 'margin-top:12px' }, srvInfo,
    h('div', { class: 'row', style: 'margin-top:8px' },
      h('button', { class: 'btn', id: 'srv-stop', onclick: () => act(async () => { await api('POST', '/api/local/stop', {}); pollStatus(); }) }, t('Stoppen')),
      h('button', { class: 'btn', id: 'srv-logbtn', onclick: (ev) => { const b = ev.currentTarget; act(async () => {
        if (srvLog.style.display !== 'none') { srvLog.style.display = 'none'; b.textContent = t('Protokoll zeigen'); return; }     // zweiter Klick blendet es wieder aus
        const r = await api('GET', '/api/local/log'); srvLog.textContent = r.log || t('(leer)'); srvLog.style.display = ''; b.textContent = t('Protokoll ausblenden');
        srvLog.scrollTop = srvLog.scrollHeight;
      }); } }, t('Protokoll zeigen'))), srvLog), llamaBody);
  srvCard.addEventListener('toggle', () => { OPEN_PANELS.srv = srvCard.open; });

  // Modelle
  const mine = [h('h2', {}, t('Meine Modelle'))];
  if (!data.models.length) mine.push(h('div', { class: 'card muted' }, t('Noch keine Modelle gefunden. Lade unten eines herunter oder gib in den Pfad-Einstellungen einen Ordner an.')));
  data.models.forEach((m) => mine.push(modelCard(m, gpu)));

  // Download
  const results = h('div'), files = h('div');
  const q = h('input', { type: 'text', id: 'hf-q', placeholder: t('Suchbegriff, Nutzer/Repository (auch mit :Quantisierung), Hugging-Face-Adresse oder llama-cli-Befehl') });
  // Eingaben verstehen: „owner/name“, „owner/name:QUANT“, Adresse einer Hugging-Face-Seite oder ein kopierter Befehl wie „llama-cli -hf owner/name:QUANT“.
  const parseHF = (text) => {
    let s = text.trim();
    const cmd = s.match(/(?:^|\s)(?:-hf|--hf-repo)\s+([^\s"']+)/);
    if (cmd) s = cmd[1];
    const url = s.match(/huggingface\.co\/([\w.-]+\/[\w.-]+)/i);
    if (url) return { repo: url[1], quant: '' };
    const m = s.match(/^([\w.-]+\/[\w.-]+)(?::([\w.-]+))?$/);
    return m ? { repo: m[1], quant: m[2] || '' } : null;
  };
  const norm = (s) => s.toLowerCase().replace(/[^a-z0-9]/g, '');
  const showFiles = (repo, quant = '') => act(async () => {
    const r = await api('GET', '/api/hf/files?repo=' + encodeURIComponent(repo));
    const q = norm(quant), hit = (f) => q && norm(f.file).includes(q);
    const list = r.files.slice().sort((a, b) => (hit(b) ? 1 : 0) - (hit(a) ? 1 : 0));
    files.replaceChildren(h('div', { class: 'row sp', style: 'margin-top:12px' }, h('h2', { style: 'margin:0' }, repo),
      h('button', { class: 'btn small', onclick: () => { files.replaceChildren(); if (pickRow) { pickRow(null); } } }, t('✕ Schließen'))), ...(quant && !list.some(hit) ? [h('p', { class: 'muted small' }, t('Keine Datei zu „{0}“ gefunden. Hier sind alle Dateien des Repositories.', quant))] : []), h('table', {}, list.map((f) => h('tr', {}, h('td', {}, f.file, f.mmproj ? h('span', { class: 'badge', style: 'margin-left:6px' }, t('Bildteil')) : null, /^ple-/i.test(f.file) ? h('span', { class: 'badge', style: 'margin-left:6px' }, t('Zusatzdatei, wird automatisch mitgeladen')) : null, hit(f) ? h('span', { class: 'badge', style: 'margin-left:6px' }, t('passt zu deiner Eingabe')) : null, uncBadge(f.file)),
      h('td', { class: 'nw' }, fmtBytes(f.size) + (f.total && f.total > f.size * 1.05 ? ' (' + t('gesamt {0}', fmtBytes(f.total)) + ')' : '')),
      h('td', { class: 'nw', title: t('Grobe Schätzung aus Dateigröße und diesem Rechner') }, f.fit && fitLabels()[f.fit] ? [h('span', { class: 'pill ' + fitLabels()[f.fit][0] }, fitLabels()[f.fit][1]), f.tps ? h('span', { class: 'muted small', style: 'margin-left:6px' }, '≈ ' + Math.round(f.tps) + ' ' + t('Token/s')) : null] : null), h('td', {}, h('button', { class: 'btn small', onclick: () => act(async () => {
        await api('POST', '/api/hf/download', { repo, file: f.file });
        const comp = f.mmproj ? null : r.files.find((x) => x.file === 'ple-' + f.file.replace(/-\d{5}-of-\d{5}\.gguf$/i, '.gguf'));
        if (comp) await api('POST', '/api/hf/download', { repo, file: comp.file });      // gehört zum Modell, ohne sie startet es nicht
        toast(comp ? t('Download gestartet (mit Zusatzdatei {0})', comp.file) : t('Download gestartet')); pollJobs(); }) }, t('Herunterladen')))))),
      h('p', { class: 'muted small' }, t('Ziel: {0}. Faustregel: Q4-Varianten (z. B. Q4_K_M, IQ4_XS) sind ein guter Kompromiss aus Größe und Qualität.', data.download_dir)));
  });
  // Trefferliste: Auswahl wird hervorgehoben, danach klappt die Liste zu (Kopfzeile zum Auf- und Zuklappen und Schließen).
  let pickRow = null;
  const search = () => act(async () => {
    const text = q.value.trim(); if (!text) return;
    const ref = parseHF(text);
    if (ref) { results.replaceChildren(); pickRow = null; return showFiles(ref.repo, ref.quant); }
    const r = await api('GET', '/api/hf/search?q=' + encodeURIComponent(text));
    files.replaceChildren();
    if (!r.results.length) { results.replaceChildren(h('p', { class: 'muted small' }, t('Keine Treffer.')), h('p', { class: 'muted small' }, t('Tipp: Suche nach dem Modellnamen ohne Quantisierung, zum Beispiel „Qwen3.5 35B“. Die Quantisierung (Q4_K_M und so weiter) wählst du danach in der Dateiliste.'))); pickRow = null; return; }
    const loc = I18N.lang === 'en' ? 'en-US' : 'de-DE';
    let chosen = null;
    const info = h('span', { class: 'small' }), toggle = h('button', { class: 'btn small' });
    const rows = r.results.map((x) => {
      const tr = h('tr', { class: 'hfrow', onclick: () => { pick(x.id); showFiles(x.id); } }, h('td', {}, x.id, uncBadge(x.id)), h('td', { class: 'muted' }, t('{0} Downloads', x.downloads.toLocaleString(loc))));
      tr.dataset.repo = x.id; return tr;
    });
    const table = h('table', { class: 'hftable' }, rows);
    const setOpen = (open) => {
      table.style.display = open ? '' : 'none';
      toggle.textContent = open ? t('Liste einklappen') : t('Alle {0} Treffer zeigen', rows.length);
      info.replaceChildren(chosen && !open ? h('span', {}, t('Ausgewählt: '), h('b', {}, chosen)) : h('span', { class: 'muted' }, t('{0} Treffer für „{1}“', rows.length, text)));
    };
    const pick = (id) => {
      chosen = id;
      rows.forEach((tr) => tr.classList.toggle('sel', tr.dataset.repo === id));
      setOpen(!id);
    };
    pickRow = pick;
    toggle.onclick = () => setOpen(table.style.display === 'none');
    const close = h('button', { class: 'btn small', onclick: () => { results.replaceChildren(); files.replaceChildren(); pickRow = null; } }, t('✕ Schließen'));
    results.replaceChildren(h('div', { class: 'row sp', style: 'margin-top:10px' }, info, h('div', { class: 'row' }, toggle, close)), table);
    setOpen(true);
  });
  q.addEventListener('keydown', (e) => { if (e.key === 'Enter') search(); });
  const hfCard = h('div', { class: 'card' }, h('h2', {}, t('Modelle herunterladen (Hugging Face)')), h('div', { class: 'row' }, q, h('button', { class: 'btn', onclick: search }, t('Suchen'))), results, files);

  // Downloads: eigene Karte ganz oben, nur sichtbar wenn es Downloads gibt
  const dlCard = h('div', { id: 'dl-card', class: 'card', style: 'display:none' },
    h('div', { class: 'row sp' }, h('h2', { style: 'margin:0' }, t('Downloads')), h('div', { class: 'row' }, h('span', { id: 'dl-sum', class: 'muted small' }),
      h('button', { class: 'btn small', id: 'dl-clear', onclick: () => act(async () => { for (const j of JOBS.list.filter((x) => x.state !== 'running')) await api('POST', '/api/jobs/' + j.id + '/remove', {}); pollJobs(); }) }, t('Beendete entfernen')))),
    h('div', { id: 'jobs-llama' }));
  // Reihenfolge: normal zuerst die eigenen Modelle; fehlt llama.cpp oder ein Modell, steht die Einrichtung vorn
  const setup = !L.exe || !data.models.length;
  page.append(dlCard, ...(setup ? [srvCard, recCard, ...mine, devCard, hfCard] : [devCard, ...mine, recCard, srvCard, hfCard]).filter(Boolean));

  // Abfragen im Hintergrund
  const pill = { ready: t('Modell bereit'), loading: t('lädt …'), error: t('Fehler'), extern: t('läuft extern'), stopped: t('aus') };
  async function pollStatus() {
    const st = await api('GET', '/api/local/status'); S.llama = st;
    updateRunButtons();
    const p = $('srv-pill'); if (!p) return;
    p.className = 'pill ' + st.state; p.textContent = pill[st.state] || st.state;
    if (st.state === 'error' && !window.__srvOpened) { const dd = p.closest('details'); if (dd) dd.open = true; window.__srvOpened = true; }
    if (st.state !== 'error') window.__srvOpened = false;
    const stp = $('srv-stop'); if (stp) { const live = ['ready', 'loading'].includes(st.state); stp.disabled = !live; stp.title = live ? '' : t('Der Server läuft gerade nicht. Er startet von selbst, sobald ein Agent ihn braucht.'); }
    const lb = $('srv-logbtn'); if (lb) lb.classList.toggle('primary', st.state === 'error');
    $('srv-info').className = st.state === 'error' ? 'errbox' : 'muted small'; $('srv-info').style.display = st.state === 'error' ? 'block' : '';
    $('srv-info').textContent = st.state === 'extern' ? t('Auf Port {0} läuft ein Server, den LokalAgent nicht gestartet hat.', st.port)
      : st.model_id ? t('Modell: {0} · Port {1}', st.model_id.split(/[\\/]/).pop(), st.port)       : st.state === 'error' ? st.error + ' ' + t('Die genauen Meldungen von llama-server stehen im Protokoll.') : t('Kein Modell geladen. Es startet automatisch, sobald ein Agent es braucht.');
  }
  async function pollJobs() {
    const { jobs: js } = await api('GET', '/api/jobs'); const el = $('jobs-llama'); if (!el) return;      // eine Liste, in der Karte „Downloads“
    JOBS.record(js);
    const jtxt = (j) => j.state === 'error' ? j.error : j.state === 'done' ? t('fertig') : fmtBytes(j.done) + (j.total ? ' / ' + fmtBytes(j.total) : '') + jobRate(j);
    $('dl-card').style.display = js.length ? '' : 'none';
    const sm = JOBS.summary();
    $('dl-sum').textContent = sm.n ? (sm.total ? fmtBytes(sm.done) + ' / ' + fmtBytes(sm.total) + ' · ' + sm.pct + ' %' : '') + (sm.speed ? ' · ' + fmtBytes(sm.speed) + '/s' : '') + (sm.eta ? ' · ' + t('noch ca. {0}', fmtEta(sm.eta)) : '') : '';
    $('dl-clear').style.display = js.some((j) => j.state !== 'running') ? '' : 'none';
    const row = (j) => {
      const st = jtxt(j);
      const w = (j.state === 'done' ? 100 : j.total ? Math.round(100 * j.done / j.total) : 3) + '%';
      const d = h('div', { style: 'margin-top:10px', 'data-job': j.id },
        h('div', { class: 'row sp small' }, h('span', {}, j.title), h('span', { class: 'jst' + (j.state === 'error' ? ' muted' : '') }, st)),
        h('div', { class: 'bar' }, h('i', { style: 'width:' + w })),
        j.state === 'running' ? h('button', { class: 'btn small jcancel', style: 'margin-top:4px', onclick: () => act(() => api('POST', '/api/jobs/' + j.id + '/cancel', {})).then(pollJobs) }, t('Abbrechen'))
          : h('button', { class: 'btn small', style: 'margin-top:4px', onclick: () => act(() => api('POST', '/api/jobs/' + j.id + '/remove', {})).then(pollJobs) }, t('Entfernen')));
      d.dataset.state = j.state; return d;
    };
    // Bestehende Zeilen nur aktualisieren, damit der Knopf beim Klicken nicht ausgetauscht wird.
    const draw = (target) => {
      const want = js.slice(-12);
      if (Array.from(target.children).map((c) => c.dataset.job + c.dataset.state).join() !== want.map((j) => j.id + j.state).join()) {
        target.replaceChildren(...want.map(row)); return;
      }
      want.forEach((j, i) => {
        const c = target.children[i];
        c.querySelector('.jst').textContent = jtxt(j);
        c.querySelector('.bar i').style.width = (j.state === 'done' ? 100 : j.total ? Math.round(100 * j.done / j.total) : 3) + '%';
      });
    };
    // Knopf der Empfehlungszeile zeigt den Fortschritt des zugehörigen Downloads
    document.querySelectorAll('.recbtn').forEach((b) => {
      const mine = js.filter((j) => j.state === 'running' && j.title.startsWith(b.dataset.repo + ':'));
      if (!mine.length) { if (b.disabled) { b.disabled = false; b.textContent = b.dataset.label; } return; }
      const done = mine.reduce((s, j) => s + j.done, 0), total = mine.reduce((s, j) => s + j.total, 0);
      b.disabled = true; b.textContent = total ? t('Lädt … {0} %', Math.floor(100 * done / total)) : t('Lädt …');
    });
    draw(el);
    if (js.some((j) => j.state === 'done' && !j.seen)) js.forEach((j) => { j.seen = true; });
  }
  window.pollJobs = pollJobs;
  pollStatus(); pollJobs();
  every(2000, () => { pollStatus(); pollJobs(); pollOpt(); });
}
function store_exe() { return S.config.llama.server_exe || ''; }

let optPrev = null;
const OPT_UI = {};            // Protokollfeld je Modellkarte: nur die Karte des optimierten Modells zeigt Protokoll und Abbrechen
const OPEN_PANELS = {};          // welche Bereiche aufgeklappt sind, bleibt beim Neuzeichnen erhalten
async function pollOpt() {
  const st = await api('GET', '/api/optimize/status');
  const was = optPrev; optPrev = st.state;
  for (const [id, log] of Object.entries(OPT_UI)) {
    if (!log.isConnected) { delete OPT_UI[id]; continue; }
    const mine = st.model === id, run = st.state === 'running';
    if (mine) {
      log.textContent = st.log.map((l) => l.t + '  ' + l.text).join('\n');
      log.scrollTop = log.scrollHeight;
    }
    log.style.display = mine && st.log.length ? '' : 'none';
    const b = document.querySelector('[data-optbtn="' + id + '"]'), c = document.querySelector('[data-optcancel="' + id + '"]');
    if (b) { b.disabled = run; b.textContent = run && mine ? t('⚡ Optimierung läuft …') : t('⚡ Automatisch optimieren'); }
    if (c) c.style.display = run && mine ? '' : 'none';
  }
  // Nur beim Übergang "läuft" → "fertig" einmal neu zeichnen, damit das Ergebnis in der Karte steht.
  if (was === 'running' && st.state !== 'running') {
    toast(st.state === 'done' ? t('Optimierung abgeschlossen') : st.state === 'cancelled' ? t('Optimierung abgebrochen') : t('Optimierung fehlgeschlagen'), st.state === 'error');
    setTimeout(() => { if (location.hash.startsWith('#/models') && !(location.hash.split('/')[2])) render(); }, 600);
  }
}

// Start/Stopp auf den Modellkarten: folgt immer dem aktuellen Serverstatus (auch wenn der Server sich selbst beendet).
const isRunning = (id) => S.llama && S.llama.model_id === id && ['ready', 'loading'].includes(S.llama.state);
function updateRunButtons() {
  document.querySelectorAll('[data-run]').forEach(setRunButton);
  document.querySelectorAll('[data-del]').forEach((b) => {
    const on = isRunning(b.dataset.del);
    b.disabled = on; b.title = on ? t('Läuft gerade, erst stoppen') : t('Modell von der Festplatte löschen');
  });
}
function setRunButton(b) {
    const id = b.dataset.run, on = isRunning(id);
    b.className = 'btn small' + (on ? '' : ' primary');
    b.textContent = on ? (S.llama.state === 'loading' ? t('Stoppen (lädt …)') : t('Stoppen')) : t('Starten');
    b.onclick = () => act(async () => {
      if (on) { await api('POST', '/api/local/stop', {}); toast(t('Modell gestoppt')); }
      else { await api('POST', '/api/local/start', { model: id }); toast(t('Modell wird gestartet')); }
      S.llama = await api('GET', '/api/local/status'); updateRunButtons();
    });
}

/* Eignung und Geschwindigkeit: gemessen (nach der Optimierung) oder geschätzt aus Dateigröße und Gerät */
const fitLabels = () => ({ gut: ['ready', t('schnell')], geht: ['loading', t('läuft gut')], langsam: ['error', t('langsam')], zu_gross: ['stopped', t('zu groß')] });
function fitLine(m, o) {
  const g = o && o.gen ? Number(o.gen) : 0;      // gemessener Wert hat Vorrang vor der Schätzung
  const lab = g ? (g >= 15 ? fitLabels().gut : g >= 8 ? fitLabels().geht : fitLabels().langsam) : fitLabels()[m.est_fit];
  if (!lab) return null;
  const txt = o && o.gen ? t('{0} Token/s gemessen', num(o.gen)) : m.est_tps ? t('≈ {0} Token/s geschätzt', Math.round(m.est_tps)) : '';
  return h('div', { class: 'small', style: 'margin-top:6px', title: t('Die Schätzung stammt aus Dateigröße und Gerät. Nach „Automatisch optimieren“ steht hier der gemessene Wert.') },
    h('span', { class: 'pill ' + lab[0] }, lab[1]), txt ? h('span', { class: 'muted', style: 'margin-left:8px' }, txt) : null);
}
const UNCENSORED = /heretic|uncensor|abliterat|unfilter|jailbreak|no[-_ ]?refusal/i;
const uncBadge = (name) => (UNCENSORED.test(name) ? h('span', { class: 'badge warn', style: 'margin-left:6px', title: t('Dieses Modell wurde so verändert, dass es kaum noch ablehnt. Verantwortung und Prüfung der Antworten liegen bei dir.') }, t('unzensiert')) : null);
function modelCard(m, gpu) {
  const p = m.profile, o = m.optimized;
  const tags = [m.arch, gb(m.size)];
  if (m.experts) tags.push(t('MoE · {0} Experts', m.experts)); if (m.mmproj) tags.push(t('Bilder')); if (m.nextn) tags.push('MTP');
  const summary = t('Kontext {0}', kfmt(p.ctx)) + ' · ' + (m.experts ? t('Experts im RAM: {0} von {1} Schichten', p.ncmoe, m.blocks) : p.ngl >= 99 ? t('alle Schichten auf der GPU') : t('{0} Schichten auf der GPU', p.ngl)) + ' · ' + t('{0} Threads', p.threads);
  const panel = h('div', { style: 'display:none;margin-top:12px' });
  const log = h('pre', { class: 'log', style: 'display:none' });
  const running = isRunning(m.id);
  const runBtn = h('button', { class: 'btn small', 'data-run': m.id }); setRunButton(runBtn);
  const numIn = (id, val, extra = {}) => h('input', { type: 'number', id: 'p-' + id + m.path.length, value: val, ...extra });
  const pid = (k) => $('p-' + k + m.path.length);
  const profileForm = () => {
    OPT_UI[m.id] = log;
    const sel = h('select', { id: 'p-ctxsel' + m.path.length }, [4096, 8192, 16384, 32768, 65536, 131072, 262144].filter((x) => !m.ctx_train || x <= m.ctx_train).map((x) => h('option', { value: x }, kfmt(x))));
    sel.value = String(p.ctx); sel.addEventListener('change', () => { pid('ctx').value = sel.value; });
    panel.replaceChildren(...[h('div', { class: 'grid2' },
      field(t('Kontext (Token)'), h('div', { class: 'row', style: 'flex-wrap:nowrap' }, numIn('ctx', p.ctx, { min: '512', step: '1024' }), sel), t('Mehr Kontext braucht mehr Speicher.')),
      m.experts ? field(t('Experts im RAM (Schichten)'), numIn('ncmoe', p.ncmoe, { min: '0', max: String(m.blocks) }), t('Höher spart VRAM, niedriger ist schneller, bis der VRAM überläuft.')) : field(t('Schichten auf der GPU'), numIn('ngl', p.ngl, { min: '0' }), t('99 = alle')),
      field(t('CPU-Threads'), numIn('threads', p.threads, { min: '1' }), t('Bei Hybrid-CPUs am besten die Zahl der schnellen Kerne.')),
      field(t('Gleichzeitige Gespräche'), numIn('np', p.np, { min: '1' })),
      field(t('Temperatur'), h('input', { type: 'number', id: 'p-temp' + m.path.length, value: p.temp ?? '', step: '0.05', min: '0', max: '2' })),
      field(t('KV-Cache'), h('select', { id: 'p-kv' + m.path.length, value: p.kv }, ['f16', 'q8_0', 'q4_0'].map((k) => h('option', { value: k }, k))), t('q8_0 spart Speicher, kostet aber meist Tempo.')),
      field(t('Batch / Ubatch (0 = Standard)'), h('div', { class: 'row', style: 'flex-wrap:nowrap' }, numIn('batch', p.batch, { min: '0' }), numIn('ubatch', p.ubatch, { min: '0' }))),
      field(t('Weitere Argumente für llama-server'), h('input', { type: 'text', id: 'p-extra' + m.path.length, value: p.extra }))),
      h('div', { class: 'row', style: 'margin-top:10px' },
        h('label', { class: 'chk' }, h('input', { type: 'checkbox', id: 'p-flash' + m.path.length, checked: p.flash }), t('Flash Attention')),
        m.nextn ? h('label', { class: 'chk' }, h('input', { type: 'checkbox', id: 'p-mtp' + m.path.length, checked: p.mtp }), t('MTP (schnelleres Schreiben)')) : null,
        m.mmproj ? h('label', { class: 'chk' }, h('input', { type: 'checkbox', id: 'p-mm' + m.path.length, checked: p.mmproj }), t('Bildverständnis (braucht mehr RAM)')) : null),
      // Automatische Optimierung: Grenzen hier, Start mit dem Knopf unten, Fortschritt im Protokoll darunter
      h('div', { class: 'grid2', style: 'margin-top:12px' },
        field(t('Höchster Kontext beim Optimieren (leer = automatisch)'), h('input', { type: 'number', id: 'o-ctx', value: '', placeholder: t('Automatisch'), min: '2048', step: '1024' }), t('Automatisch geht bis 128k, begrenzt durch das Modell.')),
        field(t('VRAM-Reserve für das System (MB)'), h('input', { type: 'number', id: 'o-res', value: 900, min: '0', step: '100' }), t('Bleibt für Desktop und Browser frei.'))),
      m.nextn ? h('label', { class: 'chk', style: 'margin-top:8px' }, h('input', { type: 'checkbox', id: 'o-mtp' }), t('MTP beim Optimieren ebenfalls testen')) : null,
      h('div', { class: 'row', style: 'margin-top:12px' }, h('button', { class: 'btn primary', onclick: () => act(async () => {
        const g = (k) => pid(k).value;
        await api('PUT', '/api/local/profile', { model: m.id, profile: {
          ctx: g('ctx'), ncmoe: m.experts ? g('ncmoe') : p.ncmoe, ngl: m.experts ? p.ngl : g('ngl'), threads: g('threads'), np: g('np'), temp: g('temp'),
          kv: g('kv'), batch: g('batch'), ubatch: g('ubatch'), extra: g('extra'), flash: pid('flash').checked,
          mtp: m.nextn ? pid('mtp').checked : false, mmproj: m.mmproj ? pid('mm').checked : false } });
        toast(t('Gespeichert. Gilt beim nächsten Start des Modells.')); await reload(); }) }, t('Speichern')),
        h('button', { class: 'btn', 'data-optbtn': m.id, title: t('Testet mit dem echten Modell die besten Werte für diesen Rechner. Dauert 10 bis 30 Minuten, den Rechner in der Zeit möglichst in Ruhe lassen.'),
          onclick: () => act(async () => { log.dataset.done = ''; await api('POST', '/api/optimize/start', { model: m.id, ctx: $('o-ctx').value, reserve_mb: $('o-res').value, try_mtp: m.nextn ? $('o-mtp').checked : false }); pollOpt(); }) }, t('⚡ Automatisch optimieren')),
        h('button', { class: 'btn danger', 'data-optcancel': m.id, style: 'display:none', onclick: () => act(() => api('POST', '/api/optimize/cancel', {})) }, t('Optimierung abbrechen')),
        h('button', { class: 'btn', onclick: () => togglePanel() }, t('Schließen'))),
      log].filter((x) => x != null));
    pollOpt();
  };
  const togglePanel = () => {
    const open = panel.style.display === 'none';
    if (open) profileForm();
    panel.style.display = open ? '' : 'none';
    OPEN_PANELS[m.id + ':cfg'] = open;
  };
  const card = h('div', { class: 'card' },
    h('div', { class: 'row sp' }, h('div', {}, h('b', {}, m.name), h('div', { class: 'muted small' }, m.repo + ' · ' + tags.join(' · '))),
      h('div', { class: 'row' },
        h('button', { class: 'btn small', onclick: () => togglePanel() }, t('Einstellungen')),
        h('button', { class: 'btn small', 'data-del': m.id, title: running ? t('Läuft gerade, erst stoppen') : t('Modell von der Festplatte löschen'), disabled: running, onclick: async () => {
          const users = S.config.agents.filter((a) => a.model === m.id).map((a) => a.name);
          const msg = (m.path.toLowerCase().includes('.lmstudio')
            ? t('Modell „{0}“ ({1}) endgültig von der Festplatte löschen?\n\n{2}\n\nDas geht nicht rückgängig und betrifft auch LM Studio, das diese Datei ebenfalls nutzt.', m.name, gb(m.size), m.path)
            : t('Modell „{0}“ ({1}) endgültig von der Festplatte löschen?\n\n{2}\n\nDas geht nicht rückgängig.', m.name, gb(m.size), m.path))
            + (users.length ? '\n\n' + t('Diese Agenten nutzen es und brauchen danach ein anderes Modell: {0}.', users.join(', ')) : '');
          if (await ask(msg, t('Löschen'))) act(async () => { const r = await api('POST', '/api/local/delete', { model: m.id }); toast(t('{0} freigegeben', gb(r.freed))); await reload(); });
        } }, icon('trash')),
        runBtn)),
    h('div', { class: 'small', style: 'margin-top:6px' }, summary),
    fitLine(m, o),
    o ? h('div', { class: 'small', style: 'color:var(--ok)' }, t('✓ Optimiert am {0}: {1} Token/s beim Schreiben, {2} beim Einlesen, VRAM {3}', o.date, num(o.gen), o.pp, gb(o.vram)) + (o.baseline_gen ? ' ' + t('(Basis {0})', num(o.baseline_gen)) : '')) : h('div', { class: 'small muted' }, t('Noch nicht optimiert. Die Werte oben sind ein Vorschlag aus Modell- und Gerätegröße.')),
    panel);
  if (OPEN_PANELS[m.id + ':cfg'] || OPEN_PANELS[m.id + ':opt']) { OPEN_PANELS[m.id + ':opt'] = false; togglePanel(); }
  return card;
}

/* Online-Konto in zwei Schritten: Anbieter wählen, Schlüssel einfügen, „Verbinden“. Modelle werden automatisch geladen. */
function connectCard(page) {
  const box = h('div', { class: 'card', style: 'order:-1' });
  const cloud = S.presets.filter((x) => !x.local);
  const step1 = () => {
    box.replaceChildren(h('h2', {}, t('Online-Konto verbinden')),
      h('p', { class: 'muted small' }, t('Wähle deinen Anbieter. Mit deinem eigenen API-Schlüssel sendet dieser Agent Nachrichten, Dateien und Bilder an den Anbieter. Kosten und Datenschutz liegen bei dir. Prüfe dort die Bedingungen und lege am besten ein Ausgabenlimit fest.')),
      h('div', { class: 'tiles' }, cloud.map((x) => h('button', { class: 'tile', onclick: () => step2(x) }, h('b', {}, x.name)))));
  };
  const step2 = (x) => {
    const key = h('input', { type: 'password', placeholder: t('API-Schlüssel hier einfügen'), autocomplete: 'off', style: 'flex:1' });
    box.replaceChildren(h('div', { class: 'row sp' }, h('h2', {}, t('{0} verbinden', x.name)), h('button', { class: 'btn small', onclick: step1 }, t('← Zurück'))),
      h('ol', { class: 'small', style: 'line-height:1.7' },
        h('li', {}, t('Schlüssel erstellen: '), h('a', { href: x.keys_url, target: '_blank', rel: 'noopener noreferrer' }, x.keys_url.replace('https://', ''))),
        h('li', {}, t('Schlüssel kopieren und hier einfügen.')),
        h('li', {}, t('Auf „Verbinden“ klicken. LokalAgent lädt die Modelle selbst.'))),
      x.hint ? h('p', { class: 'muted small' }, x.hint) : null,
      h('div', { class: 'row' }, key, h('button', { class: 'btn primary', onclick: () => act(async () => {
        if (!key.value.trim()) throw new Error(t('Bitte zuerst den Schlüssel einfügen.'));
        const { id } = await api('POST', '/api/providers', { name: x.name, base_url: x.base_url, api_key: key.value.trim() });
        key.value = '';
        try { const r = await api('POST', '/api/providers/' + id + '/models', {}); await refreshState(); step3(id, x.name, r.models); }
        catch (e) { await refreshState(); toast(t('Gespeichert, aber die Verbindung klappt nicht: {0}', e.message), true); await reload(); }
      }) }, t('Verbinden'))),
      h('p', { class: 'muted small' }, t('Der Schlüssel wird nur auf diesem Rechner gespeichert und nie in der Oberfläche angezeigt. Du kannst ihn jederzeit löschen.')));
  };
  const step3 = (pid, name, models) => {
    const sel = h('select', {}, models.map((m) => h('option', { value: m }, m)));
    box.replaceChildren(h('h2', {}, t('✓ {0} ist verbunden', name)), h('p', { class: 'small' }, t('{0} Modelle gefunden. Wähle eines und lege direkt einen Agenten an:', models.length)),
      h('div', { class: 'row' }, sel, h('button', { class: 'btn primary', onclick: () => act(async () => {
        const a = await api('POST', '/api/agents', { name: name.split(' ')[0], provider: pid, model: sel.value });
        await refreshState(); location.hash = '#/agents/' + a.id; }) }, t('Agent anlegen')),
        h('button', { class: 'btn', onclick: () => act(reload) }, t('Fertig'))));
  };
  step1();
  page.append(box);
}

async function onlineTab(page) {
  const provs = S.config.providers.filter((p) => p.type !== 'llama');
  page.append(h('p', { class: 'muted' }, t('Jeder Anbieter mit OpenAI-kompatibler Schnittstelle funktioniert.') + ' ' + (S.hw && S.hw.os === 'windows' ? t('Schlüssel werden mit Windows verschlüsselt (DPAPI) gespeichert und erscheinen nie in der Oberfläche.') : t('Schlüssel liegen in der Konfigurationsdatei, die nur dein Benutzer lesen kann und erscheinen nie in der Oberfläche.'))));
  provs.forEach((p) => {
    const key = h('input', { type: 'password', placeholder: p.has_key ? t('•••••• (gespeichert, leer lassen zum Behalten)') : t('API-Schlüssel'), autocomplete: 'off' });
    const name = h('input', { type: 'text', value: p.name }), url = h('input', { type: 'text', value: p.base_url });
    const mods = h('div', { class: 'muted small', style: 'margin-top:8px' }, p.models.length ? t('{0} Modelle: {1}', p.models.length, p.models.slice(0, 12).join(', ') + (p.models.length > 12 ? ' …' : '')) : t('Modelle noch nicht geladen.'));
    page.append(h('div', { class: 'card' }, h('div', { class: 'grid2' }, field(t('Name'), name), field(t('Adresse'), url), field(t('API-Schlüssel'), key)),
      h('div', { class: 'row', style: 'margin-top:10px' },
        h('button', { class: 'btn primary', onclick: () => act(async () => { await api('PUT', '/api/providers/' + p.id, { name: name.value, base_url: url.value, api_key: key.value }); toast(t('Gespeichert')); await reload(); }) }, t('Speichern')),
        h('button', { class: 'btn', onclick: () => act(async () => { if (key.value) await api('PUT', '/api/providers/' + p.id, { name: name.value, base_url: url.value, api_key: key.value }); const r = await api('POST', '/api/providers/' + p.id + '/models', {}); toast(t('{0} Modelle geladen', r.models.length)); await reload(); }) }, t('Verbindung testen / Modelle laden')),
        p.has_key ? h('button', { class: 'btn', onclick: () => act(async () => { await api('PUT', '/api/providers/' + p.id, { clear_key: true }); await reload(); }) }, t('Schlüssel löschen')) : null,
        h('span', { style: 'flex:1' }),
        h('button', { class: 'btn danger', onclick: async () => { if (await ask(t('Anbieter „{0}“ entfernen?', p.name), t('Entfernen'))) act(async () => { await api('DELETE', '/api/providers/' + p.id); await reload(); }); } }, t('Entfernen'))), mods));
  });
  connectCard(page);
  const preset = h('select', {}, h('option', { value: '' }, t('– Vorlage wählen –')), S.presets.map((x) => h('option', { value: x.base_url }, x.name)));
  const n = h('input', { type: 'text', placeholder: t('Name') }), u = h('input', { type: 'text', placeholder: 'https://…/v1' }), k = h('input', { type: 'password', placeholder: t('API-Schlüssel'), autocomplete: 'off' });
  preset.addEventListener('change', () => { u.value = preset.value; n.value = preset.selectedOptions[0].text; });
  page.append(h('details', { class: 'card' }, h('summary', { style: 'cursor:pointer;font-weight:600' }, t('Eigener Anbieter (Adresse selbst eintragen)')), h('div', { class: 'grid2', style: 'margin-top:10px' }, field(t('Vorlage'), preset), field(t('Name'), n), field(t('Adresse'), u), field(t('API-Schlüssel'), k)),
    h('button', { class: 'btn primary', style: 'margin-top:10px', onclick: () => act(async () => { await api('POST', '/api/providers', { name: n.value, base_url: u.value, api_key: k.value }); toast(t('Hinzugefügt')); await reload(); }) }, t('Hinzufügen')),
    h('p', { class: 'muted small' }, t('Anthropic (Claude) wird über die OpenAI-kompatible Schnittstelle angebunden. Einige Sonderfunktionen stehen dort nicht zur Verfügung.'))));
}

/* ================= Websuche ================= */
VIEWS.web = async (main) => {
  const page = h('div', { class: 'page' }); main.append(page);
  page.append(...pageHead(t('Websuche'), t('Mit diesen Einstellungen suchen Agenten im Internet. Dabei verlassen Suchbegriffe deinen Rechner.')));
  const w = S.config.websearch, P = S.websearch_providers;
  const prov = h('select', { id: 'w-prov', value: w.provider }, Object.entries(P).map(([k, v]) => h('option', { value: k }, v.label)));
  const box = h('div');
  const draw = () => {
    const d = P[prov.value]; box.replaceChildren();
    if (d.url) box.append(field(t('SearXNG-Adresse'), h('input', { type: 'text', id: 'w-url', value: w.searxng_url, placeholder: 'http://localhost:8888' }), t('Eine eigene Instanz schützt deine Suchanfragen am besten.')));
    if (d.key) box.append(field(t('API-Schlüssel'), h('input', { type: 'password', id: 'w-key', placeholder: w.has_key ? t('•••••• (gespeichert)') : t('Schlüssel'), autocomplete: 'off' })));
    if (d.cx) box.append(field(t('Suchmaschinen-ID (cx)'), h('input', { type: 'text', id: 'w-cx', value: w.google_cx || '' }),
      t('Beides legst du bei Google in der „Programmable Search Engine“ an (programmablesearchengine.google.com). Kostenlos sind etwa 100 Anfragen pro Tag. Ob Google die Schnittstelle für neue Konten noch freigibt, bitte dort prüfen.')));
    if (prov.value === 'brave') box.append(h('p', { class: 'muted small' }, h('span', {}, t('Schlüssel erstellen: ')), h('a', { href: 'https://brave.com/search/api/', target: '_blank', rel: 'noopener noreferrer' }, 'brave.com/search/api'),
      t(' (kostenpflichtiger Tarif, eine Kreditkarte ist nötig). Bis ein Schlüssel eingetragen ist, nutzt LokalAgent ersatzweise die kostenlose Suche.')));
    if (prov.value === 'duckduckgo') box.append(h('p', { class: 'muted small' }, t('Ohne Schlüssel und ohne Kosten: LokalAgent probiert DuckDuckGo, dann Bing und zuletzt Wikipedia. Ausgefallene Quellen werden 5 Minuten übersprungen. Für zuverlässigere Treffer gibt es Tavily mit kostenlosem Tarif (1.000 Anfragen im Monat, keine Kreditkarte nötig).')));
  };
  prov.addEventListener('change', draw); draw();
  const out = h('pre', { class: 'log', style: 'display:none' });
  page.append(h('div', { class: 'card' },
    h('div', { class: 'grid2' }, field(t('Suchanbieter'), prov), box,
      field(t('Treffer pro Suche'), h('input', { type: 'number', id: 'w-max', value: w.max_results, min: '1', max: '15' })),
      field(t('Zeichen pro abgerufener Seite'), h('input', { type: 'number', id: 'w-chars', value: w.fetch_chars, min: '1000', max: '50000', step: '1000' }), t('Weniger spart Kontext bei kleinen Modellen.'))),
    h('div', { style: 'height:10px' }),
    field(t('Gesperrte Seiten (eine Domain pro Zeile)'), h('textarea', { id: 'w-block', rows: 3, style: 'min-height:0' }, w.blocklist.join('\n'))),
    h('div', { style: 'margin-top:10px' }, check(t('Heutiges Datum in die Ergebnisse schreiben (hilft bei aktuellen Fragen)'), w.add_date, null)),
    h('div', { class: 'row', style: 'margin-top:12px' },
      h('button', { class: 'btn primary', onclick: () => act(async () => {
        await api('PUT', '/api/websearch', { provider: prov.value, searxng_url: $('w-url') ? $('w-url').value : undefined, google_cx: $('w-cx') ? $('w-cx').value : undefined,api_key: $('w-key') ? $('w-key').value : undefined,
          max_results: $('w-max').value, fetch_chars: $('w-chars').value, blocklist: $('w-block').value, add_date: main.querySelector('.chk input').checked });
        toast(t('Gespeichert')); await reload(); }) }, t('Speichern')),
      h('button', { class: 'btn', onclick: () => act(async () => { out.style.display = ''; out.textContent = t('Suche läuft …'); const r = await api('POST', '/api/websearch/test', { query: 'Hamburg Hafen' }); out.textContent = r.ok ? r.text : t('Fehler: {0}', r.text); }) }, t('Testsuche (Speichern zuerst)'))), out));
};

/* ================= Einstellungen ================= */
function qrFor(url) {
  try { return h('div', { class: 'qr' }, QR.svg(url, 200)); }
  catch (e) { return h('div', { class: 'errbox' }, t('QR-Code nicht möglich: {0}', e.message)); }
}
VIEWS.settings = async (main) => {
  const page = h('div', { class: 'page', style: 'display:none' }); main.append(page);      // bleibt unsichtbar, bis die Karten gruppiert sind (sonst erscheint kurz „Fernzugriff“ vor den zugeklappten Gruppen)
  page.append(...pageHead(t('Einstellungen'), t('Fernzugriff, Autostart, Protokoll und Datenschutz.')));
  const R = await api('GET', '/api/remote'), local = S.local;
  const auto = await api('GET', '/api/autostart');
  const urlIn = h('input', { type: 'text', readonly: true, value: R.url || '' });
  page.append(h('div', { class: 'card', 'data-card': 'fern' }, h('div', { class: 'row sp' }, h('h2', {}, t('Fernzugriff über Tailscale')),
    h('span', { class: 'pill ' + (R.listening ? 'ready' : '') }, R.listening ? t('aktiv') : t('aus'))),
    h('p', { class: 'muted small' }, t('So erreichst du deinen Agenten vom Handy aus, ohne Cloud-Dienst: Installiere Tailscale auf PC und Handy, melde beide im selben Konto an und schalte den Zugriff hier ein. Der Server lauscht dann nur auf der Tailscale-Adresse und verlangt einen Zugangsschlüssel.')),
    h('p', { class: 'small' }, R.tailscale.installed ? t('Tailscale gefunden. Adresse: {0}', (R.tailscale.ip || t('nicht angemeldet')) + (R.tailscale.dns ? ' (' + R.tailscale.dns + ')' : '')) : t('⚠ Tailscale wurde nicht gefunden (tailscale.com/download).')),
    (R.error && !(R.tailscale.installed && !R.tailscale.ip && !R.tailscale.dns)) ? h('div', { class: 'errbox' }, R.error) : null,
    (R.tailscale.installed && !R.tailscale.ip && !R.tailscale.dns) ? h('div', { class: 'hint' }, t('Tailscale läuft nicht oder ist nicht angemeldet. Solange keine Tailscale-Adresse da ist, bleiben QR-Code, Adresse und Passwortfeld ausgeblendet. Öffne Tailscale und verbinde dich (Symbol im Infobereich der Taskleiste), dann erscheinen sie hier von selbst.')) : null,
    check(t('Fernzugriff einschalten'), R.enabled, (e) => local && act(async () => { await api('PUT', '/api/remote', { enabled: e.target.checked }); await render(); })),
    check(t('Rechteklasse 3 aus der Ferne wie Klasse 2 behandeln (empfohlen: Änderungen brauchen deine Freigabe)'), R.downgrade_class3, (e) => local && act(() => api('PUT', '/api/remote', { downgrade_class3: e.target.checked }))),
    R.url ? h('div', { class: 'qrbox' }, qrFor(R.url),
      h('div', {}, h('b', {}, t('Mit dem Handy scannen')),
        h('p', { class: 'muted small', style: 'margin:4px 0 0' }, t('Kamera-App öffnen und auf den Code halten (Tailscale muss auf dem Handy verbunden sein). Der Code enthält den Zugangsschlüssel, also nicht fotografieren oder weitergeben.')))) : null,
    R.url ? h('div', { style: 'margin-top:10px' }, field(t('Eigenes Passwort festlegen (statt des zufälligen Schlüssels, mindestens 8 Zeichen, ohne Leerzeichen)'),
      h('div', { class: 'row', style: 'flex-wrap:nowrap' }, h('input', { type: 'password', id: 'r-pw', autocomplete: 'new-password', placeholder: t('Neues Passwort') }),
        h('button', { class: 'btn', onclick: () => act(async () => { await api('PUT', '/api/remote', { password: $('r-pw').value }); toast(t('Passwort gespeichert. Bisherige Geräte müssen sich neu anmelden.')); await render(); }) }, t('Speichern')))),
      h('p', { class: 'muted small', style: 'margin:4px 0 0' }, t('Am Handy erscheint dann eine Anmeldemaske. Das Passwort steht wie der Schlüssel in der Konfigurationsdatei dieses Rechners. Nach 5 falschen Eingaben ist die Adresse 5 Minuten gesperrt.'))) : null,
    R.url ? h('div', { style: 'margin-top:10px' }, field(t('Oder als Adresse (enthält den Zugangsschlüssel, nicht weitergeben)'), h('div', { class: 'row', style: 'flex-wrap:nowrap' }, urlIn,
      h('button', { class: 'btn', onclick: () => { navigator.clipboard.writeText(R.url); toast(t('Kopiert')); } }, t('Kopieren')),
      h('button', { class: 'btn', onclick: async () => { if (local && await ask(t('Neuen Schlüssel erzeugen? Bisherige Geräte müssen sich neu anmelden.'), t('Neu erzeugen'), false)) act(async () => { await api('PUT', '/api/remote', { new_token: true }); await render(); }); } }, t('Neu erzeugen'))))) : null,
    !local ? h('p', { class: 'muted small' }, t('Diese Einstellungen lassen sich nur am Rechner selbst ändern.')) : null));
  const lm = await api('GET', '/api/local/models').catch(() => ({ models: [] }));
  const preSel = h('select', { id: 'c-pre', style: 'width:auto;max-width:420px', disabled: !local, onchange: (ev) => act(async () => {
    await api('PUT', '/api/local/settings', { preload_model: ev.target.value }); S.config.llama.preload_model = ev.target.value; toast(t('Gespeichert')); }) },
    h('option', { value: '' }, t('Nein, erst wenn ein Agent es braucht')), lm.models.map((m) => h('option', { value: m.id }, m.name || m.id)));
  preSel.value = (S.config.llama && S.config.llama.preload_model) || '';
  page.append(h('div', { class: 'card', 'data-card': 'autostart' }, h('h2', {}, t('Autostart')),
    h('p', { class: 'muted small' }, t('LokalAgent startet dann beim Anmelden am Rechner im Hintergrund, damit der Fernzugriff immer bereit ist.')),
    check(t('Beim Anmelden starten'), auto.enabled, (e) => act(async () => { await api('POST', '/api/autostart', { enabled: e.target.checked }); toast(t('Gespeichert')); })),
    h('div', { style: 'margin-top:14px' }, field(t('Modell laden, sobald LokalAgent startet'), preSel,
      t('Das Modell wird geladen und aufgewärmt, sobald LokalAgent startet, bei eingeschaltetem Autostart also gleich nach der Anmeldung. Der erste Auftrag muss dann nicht warten. Nach der Leerlaufzeit gibt der Server es wieder frei (Modelle → Pfade und Server-Einstellungen, 0 = nie).')))));
  const sc = await api('GET', '/api/shortcuts').catch(() => ({}));
  const scBox = (key, label) => h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: !!sc[key], disabled: !local,
    onchange: (e) => act(async () => { await api('POST', '/api/shortcuts', e.target.checked ? { [key]: true } : { ['remove_' + key]: true }); toast(e.target.checked ? t('Verknüpfung angelegt') : t('Verknüpfung entfernt')); }) }), label);
  page.append(h('div', { class: 'card', 'data-card': 'programm' }, h('h2', {}, t('Als Programm nutzen')),
    h('p', { class: 'muted small' }, t('Mit einer Verknüpfung startet LokalAgent in einem eigenen Fenster ohne Adressleiste und mit eigenem Symbol. Wird das Fenster geschlossen, endet das Programm samt Modell (außer der Fernzugriff ist eingeschaltet).')),
    scBox('start_menu', { windows: t('Im Startmenü'), macos: t('In „Programme“ des Benutzers'), linux: t('Im Anwendungsmenü') }[S.hw.os] || t('Im Startmenü')),
    scBox('desktop', S.hw.os === 'windows' ? t('Auf dem Desktop') : t('Auf dem Schreibtisch')),
    h('p', { class: 'muted small' }, {
      windows: t('An die Taskleiste heften: LokalAgent über die Verknüpfung starten, dann in der Taskleiste mit der rechten Maustaste auf das Symbol klicken und „An Taskleiste anheften“ wählen. Im Startmenü geht es über „Verknüpfung → An Start anheften“.'),
      macos: t('Ins Dock legen: LokalAgent über das App-Symbol starten, dann im Dock mit der rechten Maustaste auf das Symbol klicken und „Optionen → Im Dock behalten“ wählen. Beim ersten Start fragt macOS eventuell nach einer Bestätigung (Rechtsklick → Öffnen).'),
      linux: t('Je nach Desktop lässt sich der Eintrag aus dem Anwendungsmenü per Rechtsklick an die Leiste oder zu den Favoriten hinzufügen. Auf dem Schreibtisch braucht die Datei eventuell per Rechtsklick „Start erlauben“.') }[S.hw.os])));
  const theme = h('select', { value: localStorage.getItem('theme') || '' }, [['', t('Wie das System')], ['light', t('Hell')], ['dark', t('Dunkel')]].map(([k, lab]) => h('option', { value: k }, lab)));
  theme.addEventListener('change', () => { if (theme.value) localStorage.setItem('theme', theme.value); else localStorage.removeItem('theme'); applyTheme(); });
  const langSel = h('select', { value: (S.config && S.config.language) || 'auto' }, [['auto', t('Automatisch (Sprache des Systems)')], ['de', 'Deutsch'], ['en', 'English']].map(([k, lab]) => h('option', { value: k }, lab)));
  langSel.addEventListener('change', () => act(async () => { await api('PUT', '/api/language', { language: langSel.value }); location.reload(); }));
  const SW = ['#00b96b', '#2f7de1', '#e8590c', '#e03131', '#c9971c'];      // Grün (Standard), Blau, Orange, Rot, Gold
  const pick = (c) => { if (c) localStorage.setItem('accent', c); else localStorage.removeItem('accent'); applyAccent(); render(); };
  const cur = localStorage.getItem('accent') || '';
  const accentRow = h('div', { class: 'row', style: 'gap:8px;align-items:center' },
    SW.map((c) => h('button', { type: 'button', class: 'swatch' + ((cur || SW[0]).toLowerCase() === c ? ' on' : ''), style: 'background:' + c, title: c === SW[0] ? t('Standard (Grün)') : c, onclick: () => pick(c === SW[0] ? '' : c) })),
    h('input', { type: 'color', class: 'swatchpick', value: cur || SW[0], title: t('Eigene Farbe wählen'), onchange: (e) => pick(e.target.value) }));
  page.append(h('div', { class: 'card', 'data-card': 'darstellung' }, h('h2', {}, t('Darstellung')), field(t('Farbschema'), theme), field(t('Akzentfarbe'), accentRow), field(t('Sprache') + ' / Language', langSel)));
  page.append(h('div', { class: 'card', 'data-card': 'notify' }, h('h2', {}, t('Benachrichtigungen')),
    h('p', { class: 'muted small' }, t('Eine Meldung des Betriebssystems, wenn ein Agent fertig ist oder eine Freigabe braucht und du gerade in einem anderen Programm arbeitest. Sie zeigt nur den Chatnamen, keine Inhalte. Der Chat muss dafür in LokalAgent geöffnet bleiben.')),
    check(t('Benachrichtigen'), NOTIFY.on, (ev) => act(async () => {
      const box = ev.target;
      if (!box.checked) {
        localStorage.removeItem('notify'); localStorage.removeItem('notifyNative');
        await api('POST', '/api/notify', { off: true }).catch(() => { /* Fernzugriff: nichts zu entfernen */ });
        return;
      }
      const native = await api('POST', '/api/notify', {}).then((r) => r.native, () => false);
      if (native) { localStorage.setItem('notify', '1'); localStorage.setItem('notifyNative', '1'); toast(t('Gespeichert')); return; }
      const perm = 'Notification' in window ? await Notification.requestPermission() : 'denied';
      if (perm !== 'granted') { box.checked = false; toast(t('Benachrichtigungen sind für dieses Fenster blockiert oder nicht verfügbar.'), true); return; }
      localStorage.setItem('notify', '1');
      toast(t('Gespeichert'));
    }))));
  page.append(h('div', { class: 'card', 'data-card': 'handbuch' }, h('h2', {}, t('Handbuch')),
    h('p', { class: 'muted small' }, t('Anleitung und Dokumentation mit Bildern: Einrichtung, alle Funktionen und alle Sicherheitsfunktionen. Das Handbuch gibt es auf Deutsch und Englisch, es folgt der gewählten Sprache.')),
    h('div', { class: 'row' }, h('a', { class: 'btn primary', href: '/handbuch/', target: '_blank', rel: 'noopener' }, t('Handbuch öffnen')), ' ',
      h('a', { class: 'btn', href: '/handbuch/' + (S.lang === 'en' ? 'LokalAgent-Manual.pdf' : 'LokalAgent-Handbuch.pdf'), download: S.lang === 'en' ? 'LokalAgent-Manual.pdf' : 'LokalAgent-Handbuch.pdf' }, t('Als PDF herunterladen')))));
  const log = h('pre', { class: 'log', style: 'display:none' });
  page.append(h('div', { class: 'card', 'data-card': 'protokoll' }, h('h2', {}, t('Protokoll')),
    h('p', { class: 'muted small' }, t('Jeder Werkzeugaufruf und jede Freigabe wird in audit.log festgehalten, ebenso Zugriffe aus der Ferne.')),
    h('button', { class: 'btn', onclick: (ev) => { const b = ev.currentTarget;
      if (log.style.display !== 'none') { log.style.display = 'none'; b.textContent = t('Letzte Einträge zeigen'); return; }
      act(async () => { const r = await api('GET', '/api/audit?n=120'); log.textContent = r.lines.join('\n') || t('(leer)'); log.style.display = ''; b.textContent = t('Einträge ausblenden'); }); } }, t('Letzte Einträge zeigen')), log));
  page.append(h('div', { class: 'card', 'data-card': 'daten' }, h('h2', {}, t('Datenschutz')),
    h('ul', { class: 'small' },
      h('li', {}, t('Nichts verlässt den Rechner, außer an Anbieter, Suchdienste und Downloads, die du selbst einrichtest oder anklickst.')),
      h('li', {}, t('Keine Statistik, keine Fehlerberichte, keine Cloud-Konten.')),
      h('li', {}, t('Die Update-Prüfung ist ausgeschaltet, bis du sie einschaltest. Sie fragt nur api.github.com und sendet keine Daten von dir.')),
      h('li', {}, S.hw.os === 'windows' ? t('API-Schlüssel sind mit deinem Windows-Konto verschlüsselt.') : t('API-Schlüssel liegen in der Konfigurationsdatei, die nur dein Benutzer lesen kann (Rechte 600). Eine Verschlüsselung wie unter Windows gibt es hier nicht.')),
      h('li', {}, t('Die Oberfläche lauscht nur auf 127.0.0.1, außer du schaltest den Fernzugriff ein.')))));
  let U = await api('GET', '/api/update').catch(() => null);
  let updCard = null;
  /* Nur diese Karte wird ausgetauscht (nicht die ganze Seite), damit aufgeklappte Gruppen und die Bildlaufposition bleiben. */
  const setUpd = (nu) => {
    S.update = U = nu;
    const n = updCard && updCard.isConnected ? buildUpd() : null;
    if (n) {
      const det = updCard.closest('details');
      updCard.replaceWith(n); updCard = n;
      const sm = det && det.querySelector(':scope > summary .asum');
      if (sm) sm.textContent = (U.available && !U.ignored) ? t('Update verfügbar: Version {0}', U.latest) : t('Handbuch und Version {0}', S.version);
    }
    renderRail('settings');
  };
  const buildUpd = () => {
    const shown = U.available && !U.ignored;
    const runBox = h('div', { class: 'hint', style: 'display:none;white-space:pre-wrap' });
    const manual = h('div', { style: 'display:none;margin-top:8px' },
      h('p', { class: 'muted small' }, t('So aktualisierst du: LokalAgent beenden, die neue Zip-Datei von der Release-Seite entpacken und den alten Programmordner ersetzen. Bei einer Installation mit Git genügt „git pull“. Deine Daten liegen im Benutzerordner und bleiben erhalten.')),
      h('a', { class: 'btn', href: U.url, target: '_blank', rel: 'noopener noreferrer' }, t('Release-Seite öffnen')));
    /* Automatisch: startet das Skript lokalagent/updater.py und zeigt dessen Fortschritt. */
    const runUpd = async () => {
      if (!await ask(t('LokalAgent lädt Version {0} von github.com/Odnar-Lab/lokalagent, prüft die Prüfsumme (SHA256), sichert die alten Programmdateien und tauscht sie aus. Chats, Agenten und Einstellungen bleiben unberührt. Danach musst du LokalAgent neu starten.', U.latest), t('Aktualisieren'), false)) return;
      runBox.style.display = ''; runBox.textContent = t('Starte die Aktualisierung …');
      let r = await api('POST', '/api/update/run', { force: !!(U.busy && U.busy.length) });
      while (r.state === 'starting' || r.state === 'running') {
        await new Promise((ok) => setTimeout(ok, 1500));
        if (!runBox.isConnected) return;
        r = await api('GET', '/api/update/run'); runBox.textContent = r.message || '';
      }
      runBox.textContent = r.message || '';
      toast(r.state === 'done' ? t('Aktualisiert. Bitte LokalAgent neu starten.') : t('Die Aktualisierung ist nicht gelungen'), r.state !== 'done');
    };
    return h('div', { class: 'card', 'data-card': 'updates' }, h('div', { class: 'row sp' }, h('h2', {}, t('Nach Updates suchen')),
      h('span', { class: 'pill ' + (shown ? 'ready' : '') }, shown ? t('Update verfügbar') : (U.enabled ? t('automatisch') : t('von Hand')))),
      h('p', { class: 'muted small' }, t('LokalAgent kann bei GitHub nachsehen, ob es eine neuere Version gibt. Dabei geht nur eine Anfrage an api.github.com hinaus, ohne Kennung und ohne Daten von dir. Ohne deine Zustimmung wird nichts heruntergeladen oder installiert.')),
      check(t('Beim Start einmal täglich prüfen'), U.enabled, (e) => local && act(async () => { setUpd(await api('PUT', '/api/update', { check: e.target.checked })); toast(t('Gespeichert')); })),
      h('div', { class: 'row', style: 'margin-top:8px' },
        h('button', { class: 'btn', disabled: !local, onclick: () => act(async () => { const r = await api('POST', '/api/update/check', {}); setUpd(r);
          toast(r.error ? t('Die Prüfung ist nicht gelungen (kein Netz?)') : r.available ? t('Version {0} ist verfügbar', r.latest) : t('Du hast die neueste Version')); }) }, t('Jetzt prüfen')),
        h('span', { class: 'muted small' }, U.last_check ? t('Zuletzt geprüft: {0}', new Date(U.last_check * 1000).toLocaleString()) : t('Noch nicht geprüft'))),
      U.error ? h('div', { class: 'hint' }, t('Die letzte Prüfung ist nicht gelungen (kein Netz?)')) : null,
      U.available ? h('div', { style: 'margin-top:12px' },
        h('p', {}, h('b', {}, t('Version {0} ist verfügbar (du hast {1})', U.latest, U.current))),
        U.notes ? h('div', { class: 'updnotes' }, U.notes) : null,
        (U.busy && U.busy.length) ? h('div', { class: 'hint' }, t('Achtung, es laufen gerade: {0}. Ein Neustart bricht sie ab.', U.busy.join(', '))) : null,
        h('p', { class: 'muted small' }, t('Wähle, wie es weitergehen soll. Chats, Agenten und Einstellungen bleiben in jedem Fall erhalten.')),
        h('div', { class: 'row' },
          h('button', { class: 'btn primary', disabled: !local || U.git, onclick: () => act(runUpd) }, t('Automatisch aktualisieren')),
          h('button', { class: 'btn', onclick: () => { manual.style.display = manual.style.display === 'none' ? '' : 'none'; } }, t('Von Hand aktualisieren')),
          local ? h('button', { class: 'btn', onclick: () => act(async () => { setUpd(await api('PUT', '/api/update', { ignore: U.ignored ? '' : U.latest })); }) }, U.ignored ? t('Doch anzeigen') : t('Nicht aktualisieren (Version ignorieren)')) : null),
        U.git ? h('div', { class: 'hint' }, t('Dies ist eine Git-Installation. Aktualisiere dort mit „git pull“.')) : null,
        runBox, manual) : null);
  };
  if (U) { updCard = buildUpd(); page.append(updCard); }
  page.append(h('div', { class: 'card', 'data-card': 'version' }, h('div', { class: 'row sp' }, h('div', {}, h('b', {}, 'LokalAgent ' + S.version), h('div', { class: 'muted small' }, t('Open Source. Alle Daten bleiben lokal auf diesem Rechner. Der Ordner steht im Handbuch im Kapitel „Wo liegen die Daten?“.'))),
    local ? h('button', { class: 'btn danger', onclick: async () => { if (await ask(t('LokalAgent beenden? Das lokale Modell wird gestoppt.'), t('Beenden'))) api('POST', '/api/quit', {}).then(() => document.body.replaceChildren(h('p', { class: 'pad' }, t('LokalAgent wurde beendet. Dieses Fenster kann geschlossen werden.')))); } }, t('Beenden')) : null)));
  // Gruppen zum Auf- und Zuklappen. Die Karten werden über data-card gefunden, nicht über ihre Anzahl: Eine neue Karte
  // ohne Gruppe bleibt einfach sichtbar, statt die ganze Gruppierung abzuschalten.
  const groups = [['set1', 'settings', t('Allgemein'), t('Aussehen, Sprache und Start des Programms.'), t('Farbschema, Sprache, Programm, Autostart'), ['darstellung', 'notify', 'programm', 'autostart']],
    ['set2', 'phone', t('Fernzugriff'), t('LokalAgent vom Handy aus nutzen, über Tailscale und ohne Cloud.'), R.listening ? t('aktiv') : t('aus'), ['fern']],
    ['set3', 'lock', t('Sicherheit und Daten'), t('Protokoll aller Aktionen und Hinweise zum Datenschutz.'), t('Protokoll, Datenschutz'), ['protokoll', 'daten']],
    ['set4', 'help', t('Hilfe'), t('Handbuch, Updates, Version und Beenden.'), (U && U.available && !U.ignored) ? t('Update verfügbar: Version {0}', U.latest) : t('Handbuch und Version {0}', S.version), ['updates', 'handbuch', 'version']]];
  const card = (name) => page.querySelector(':scope > .card[data-card="' + name + '"]');
  groups.map(([key, ic, title, desc, sum, names]) => [key, ic, title, desc, sum, names.map(card).filter(Boolean)])
    .forEach((g) => page.append(asec(...g)));
  page.style.display = '';
};
