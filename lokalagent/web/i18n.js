'use strict';
/* Zwei Sprachen: Deutsch (Quelltext) und Englisch.
   Der deutsche Text ist zugleich der Schlüssel:  t('Modell „{0}“ gelöscht', name)
   Platzhalter heißen {0}, {1} usw. Die englischen Wörterbücher stehen in web/lang/*.js und rufen I18N.add({...}) auf.
   Fehlt ein Eintrag, erscheint der deutsche Text (und eine Meldung in der Konsole, wenn localStorage.i18nDebug gesetzt ist). */
const I18N = {
  lang: 'de', en: {},
  add(d) { Object.assign(this.en, d); },
  set(l) { this.lang = l === 'en' ? 'en' : 'de'; document.documentElement.lang = this.lang; },
};
function t(de, ...args) {
  let s = de;
  if (I18N.lang === 'en') {
    s = I18N.en[de];
    if (s === undefined) { s = de; if (localStorage.getItem('i18nDebug')) console.warn('[i18n] fehlt:', de); }
  }
  args.forEach((v, i) => { s = s.split('{' + i + '}').join(String(v)); });
  return s;
}
// Zahlen: Deutsch mit Komma, Englisch mit Punkt
const num = (x) => (I18N.lang === 'en' ? String(x) : String(x).replace('.', ','));
