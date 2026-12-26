/* What the setlist pages share: a setlist's sheets, its rows and their keys,
 * and its date. Needs user-store.js and keys.js, and
 * ui.js where a setlist is changed.
 *
 * A setlist is { id, name, date, notes, rows }, a row a song
 * ({ type: 'song', id, key }, plus source: 'local' for one of the user's own
 * sheets) or a pause ({ type: 'break' }).
 */
(function () {
  const store = window.leadsheetStore;
  const { readKey, keyList, keyName, prefersFlats, semitonesTo } = window.Keys;

  /* ---------- The sheets ---------- */
  const sourceOf = row => (row.source === 'local' ? 'local' : 'archive');

  // The sheets there are to play: the archive's, which come with the page
  // (window.LIBRARY), and the user's own (`own`, when the page has read them
  // already). sheetFor(row) finds a row's, nothing when it's been deleted.
  async function loadSheets(own) {
    const archive = window.LIBRARY.archive;
    if (!own) {
      await store.forgetLostOriginals(archive.map(s => s.id));
      own = await store.list('sheets');
    }
    const byId = docs => new Map(docs.map(doc => [doc.id, doc]));
    const sheets = { archive: byId(archive), local: byId(own) };
    return { archive, own, sheetFor: row => sheets[sourceOf(row)].get(row.id) };
  }
  // The same of a share link's gig (window.SHARED_GIG): its whole sheets
  // come with the page.
  function sharedSheets(shared) {
    return { sheetFor: row => shared[sourceOf(row)][row.id] };
  }

  // A row's whole sheet: one of the user's own or the archive's, fetched.
  // `title` names it if that fails.
  async function loadSheet(row, title) {
    if (row.source === 'local') {
      const sheet = await store.get('sheets', row.id);
      if (!sheet) throw new Error(`"${title}" isn't saved any more`);
      return sheet;
    }
    const resp = await fetch(`/sheets/${encodeURIComponent(row.id)}/json`);
    if (!resp.ok) throw new Error(`couldn't load "${title}"`);
    return resp.json();
  }

  /* ---------- Rows and their keys ---------- */
  // How far it's moved, in whole tones: "1.5 ↑"; empty when not.
  function amountLabel(semitones) {
    return semitones ? `${Math.abs(semitones) / 2} ${semitones > 0 ? '↑' : '↓'}` : '';
  }
  // The key a row is played in, as the setlist's page shows it: "E (1 ↑)",
  // the sheet's own key text when it can't be read, or ''.
  function rowKeyLabel(sheet, key) {
    const sheetKey = readKey(sheet.key);
    if (!sheetKey) return String(sheet.key || '').trim();
    const amount = amountLabel(semitonesTo(sheetKey, key));
    return amount ? `${key} (${amount})` : key;
  }
  // A setlist's rows as its pages play them: sheets deleted since are
  // dropped, and a key that no longer fits its sheet (whose key was changed)
  // falls back to the sheet's own.
  function playableRows(setlist, sheetFor) {
    return (setlist.rows || []).filter(r => r.type === 'break' || sheetFor(r)).map(r => {
      if (r.type === 'break') return { type: 'break' };
      const sheet = sheetFor(r);
      const sheetKey = readKey(sheet.key);
      const fits = sheetKey && keyList(sheetKey.minor).includes(r.key);
      const row = { type: 'song', id: r.id, key: fits ? r.key : keyName(sheet.key) };
      if (r.source === 'local') row.source = 'local';
      return row;
    });
  }
  // A row's sheet and how to draw it for the editor's bundle mode: how far
  // to move it, and whether to spell it with flats.
  function pageFor(row, sheet) {
    const sheetKey = readKey(sheet.key);
    return {
      sheet,
      semitones: sheetKey ? semitonesTo(sheetKey, row.key) : 0,
      flats: sheetKey ? prefersFlats(keyList(sheetKey.minor).indexOf(row.key), sheetKey.minor) : false,
    };
  }

  /* ---------- The setlist a page shows ---------- */
  // { setlist, stored }: the one the URL's #fragment names, or with #new a
  // new one. That isn't stored until its first save, so + doesn't leave empty
  // ones behind. `setlist` is null when there's none of that name.
  const blankSetlist = () => ({
    setlist: { id: store.newId('setlists'), name: '', date: '', notes: '', rows: [] },
    stored: false,
  });
  async function openSetlist() {
    const id = decodeURIComponent(location.hash.slice(1));
    if (id === 'new') return blankSetlist();
    return { setlist: id ? await store.get('setlists', id) : null, stored: true };
  }
  const titleOf = (doc, name = doc.setlist.name) => (
    String(name || '').trim() || (doc.stored ? 'Untitled setlist' : 'New setlist'));
  // The URL names the setlist once it's saved, so a reload or its other page
  // opens it. Returns the #fragment, for the links to those.
  function nameInUrl(doc) {
    const hash = doc.stored ? `#${encodeURIComponent(doc.setlist.id)}` : '#new';
    if (location.hash !== hash) history.replaceState(null, '', hash);
    return hash;
  }

  // Saves what the page changes by itself (UI.autosave): `changes()` gives
  // it as fields of the setlist, `saved()` runs after each save.
  function autosave(doc, { changes, saved, status }) {
    const refuse = message => ({ ok: false, status: 400, text: async () => message });
    return window.UI.autosave({
      snapshot: () => JSON.stringify(changes()),
      send: async (body, { keepalive }) => {
        try {
          // Onto the setlist as it is now, so what was changed on its other
          // page, in another tab, isn't undone. There's no time to ask when
          // leaving the page.
          const latest = keepalive || !doc.stored ? doc.setlist : await store.get('setlists', doc.setlist.id);
          if (!latest) return refuse('This setlist has been deleted.');
          doc.setlist = Object.assign(latest, JSON.parse(body));
          await store.save('setlists', doc.setlist.id, doc.setlist, { keepalive });
          return { ok: true };
        } catch (err) {
          if (store.onServer) throw err;
          return refuse("Couldn't save in this browser (storage full or blocked).");
        }
      },
      saved: () => { doc.stored = true; saved(); },
      status,
      retry: store.onServer ? 5000 : 0,
    });
  }
  // A link to the setlist's other page waits for the last change to be
  // stored, or that page would open without it.
  function waitForSave(link, saver) {
    link.addEventListener('click', async e => {
      if (saver.isSaved() || e.metaKey || e.ctrlKey || e.shiftKey) return;
      e.preventDefault();
      await saver.settled();
      location.href = link.href;
    });
  }

  /* ---------- Its date and number of songs ---------- */
  const songCount = rows => {
    const n = (rows || []).filter(r => r.type === 'song').length;
    return `${n} song${n === 1 ? '' : 's'}`;
  };

  const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July',
    'August', 'September', 'October', 'November', 'December'];
  // "2026-09-05" as "5 September 2026", or `short` "5 Sep 2026"; '' for none.
  function dateLabel(value, short) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value || '');
    if (!m) return '';
    const month = MONTHS[Number(m[2]) - 1];
    return `${Number(m[3])} ${short ? month.slice(0, 3) : month} ${m[1]}`;
  }

  window.Setlists = {
    loadSheets, sharedSheets, loadSheet, amountLabel, rowKeyLabel, playableRows, pageFor,
    blankSetlist, openSetlist, titleOf, nameInUrl, autosave, waitForSave,
    songCount, MONTHS, dateLabel,
  };
})();
