/* What the setlist editor (/setlist/edit), the setlist's page (/setlist/view)
 * and live mode (/setlist/live) share: a setlist's rows and keys, and the PDF
 * of a setlist -- each sheet in order, in the setlist's key or its own,
 * perhaps after a setlist page split into sets at the pauses. Needs keys.js.
 * The setlist's page includes _setlist_pdf.html (the menu, the modals and the
 * lead sheet editor's page off screen, which draws each sheet in turn; see
 * window.buildLeadSheetBundle in leadsheet-editor.js).
 */
(function () {
  const { readKey, keyList, prefersFlats, semitonesTo } = window.Keys;

  /* ---------- Rows and their keys ---------- */
  function originalKey(sheet) {
    const k = readKey(sheet.key);
    return k ? keyList(k.minor)[k.pc] : '';
  }
  // How far it's moved, in whole tones like the key menu ("1.5 ↑"); empty when not.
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
  // dropped, and a key that no longer fits its sheet falls back to the
  // sheet's own.
  function playableRows(setlist, sheetFor) {
    return (setlist.rows || []).filter(r => r.type === 'break' || sheetFor(r)).map(r => {
      if (r.type === 'break') return { type: 'break' };
      const sheet = sheetFor(r);
      const sheetKey = readKey(sheet.key);
      const fits = sheetKey && keyList(sheetKey.minor).includes(r.key);
      const row = { type: 'song', id: r.id, key: fits ? r.key : originalKey(sheet) };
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

  // "2026-09-05" as the James Band intern app writes it: "5. sep. 2026".
  const DA_MONTHS_ABBR = ['jan.', 'feb.', 'mar.', 'apr.', 'maj', 'jun.',
    'jul.', 'aug.', 'sep.', 'okt.', 'nov.', 'dec.'];
  function danishDate(value) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value || '');
    return m ? `${Number(m[3])}. ${DA_MONTHS_ABBR[Number(m[2]) - 1]} ${m[1]}` : '';
  }
  // ... and as the setlist's date picker shows it: "5 September 2026".
  const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July',
    'August', 'September', 'October', 'November', 'December'];
  function longDate(value) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value || '');
    return m ? `${Number(m[3])} ${MONTHS[Number(m[2]) - 1]} ${m[1]}` : '';
  }

  /* ---------- PDF ---------- */
  // A row's whole sheet: one of the user's own (source 'local', from the
  // store) or the archive's, fetched. `title` names it if that fails.
  async function loadSheet(store, row, title) {
    if (row.source === 'local') {
      const sheet = await store.get('sheets', row.id);
      if (!sheet) throw new Error(`"${title}" isn't saved any more`);
      return sheet;
    }
    const resp = await fetch(`/sheets/${encodeURIComponent(row.id)}/json`);
    if (!resp.ok) throw new Error(`couldn't load "${title}"`);
    return resp.json();
  }

  // Makes a page's PDFs, one at a time, behind the progress modal (the same
  // as the intern app's gig page). `current()` gives the setlist as it is
  // now, { name, date, rows } (rows as stored, without the page's own
  // fields); `loadSheet(row)` resolves to the row's whole sheet, or throws
  // with what went wrong. `onError(text)` shows why there's no PDF.
  //
  // What to make is told by the options:
  //   original   every sheet in its own key, not the setlist's
  //   setlist    the setlist page first, and a "Set 1", "Set 2", ... page
  //              before each set's sheets
  //   picks      only these rows, by their place in `rows`
  function pdfMaker({ current, loadSheet, displayTitle, onError }) {
    // The last PDF made, and what it was made from (see snapshot()).
    let file = null;
    let fileSnapshot = null;
    // The latest one asked for: { cancelled, done }.
    let latest = null;

    const modal = document.getElementById('bundle-modal');
    const text = document.getElementById('bundle-modal-text');
    const bar = document.getElementById('bundle-modal-bar');
    function showProgress(done, total) {
      text.textContent = total ? `Preparing lead sheets… ${done}/${total}` : 'Preparing lead sheets…';
      bar.style.width = `${total ? (done / total) * 100 : 0}%`;
    }
    // Closing the progress modal (ui.js) stops making the PDF.
    modal.addEventListener('modal:closed', () => { if (latest) latest.cancelled = true; });

    async function buildPlan(setlist, { original, setlist: withSetlist, picks }) {
      const rows = setlist.rows.filter((row, i) => row.type === 'break' || !picks || picks.includes(i));
      const songRows = rows.filter(r => r.type === 'song');
      const fetched = await Promise.all(songRows.map(loadSheet));
      const sheetOf = new Map(songRows.map((row, i) => [row, fetched[i]]));

      const sets = [[]];
      const pages = [];
      rows.forEach(row => {
        if (row.type === 'break') { sets.push([]); return; }
        const sheet = sheetOf.get(row);
        const page = original ? { sheet, semitones: 0, flats: false } : pageFor(row, sheet);
        const key = readKey(sheet.key) ? row.key : '';
        sets[sets.length - 1].push({ title: displayTitle(sheet), key: key || String(sheet.key || '').trim(), amount: amountLabel(page.semitones) });
        // Numbered like the setlist page, which skips empty sets.
        if (withSetlist) page.set = sets.filter(set => set.length).length;
        pages.push(page);
      });

      const name = String(setlist.name || '').trim();
      const base = name.replace(/[\\/:*?"<>|]+/g, '').trim();
      return {
        pages,
        // No sets, no setlist page.
        sets: withSetlist ? sets.filter(set => set.length) : [],
        // Under "Setlist", like the James Band intern app's gig PDF:
        // "Bryllup · 29. aug. 2026" (there it's the venue and the date).
        subtitle: [name, danishDate(setlist.date)].filter(Boolean).join(' · '),
        filename: `${base || 'Setlist'}, lead sheets${original ? ' (original keys)' : ''}.pdf`,
      };
    }

    function snapshot(setlist, options) {
      return JSON.stringify([options, setlist.name, setlist.date, setlist.rows]);
    }

    async function build(run, previous, setlist, options) {
      const stopIfCancelled = () => { if (run.cancelled) throw new Error('cancelled'); };
      try {
        // There's one sheet page to draw on, and a PDF that was just
        // cancelled may still be on its last sheet.
        await previous;
        const plan = await buildPlan(setlist, options);
        // Called as sheet i of n starts drawing, so i - 1 are done.
        const made = await window.buildLeadSheetBundle(plan, (i, n) => {
          stopIfCancelled();
          showProgress(i - 1, n);
        });
        stopIfCancelled();
        file = made;
        fileSnapshot = snapshot(setlist, options);
        return file;
      } catch (err) {
        if (!run.cancelled) onError(`Couldn't build the PDF: ${err && err.message ? err.message : err}`);
        return null;
      } finally {
        if (run === latest) modal.hidden = true;
      }
    }

    return {
      // The PDF of the setlist as it is now: made once and reused until the
      // setlist changes. Null when there's nothing to make, it was
      // cancelled or it failed.
      async make(options) {
        const setlist = current();
        if (!setlist.rows.some(r => r.type === 'song')) {
          onError('Add some lead sheets first.');
          return null;
        }
        if (file && fileSnapshot === snapshot(setlist, options)) return file;
        const previous = latest && latest.done;
        const run = latest = { cancelled: false };
        showProgress(0, 0);
        modal.hidden = false;
        run.done = build(run, previous, setlist, options);
        return run.done;
      },
    };
  }

  function download(file) {
    const url = URL.createObjectURL(file);
    const a = document.createElement('a');
    a.href = url;
    a.download = file.name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }

  // Opens and closes a button's menu: on the button, a click outside `wrap`
  // and Esc. Returns a function that closes it.
  function wireMenu(btn, list, wrap) {
    const setOpen = open => { list.hidden = !open; btn.setAttribute('aria-expanded', String(open)); };
    btn.addEventListener('click', () => setOpen(list.hidden));
    document.addEventListener('click', e => {
      if (!list.hidden && !wrap.contains(e.target)) setOpen(false);
    });
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape' && !list.hidden) { setOpen(false); btn.focus(); }
    });
    return () => setOpen(false);
  }

  /* ---------- The setlist page's Lead sheets menu ---------- */
  // The James Band intern app's: original keys, the setlist's keys, those
  // after the setlist page and with a page before each set, or Custom: pick
  // the songs, then either kind of keys. Needs ui.js, for the modals and errors.
  function wireLeadSheets(setlist) {
    const pdfs = pdfMaker({ ...setlist, onError: text => window.UI.toast(text, true) });
    const MODES = {
      original: { original: true },
      transposed: {},
      setlist: { setlist: true },
    };
    async function run(options) {
      const file = await pdfs.make(options);
      if (file) download(file);
    }

    const btn = document.getElementById('leadsheets-btn');
    const menu = document.getElementById('leadsheets-menu');
    const closeMenu = wireMenu(btn, menu, btn.parentElement);
    menu.querySelectorAll('[data-mode]').forEach(item => item.addEventListener('click', () => {
      closeMenu();
      run(MODES[item.dataset.mode]);
    }));

    const modal = document.getElementById('custom-modal');
    const list = document.getElementById('custom-list');
    const modeBtns = [...modal.querySelectorAll('[data-custom-mode]')];
    const picked = () => [...list.querySelectorAll('input:checked')].map(box => Number(box.value));
    function sync() {
      list.querySelectorAll('.custom-row').forEach(row => {
        row.classList.toggle('is-off', !row.querySelector('input').checked);
      });
      modeBtns.forEach(b => { b.disabled = !picked().length; });
    }
    function customRow(row, index) {
      const li = document.createElement('li');
      li.className = 'custom-row';
      const label = document.createElement('label');
      label.className = 'custom-row__pick';
      const box = document.createElement('input');
      box.type = 'checkbox';
      box.value = index;
      const title = document.createElement('span');
      title.className = 'custom-row__title';
      title.textContent = setlist.titleOf(row);
      label.append(box, title);
      li.appendChild(label);
      return li;
    }
    // Each opening starts with nothing picked.
    document.getElementById('leadsheets-custom').addEventListener('click', () => {
      closeMenu();
      list.replaceChildren(...setlist.current().rows
        .map((row, i) => (row.type === 'song' ? customRow(row, i) : null)).filter(Boolean));
      sync();
      modal.hidden = false;
    });
    list.addEventListener('change', sync);
    modeBtns.forEach(b => b.addEventListener('click', () => {
      const picks = picked();
      modal.hidden = true;
      run({ ...MODES[b.dataset.customMode], picks });
    }));
  }

  window.SetlistPdf = {
    readKey, keyList, prefersFlats, semitonesTo, originalKey, amountLabel, rowKeyLabel,
    danishDate, longDate, playableRows, pageFor, loadSheet, wireLeadSheets,
  };
})();
