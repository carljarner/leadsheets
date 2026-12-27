/* A setlist's page (setlist_view.html): its details, which save by
 * themselves, and its songs, changed in the setlist editor (setlist-edit.js).
 * From a share link (window.SHARED_GIG: the setlist and its songs' whole
 * sheets) it can only be read, and shows the songs' arrangements too when
 * the setlist is the admin's (window.ARRANGEMENTS).
 */
(async function () {
  const store = window.leadsheetStore;
  const { keyName } = window.Keys;
  const {
    loadSheets, sharedSheets, loadSheet, rowKeyLabel, playableRows,
    openSetlist, titleOf, nameInUrl, autosave, waitForSave,
  } = window.Setlists;
  const shared = window.SHARED_GIG || null;
  const { sheetFor } = shared ? sharedSheets(shared) : await loadSheets();
  const doc = shared ? { setlist: shared.setlist, stored: true } : await openSetlist();
  if (!doc.setlist) {
    document.getElementById('gig-missing').hidden = false;
    return;
  }

  const rows = playableRows(doc.setlist, sheetFor);
  const hasSongs = rows.some(r => r.type === 'song');

  /* ---------- Gig details ---------- */
  const venue = document.getElementById('gig-venue');
  const notes = document.getElementById('gig-notes');
  const date = window.makeDatePicker(document.querySelector('.gig-date'));
  venue.value = doc.setlist.name || '';
  notes.value = doc.setlist.notes || '';
  date.set(doc.setlist.date || '');
  const details = () => ({ name: venue.value, date: date.get(), notes: notes.value });

  function showName() {
    const name = titleOf(doc, venue.value);
    document.title = `${name} · leadsheets.dk`;
    document.getElementById('gig-name').textContent = name;
  }
  showName();
  if (!shared) wireDetails();

  // The details save by themselves, a moment after typing stops.
  function wireDetails() {
    const edit = document.getElementById('gig-edit');
    const shareBtn = document.getElementById('gig-link'); // not a visitor's
    // What names the setlist, once there is one to name.
    function showStored() {
      edit.href = `/setlist/edit${nameInUrl(doc)}`;
      if (shareBtn) shareBtn.hidden = !doc.stored;
    }
    showStored();
    if (shareBtn) window.wireShareLink(shareBtn, doc.setlist.id);

    const status = document.getElementById('gig-status');
    const saver = autosave(doc, {
      changes: details,
      saved: () => { showName(); showStored(); },
      status: (text, isError) => {
        status.textContent = text;
        status.classList.toggle('save-status--error', !!isError);
      },
    });
    [venue, notes].forEach(field => {
      field.addEventListener('input', saver.schedule);
      field.addEventListener('change', saver.save);
    });
    venue.addEventListener('input', showName);
    date.onChange(saver.save);
    waitForSave(edit, saver);
    // Coming Back can show the page as it was left, before what was
    // changed in the editor since.
    window.addEventListener('pageshow', e => { if (e.persisted) location.reload(); });
  }

  /* ---------- The songs ---------- */
  // A song's lead sheet opens in Practice mode in the setlist's key (?key=,
  // only when that's not the sheet's own), still in the Setlist tab and
  // with a link back here (?from=; a share link's sheets link back by
  // themselves).
  function sheetHref(row, sheet) {
    const params = new URLSearchParams();
    if (row.key && row.key !== keyName(sheet.key)) params.set('key', row.key);
    if (!shared) params.set('from', doc.setlist.id);
    const query = params.toString() ? `?${params}` : '';
    if (shared) return `${shared.base}/sheets/${encodeURIComponent(row.id)}${query}`;
    return row.source === 'local'
      ? `/setlist/draft${query}#${encodeURIComponent(row.id)}`
      : `/setlist/sheets/${encodeURIComponent(row.id)}${query}`;
  }
  function songRow(row) {
    const tr = document.createElement('tr');
    if (row.type === 'break') {
      tr.className = 'setlist-break-row';
      const cell = tr.insertCell();
      cell.colSpan = 4;
      cell.innerHTML = '<span class="setlist-break-cell__bar"></span>';
      return tr;
    }
    const sheet = sheetFor(row);
    const link = document.createElement('a');
    link.className = 'gig-song';
    link.href = sheetHref(row, sheet);
    link.title = 'Open the lead sheet';
    link.textContent = store.displayTitle(sheet);
    tr.insertCell().appendChild(link);
    tr.insertCell().textContent = sheet.artist || '';
    tr.insertCell().textContent = String(sheet.key || '').trim() || 'No key';
    tr.insertCell().textContent = rowKeyLabel(sheet, row.key) || 'No key';
    return tr;
  }
  document.getElementById('gig-songs').append(...rows.map(songRow));
  document.getElementById('gig-table').hidden = !hasSongs;
  document.getElementById('gig-empty').hidden = hasSongs;

  /* ---------- The buttons ---------- */
  const live = document.getElementById('gig-live');
  if (!shared) live.href = `/setlist/live#${encodeURIComponent(doc.setlist.id)}`;
  live.hidden = document.getElementById('leadsheets-wrap').hidden = !hasSongs;
  const sheetTitle = row => store.displayTitle(sheetFor(row));
  window.wireLeadSheets({
    current: () => ({ ...details(), rows }),
    loadSheet: row => (shared ? sheetFor(row) : loadSheet(row, sheetTitle(row))),
    titleOf: sheetTitle,
  });
  document.getElementById('gig').hidden = false;
  if (shared) {
    document.getElementById('gig-lyrics').hidden = !hasSongs;
    if (window.ARRANGEMENTS) wireArrangements();
  }

  /* ---------- Arrangements (from a share link) ---------- */
  // The switch shows the songs as the overview's table or as cards with
  // their arrangements. A version has its original's arrangements.
  function wireArrangements() {
    const views = document.getElementById('gig-show');
    const buttons = [...views.querySelectorAll('button')];
    const list = document.getElementById('gig-cards');
    views.hidden = !hasSongs;
    list.append(...rows.map((row, i) => {
      if (row.type === 'break') {
        const li = document.createElement('li');
        li.className = 'gig-cards__break';
        li.innerHTML = '<span class="setlist-break-cell__bar"></span>';
        return li;
      }
      const sheet = sheetFor(row);
      return window.ArrangementCards.card({
        id: sheet.based_on ? sheet.based_on.id : row.id,
        uid: `song-${i}`,
        title: store.displayTitle(sheet),
        artist: sheet.artist || '',
        keyLabel: rowKeyLabel(sheet, row.key),
      });
    }));
    buttons.forEach(btn => btn.addEventListener('click', () => {
      const cards = btn.dataset.show === 'arrangements';
      list.hidden = !cards;
      document.getElementById('gig-table').hidden = cards;
      buttons.forEach(b => b.setAttribute('aria-pressed', String(b === btn)));
    }));
  }
})();
