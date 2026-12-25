/* Common presentation layer. Never translates IDs, API payloads or user content. */
(() => {
  'use strict';
  const root = document.documentElement;
  const locale = root.lang === 'en' ? 'en' : 'fr';
  const catalog = window.GHDEMessages || {};
  const lookup = (key, fallback) => Object.hasOwn(catalog, key)
    ? (catalog[key][locale] ?? fallback) : fallback;
  function t(key, fallback, values = []) {
    return String(lookup(key, fallback ?? key)).replace(/⟦(\d+)⟧/g,
      (match, index) => Number(index) < values.length ? String(values[Number(index)]) : match);
  }
  const status = value => lookup('status.' + String(value), value);
  // Known server messages are localized at presentation boundaries only.
  // Unknown diagnostics stay verbatim for troubleshooting.
  function error(message) {
    if (typeof message !== 'string') return message;
    const exact = lookup('error.' + message, null);
    if (exact !== null) return exact;
    const match = message.match(/^Le poste de travail a refusé (la prévisualisation|la restauration) \(HTTP ([0-9]{3})\)\. Vérifiez le ZIP, le workspace actuel et les droits\.$/);
    if (match) {
      const pattern = 'Le poste de travail a refusé ' + match[1] + ' (HTTP ⟦0⟧). Vérifiez le ZIP, le workspace actuel et les droits.';
      return t('error.' + pattern, pattern, [match[2]]);
    }
    return message;
  }
  window.GHDEI18n = Object.freeze({locale, intlLocale: locale === 'en' ? 'en-GB' : 'fr-FR', t, status, error});
  for (const select of document.querySelectorAll('[data-ghde-language]')) {
    select.value = locale;
    select.addEventListener('change', () => {
      const next = select.value;
      if (next === locale || !['fr','en'].includes(next)) return;
      if (!window.confirm(t('ui.change_language_unsaved_changes_on_thi_442afc01de', 'Change language? Unsaved changes on this page may be lost.'))) { select.value = locale; return; }
      const name = root.dataset.localeCookie, path = root.dataset.localePath;
      if (!name || !path) return;
      // Page reload preserves the URL fragment (navigation/invitation).
      document.cookie = name + '=' + next + '; Path=' + path +
        '; Max-Age=31536000; SameSite=Strict' + (location.protocol === 'https:' ? '; Secure' : '');
      location.reload();
    });
  }
})();
