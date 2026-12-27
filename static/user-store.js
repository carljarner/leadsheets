/* The user's own things:
 *   sheets   -- their lead sheets, and versions made with Customize. Of the
 *               admin's only the versions are here; the rest are in the
 *               archive (own_sheets.py)
 *               (those carry `based_on: { id, title, source }`, source being
 *               'archive' -- the default -- or 'local' for one of these sheets,
 *               and `version_name`: above the title on the sheet itself,
 *               "Song (MatRevy 26)" in lists)
 *   setlists -- named setlists: { name, rows }
 *   repertoire -- the songs they play, one record each, with what each is
 *               connected to: { title, artist, key, sheet, lyrics }
 *               (repertoire.py says what's in them, library.js connects them)
 *   lyrics   -- { title, artist, key, blocks } (lyrics.py). Those changed for a
 *               version of a sheet have the version's id (Library.lyricsOfSheet)
 *
 * Visitors keep them in this browser's localStorage. Members and the admin
 * keep them on the server (/me/<kind>/<id>, see user_store.py), so they're the
 * same on every device; base.html sets window.LEADSHEETS_SERVER_STORE for whoever
 * has their things there, with the lists the page starts by reading, so it
 * needn't fetch them, and LEADSHEETS_OWNER, whose they are. The admin has the
 * archive too (LEADSHEETS_HAS_ARCHIVE).
 * Both backends have the same methods and every method returns a Promise,
 * so the pages don't care which one they get. Records carry a random id and
 * updated_at, which is all that merging (Import, or the admin's first visit
 * uploading what this browser holds, or a member moving it) needs.
 *
 * In the browser, each record is one entry ("leadsheets:draft:<id>",
 * "leadsheets:setlist:<id>") plus an index per kind for the lists
 * ("leadsheets:drafts", "leadsheets:setlists", ...). Sheets keep their old draft
 * keys, so drafts saved before setlists and versions existed still load.
 * Storage can be blocked or full: reads fall back to nothing, writes reject.
 */
