/* Live mode: a setlist's lead sheets (or lyrics) on stage, one song at a
 * time. Ported from the James Band intern app.
 *
 * The setlist's id is in the URL's #fragment, or, from a share link, it
 * comes with the page along with its songs' sheets and lyrics
 * (window.SHARED_GIG). Everything is loaded before the first song shows, so
 * nothing needs the network once the gig is on.
 */
(async function () {
  const store = window.leadsheetStore;
  const { readKey, semitonesBetween } = window.Keys;
  const { loadSheets, sharedSheets, loadSheet, playableRows, pageFor, openSetlist, titleOf, dateLabel } = window.Setlists;
  const shared = window.SHARED_GIG || null;
  const nav = document.getElementById('live-songs');
  const songs = []; // { title, set, key, page, lyrics }, page and lyrics null when missing
  const stage = document.getElementById('live-stage');
  const sheetBox = document.getElementById('live-sheet');
  const fullscreenBtn = document.getElementById('live-fullscreen');
  const menuBtn = document.getElementById('live-menu');
  const side = document.getElementById('live-side');
  const backdrop = document.getElementById('live-backdrop');
  const barTitle = document.getElementById('live-bar-title');
  const barCount = document.getElementById('live-bar-count');
  // Must match live mode's small-screen block in library.css.
  const compact = window.matchMedia('(max-width: 1100px), (pointer: coarse)');
  const drawn = new Map(); // song -> its sheet's SVG, drawn once
  const lyricsSheets = new Map(); // song -> its lyrics page, built once
  const modeButtons = [...document.querySelectorAll('.view-switch button')];
  const buttons = [];
  let current = 0;
  // 'sheets' or 'lyrics', remembered between visits.
  const MODE_KEY = 'leadsheets:live-mode';
  let mode = 'sheets';
  try { if (localStorage.getItem(MODE_KEY) === 'lyrics') mode = 'lyrics'; } catch (err) { /* no storage */ }

  /* ---------- The setlist ---------- */
  // Loads the setlist's songs, each with what it shows. A sheet that can't
  // be loaded is only missing from its own song.
  async function loadSongs() {
    let setlist, sheetFor, load, lyricsFor;
    if (shared) {
      setlist = shared.setlist;
      ({ sheetFor } = sharedSheets(shared));
      load = async row => sheetFor(row);
      lyricsFor = async row => shared.lyrics[`${row.source === 'local' ? 'local' : 'archive'}:${row.id}`];
    } else {
      const library = await Library.load();
      ({ setlist } = await openSetlist());
      // The library has the user's own sheets, but a viewer's is the admin's.
      ({ sheetFor } = await loadSheets(Library.readOnly ? null
        : library.versions.concat(library.sheets.filter(s => s.source === 'local'))));
      load = row => loadSheet(row, store.displayTitle(sheetFor(row)));
      lyricsFor = async row => {
        const source = row.source === 'local' ? 'local' : 'archive';
        const doc = Library.lyricsOfSheet(library, Object.assign({}, sheetFor(row), { source }));
        // A viewer's come with the page, whole.
        return !doc || doc.blocks ? doc : store.get('lyrics', doc.id);
      };
    }
    if (!setlist) return null;

    let set = 1;
    const rows = [];
    for (const row of playableRows(setlist, sheetFor)) {
      // Pauses split the songs into sets; two in a row make no empty one.
      if (row.type === 'song') rows.push({ row, set });
      else if (rows.length && rows[rows.length - 1].set === set) set++;
    }
    const orNull = promise => promise.catch(() => null);
    songs.push(...await Promise.all(rows.map(async ({ row, set }) => {
      const [sheet, lyrics] = await Promise.all([orNull(load(row)), orNull(lyricsFor(row))]);
      const known = sheetFor(row);
      const key = readKey(known.key) ? row.key : String(known.key || '').trim();
      return {
        title: store.displayTitle(known),
        set,
        key,
        page: sheet ? pageFor(row, sheet) : null,
        // In the key it's played in, with an arrow when that isn't the
        // lyrics' own, and with the version's name.
        lyrics: lyrics ? Object.assign({}, lyrics, { version_name: String(known.version_name || '').trim() }, key
          ? { key, semitones: semitonesBetween(lyrics.key, key) }
          : {}) : null,
      };
    })));
    return setlist;
  }

  const setlist = await loadSongs().catch(() => null);
  if (!setlist) {
    sheetBox.appendChild(placeholder("This setlist can't be loaded."));
    return;
  }
  const name = titleOf({ setlist, stored: true });
  document.title = `${name} · Live · leadsheets.dk`;
  document.getElementById('live-name').textContent = name;
  document.getElementById('live-date').textContent = dateLabel(setlist.date);
  if (!shared) document.getElementById('live-back').href = `/setlist/view#${encodeURIComponent(setlist.id)}`;

  /* ---------- The sidebar ---------- */
  // Every song in setlist order, under its set's heading when there's more
  // than one set.
  const manySets = new Set(songs.map(s => s.set)).size > 1;
  let lastSet = null;
  songs.forEach((song, i) => {
    if (manySets && song.set !== lastSet) {
      const h = document.createElement('div');
      h.className = 'live__set';
      h.textContent = `Set ${song.set}`;
      nav.appendChild(h);
      lastSet = song.set;
    }
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'live__song';
    const num = document.createElement('span');
    num.className = 'live__song-num';
    num.textContent = i + 1;
    const title = document.createElement('span');
    title.className = 'live__song-title';
    title.textContent = song.title;
    btn.append(num, title);
    if (song.key) {
      const key = document.createElement('span');
      key.className = 'live__song-key';
      key.textContent = song.key;
      btn.appendChild(key);
    }
    btn.addEventListener('click', () => { show(i); btn.blur(); setMenu(false); });
    nav.appendChild(btn);
    buttons.push(btn);
  });

  /* ---------- The stage ---------- */
  function sheetSvg(song) {
    if (!drawn.has(song)) {
      const parsed = new DOMParser().parseFromString(window.renderLeadSheetMarkup(song.page), 'image/svg+xml');
      const svg = document.importNode(parsed.documentElement, true);
      // Let the viewBox scale it to the stage instead of its page size.
      svg.removeAttribute('width');
      svg.removeAttribute('height');
      drawn.set(song, svg);
    }
    return drawn.get(song);
  }

  // Whether the song has what the current mode shows.
  function hasContent(song) {
    return mode === 'lyrics' ? !!song.lyrics : !!song.page;
  }

  // The lyrics page, scaled to fit the stage the way a lead sheet does.
  // Lyrics longer than a page keep that scale and scroll.
  function showLyrics(song) {
    let sheet = lyricsSheets.get(song);
    if (!sheet) {
      sheet = LyricsRender.sheet(song.lyrics);
      lyricsSheets.set(song, sheet);
    }
    const box = document.createElement('div');
    box.className = 'live__lyrics';
    box.appendChild(sheet);
    sheetBox.appendChild(box);
    sheet.style.transform = '';
    const long = LyricsRender.fit(sheet);
    const w = sheet.offsetWidth;
    const pageH = w * 297 / 210;
    const scale = Math.min(sheetBox.clientWidth / w, sheetBox.clientHeight / pageH);
    sheet.style.transform = `scale(${scale})`;
    box.style.width = `${w * scale}px`;
    box.style.height = `${sheet.offsetHeight * scale}px`;
    sheetBox.classList.toggle('is-scrolling', long);
  }

  function setMode(next, redraw = true) {
    mode = next;
    try { localStorage.setItem(MODE_KEY, mode); } catch (err) { /* no storage */ }
    modeButtons.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.mode === mode)));
    buttons.forEach((b, i) => b.classList.toggle('is-missing', !hasContent(songs[i])));
    if (redraw && songs.length) show(current);
  }
  modeButtons.forEach(b => b.addEventListener('click', () => { setMode(b.dataset.mode); b.blur(); }));

  function placeholder(text) {
    const div = document.createElement('div');
    div.className = 'live__placeholder';
    div.textContent = text;
    return div;
  }

  function show(i) {
    if (!songs.length) return;
    current = Math.max(0, Math.min(songs.length - 1, i));
    const song = songs[current];
    sheetBox.replaceChildren();
    sheetBox.classList.remove('is-scrolling');
    if (mode === 'lyrics') {
      if (!song.lyrics) sheetBox.appendChild(placeholder(`No lyrics for ${song.title}`));
      else showLyrics(song);
    } else if (!song.page) {
      sheetBox.appendChild(placeholder(`No lead sheet for ${song.title}`));
    } else {
      sheetBox.appendChild(sheetSvg(song));
    }
    // Every song starts at its top left, whatever the last one was scrolled to.
    sheetBox.scrollTop = 0;
    sheetBox.scrollLeft = 0;
    buttons.forEach((b, j) => b.classList.toggle('is-current', j === current));
    buttons[current].scrollIntoView({ block: 'nearest' });
    barTitle.textContent = song.key ? `${song.title} (${song.key})` : song.title;
    barCount.textContent = `${current + 1} / ${songs.length}`;
  }

  // The setlist drawer (small screens).
  function setMenu(open) {
    side.classList.toggle('is-open', open);
    backdrop.hidden = !open;
    menuBtn.setAttribute('aria-expanded', String(open));
    if (open && buttons[current]) buttons[current].scrollIntoView({ block: 'center' });
  }
  menuBtn.addEventListener('click', () => setMenu(!side.classList.contains('is-open')));
  backdrop.addEventListener('click', () => setMenu(false));
  compact.addEventListener('change', () => setMenu(false));

  function toggleFullscreen() {
    if (document.fullscreenElement) document.exitFullscreen();
    else document.documentElement.requestFullscreen().catch(() => {});
  }
  // iPhones can't go fullscreen.
  if (!document.documentElement.requestFullscreen) fullscreenBtn.hidden = true;
  fullscreenBtn.addEventListener('click', () => { toggleFullscreen(); fullscreenBtn.blur(); });
  document.addEventListener('fullscreenchange', () => {
    fullscreenBtn.textContent = document.fullscreenElement ? 'Exit fullscreen' : 'Fullscreen';
  });

  // Arrows and Enter step through the songs (a page-turner pedal sends
  // arrows or Page Up/Down too).
  const NEXT = ['ArrowRight', 'ArrowDown', 'Enter', ' ', 'PageDown'];
  const PREV = ['ArrowLeft', 'ArrowUp', 'Backspace', 'PageUp'];
  document.addEventListener('keydown', e => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.target && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
    if (e.key === 'Escape') { setMenu(false); return; }
    let to = null;
    if (NEXT.includes(e.key)) to = current + 1;
    else if (PREV.includes(e.key)) to = current - 1;
    else if (e.key === 'Home') to = 0;
    else if (e.key === 'End') to = songs.length - 1;
    else if (e.key === 'f' || e.key === 'F') { e.preventDefault(); toggleFullscreen(); return; }
    else if (e.key === 'l' || e.key === 'L') { e.preventDefault(); setMode(mode === 'lyrics' ? 'sheets' : 'lyrics'); return; }
    if (to === null) return;
    e.preventDefault();
    show(to);
  });

  // Clicking the right half of the sheet goes on, the left half back --
  // on small screens only in the bottom corners, so the rest of the sheet
  // can be touched (and pinch-zoomed) freely.
  stage.addEventListener('click', e => {
    const box = stage.getBoundingClientRect();
    if (!songs.length) return;
    if (compact.matches && e.clientY - box.top < box.height * 0.7) return;
    show(e.clientX - box.left > box.width / 2 ? current + 1 : current - 1);
  });

  // Swiping: left for the next song, right for the one before. One finger
  // only, mostly sideways, so pinch-zooming and scrolling don't count.
  let touch = null;
  stage.addEventListener('touchstart', e => {
    touch = e.touches.length === 1 ? { x: e.touches[0].clientX, y: e.touches[0].clientY } : null;
  }, { passive: true });
  stage.addEventListener('touchmove', e => { if (e.touches.length > 1) touch = null; }, { passive: true });
  stage.addEventListener('touchend', e => {
    if (!touch || window.visualViewport && window.visualViewport.scale > 1.05) { touch = null; return; }
    const dx = e.changedTouches[0].clientX - touch.x;
    const dy = e.changedTouches[0].clientY - touch.y;
    touch = null;
    if (Math.abs(dx) < 50 || Math.abs(dx) < Math.abs(dy) * 1.5) return;
    show(dx < 0 ? current + 1 : current - 1);
  });

  // A lyrics page's scale follows the stage's size.
  let resizeFrame = 0;
  addEventListener('resize', () => {
    cancelAnimationFrame(resizeFrame);
    resizeFrame = requestAnimationFrame(() => { if (mode === 'lyrics' && songs.length) show(current); });
  });

  setMode(mode, false);
  if (!songs.length) {
    sheetBox.appendChild(placeholder('This setlist has no songs yet.'));
    return;
  }
  // Drawn once the music fonts are in: section boxes are as wide as their text.
  Promise.all(['MuseJazzText', 'MuseJazz'].map(f => document.fonts.load(`20px ${f}`)))
    .catch(() => {})
    .then(() => show(0));
})();
