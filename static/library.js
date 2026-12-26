/* The user's library: their repertoire, and the lead sheets and lyrics of
 * its songs. Used by the Lyrics, Lead Sheets, Arrangements and Repertoire
 * pages and by live mode; ported from the James Band intern app
 * (song_links.py, _library_sections.html, library-search.js).
 *
 * The page sets window.LIBRARY = { archive }, and for a viewer, who looks at
 * the admin's library, also { readOnly: true, songs, sheets, lyrics }.
 * Everyone else's comes from static/user-store.js.
 *
 * What a song is connected to is on the song (see repertoire.py): `sheet`
 * ({ id, source }) and `lyrics` (an id), each absent while it has none (then
 * one with the song's title connects by itself). A sheet or lyrics belongs to
 * at most one song.
 */
(function () {
  const page = window.LIBRARY || {};
  const store = window.leadsheetStore;
  const readOnly = !!page.readOnly;

  // A title as titles are compared: trimmed, case folded. Like repertoire.fold.
  const fold = title => String(title || '').trim().toLowerCase();
  const byTitle = (a, b) => String(a.title || '').localeCompare(String(b.title || ''), 'da', { sensitivity: 'base', numeric: true });

  /* ---------- What a song is connected to, per kind ---------- */
  // `ref` is how a song names a doc of that kind, `same` whether two refs are
  // the same doc.
  const KINDS = {
    sheet: {
      ref: doc => ({ id: doc.id, source: doc.source }),
      same: (a, b) => !!a && !!b && a.id === b.id && a.source === b.source,
    },
    lyrics: {
      ref: doc => doc.id,
      same: (a, b) => !!a && a === b,
    },
  };

  /* ---------- Loading ---------- */
  // The archive is as it was when the page was made. When a page loads the
  // library again later, a sheet that isn't in it may just be newer, so only
  // the first load takes it for deleted.
  let archiveIsFresh = true;

  async function load() {
    const fresh = archiveIsFresh;
    archiveIsFresh = false;
    const archive = (page.archive || []).map(s => Object.assign({ source: 'archive' }, s));
    let songs, own, lyrics;
    if (readOnly) {
      songs = page.songs || [];
      own = page.sheets || [];
      lyrics = page.lyrics || [];
    } else {
      // Always with the whole archive the user can see (see user-store.js).
      await store.forgetLostOriginals(fresh ? archive.map(s => s.id) : null);
      [songs, own, lyrics] = await Promise.all(['repertoire', 'sheets', 'lyrics'].map(kind => store.list(kind)));
    }
    own = own.map(s => Object.assign({}, s, { source: 'local', title: s.title || 'Untitled' }));
    // Versions live under their song's sheet, so only originals are connected.
    const sheets = archive.concat(own.filter(s => !s.based_on)).sort(byTitle);
    const versions = own.filter(s => s.based_on);
    // So do the lyrics changed for a version, which have the version's id.
    const versionIds = new Set(versions.map(v => v.id));
    const library = {
      readOnly,
      songs: [...songs].sort(byTitle),
      lyrics: lyrics.filter(d => !versionIds.has(d.id)).sort(byTitle),
      sheets,
      versions,
      versionLyrics: lyrics.filter(d => versionIds.has(d.id)),
    };
    await autoLink(library, fresh);
    return library;
  }

  function docsOf(library, kind) { return kind === 'sheet' ? library.sheets : library.lyrics; }

  // The song's sheet or lyrics, or null.
  function docOf(library, kind, song) {
    if (!song[kind]) return null;
    return docsOf(library, kind).find(d => KINDS[kind].same(song[kind], KINDS[kind].ref(d))) || null;
  }
  function songOf(library, kind, doc) {
    return library.songs.find(s => KINDS[kind].same(s[kind], KINDS[kind].ref(doc))) || null;
  }
  function versionsOf(library, sheet) {
    return library.versions.filter(v => v.based_on.id === sheet.id && (v.based_on.source || 'archive') === sheet.source);
  }

  // The song's key: its lead sheet's when that has one, otherwise its own.
  function keyOf(library, song) {
    const sheet = docOf(library, 'sheet', song);
    return (sheet && window.Keys.keyName(sheet.key)) || song.key || '';
  }

  /* ---------- Connecting by title ---------- */
  // Connects every song without a sheet or lyrics to the one with its title.
  // Exactly its title, since a connection can't be changed by hand and what's
  // connected is deleted with the song. A connection to something deleted
  // since is dropped first. Stored with the songs' own timestamps, since it
  // isn't an edit, and not at all for a viewer, who just sees it.
  async function autoLink(library, archiveFresh) {
    const changed = new Set();
    for (const kind of ['sheet', 'lyrics']) {
      for (const song of library.songs) {
        if (!song[kind] || docOf(library, kind, song)) continue;
        if (song[kind].source === 'archive' && !archiveFresh) continue;
        delete song[kind];
        changed.add(song);
      }
      const free = docsOf(library, kind).filter(doc => !songOf(library, kind, doc));
      for (const doc of free) {
        const same = library.songs.filter(song => !song[kind] && fold(song.title) === fold(doc.title));
        if (same.length !== 1) continue;
        same[0][kind] = KINDS[kind].ref(doc);
        changed.add(same[0]);
      }
    }
    if (readOnly) return;
    try {
      for (const song of changed) await store.saveQuietly('repertoire', song);
    } catch (err) { /* storage full, or the server failed: connected again next time */ }
  }

  /* ---------- Connecting ---------- */
  // After the first save of a sheet or lyrics made for `song` (from its card
  // under Missing): connects them, whatever title it was saved with. A song
  // that got one in the meantime keeps that.
  async function connectNew(kind, doc, song) {
    const stored = await store.get('repertoire', song.id);
    if (!stored || stored[kind]) return;
    stored[kind] = KINDS[kind].ref(doc);
    await store.save('repertoire', song.id, stored);
  }

  // A new song made from a sheet or lyrics, connected to it.
  async function addSongFor(library, kind, doc) {
    const song = {
      id: store.newId('repertoire'),
      title: doc.title,
      artist: doc.artist || '',
      key: window.Keys.keyName(doc.key),
      [kind]: KINDS[kind].ref(doc),
    };
    await store.save('repertoire', song.id, song);
    library.songs.push(song);
    library.songs.sort(byTitle);
    return song;
  }

  /* ---------- Removing a song ---------- */
  // What is deleted along with a song: { sheet, versions, lyrics,
  // versionLyrics }, as stored now, since the page may have been open a while.
  // `versionLyrics` is how many versions have lyrics of their own. Its
  // arrangements are the server's, which deletes them with the sheet and the
  // song.
  async function belongingsOf(song) {
    const stored = await store.get('repertoire', song.id) || song;
    const [own, lyrics] = await Promise.all([store.list('sheets'), store.list('lyrics')]);
    const ref = stored.sheet;
    const found = ref && (ref.source === 'archive' ? store.onServer : own.some(s => s.id === ref.id));
    const versions = found
      ? own.filter(s => s.based_on && s.based_on.id === ref.id && (s.based_on.source || 'archive') === ref.source)
      : [];
    return {
      sheet: found ? ref : null,
      versions,
      lyrics: lyrics.some(d => d.id === stored.lyrics) ? stored.lyrics : null,
      versionLyrics: versions.filter(v => lyrics.some(d => d.id === v.id)).length,
    };
  }

  // Deletes a song and everything that goes with it. The versions go before
  // their original, or they'd become sheets of their own, and the song goes
  // last, so if something fails on the way it can be removed again.
  async function removeSong(library, song) {
    const without = (docs, id) => docs.filter(d => d.id !== id);
    const { sheet, versions, lyrics } = await belongingsOf(song);
    for (const version of versions) {
      await store.remove('sheets', version.id); // and its lyrics
      library.versions = without(library.versions, version.id);
      library.versionLyrics = without(library.versionLyrics, version.id);
    }
    if (sheet) {
      if (sheet.source === 'archive') {
        await removeFromArchive(sheet.id);
        // The page's own list too: a later load() must not bring it back.
        page.archive = without(page.archive || [], sheet.id);
      } else {
        await store.remove('sheets', sheet.id);
      }
      library.sheets = library.sheets.filter(s => !KINDS.sheet.same(s, sheet));
    }
    if (lyrics) {
      await store.remove('lyrics', lyrics);
      library.lyrics = without(library.lyrics, lyrics);
    }
    await store.remove('repertoire', song.id);
    library.songs = without(library.songs, song.id);
  }

  async function removeFromArchive(id) {
    // It answers with a redirect to Lead Sheets, which isn't worth loading.
    const resp = await fetch(`/sheets/${encodeURIComponent(id)}/delete`, { method: 'POST', redirect: 'manual' });
    const gone = resp.type === 'opaqueredirect' || resp.ok || resp.status === 404;
    if (!gone) throw new Error(`Server error ${resp.status}`);
  }

  /* ---------- What goes with what ---------- */
  // The sheet a version is of, as a song names it; any other sheet is its own.
  const originalOf = sheet => (sheet.based_on
    ? { id: sheet.based_on.id, source: sheet.based_on.source || 'archive' }
    : KINDS.sheet.ref(sheet));
  const songOfSheet = (library, sheet) => library.songs.find(s => KINDS.sheet.same(s.sheet, originalOf(sheet))) || null;

  // The lyrics live mode shows for a setlist's sheet: its song's, or else
  // the ones with the sheet's title. A version has its original's until
  // they're changed for it (in the lyrics editor): from then on it has its
  // own, stored under the version's id. The same as
  // repertoire.lyrics_of_sheet, for share links.
  function lyricsOfSheet(library, sheet) {
    const changed = sheet.source === 'local' && library.versionLyrics.find(d => d.id === sheet.id);
    return changed || originalLyrics(library, sheet);
  }
  function originalLyrics(library, sheet) {
    const song = songOfSheet(library, sheet);
    const own = song && docOf(library, 'lyrics', song);
    if (own) return own;
    return library.lyrics.find(d => fold(d.title) === fold(sheet.title)) || null;
  }

  // The lead sheet that lyrics go with: their song's, or without a song one
  // with their title. It has the versions they have.
  function sheetOfLyrics(library, doc, song) {
    if (song) return docOf(library, 'sheet', song);
    return library.sheets.find(s => (originalLyrics(library, s) || {}).id === doc.id) || null;
  }

  // The YouTube and Spotify links of a lead sheet: [{ label, url }].
  async function practiceLinks(sheet) {
    if (!sheet) return [];
    let doc = null;
    try {
      doc = sheet.source === 'local'
        ? await store.get('sheets', sheet.id)
        : await (await fetch(`/sheets/${encodeURIComponent(sheet.id)}/json`)).json();
    } catch (err) { /* no links, then */ }
    return [['youtube_url', 'YouTube'], ['spotify_url', 'Spotify']]
      .filter(([field]) => doc && /^https?:\/\//i.test(doc[field] || ''))
      .map(([field, label]) => ({ label, url: doc[field] }));
  }

  /* ---------- Addresses ---------- */
  function sheetHref(sheet) {
    const id = encodeURIComponent(sheet.id);
    if (sheet.source === 'archive') return `/sheets/${id}`;
    return readOnly ? `/drafts/${id}` : `/draft?mode=edit#${id}`;
  }
  function lyricsHref(doc) {
    const id = encodeURIComponent(doc.id);
    return readOnly ? `/lyrics/${id}` : `/lyrics/edit#${id}`;
  }

  /* ---------- The Lyrics and Lead Sheets pages ---------- */
  const TEXT = {
    sheet: {
      noneWith: 'No repertoire song has a lead sheet yet.',
      allHave: 'Every repertoire song has a lead sheet.',
      unlinked: 'Lead sheets not connected to a song.' + (readOnly ? '' : ' Add their songs under Repertoire.'),
      write: 'Make its lead sheet',
      // The admin's sheets are on the server from the first save.
      newHref: song => (store.onServer
        ? `/sheets/new?mode=edit&song=${encodeURIComponent(song.id)}`
        : `/draft?mode=edit&song=${encodeURIComponent(song.id)}#new`),
      href: sheetHref,
    },
    lyrics: {
      noneWith: 'No repertoire song has lyrics yet.',
      allHave: 'Every repertoire song has lyrics.',
      unlinked: 'Lyrics not connected to a song.' + (readOnly ? '' : ' Add a song with the same title under Repertoire.'),
      write: 'Write the lyrics',
      newHref: song => `/lyrics/edit?song=${encodeURIComponent(song.id)}#new`,
      href: lyricsHref,
    },
  };

  function mk(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text) el.textContent = text;
    return el;
  }

  // A card linking to `href`, or a plain one without.
  function card(title, artist, href, { search = '' } = {}) {
    const li = mk('li', 'setlist-card leadsheet-card library-card');
    li.dataset.search = [title, artist, search].filter(Boolean).join(' ').toLowerCase();
    const link = mk(href ? 'a' : 'div', 'leadsheet-card__link');
    if (href) link.href = href;
    const head = mk('div', 'setlist-card__header');
    head.appendChild(mk('span', '', title));
    link.appendChild(head);
    if (artist) link.appendChild(mk('div', 'leadsheet-card__artist', artist));
    li.appendChild(link);
    return li;
  }

  // The card of a song's sheet or lyrics (`song` null for one of no song).
  function docCard(kind, song, doc) {
    const { title, artist } = song || doc;
    return card(title, artist, TEXT[kind].href(doc), { search: doc.title });
  }

  // A song without one: a dashed card that opens a new, unsaved one for it.
  function missingCard(kind, song) {
    const li = card(song.title, song.artist, readOnly ? '' : TEXT[kind].newHref(song));
    li.classList.add('library-card--empty');
    if (!readOnly) li.firstChild.title = TEXT[kind].write;
    return li;
  }

  // One section: "Missing 12", then its cards or a line saying there are none.
  function section(title, count, { hint = '', empty = '' } = {}) {
    const el = mk('section', 'setlist-section library-section');
    const h2 = mk('h2', '', title);
    h2.appendChild(mk('span', 'muted library-section__count', String(count)));
    el.appendChild(h2);
    if (hint) el.appendChild(mk('p', 'muted library-section__hint', hint));
    if (!count && empty) el.appendChild(mk('p', 'muted library-section__empty', empty));
    return el;
  }

  // The songs with a doc of `kind`, those missing one, and the docs of no song.
  function sections(library, kind) {
    const has = library.songs.filter(song => docOf(library, kind, song));
    return {
      has,
      missing: library.songs.filter(song => !has.includes(song)),
      unlinked: docsOf(library, kind).filter(doc => !songOf(library, kind, doc)),
    };
  }

  const NO_SONGS = readOnly
    ? 'The repertoire is empty.'
    : 'Your repertoire is empty. Add your songs under Repertoire.';

  function renderSections(container, library, kind) {
    const { has, missing, unlinked } = sections(library, kind);
    const text = TEXT[kind];
    const add = (title, cards, opts) => {
      const el = section(title, cards.length, opts);
      if (cards.length) {
        const ul = mk('ul', 'setlist-cards');
        ul.append(...cards);
        el.appendChild(ul);
      }
      container.appendChild(el);
    };
    container.replaceChildren();
    add('Repertoire', has.map(song => docCard(kind, song, docOf(library, kind, song))),
      { empty: library.songs.length ? text.noneWith : NO_SONGS });
    if (library.songs.length) add('Missing', missing.map(song => missingCard(kind, song)), { empty: text.allHave });
    if (unlinked.length) add('Not connected', unlinked.map(doc => docCard(kind, null, doc)), { hint: text.unlinked });
  }

  // The search box: hides the cards, and while searching the sections, that
  // don't match every word typed. Reads the page each time, since cards are
  // redrawn. Returns the function that applies it.
  function wireSearch(input, empty, cardSelector = '.library-card') {
    function filter() {
      const terms = input.value.toLowerCase().split(/\s+/).filter(Boolean);
      let shownTotal = 0;
      for (const el of document.querySelectorAll('.library-section')) {
        let shown = 0;
        for (const c of el.querySelectorAll(cardSelector)) {
          c.hidden = !terms.every(t => c.dataset.search.includes(t));
          if (!c.hidden) shown++;
        }
        shownTotal += shown;
        el.hidden = terms.length > 0 && !shown;
      }
      empty.hidden = !terms.length || shownTotal > 0;
    }
    input.addEventListener('input', filter);
    return filter;
  }

  // Coming Back can show a page as it was left, before what was changed
  // since; its records would then be saved over the newer ones.
  function reloadOnReturn() {
    window.addEventListener('pageshow', e => { if (e.persisted) location.reload(); });
  }

  window.Library = {
    readOnly, load, docOf, songOf, songOfSheet, versionsOf, keyOf, connectNew, addSongFor,
    belongingsOf, removeSong,
    lyricsOfSheet, originalLyrics, sheetOfLyrics, practiceLinks, sheetHref, lyricsHref,
    card, section, sections, renderSections, wireSearch, reloadOnReturn, NO_SONGS,
  };
})();