(function () {
  const KIND_NAMES = ['sheets', 'setlists', 'repertoire', 'lyrics'];

  // What a list shows without loading every record.
  function summary(kind, doc) {
    // A song is small, and its page shows all of it.
    if (kind === 'repertoire') return doc;
    if (kind === 'setlists') {
      return { id: doc.id, name: doc.name || '', date: doc.date || '', updated_at: doc.updated_at };
    }
    const entry = { id: doc.id, title: doc.title || 'Untitled', artist: doc.artist || '', key: doc.key || '', updated_at: doc.updated_at };
    if (doc.based_on) entry.based_on = doc.based_on;
    if (doc.version_name) entry.version_name = doc.version_name;
    return entry;
  }

  // A sheet's title in a list, with its version's name: "Song (MatRevy 26)".
  function displayTitle(sheet) {
    const title = sheet.title || 'Untitled';
    const name = String(sheet.version_name || '').trim();
    return name ? `${title} (${name})` : title;
  }

  function newId(kind) {
    const tag = { setlists: 'setlist', repertoire: 'song', lyrics: 'lyrics' }[kind] || 'draft';
    return `${tag}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
  }

  /* ---------- In this browser ---------- */
  const browser = (function () {
    const KINDS = {
      sheets: { index: 'leadsheets:drafts', prefix: 'leadsheets:draft:' },
      setlists: { index: 'leadsheets:setlists', prefix: 'leadsheets:setlist:' },
      repertoire: { index: 'leadsheets:repertoire', prefix: 'leadsheets:song:' },
      lyrics: { index: 'leadsheets:lyrics', prefix: 'leadsheets:lyric:' },
    };
    const VERSION_KEY = 'leadsheets:store-version';
    const VERSION = 2;

    function read(key) {
      try {
        const raw = localStorage.getItem(key);
        return raw ? JSON.parse(raw) : null;
      } catch (err) {
        return null;
      }
    }
    function write(key, value) {
      localStorage.setItem(key, JSON.stringify(value));
    }
    function kindOf(kind) {
      const k = KINDS[kind];
      if (!k) throw new Error(`Unknown kind "${kind}".`);
      return k;
    }
    function listSync(kind) {
      const index = read(kindOf(kind).index);
      return Array.isArray(index) ? index : [];
    }

    // Stores `doc` as it is (updated_at included). The index is kept newest
    // first, which also puts an imported backup's records in their places.
    function put(kind, doc) {
      const k = kindOf(kind);
      write(k.prefix + doc.id, doc);
      const index = [summary(kind, doc)].concat(listSync(kind).filter(d => d.id !== doc.id));
      index.sort((a, b) => String(b.updated_at || '').localeCompare(String(a.updated_at || '')));
      write(k.index, index);
      askToPersist();
      return doc;
    }

    // Ask the browser not to clear this site's storage when space runs low
    // (and, in Safari, after a week without a visit). It may say no; asked
    // once per page.
    let persistAsked = false;
    function askToPersist() {
      if (persistAsked) return;
      persistAsked = true;
      try {
        if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
      } catch (err) { /* not supported */ }
    }

    // Version 1 kept drafts with a thinner index (no key, no based_on) and a
    // single setlist under "leadsheets:setlist".
    function migrate() {
      if (read(VERSION_KEY) >= VERSION) return;
      try {
        const sheets = KINDS.sheets;
        write(sheets.index, listSync('sheets').map(entry => {
          const doc = read(sheets.prefix + entry.id);
          return doc ? summary('sheets', doc) : entry;
        }));
        const old = read('leadsheets:setlist');
        if (old && Array.isArray(old.rows) && (old.rows.length || old.name)) {
          const now = new Date().toISOString();
          put('setlists', { id: newId('setlists'), name: old.name || '', rows: old.rows, created_at: now, updated_at: now });
        }
        localStorage.removeItem('leadsheets:setlist');
        write(VERSION_KEY, VERSION);
      } catch (err) { /* storage blocked: try again next time */ }
    }
    migrate();

    return {
      async list(kind) { return listSync(kind); },
      async all(kind) {
        const k = kindOf(kind);
        return listSync(kind).map(entry => read(k.prefix + entry.id)).filter(Boolean);
      },
      async get(kind, id) { return read(kindOf(kind).prefix + id); },
      async save(kind, id, doc) {
        const now = new Date().toISOString();
        const existing = read(kindOf(kind).prefix + id);
        const created = (existing && existing.created_at) || doc.created_at || now;
        return put(kind, Object.assign({}, doc, { id, created_at: created, updated_at: now }));
      },
      async putAsIs(kind, doc) { return put(kind, doc); },
      async remove(kind, id) {
        const k = kindOf(kind);
        localStorage.removeItem(k.prefix + id);
        write(k.index, listSync(kind).filter(d => d.id !== id));
      },
      // Removes a record that has been copied somewhere else, unless it was
      // changed since (in another tab).
      async removeCopied(kind, doc) {
        const now = read(kindOf(kind).prefix + doc.id);
        if (now && now.updated_at !== doc.updated_at) return false;
        await this.remove(kind, doc.id);
        return true;
      },
    };
  })();

  /* ---------- On the server ---------- */
  const server = (function () {
    const url = (kind, id, query = '') => `/me/${kind}${id ? '/' + encodeURIComponent(id) : ''}${query}`;
    // Every request says whose page this is. The server refuses it when
    // someone else has logged in since, in another tab: what's on this page
    // isn't theirs.
    const ask = (address, options = {}) => fetch(address, Object.assign({}, options, {
      headers: Object.assign({ 'X-Leadsheets-User': window.LEADSHEETS_OWNER || '' }, options.headers),
    }));
    async function check(resp) {
      if (resp.ok) { showLoggedOut(null); return resp; }
      const text = await resp.text();
      if (resp.status === 403 || resp.status === 409) showLoggedOut(resp.status);
      throw Object.assign(new Error(messageIn(text) || `Server error ${resp.status}`), { status: resp.status });
    }
    // Some answers are the message itself, others { detail: message }.
    function messageIn(text) {
      try { return JSON.parse(text).detail || text; } catch (err) { return text; }
    }

    // Logged out in another tab, or after a long time: what's on the page is
    // still there, but can't be saved until they're back. Said at the top of
    // whatever page it is, until something is saved again.
    let bar = null;
    function showLoggedOut(status) {
      if (!status) { if (bar) bar.remove(); bar = null; return; }
      if (bar) return;
      bar = document.createElement('div');
      bar.className = 'logged-out no-print';
      bar.setAttribute('role', 'alert');
      const link = document.createElement('a');
      if (status === 403) {
        link.href = window.LEADSHEETS_OWNER === 'admin' ? '/login/admin' : '/login';
        link.target = '_blank';
        link.textContent = 'Log in in another tab';
        bar.append("You've been logged out, so this page can't save. ", link, ', then come back here.');
      } else {
        link.href = location.href;
        link.textContent = 'Reload the page';
        link.addEventListener('click', e => { e.preventDefault(); location.reload(); });
        bar.append('Someone else is logged in here now, so this page can\'t save. ', link, ' to go on.');
      }
      document.body.prepend(bar);
    }

    const getJson = async address => (await check(await ask(address))).json();
    function putJson(kind, doc, query, keepalive = false) {
      noteChange();
      return ask(url(kind, doc.id, query), {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(doc),
        keepalive,
      }).then(check).then(r => r.json());
    }

    // The lists that came with the page ({ kind: docs }) answer the first
    // read of their kind; after that it's the server's turn. A page asked
    // for before this tab's last change was stored would have them as they
    // were before it (a save sent while leaving a page reaches the server
    // after the next page has been made), so then they aren't used at all.
    const CHANGED_KEY = 'leadsheets:changed-at';
    const TIME_TO_SAVE = 10000;
    let withPage = Object.assign({}, window.LEADSHEETS_SERVER_STORE);
    try {
      const changedAt = Number(sessionStorage.getItem(CHANGED_KEY)) || 0;
      if (changedAt > performance.timeOrigin - TIME_TO_SAVE) withPage = {};
    } catch (err) { withPage = {}; }
    function noteChange() {
      withPage = {};
      try { sessionStorage.setItem(CHANGED_KEY, Date.now()); } catch (err) { /* then it never trusts the page's */ }
    }
    function takeFromPage(kind) {
      const docs = withPage[kind];
      delete withPage[kind];
      return docs;
    }

    return {
      async list(kind) {
        return (takeFromPage(kind) || await getJson(url(kind))).map(doc => summary(kind, doc));
      },
      // Setlists have no long fields, so their list is already whole.
      async all(kind) {
        return (kind === 'setlists' && takeFromPage(kind)) || getJson(url(kind, '', '?whole=1'));
      },
      async get(kind, id) {
        const setlists = kind === 'setlists' && takeFromPage(kind);
        if (setlists) return setlists.find(doc => doc.id === id) || null;
        const resp = await ask(url(kind, id));
        if (resp.status === 404) return null;
        return (await check(resp)).json();
      },
      async save(kind, id, doc, { keepalive } = {}) { return putJson(kind, Object.assign({}, doc, { id }), '', keepalive); },
      async putAsIs(kind, doc) { return putJson(kind, doc, '?keep_times=1'); },
      async remove(kind, id) {
        noteChange();
        const resp = await ask(url(kind, id), { method: 'DELETE' });
        if (resp.status !== 404) await check(resp);
      },
      async shareLink(id, method) {
        const resp = await check(await ask(url('setlists', id) + '/share', { method }));
        const path = method === 'DELETE' ? null : (await resp.json()).path;
        return path && location.origin + path;
      },
    };
  })();

  /* ---------- The store ---------- */
  const onServer = !!window.LEADSHEETS_SERVER_STORE;
  // The admin's sheets are in the archive, apart from versions.
  const hasArchive = onServer && !!window.LEADSHEETS_HAS_ARCHIVE;
  const backend = onServer ? server : browser;

  // Merges records in: matched by id, and of two copies the newer
  // updated_at wins. Returns how many were added or updated. With `skip`, a
  // record the server says it can't store is given to that and left out
  // instead of stopping the rest.
  async function mergeInto(target, data, { progress, skip } = {}) {
    // What others point at goes first (a song at its lyrics, a version at its
    // original): a page that finds the other end missing takes it for deleted,
    // and this can stop halfway.
    const ORDER = ['sheets', 'lyrics', 'repertoire', 'setlists'];
    let changed = 0;
    let done = 0;
    const all = KIND_NAMES.reduce((n, kind) => n + (Array.isArray(data[kind]) ? data[kind].length : 0), 0);
    for (const kind of ORDER) {
      const docs = Array.isArray(data[kind]) ? [...data[kind]] : [];
      if (!docs.length) continue;
      if (kind === 'sheets') docs.sort((a, b) => !!(a && a.based_on) - !!(b && b.based_on));
      const have = new Map((await target.list(kind)).map(entry => [entry.id, entry]));
      for (const doc of docs) {
        if (progress) progress(++done, all);
        if (!doc || typeof doc.id !== 'string' || !doc.id) continue;
        const existing = have.get(doc.id);
        if (existing && String(existing.updated_at || '') >= String(doc.updated_at || '')) continue;
        try {
          await target.putAsIs(kind, doc);
          changed++;
        } catch (err) {
          // 400: it can't be stored as it is. 404: its id can't be one.
          if (!skip || ![400, 404].includes(err.status)) throw err;
          skip(kind, doc);
        }
      }
    }
    return changed;
  }

  async function exportFrom(source) {
    const out = { app: 'leadsheets.dk', version: 2, exported_at: new Date().toISOString() };
    for (const kind of KIND_NAMES) out[kind] = await source.all(kind);
    return out;
  }

  // The admin's first visit after their things moved to the server copies
  // up whatever this browser holds, once. The browser's copies are left be.
  const UPLOADED_KEY = 'leadsheets:uploaded-to-server';
  async function uploadBrowserRecords() {
    try {
      if (localStorage.getItem(UPLOADED_KEY)) return;
      await mergeInto(server, await exportFrom(browser));
      localStorage.setItem(UPLOADED_KEY, new Date().toISOString());
    } catch (err) { /* storage blocked or the server failed: try again next time */ }
  }
  const ready = hasArchive ? uploadBrowserRecords() : Promise.resolve();

  // A member's browser may hold songs from before they had an account, or
  // someone else's, who uses the same computer. So it's never done unasked
  // (static/account.js asks). Each record is only removed here once it has
  // been read back from the server, since there's no other copy. Returns how
  // many are still in the browser.
  async function moveFromBrowser(progress) {
    const data = await exportFrom(browser);
    await mergeInto(server, data, { progress, skip() {} });
    const LONG = { sheets: 'elements', lyrics: 'blocks', setlists: 'rows' };
    let left = 0;
    for (const kind of KIND_NAMES) {
      if (!data[kind].length) continue;
      const stored = new Map((await server.all(kind)).map(doc => [doc.id, doc]));
      for (const doc of data[kind]) {
        const copy = stored.get(doc.id);
        const field = LONG[kind];
        const isThere = copy && (String(copy.updated_at) > String(doc.updated_at || '')
          || (String(copy.updated_at) === String(doc.updated_at)
            && (!field || (copy[field] || []).length === (doc[field] || []).length)));
        if (!isThere || !await browser.removeCopied(kind, doc)) left++;
      }
    }
    return { left };
  }

  // The other answer: they're nobody's, or not wanted. What's in the account
  // isn't touched, also where it has the same id.
  async function deleteFromBrowser() {
    for (const kind of KIND_NAMES) {
      for (const entry of await browser.list(kind)) await browser.remove(kind, entry.id);
    }
  }

  // Versions whose original is gone -- deleted from the archive, or one of
  // the user's own sheets deleted -- become sheets of their own. Stored with
  // their timestamps: it isn't an edit. Without archiveIds only the user's
  // own originals are checked. The server does this for the admin's
  // (own_sheets.py).
  async function forgetLostOriginals(archiveIds) {
    if (hasArchive) return;
    const inArchive = new Set(archiveIds || []);
    const sheets = await backend.list('sheets');
    const own = new Set(sheets.map(s => s.id));
    for (const entry of sheets) {
      const b = entry.based_on;
      if (!b) continue;
      const found = b.source === 'local' ? own.has(b.id) : archiveIds ? inArchive.has(b.id) : true;
      if (found) continue;
      const doc = await backend.get('sheets', entry.id);
      if (!doc) continue;
      delete doc.based_on;
      await backend.putAsIs('sheets', doc);
      // The lyrics changed for it are then lyrics like any other, with its
      // name when others have their title.
      const lyrics = await backend.list('lyrics');
      const title = d => String(d.title || '').trim().toLowerCase();
      if (!lyrics.some(d => d.id === doc.id) || !lyrics.some(d => d.id !== doc.id && title(d) === title(doc))) continue;
      const changed = await backend.get('lyrics', doc.id);
      if (changed) await backend.putAsIs('lyrics', Object.assign(changed, { title: displayTitle(doc) }));
    }
  }

  const store = {
    newId,
    displayTitle,
    // True when the user's things are on the server, not in this browser.
    onServer,
    // True for the admin, who also has the archive and what belongs to it.
    hasArchive,

    // What there is of a kind: enough of each record to list it, newest first ...
    async list(kind) { await ready; return backend.list(kind); },
    // ... or every record whole.
    async all(kind) { await ready; return backend.all(kind); },
    async get(kind, id) { await ready; return backend.get(kind, id); },

    // Saves `doc` under `id`, stamping updated_at (and created_at the first
    // time). Rejects when it can't be stored. `keepalive` lets a save sent
    // while leaving the page finish. A page that wants to know about someone
    // else's save (a new sheet's first one, by the editor) listens for
    // 'leadsheets:saved' on document.
    async save(kind, id, doc, opts) {
      await ready;
      const saved = await backend.save(kind, id, doc, opts);
      document.dispatchEvent(new CustomEvent('leadsheets:saved', { detail: { kind, id } }));
      return saved;
    },

    // Stores a record with the timestamps it has: for changes that aren't
    // edits, such as a song connected by its title.
    async saveQuietly(kind, doc) { await ready; return backend.putAsIs(kind, doc); },

    async remove(kind, id) {
      await ready;
      // A version takes the lyrics changed for it along. The server does that
      // itself (routes/me.py).
      const sheet = kind === 'sheets' && !onServer ? await backend.get(kind, id) : null;
      await backend.remove(kind, id);
      if (sheet && sheet.based_on) await backend.remove('lyrics', id);
      if (kind === 'sheets') await forgetLostOriginals(null);
    },

    // A setlist's share link (static/share-link.js), null when it has none:
    // 'GET' it, 'POST' for a new one, or 'DELETE' it. Only what's on the
    // server can be shared.
    async shareLink(id, method) { await ready; return server.shareLink(id, method); },

    // Call with the archive's sheet ids, on a page that has them.
    async forgetLostOriginals(archiveIds) { await ready; return forgetLostOriginals(archiveIds); },

    // How many records of each kind this browser holds, wherever the user's
    // own are: { sheets: 3, ... }. For moving them to an account, or
    // deleting them.
    async inBrowser() {
      const counts = {};
      for (const kind of KIND_NAMES) counts[kind] = (await browser.list(kind)).length;
      return counts;
    },
    moveFromBrowser,
    deleteFromBrowser,

    // Everything, as one object for a backup file.
    async exportAll() { await ready; return exportFrom(backend); },

    async importAll(data) {
      if (!data || typeof data !== 'object') throw new Error('Not a leadsheets.dk backup.');
      await ready;
      return mergeInto(backend, data);
    },
  };

  /* ---------- Backup buttons ---------- */
  // Of the pages that have them (_backup.html for visitors, account.html for
  // members; they load ui.js too). Import opens a file picker, and everything may have
  // changed after it, so the page starts afresh.
  function wireBackupButtons(exportBtn, importBtn) {
    exportBtn.addEventListener('click', async () => {
      const data = await store.exportAll();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      window.UI.download(blob, `leadsheets-backup-${new Date().toISOString().slice(0, 10)}.json`);
    });

    const picker = document.createElement('input');
    picker.type = 'file';
    picker.accept = 'application/json,.json';
    picker.hidden = true;
    document.body.appendChild(picker);
    importBtn.addEventListener('click', () => picker.click());
    picker.addEventListener('change', async () => {
      const file = picker.files[0];
      picker.value = '';
      if (!file) return;
      try {
        const changed = await store.importAll(JSON.parse(await file.text()));
        if (!changed) {
          window.UI.toast('Everything in that backup is already here.');
          return;
        }
        window.UI.toastNext(`Imported ${changed} item${changed === 1 ? '' : 's'}.`);
        location.reload();
      } catch (err) {
        window.UI.toast(err && err.name === 'QuotaExceededError'
          ? "Couldn't import all of it. This browser's storage is full."
          : err && err.status ? `Couldn't import all of it. ${err.message}`
            : "Couldn't import that file. Is it a leadsheets.dk backup?", true);
      }
    });
  }
  const exportBtn = document.getElementById('backup-export');
  if (exportBtn) wireBackupButtons(exportBtn, document.getElementById('backup-import'));

  window.leadsheetStore = store;
})();
