/* The Repertoire page: the song table, saved row by row as it's edited.
 * Ported from the James Band intern app, without its singers' columns and
 * with the songs in static/user-store.js.
 */
(async function () {
  const store = window.leadsheetStore;
  const readOnly = Library.readOnly;
  const body = document.getElementById('repertoire-body');
  const saveStatus = document.getElementById('save-status');
  Library.reloadOnReturn();

  const library = await Library.load();
  // Each row's song as it's stored: the fields in the table, and what isn't
  // in it (the connections), which a save sends back as they were.
  const songOfRow = new Map();

  function mk(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text) el.textContent = text;
    return el;
  }

  function setStatus(text, isError) {
    saveStatus.textContent = text;
    saveStatus.classList.toggle('save-status--error', !!isError);
  }

  function updateCount() {
    const n = songOfRow.size;
    document.getElementById('song-count').textContent = `${n} song${n === 1 ? '' : 's'}`;
    document.getElementById('repertoire-wrap').hidden = !body.children.length;
    document.getElementById('repertoire-empty').hidden = !!body.children.length;
  }

  /* ---------- Rows ---------- */
  const TEXT_FIELDS = ['title', 'artist'];
  const field = (row, name) => row.querySelector(`[data-field="${name}"]`);

  // What a song has, one narrow column each: a sheet of paper for lyrics, a
  // note for its lead sheet, a clef on a staff for arrangements (the last two
  // are MuseJazz's own, as on the sheets). Blank when it hasn't got one.
  const ICONS = {
    lyrics: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"><path d="M5.5 2.5h8.5l4.5 4.5v14.5h-13zM14 2.5V7h4.5M8.5 11.5h7M8.5 14.5h7M8.5 17.5h4"/></svg>',
    sheet: '<svg viewBox="0 0 24 24" fill="currentColor"><path transform="translate(6 3) scale(1.13)" d="M5.3 0V2.4V3V3.4V3.4C5.3 6.5 5.4 8.6 5.4 11.5C5 11.3 4.5 11.1 3.7 11.1C3 11.1 2.1 11.5 1.3 12.3C0.4 13.1 0 13.8 0 14.6C0 15.1 0.2 15.5 0.6 15.7C1 15.9 1.4 16 1.9 16C2.7 16 3.6 15.7 4.5 15C5.2 14.5 5.6 14 5.8 13.4C5.8 13.4 5.8 13.4 5.8 13.4C5.9 13.2 5.9 13 5.9 12.9C5.9 12.7 5.9 12.5 5.9 12.2V11.9C5.9 9 5.9 7 5.9 4.6L6.1 4.8C6.7 5.4 9 7.5 9 9.6C9 9.9 9 10.2 8.9 10.5C8.8 11.7 8.4 13 7.6 14.3C7.5 14.6 7.4 14.7 7.4 14.8C7.4 15 7.6 15 7.8 15H8L8.2 14.6C9.1 13.2 9.6 11.6 9.7 9.9C9.8 9.4 9.8 9.1 9.8 8.5V8.2C9.8 7.5 9.8 6.7 9.2 4.7C8.7 3.2 8.6 3.3 8 2.4C7.3 1.3 6.1 0 5.6 0Z"/></svg>',
    arrangements: '<svg viewBox="0 0 24 24" fill="currentColor"><path fill="none" stroke="currentColor" stroke-width="0.7" opacity="0.5" d="M1 7.35h22M1 9.9h22M1 12.45h22M1 15h22M1 17.55h22"/><path transform="translate(5 1.3)" d="M2.2 0.4C2.2 0.4 2.3 1.3 2.5 3L2.8 5.5L2.8 5.6C2.7 5.8 2.4 6.5 1.9 7.7C1 10 0.4 11.7 0.2 12.8C0.1 13.3 0 13.8 0 14.2C0 14.8 0.1 15.3 0.3 15.8C0.7 17.1 1.7 17.8 3.3 17.8C3.5 17.8 3.7 17.7 4 17.7C4.1 17.7 4.1 17.6 4.2 17.6C4.3 17.6 4.3 17.7 4.4 17.9C4.4 18 4.4 18.2 4.4 18.4C4.4 19.2 4.1 20 3.8 20.5L3.7 20.7L3.7 21C3.7 21.6 3.8 22 4.1 22C4.1 22 4.2 22 4.3 21.9C4.4 21.8 4.5 21.7 4.5 21.6C4.8 21.1 5 20 5 19C5 18.5 4.9 17.8 4.8 17.4V17.4C4.8 17.4 4.8 17.4 4.9 17.4C5 17.3 5.4 17 5.4 16.9C6 16.5 6.6 15.6 6.8 14.9C7 14.5 7.1 13.9 7.2 13.1C7.2 12.9 7.2 12.7 7.2 12.5C7.2 12.1 7.2 11.8 7.1 11.6C6.9 10.7 6.5 10.4 5.7 10.4C5.6 10.4 5.5 10.4 5.5 10.4C4.9 10.5 4.4 10.7 4 11.2L3.8 11.3L3.8 11.1C3.7 10.1 3.6 8.8 3.5 7.1L3.5 6.7L3.6 6.2C4.1 5.1 4.3 4.1 4.3 3.3C4.3 1.8 3.8 0.7 2.8 0.1C2.7 0 2.6 0 2.5 0C2.3 0 2.2 0.2 2.2 0.4ZM3 2.4C3.1 2.4 3.1 2.4 3.1 2.5C3.3 2.5 3.5 2.7 3.6 3C3.6 3.1 3.6 3.1 3.6 3.2C3.6 3.5 3.5 4.1 3.3 4.9C3.2 4.9 3.2 5.1 3.2 5.1C3.1 5.1 3.1 4.8 3 4.3C3 3.8 2.9 3.3 2.9 2.8V2.7C2.9 2.5 2.9 2.4 3 2.4ZM3.4 11.5V11.6L3.1 12.1C2.8 12.5 2.6 12.8 2.5 13.1C2.1 13.7 1.8 14.4 1.8 15.3C1.8 15.5 1.8 15.6 1.8 15.6C1.7 15.6 1.3 15.4 1.3 15.4C0.9 15.2 0.7 14.8 0.7 14.2C0.7 14.2 0.7 14.1 0.7 14C0.8 13.1 1.6 11.1 2.9 8.1C2.9 8.1 3 7.8 3 7.8C3.1 7.8 3.4 11.5 3.4 11.5ZM6.5 12.4C6.5 12.4 6.5 12.5 6.5 12.5C6.5 13 6.2 13.5 5.7 14.2C5.4 14.6 5.1 14.9 4.8 15.1C4.6 15.2 4.4 15.3 4.4 15.3C4.3 15.3 4.3 15.2 4.3 15.1C4.3 14.8 4.1 13.4 4.1 13.1C4.1 12.8 4.2 12.8 4.3 12.7C4.5 12.5 5.3 12 5.8 12C6.1 12 6.4 12.2 6.5 12.4ZM3.8 14C3.8 14.5 3.9 14.8 3.9 15.1C3.9 15.4 3.9 15.5 3.9 15.5C3.9 15.6 3.8 15.6 3.6 15.6C3.2 15.7 3 15.7 2.8 15.7C2.7 15.7 2.6 15.7 2.6 15.7L2.4 15.7L2.4 15.6C2.4 15.4 2.5 15.2 2.5 15C2.8 14.3 3.1 13.9 3.5 13.4C3.6 13.3 3.7 13.2 3.7 13.2C3.7 13.2 3.7 13.5 3.8 14Z"/></svg>',
  };
  // Files per lead sheet or song; null for a visitor, who has no Arrangements.
  const files = window.ARRANGEMENT_FILES;
  const columns = files ? ['lyrics', 'sheet', 'arrangements'] : ['lyrics', 'sheet'];

  // Where a song's lyrics, lead sheet and arrangements are, if it has any.
  function linksOf(song) {
    const lyrics = Library.docOf(library, 'lyrics', song);
    const sheet = Library.docOf(library, 'sheet', song);
    // Arrangements are kept with the lead sheet, or with the song until it
    // has one (see arrangements.py).
    const owner = (sheet || song).id;
    const hasFiles = files && ((files[owner] || 0) + (files[song.id] || 0)) > 0;
    return {
      lyrics: lyrics && [Library.lyricsHref(lyrics), 'Open the lyrics'],
      sheet: sheet && [Library.sheetHref(sheet), 'Open the lead sheet'],
      arrangements: hasFiles && [`/arrangements#${encodeURIComponent(owner)}`, 'Open the arrangements'],
    };
  }

  // A song with a lead sheet takes the sheet's key, so it can't be picked here.
  function lockKey(row, key) {
    const select = field(row, 'key');
    select.value = key;
    select.disabled = true;
    select.classList.add('key-from-sheet');
    select.title = 'From the lead sheet';
  }

  function buildRow(song) {
    const row = mk('tr');
    for (const name of TEXT_FIELDS) {
      const td = mk('td');
      const input = mk('input');
      input.type = 'text';
      input.dataset.field = name;
      input.maxLength = 200;
      input.value = song[name] || '';
      input.readOnly = readOnly;
      input.setAttribute('aria-label', name[0].toUpperCase() + name.slice(1));
      td.appendChild(input);
      row.appendChild(td);
    }

    const keyCell = mk('td');
    const select = Keys.makeKeySelect(song.key || '');
    select.dataset.field = 'key';
    select.disabled = readOnly;
    select.setAttribute('aria-label', 'Key');
    keyCell.appendChild(select);
    row.appendChild(keyCell);

    for (const name of columns) {
      const td = mk('td', 'has-cell');
      td.dataset.has = name;
      row.appendChild(td);
    }

    if (!readOnly) {
      const actions = mk('td', 'actions');
      const del = mk('button', 'row-delete', '×');
      del.type = 'button';
      del.title = 'Remove from the repertoire';
      del.setAttribute('aria-label', 'Remove from the repertoire');
      actions.appendChild(del);
      row.appendChild(actions);
    }
    syncRow(row, song);
    return row;
  }

  // What the row shows of the song's connections: its icons, and the key.
  function syncRow(row, song) {
    const links = linksOf(song);
    for (const name of columns) {
      const cell = row.querySelector(`[data-has="${name}"]`);
      cell.replaceChildren();
      if (!links[name]) continue;
      const [href, label] = links[name];
      const a = mk('a', 'has-link');
      a.href = href;
      a.title = label;
      a.setAttribute('aria-label', label);
      a.innerHTML = ICONS[name];
      cell.appendChild(a);
    }
    const sheet = Library.docOf(library, 'sheet', song);
    const key = sheet && Keys.keyName(sheet.key);
    if (key) lockKey(row, key);
  }

  // The row's fields as typed.
  function currentFields(row) {
    const fields = { key: field(row, 'key').value };
    for (const name of TEXT_FIELDS) fields[name] = field(row, name).value.trim();
    return fields;
  }

  function addRow(song) {
    const row = buildRow(song);
    songOfRow.set(row, song);
    body.appendChild(row);
    return row;
  }

  library.songs.forEach(addRow);
  updateCount();

  /* ---------- Sorting ---------- */
  let sortField = 'title';
  let sortDir = 1;

  function applySort() {
    const value = row => field(row, sortField).value.trim();
    const rows = [...body.children];
    rows.sort((a, b) => {
      const va = value(a), vb = value(b);
      if (!va && !vb) return 0;
      if (!va) return 1;
      if (!vb) return -1;
      return va.localeCompare(vb, 'da', { sensitivity: 'base' }) * sortDir;
    });
    // Moving a row takes the cursor out of its field.
    const focused = document.activeElement;
    rows.forEach(row => body.appendChild(row));
    if (body.contains(focused) && document.activeElement !== focused) focused.focus();
    document.querySelectorAll('th.sortable').forEach(th => {
      th.querySelector('.sort-arrow').textContent = th.dataset.field !== sortField ? '' : sortDir === 1 ? ' ▲' : ' ▼';
    });
  }
  document.querySelectorAll('th.sortable').forEach(th => {
    th.addEventListener('click', () => {
      sortDir = sortField === th.dataset.field ? -sortDir : 1;
      sortField = th.dataset.field;
      applySort();
    });
  });
  applySort();

  if (readOnly) return;

  /* ---------- Autosave ---------- */
  // Each row saves on its own (UI.autosave): typing waits a moment, the key
  // saves straight away. One status line covers them all: a
  // row's error until that row saves, else "Saving…" while any row is, else
  // "Saved".
  const savers = new Map();
  const rowStates = new Map(); // row -> 'saving' | 'saved' | its error

  function showRowStates() {
    const states = [...rowStates.values()];
    const error = states.find(st => st !== 'saving' && st !== 'saved');
    if (error) setStatus(error, true);
    else if (states.includes('saving')) setStatus('Saving…');
    else setStatus('Saved');
  }

  // Everything of the song that a save sends, as one string to compare.
  const snapshot = row => JSON.stringify(Object.assign({}, songOfRow.get(row), currentFields(row)));

  function saverFor(row, initial = snapshot(row)) {
    if (!savers.has(row)) {
      savers.set(row, UI.autosave({
        snapshot: () => snapshot(row),
        initial,
        blocked: () => !field(row, 'title').value.trim() && 'A song needs a title to be saved',
        send: async (text, opts) => {
          const song = JSON.parse(text);
          try {
            await store.save('repertoire', song.id, song, opts);
            return { ok: true };
          } catch (err) {
            return { ok: false, text: async () => `Couldn't save "${song.title}"${store.onServer ? '' : ' in this browser (storage full or blocked)'}.` };
          }
        },
        status: (text, isError) => {
          rowStates.set(row, isError || text.startsWith('A song') ? text : text === 'Saved' ? 'saved' : 'saving');
          showRowStates();
        },
      }));
    }
    return savers.get(row);
  }
  // The savers are made before anything is typed, so each knows what its
  // row held to begin with.
  [...body.children].forEach(row => saverFor(row));

  body.addEventListener('input', e => {
    const row = e.target.closest('tr');
    if (!e.target.dataset.field || !songOfRow.has(row)) return; // not added yet
    if (e.target.tagName === 'SELECT') saverFor(row).save();
    else saverFor(row).schedule();
  });

  /* ---------- Adding ---------- */
  // Stores a new song: with a lead sheet and lyrics of the same title when
  // there are any (Library.load connects them), which a fresh look at the
  // library finds.
  async function storeNew(row, song) {
    await store.save('repertoire', song.id, song);
    Object.assign(library, await Library.load());
    const stored = library.songs.find(s => s.id === song.id) || song;
    songOfRow.set(row, stored);
    syncRow(row, stored);
    return stored;
  }

  document.getElementById('add-song').addEventListener('click', () => {
    const row = buildRow({});
    body.appendChild(row);
    updateCount();
    const title = field(row, 'title');
    title.focus();
    row.scrollIntoView({ block: 'nearest' });

    let adding = false;
    async function commit() {
      if (adding || songOfRow.has(row)) return;
      if (!title.value.trim()) { row.remove(); updateCount(); return; }
      adding = true;
      const song = Object.assign({ id: store.newId('repertoire') }, currentFields(row));
      try {
        await storeNew(row, song);
      } catch (err) {
        songOfRow.delete(row);
        UI.toast("Couldn't add the song.", true);
        adding = false;
        return;
      }
      // More may have been typed while the song was being added.
      saverFor(row, JSON.stringify(Object.assign({}, songOfRow.get(row), song)));
      saverFor(row).save();
      applySort();
      updateCount();
      updateFromSheets();
    }
    title.addEventListener('keydown', e => {
      if (e.key === 'Enter') { e.preventDefault(); title.blur(); }
    });
    title.addEventListener('blur', commit);
  });

  // The + at the top: title and artist in a dialog, so a long table needn't
  // be scrolled to its end.
  const songModal = document.getElementById('song-modal');
  const songTitle = document.getElementById('song-title');
  const songArtist = document.getElementById('song-artist');
  const songOk = document.getElementById('song-ok');
  let newId = '';
  document.getElementById('new-song').addEventListener('click', () => {
    // One id per dialog, so trying again after an error can't add it twice.
    newId = store.newId('repertoire');
    songTitle.value = songArtist.value = '';
    songModal.hidden = false;
    songTitle.focus();
  });
  document.getElementById('song-form').addEventListener('submit', async e => {
    e.preventDefault();
    const title = songTitle.value.trim();
    if (!title) {
      songTitle.value = '';
      songTitle.focus();
      UI.toast('Give the song a title.', true);
      return;
    }
    if (songOk.disabled) return;
    songOk.disabled = true;
    const song = { id: newId, title, artist: songArtist.value.trim(), key: '' };
    const row = buildRow(song);
    try {
      await storeNew(row, song);
    } catch (err) {
      UI.toast("Couldn't add the song.", true);
      return;
    } finally {
      songOk.disabled = false;
    }
    body.appendChild(row);
    saverFor(row);
    applySort();
    updateCount();
    updateFromSheets();
    UI.closeModal(songModal);
    UI.toast(`Added "${title}"`);
  });

  /* ---------- Removing ---------- */
  // The repertoire is what everything else hangs on, so a song takes its
  // lead sheet, lyrics and arrangements with it. That is asked twice: first
  // with what would go, then "Are you sure?".
  const removeModal = document.getElementById('remove-modal');
  const removeText = document.getElementById('remove-text');
  const removeWarning = document.getElementById('remove-warning');
  const removeDetail = document.getElementById('remove-detail');
  const removeOk = document.getElementById('remove-ok');
  const removeCancel = removeModal.querySelector('.modal-cancel');
  let removeRow = null;
  let removeStep = 0; // 1: what would go, 2: are you sure, 3: deleting

  const count = (n, what) => `${n} ${what}${n === 1 ? '' : 's'}`;

  // "It has a lead sheet with 2 versions, lyrics with 1 version and 3
  // arrangement files." Only versions with lyrics of their own count there.
  function describe(song, { sheet, versions, lyrics, versionLyrics }) {
    const parts = [];
    const withVersions = n => (n ? ` with ${count(n, 'version')}` : '');
    if (sheet) parts.push('a lead sheet' + withVersions(versions.length));
    if (lyrics || versionLyrics) parts.push('lyrics' + withVersions(versionLyrics));
    const n = files ? (files[song.id] || 0) + ((sheet && files[sheet.id]) || 0) : 0;
    if (n) parts.push(count(n, 'arrangement file'));
    const last = parts.pop();
    if (!last) return 'It has none of them yet.';
    return `It has ${parts.length ? `${parts.join(', ')} and ` : ''}${last}.`;
  }

  body.addEventListener('click', async e => {
    if (!e.target.classList.contains('row-delete')) return;
    const row = e.target.closest('tr');
    const song = songOfRow.get(row);
    if (!song) { row.remove(); updateCount(); return; }
    let detail;
    try {
      detail = describe(song, await Library.belongingsOf(song));
    } catch (err) {
      UI.toast("Couldn't look up what goes with the song. Try again.", true);
      return;
    }
    if (!removeModal.hidden) return; // a double click
    removeRow = row;
    removeStep = 1;
    removeText.textContent = `Remove "${field(row, 'title').value.trim() || 'Untitled'}" from the repertoire?`;
    removeWarning.hidden = false;
    removeDetail.textContent = detail;
    removeOk.textContent = 'Remove';
    removeModal.hidden = false;
    removeCancel.focus();
  });

  // While it's being deleted the dialog stays, so nobody leaves halfway.
  removeModal.addEventListener('modal:close', e => { if (removeStep === 3) e.preventDefault(); });
  removeModal.addEventListener('modal:closed', () => { removeRow = null; removeStep = 0; });

  removeOk.addEventListener('click', async e => {
    if (removeStep === 1) {
      removeStep = 2;
      removeText.textContent = 'Are you sure?';
      removeWarning.hidden = true;
      removeDetail.textContent = "This can't be undone.";
      removeOk.textContent = 'Delete';
      removeCancel.focus();
      return;
    }
    // The second half of a double click on Remove isn't an answer.
    if (removeStep !== 2 || e.detail > 1) return;
    const row = removeRow;
    const song = songOfRow.get(row);
    removeStep = 3;
    removeOk.disabled = removeCancel.disabled = true;
    removeOk.textContent = 'Deleting…';
    let failed = false;
    try {
      // No save may come after the delete, or the song would be back.
      await saverFor(row).settled();
      await Library.removeSong(library, song);
    } catch (err) {
      failed = true;
    }
    removeStep = 0;
    removeOk.disabled = removeCancel.disabled = false;
    UI.closeModal(removeModal);
    if (failed) {
      syncRow(row, song); // some of it may be gone
      UI.toast("Couldn't delete all of it. Try again.", true);
    } else {
      songOfRow.delete(row);
      savers.delete(row);
      rowStates.delete(row);
      row.remove();
      if (rowStates.size) showRowStates(); else setStatus('');
      updateCount();
    }
    updateFromSheets();
  });

  /* ---------- Add from lead sheets ---------- */
  const fromBtn = document.getElementById('from-sheets');
  const pickModal = document.getElementById('pick-modal');
  const pickCards = document.getElementById('pick-cards');
  const pickSearch = document.getElementById('pick-search');
  const pickOk = document.getElementById('pick-ok');
  const pickAll = document.getElementById('pick-all');
  let offered = new Map(); // card -> its sheet

  const freeSheets = () => Library.sections(library, 'sheet').unlinked;
  function updateFromSheets() {
    const n = freeSheets().length;
    fromBtn.hidden = !n;
    fromBtn.textContent = `Add from lead sheets (${n})`;
  }

  const shownCards = () => [...offered.keys()].filter(card => !card.parentElement.hidden);
  const isPicked = card => card.getAttribute('aria-pressed') === 'true';
  function setPicked(card, on) {
    card.setAttribute('aria-pressed', String(on));
    card.classList.toggle('is-picked', on);
  }
  function updatePick() {
    const n = [...offered.keys()].filter(isPicked).length;
    pickOk.disabled = !n;
    pickOk.textContent = n ? `Add (${n})` : 'Add';
    const shown = shownCards();
    pickAll.textContent = shown.length && shown.every(isPicked) ? 'Pick none' : 'Pick all';
  }

  fromBtn.addEventListener('click', () => {
    offered = new Map();
    pickCards.replaceChildren();
    for (const sheet of freeSheets()) {
      const li = mk('li');
      li.dataset.search = `${sheet.title} ${sheet.artist || ''}`.toLowerCase();
      const card = mk('button', 'pick-card');
      card.type = 'button';
      card.appendChild(mk('span', 'pick-card__title', sheet.title));
      if (sheet.artist) card.appendChild(mk('span', 'pick-card__artist', sheet.artist));
      setPicked(card, false);
      card.addEventListener('click', () => { setPicked(card, !isPicked(card)); updatePick(); });
      li.appendChild(card);
      pickCards.appendChild(li);
      offered.set(card, sheet);
    }
    pickSearch.value = '';
    updatePick();
    pickModal.hidden = false;
    pickSearch.focus();
  });
  pickSearch.addEventListener('input', () => {
    const terms = pickSearch.value.toLowerCase().split(/\s+/).filter(Boolean);
    for (const li of pickCards.children) li.hidden = !terms.every(t => li.dataset.search.includes(t));
    updatePick();
  });
  pickAll.addEventListener('click', () => {
    const shown = shownCards();
    const on = !shown.every(isPicked);
    shown.forEach(card => setPicked(card, on));
    updatePick();
  });
  pickOk.addEventListener('click', async () => {
    const picked = [...offered].filter(([card]) => isPicked(card)).map(([, sheet]) => sheet);
    pickOk.disabled = true;
    pickOk.textContent = 'Adding…';
    const added = [];
    try {
      for (const sheet of picked) added.push(await Library.addSongFor(library, 'sheet', sheet));
    } catch (err) {
      UI.toast(`Couldn't add all of them: ${err && err.message ? err.message : err}`, true);
    }
    for (const song of added) {
      const row = addRow(song);
      saverFor(row);
    }
    applySort();
    updateCount();
    updateFromSheets();
    UI.closeModal(pickModal);
    if (added.length) UI.toast(`Added ${added.length} song${added.length === 1 ? '' : 's'}`);
  });
  updateFromSheets();
})();
