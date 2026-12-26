/* The setlist editor (setlist_edit.html): picking the songs, their order and
 * keys, and the pauses between sets. Every change saves by itself. The rest
 * of the setlist is changed on its page (setlist-view.js).
 */
(async function () {
  const store = window.leadsheetStore;
  const { readKey, keyList, keyName } = window.Keys;
  const {
    loadSheets, amountLabel, playableRows, songCount, dateLabel,
    openSetlist, blankSetlist, titleOf, nameInUrl, autosave, waitForSave,
  } = window.Setlists;
  const { archive, own, sheetFor } = await loadSheets();

  /* ---------- State ---------- */
  // An address that names no setlist (any more) starts a new one.
  const doc = await openSetlist();
  if (!doc.setlist) Object.assign(doc, blankSetlist());
  // The rows are as stored (see setlists.js), each with a `uid` that is only
  // for the page.
  let uidCounter = 0;
  const withUid = row => ({ uid: 'row-' + (uidCounter++), ...row });
  const rowKey = row => `${row.source || 'archive'}:${row.id}`;
  let songs = playableRows(doc.setlist, sheetFor).map(withUid);

  const viewLink = document.getElementById('setlist-view');
  function showState() {
    viewLink.href = `/setlist/view${nameInUrl(doc)}`;
    document.getElementById('gig-name').textContent = titleOf(doc);
    document.getElementById('gig-meta').textContent = [
      dateLabel(doc.setlist.date) || 'No date', songCount(songs),
    ].join(' · ');
  }

  const saver = autosave(doc, {
    changes: () => ({ rows: songs.map(({ uid, ...row }) => row) }),
    saved: showState,
    status: (text, isError) => { if (isError) UI.toast(text, true); },
  });
  waitForSave(viewLink, saver);
  function save() {
    showState();
    saver.save();
  }
  // Coming Back can show the page as it was left, before what was changed
  // on the setlist's page since.
  window.addEventListener('pageshow', e => { if (e.persisted) location.reload(); });

  const deleteModal = document.getElementById('delete-modal');
  const deleteOk = document.getElementById('delete-ok');
  document.getElementById('setlist-delete').addEventListener('click', () => {
    document.getElementById('delete-text').textContent = `Delete "${titleOf(doc)}"?`;
    deleteModal.hidden = false;
    deleteOk.focus();
  });
  deleteOk.addEventListener('click', async () => {
    UI.closeModal(deleteModal);
    try {
      // A save on its way would bring it back.
      await saver.settled();
      if (doc.stored) await store.remove('setlists', doc.setlist.id);
      location.href = '/setlist';
    } catch (err) {
      UI.toast("Couldn't delete the setlist.", true);
    }
  });

  /* ---------- Picking sheets ---------- */
  const pickListEl = document.getElementById('sheet-pick-list');
  const searchInput = document.getElementById('sheet-search');
  let searchTerms = [];
  // The song the search field's Tab / arrow keys have moved to, as its
  // place among the songs that can still be chosen; Enter adds it.
  // Typing a search moves it to the first match.
  let activeIndex = -1;

  // A song with versions folds out (closed until opened) into "Original"
  // and its versions by name; a search opens every song it matches,
  // showing just the matching ones. `openFamilies` is what's been opened
  // by hand; `searchClosed` what's been closed during the current search.
  const openFamilies = new Set();
  const searchClosed = new Set();

  // The user's own sheets first, under their own heading, then the archive.
  // Versions (made with Customize) sit under their song, wherever it is.
  function renderPickList() {
    const chosen = new Set(songs.filter(s => s.type === 'song').map(rowKey));
    pickListEl.replaceChildren();
    const searching = searchTerms.length > 0;
    const matches = text => {
      const haystack = text.toLowerCase();
      return searchTerms.every(t => haystack.includes(t));
    };
    const familyKey = b => `${b.source === 'local' ? 'local' : 'archive'}:${b.id}`;
    const versionsOf = new Map();
    for (const sheet of own) {
      const b = sheet.based_on;
      if (!b || !sheetFor(b)) continue;
      const key = familyKey(b);
      if (!versionsOf.has(key)) versionsOf.set(key, []);
      versionsOf.get(key).push(sheet);
    }
    const isListedVersion = sheet => !!sheet.based_on && versionsOf.has(familyKey(sheet.based_on));
    const withArtist = (li, artist) => {
      if (!artist) return;
      const span = document.createElement('span');
      span.className = 'pick-list__artist';
      span.textContent = artist;
      li.appendChild(span);
    };
    const addItem = (label, artist, sheet, source, isVersion) => {
      const li = document.createElement('li');
      li.textContent = label;
      if (isVersion) li.classList.add('pick-list__version');
      withArtist(li, artist);
      const isChosen = chosen.has(rowKey({ source, id: sheet.id }));
      li.classList.toggle('is-selected', isChosen);
      if (!isChosen) {
        li.classList.add('pick-list__choice');
        li.addEventListener('click', () => chooseSong(sheet, source));
        li.choose = () => chooseSong(sheet, source);
      }
      pickListEl.appendChild(li);
    };
    const addFamily = (sheet, key, children) => {
      const isOpen = searching ? !searchClosed.has(key) : openFamilies.has(key);
      const li = document.createElement('li');
      li.className = 'pick-list__family';
      li.setAttribute('aria-expanded', String(isOpen));
      const chevron = document.createElement('span');
      chevron.className = 'pick-list__toggle';
      chevron.textContent = isOpen ? '▾' : '▸';
      li.append(chevron, sheet.title || 'Untitled');
      withArtist(li, sheet.artist);
      const toggle = () => {
        const set = searching ? searchClosed : openFamilies;
        if (set.has(key)) set.delete(key); else set.add(key);
        renderPickList();
      };
      li.addEventListener('click', toggle);
      // Without a search, the keys open and close it; with one, they go
      // straight to the songs in it.
      if (!searching) {
        li.classList.add('pick-list__choice');
        li.choose = toggle;
      }
      pickListEl.appendChild(li);
      if (isOpen) children.forEach(c => addItem(c.label, '', c.sheet, c.source, true));
    };
    const addGroup = (sheets, source, heading) => {
      const entries = [];
      for (const sheet of sheets) {
        const key = familyKey({ source, id: sheet.id });
        const versions = versionsOf.get(key);
        if (!versions) {
          if (!searching || matches(`${sheet.title} ${sheet.artist}`)) entries.push({ sheet });
          continue;
        }
        const children = [{ label: 'Original', sheet, source, text: `${sheet.title} ${sheet.artist} original` }]
          .concat(versions.map(v => {
            const name = String(v.version_name || '').trim();
            return { label: name || 'Untitled version', sheet: v, source: 'local', text: `${v.title} ${v.artist} ${name}` };
          }));
        const shown = searching ? children.filter(c => matches(c.text)) : children;
        if (shown.length) entries.push({ sheet, key, children: shown });
      }
      if (heading && entries.length) {
        const li = document.createElement('li');
        li.className = 'pick-list__group';
        li.textContent = heading;
        pickListEl.appendChild(li);
      }
      entries.forEach(e => {
        if (e.children) addFamily(e.sheet, e.key, e.children);
        else addItem(store.displayTitle(e.sheet), e.sheet.artist, e.sheet, source, false);
      });
    };
    const ownSheets = own.filter(s => !isListedVersion(s));
    addGroup(ownSheets, 'local', ownSheets.length ? 'Your sheets' : '');
    addGroup(archive, undefined, ownSheets.length ? 'Lead Sheets' : '');
    showActive();
  }

  const choices = () => [...pickListEl.querySelectorAll('.pick-list__choice')];
  function showActive() {
    const items = choices();
    if (activeIndex >= items.length) activeIndex = items.length - 1;
    items.forEach((li, i) => li.classList.toggle('is-active', i === activeIndex));
    if (items[activeIndex]) items[activeIndex].scrollIntoView({ block: 'nearest' });
  }

  searchInput.addEventListener('input', () => {
    searchTerms = searchInput.value.toLowerCase().split(/\s+/).filter(Boolean);
    searchClosed.clear();
    activeIndex = searchTerms.length ? 0 : -1;
    renderPickList();
  });
  searchInput.addEventListener('keydown', e => {
    const items = choices();
    const back = e.key === 'ArrowUp' || (e.key === 'Tab' && e.shiftKey);
    const forward = e.key === 'ArrowDown' || (e.key === 'Tab' && !e.shiftKey);
    if ((back || forward) && items.length) {
      e.preventDefault();
      if (activeIndex < 0) activeIndex = forward ? 0 : items.length - 1;
      else activeIndex = (activeIndex + (forward ? 1 : -1) + items.length) % items.length;
      showActive();
    } else if (e.key === 'Enter' && items[activeIndex]) {
      e.preventDefault();
      items[activeIndex].choose();
    }
  });

  // Choosing a song clears the search and leaves the cursor in it, ready
  // for the next one.
  function chooseSong(sheet, source) {
    searchInput.value = '';
    searchTerms = [];
    searchClosed.clear();
    activeIndex = -1;
    addSong(sheet, source);
    searchInput.focus();
  }

  function addSong(sheet, source) {
    const song = { type: 'song', id: sheet.id, key: keyName(sheet.key) };
    if (source) song.source = source;
    songs.push(withUid(song));
    renderAll();
  }

  function removeSong(uid) {
    songs = songs.filter(s => s.uid !== uid);
    renderAll();
  }

  /* ---------- The setlist table ---------- */
  const tbody = document.getElementById('setlist-body');
  const dropTail = document.getElementById('setlist-drop-tail');
  const titleHeader = document.getElementById('title-header');

  // The keys of the sheet's mode to play it in; disabled when the sheet
  // has no key to transpose from.
  function makeKeyCell(song, sheet) {
    const td = document.createElement('td');
    const select = document.createElement('select');
    select.className = 'key-select';
    const sheetKey = readKey(sheet.key);
    if (!sheetKey) {
      select.appendChild(new Option('No key', ''));
      select.disabled = true;
      select.title = 'The sheet has no key set, so it is printed as written.';
    } else {
      // "E (1 ↑)": the key and how far it is from the sheet's own, in
      // whole tones like the editor's transpose box.
      // Listed from 3 up to 2.5 down, so the sheet's own key sits in the middle.
      for (let t = 6; t >= -5; t--) {
        const k = keyList(sheetKey.minor)[(sheetKey.pc + t + 12) % 12];
        select.appendChild(new Option(t ? `${k} (${amountLabel(t)})` : k, k));
      }
      select.value = song.key;
      select.addEventListener('change', () => { song.key = select.value; save(); });
    }
    td.appendChild(select);
    return td;
  }

  function wireRowDrag(row, handle, song, label) {
    handle.addEventListener('dragstart', e => {
      dragId = song.uid;
      e.dataTransfer.effectAllowed = 'move';
      const ghost = getDragImageEl();
      ghost.textContent = label;
      e.dataTransfer.setDragImage(ghost, 12, 16);
    });
    handle.addEventListener('dragend', () => row.classList.remove('drop-target'));
    wireDropHighlight(row, () => {
      if (dragId && dragId !== song.uid) moveSong(dragId, song.uid);
    }, { stop: true });
  }

  function renderTable() {
    const songCount = songs.filter(s => s.type === 'song').length;
    titleHeader.textContent = `Title (${songCount})`;
    tbody.replaceChildren();
    songs.forEach(song => {
      const tr = document.createElement('tr');
      tr.dataset.uid = song.uid;

      if (song.type === 'break') {
        tr.className = 'setlist-break-row';
        tr.draggable = true;
        const cell = document.createElement('td');
        cell.className = 'setlist-break-cell';
        cell.colSpan = 6;
        cell.innerHTML = '<span class="setlist-break-cell__bar"></span>' +
          '<button type="button" class="setlist-break-cell__delete" title="Remove pause">&times;</button>';
        cell.querySelector('.setlist-break-cell__delete').addEventListener('click', e => {
          e.stopPropagation();
          removeSong(song.uid);
        });
        tr.appendChild(cell);
        wireRowDrag(tr, tr, song, 'Pause');
        tbody.appendChild(tr);
        return;
      }

      const sheet = sheetFor(song);
      const handleTd = document.createElement('td');
      handleTd.className = 'drag-handle';
      handleTd.draggable = true;
      handleTd.textContent = '⋮⋮';
      tr.appendChild(handleTd);

      const titleTd = document.createElement('td');
      titleTd.className = 'title-cell';
      titleTd.textContent = store.displayTitle(sheet);
      titleTd.title = store.displayTitle(sheet);
      // A version of an archive song belongs with the archive: no tag.
      if (song.source === 'local' && (!sheet.based_on || sheet.based_on.source === 'local')) {
        const tag = document.createElement('span');
        tag.className = 'mine-tag';
        tag.textContent = 'yours';
        titleTd.appendChild(tag);
      }
      tr.appendChild(titleTd);

      const artistTd = document.createElement('td');
      artistTd.className = 'artist-cell';
      artistTd.textContent = sheet.artist || '';
      artistTd.title = sheet.artist || '';
      tr.appendChild(artistTd);

      const originalTd = document.createElement('td');
      originalTd.className = 'original-key-cell';
      originalTd.textContent = String(sheet.key || '').trim() || 'No key';
      tr.appendChild(originalTd);

      tr.appendChild(makeKeyCell(song, sheet));

      const actionsTd = document.createElement('td');
      actionsTd.className = 'actions';
      const delBtn = document.createElement('button');
      delBtn.type = 'button';
      delBtn.className = 'row-delete';
      delBtn.innerHTML = '&times;';
      delBtn.title = 'Remove from the setlist';
      delBtn.addEventListener('click', () => removeSong(song.uid));
      actionsTd.appendChild(delBtn);
      tr.appendChild(actionsTd);

      wireRowDrag(tr, handleTd, song, store.displayTitle(sheet));
      tbody.appendChild(tr);
    });
  }

  function renderAll() {
    renderPickList();
    renderTable();
    save();
  }

  /* ---------- Drag-to-reorder ---------- */
  const BREAK_DRAG_ID = '__new_break__';
  let dragId = null;

  function getDragImageEl() {
    let ghost = document.getElementById('drag-image');
    if (!ghost) {
      ghost = document.createElement('div');
      ghost.id = 'drag-image';
      ghost.className = 'drag-image';
      document.body.appendChild(ghost);
    }
    return ghost;
  }

  function wireDropHighlight(el, onDrop, { stop = false } = {}) {
    let depth = 0;
    el.addEventListener('dragenter', e => {
      e.preventDefault();
      if (stop) e.stopPropagation();
      depth++;
      el.classList.add('drop-target');
    });
    el.addEventListener('dragover', e => {
      e.preventDefault();
      if (stop) e.stopPropagation();
    });
    el.addEventListener('dragleave', e => {
      if (stop) e.stopPropagation();
      depth = Math.max(0, depth - 1);
      if (depth === 0) el.classList.remove('drop-target');
    });
    el.addEventListener('drop', e => {
      e.preventDefault();
      if (stop) e.stopPropagation();
      depth = 0;
      el.classList.remove('drop-target');
      onDrop();
    });
  }

  function moveSong(uid, beforeUid) {
    let item;
    if (uid === BREAK_DRAG_ID) {
      item = withUid({ type: 'break' });
    } else {
      const idx = songs.findIndex(s => s.uid === uid);
      if (idx === -1) return;
      [item] = songs.splice(idx, 1);
    }
    const insertIdx = beforeUid ? songs.findIndex(s => s.uid === beforeUid) : -1;
    if (insertIdx === -1) songs.push(item);
    else songs.splice(insertIdx, 0, item);
    renderTable();
    save();
  }

  wireDropHighlight(dropTail, () => {
    if (dragId) moveSong(dragId, null);
  }, { stop: true });

  const breakSource = document.getElementById('break-source');
  breakSource.addEventListener('dragstart', e => {
    dragId = BREAK_DRAG_ID;
    e.dataTransfer.effectAllowed = 'copy';
    const ghost = getDragImageEl();
    ghost.textContent = 'Pause';
    e.dataTransfer.setDragImage(ghost, 12, 16);
  });
  breakSource.addEventListener('dragend', () => { dragId = null; });

  renderAll();
})();
