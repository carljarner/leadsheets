/* The lyrics editor: an A4 page in two columns, written like a document.
 * Ported from the James Band intern app. Only a few things are possible on
 * purpose: plain lines, section headings ("Verse 1", "Chorus", ... typed,
 * not picked), a blue
 * or red highlight, and one column break (Cmd+Enter). The text is a native
 * contenteditable, so undo/redo and the usual keys just work: sections are
 * <h3>, lines <div>, highlights spans with a background colour, the column
 * break an <hr>.
 *
 * What's saved is never HTML but blocks (see lyrics.py):
 *   [{type: 'section' | 'line' | 'break', runs: [{text, hl: 'blue' | 'red' | null}]}]
 * read back from the page by serialize() and drawn by renderBlocks().
 *
 * The lyrics are the user's own, from static/user-store.js: the id is in the
 * URL's #fragment, #new is a new one, and ?song=<id> names the repertoire
 * song it's for. A viewer gets the admin's instead, as window.LYRICS_DOC,
 * and can only read them.
 *
 * A version of a lead sheet has lyrics of its own at #<the version's id>:
 * the original's, until something is changed. The first save then stores
 * them under that id (see Library.lyricsOfSheet). Versions are only made and
 * named on the lead sheet.
 */
(async function () {
  const { HL_COLORS, blockElement } = LyricsRender;
  const SAVE_DELAY = 800;
  const RETRY_DELAY = 5000;
  const BLOCK_TAGS = new Set(['HR', 'DIV', 'P', 'H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'LI', 'UL', 'OL', 'BLOCKQUOTE', 'PRE', 'TABLE', 'TR', 'SECTION', 'ARTICLE', 'HEADER', 'FOOTER']);
  const SECTION_RE = /^\s*\[(.+?)\]\s*$/;

  const store = window.leadsheetStore;

  // A link to other lyrics while these are open (the address edited by hand).
  addEventListener('hashchange', () => location.reload());
  Library.reloadOnReturn();

  const library = Library.readOnly ? { songs: [], lyrics: [], sheets: [], versions: [] } : await Library.load();
  const wantedId = decodeURIComponent(location.hash.slice(1));
  let doc = window.LYRICS_DOC;
  let stored = !!doc; // false until the first save
  let song = null; // the repertoire song they're for
  const version = library.versions.find(v => v.id === wantedId) || null;
  const versionName = version ? String(version.version_name || '').trim() : '';
  const original = version && Library.originalLyrics(library, version);
  if (version) {
    song = Library.songOfSheet(library, version);
    const found = Library.lyricsOfSheet(library, version);
    const whole = found && await store.get('lyrics', found.id).catch(() => null);
    // Not to be taken for lyrics nobody has written yet, or the first thing
    // typed would replace them.
    if (found && !whole) {
      document.getElementById('lyrics-missing').hidden = false;
      return;
    }
    stored = !!found && found.id === version.id;
    doc = Object.assign({ title: version.title, artist: version.artist, key: Keys.keyName(version.key) }, whole, { id: version.id });
  } else if (!doc && wantedId && wantedId !== 'new') {
    doc = await store.get('lyrics', wantedId).catch(() => null);
    stored = !!doc;
    if (!doc) {
      document.getElementById('lyrics-missing').hidden = false;
      return;
    }
  }
  if (!doc) {
    // The id is made up front, so a save sent while leaving can create it.
    // It starts like a new lead sheet does.
    doc = { id: store.newId('lyrics'), title: 'Title', artist: 'Artist' };
    const songId = new URLSearchParams(location.search).get('song');
    song = library.songs.find(s => s.id === songId) || null;
    if (song) Object.assign(doc, { title: song.title, artist: song.artist, key: Library.keyOf(library, song) });
  } else if (!version) {
    song = Library.songOf(library, 'lyrics', doc);
  }
  document.getElementById('lyrics-layout').hidden = false;

  const sheet = document.getElementById('lyrics-sheet');
  const body = document.getElementById('lyrics-body');
  const titleEl = document.getElementById('lyrics-title');
  const artistEl = document.getElementById('lyrics-artist');
  const keyLabel = document.getElementById('lyrics-key');
  const statusEl = document.getElementById('lyrics-status');
  const longNote = document.getElementById('lyrics-long-note');
  const pageBox = document.getElementById('lyrics-page-box');
  // Phones only view the lyrics (see "Phone viewer"); iPads and up edit.
  const viewerMQ = matchMedia('(max-width: 700px)');

  const keySelect = Keys.makeKeySelect(doc.key || '');
  keySelect.classList.add('lyrics-key-select');
  keySelect.options[0].textContent = '-';
  document.getElementById('lyrics-key-slot').appendChild(keySelect);

  /* ---------- Colours ---------- */

  // A CSS colour as 'blue', 'red' or null (none, white, grey, or a colour
  // that's neither -- e.g. a yellow highlight pasted from elsewhere).
  function classifyColor(css) {
    if (!css) return null;
    // The canvas turns any CSS colour into #rrggbb or rgba(); anything it
    // can't read leaves the black set first, which counts as no colour.
    const ctx = classifyColor.ctx || (classifyColor.ctx = document.createElement('canvas').getContext('2d'));
    ctx.fillStyle = '#000';
    ctx.fillStyle = css;
    let r, g, b, a = 1;
    const hex = ctx.fillStyle;
    let m;
    if ((m = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex))) {
      [r, g, b] = [m[1], m[2], m[3]].map(h => parseInt(h, 16));
    } else if ((m = /rgba?\(([^)]+)\)/.exec(hex))) {
      [r, g, b, a = 1] = m[1].split(',').map(Number);
    } else return null;
    if (a < 0.1) return null;
    const max = Math.max(r, g, b) / 255, min = Math.min(r, g, b) / 255;
    const light = (max + min) / 2;
    const sat = max === min ? 0 : (max - min) / (1 - Math.abs(2 * light - 1));
    if (sat < 0.15 || light > 0.97 || light < 0.1) return null;
    let hue;
    const R = r / 255, G = g / 255, B = b / 255, d = max - min;
    if (max === R) hue = 60 * (((G - B) / d) % 6);
    else if (max === G) hue = 60 * ((B - R) / d + 2);
    else hue = 60 * ((R - G) / d + 4);
    if (hue < 0) hue += 360;
    if (hue >= 150 && hue <= 290) return 'blue';
    if (hue <= 40 || hue >= 300) return 'red';
    return null;
  }

  // The highlight an element itself sets: 'blue', 'red', null for "none
  // here" (an explicit transparent/other background), undefined to inherit.
  function ownHighlight(el) {
    const bg = el.style && (el.style.backgroundColor || el.style.background);
    if (bg) return classifyColor(bg);
    if (el.tagName === 'MARK') return classifyColor(el.getAttribute('data-hl') || '') || 'blue';
    return undefined;
  }

  /* ---------- Blocks <-> page ---------- */

  // Reads the blocks out of a container (the editor, or pasted HTML),
  // with the first <hr> as the column break.
  function serialize(root) {
    const blocks = [];
    let cur = null;
    function start(type) {
      // A block that opened and got nothing yet (say, a <div> wrapping
      // other blocks) is taken over rather than left as a blank line.
      if (cur && !cur.closed && !cur.runs.length) { cur.type = type; return; }
      cur = { type, runs: [] };
      blocks.push(cur);
    }
    function addText(text, hl, type) {
      text = text.replace(/[\r\n\t]+/g, ' ').replace(/\u00a0/g, ' ');
      if (!text) return;
      if (!cur || cur.closed) start(type);
      const last = cur.runs[cur.runs.length - 1];
      if (last && last.hl === hl) last.text += text;
      else cur.runs.push({ text, hl });
    }
    function walk(node, hl, type) {
      for (const child of node.childNodes) {
        if (child.nodeType === Node.TEXT_NODE) {
          addText(child.data, hl, type);
          continue;
        }
        if (child.nodeType !== Node.ELEMENT_NODE) continue;
        const tag = child.tagName;
        if (tag === 'STYLE' || tag === 'SCRIPT' || tag === 'TITLE' || tag === 'META') continue;
        if (tag === 'HR') {
          if (!blocks.some(b => b.type === 'break')) {
            cur = { type: 'break', runs: [], closed: true };
            blocks.push(cur);
          }
          continue;
        }
        if (tag === 'BR') {
          // A <br> ends the line; one at the end of a block is only there to
          // keep an empty line open, which the block's own end does too.
          if (!cur || cur.closed) start(type);
          cur.closed = true;
          continue;
        }
        const own = ownHighlight(child);
        const childHl = own === undefined ? hl : own;
        if (BLOCK_TAGS.has(tag)) {
          const childType = /^H[1-6]$/.test(tag) ? 'section' : type;
          if (tag !== 'UL' && tag !== 'OL' && tag !== 'TABLE' && tag !== 'TR') start(childType);
          walk(child, childHl, childType);
          if (cur) cur.closed = true;
        } else {
          walk(child, childHl, type);
        }
      }
    }
    walk(root, null, 'line');
    const clean = blocks.map(b => ({ type: b.type, runs: b.runs }));
    while (clean.length && !clean[clean.length - 1].runs.some(r => r.text.trim())) clean.pop();
    return clean;
  }

  function renderBlocks(blocks) {
    body.textContent = '';
    for (const block of blocks) body.appendChild(blockElement(block));
    if (!body.firstChild) body.appendChild(blockElement({ type: 'line', runs: [] }));
  }

  // The same blocks as HTML, for execCommand('insertHTML') when pasting.
  function blocksHtml(blocks) {
    const holder = document.createElement('div');
    if (blocks.length === 1 && blocks[0].type === 'line') {
      // A single line goes into the current line rather than a new one.
      holder.append(...blockElement(blocks[0]).childNodes);
    } else {
      blocks.forEach(b => holder.appendChild(blockElement(b)));
    }
    return holder.innerHTML;
  }

  // Lines written as "[Chorus]" become sections, without the brackets.
  function bracketsToSections(blocks) {
    return blocks.map(block => {
      const text = block.runs.map(r => r.text).join('');
      const m = block.type === 'line' && SECTION_RE.exec(text);
      return m ? { type: 'section', runs: [{ text: m[1].trim(), hl: block.runs[0].hl }] } : block;
    });
  }

  /* ---------- Selection helpers ---------- */

  function selectionInBody() {
    const sel = getSelection();
    return sel.rangeCount && body.contains(sel.anchorNode) ? sel : null;
  }

  // The editor's top-level block holding the caret.
  function currentBlock() {
    const sel = selectionInBody();
    if (!sel) return null;
    let node = sel.anchorNode;
    while (node && node.parentNode !== body) node = node.parentNode;
    return node && node.nodeType === Node.ELEMENT_NODE ? node : null;
  }

  function caretToEnd(el) {
    const range = document.createRange();
    range.selectNodeContents(el);
    range.collapse(false);
    const sel = getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
  }

  function textNodesInSelection(range) {
    const nodes = [];
    const walker = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const n = walker.currentNode;
      if (n.data.trim() && range.intersectsNode(n)) nodes.push(n);
    }
    return nodes;
  }

  function highlightOf(node) {
    for (let el = node.parentElement; el && el !== body; el = el.parentElement) {
      const own = ownHighlight(el);
      if (own !== undefined) return own;
    }
    return null;
  }

  /* ---------- Column break ---------- */

  // Cmd+Enter / Ctrl+Enter: the right column starts at the caret's line
  // (a line split at the caret, like Enter). There's only one break, so it
  // moves here; pressed again where it already is, it goes away.
  function columnBreak() {
    const sel = selectionInBody();
    if (!sel) return;
    if (!sel.isCollapsed) sel.collapseToStart();
    let block = currentBlock();
    if (!block || block.tagName === 'HR') return;
    const before = document.createRange();
    before.setStart(block, 0);
    before.setEnd(sel.anchorNode, sel.anchorOffset);
    const atStart = !before.toString();
    const old = body.querySelector(':scope > hr');
    if (atStart && old && block.previousElementSibling === old) {
      old.remove();
      changed();
      return;
    }
    if (!atStart) {
      document.execCommand('insertParagraph');
      block = currentBlock();
      if (!block) return;
    }
    body.querySelectorAll('hr').forEach(hr => hr.remove());
    body.insertBefore(blockElement({ type: 'break', runs: [] }), block);
    changed();
  }

  /* ---------- Formatting ---------- */

  function setBlockType(type) {
    if (!selectionInBody()) body.focus();
    document.execCommand('formatBlock', false, type === 'section' ? '<h3>' : '<div>');
    changed();
  }

  // Blue or red on the selection; the same colour again (all of it already
  // that colour) or no colour removes it.
  function highlight(color) {
    const sel = selectionInBody();
    if (!sel || sel.isCollapsed) return;
    const nodes = textNodesInSelection(sel.getRangeAt(0));
    const already = color && nodes.length && nodes.every(n => highlightOf(n) === color);
    const value = !color || already ? 'transparent' : HL_COLORS[color];
    document.execCommand('styleWithCSS', false, true);
    if (!document.execCommand('hiliteColor', false, value)) document.execCommand('backColor', false, value);
    changed();
  }

  document.querySelectorAll('.lyrics-tool[data-block], .lyrics-tool[data-hl]').forEach(btn => {
    // Keep the text selection when a toolbar button is pressed.
    btn.addEventListener('mousedown', e => e.preventDefault());
    btn.addEventListener('click', () => {
      if (btn.dataset.block) setBlockType(btn.dataset.block);
      else highlight(btn.dataset.hl || null);
    });
  });

  const blockButtons = [...document.querySelectorAll('.lyrics-tool[data-block]')];
  function syncToolbar() {
    const block = currentBlock();
    const type = block && /^H[1-6]$/.test(block.tagName) ? 'section' : 'line';
    blockButtons.forEach(b => {
      const on = b.dataset.block === type;
      b.setAttribute('aria-pressed', String(on));
      b.classList.toggle('eb-btn--on', on);
    });
  }
  document.addEventListener('selectionchange', syncToolbar);

  body.addEventListener('keydown', e => {
    const mod = e.metaKey || e.ctrlKey;
    if (e.key === 'Enter' && mod && !e.altKey && !e.shiftKey) {
      e.preventDefault();
      columnBreak();
      return;
    }
    // Few features on purpose: no bold, italic or underline.
    if (mod && !e.altKey && ['b', 'i', 'u'].includes(e.key.toLowerCase())) {
      e.preventDefault();
      return;
    }
    // Like Google Docs: ⌘⌥1 / Ctrl+Alt+1 heading, ⌘⌥0 / Ctrl+Alt+0 text.
    if (mod && e.altKey && (e.code === 'Digit1' || e.code === 'Digit0')) {
      e.preventDefault();
      setBlockType(e.code === 'Digit1' ? 'section' : 'line');
      return;
    }
    // "[Chorus]" + Enter at the end of a line makes it a section.
    if (e.key === 'Enter' && !e.shiftKey && !mod) {
      const block = currentBlock();
      const sel = selectionInBody();
      if (!block || !sel || !sel.isCollapsed || /^H[1-6]$/.test(block.tagName)) return;
      const m = SECTION_RE.exec(block.textContent);
      if (!m) return;
      const after = document.createRange();
      after.setStart(sel.anchorNode, sel.anchorOffset);
      after.setEnd(block, block.childNodes.length);
      if (after.toString().trim()) return;
      e.preventDefault();
      block.textContent = m[1].trim();
      caretToEnd(block);
      document.execCommand('formatBlock', false, '<h3>');
      const heading = currentBlock();
      if (heading) caretToEnd(heading);
      document.execCommand('insertParagraph');
      // Some browsers carry the heading over to the new line.
      const next = currentBlock();
      if (next && /^H[1-6]$/.test(next.tagName)) document.execCommand('formatBlock', false, '<div>');
      changed();
    }
  });

  // Paste keeps only text, sections and highlights.
  body.addEventListener('paste', e => {
    const data = e.clipboardData;
    if (!data) return;
    e.preventDefault();
    const html = data.getData('text/html');
    let blocks;
    if (html) {
      const parsed = new DOMParser().parseFromString(html, 'text/html');
      // A pasted <hr> (a Google Doc page break, say) isn't a column break:
      // that's only ever made here, with Cmd+Enter.
      blocks = serialize(parsed.body).filter(b => b.type !== 'break');
    } else {
      blocks = data.getData('text/plain').split(/\r\n|\r|\n/).map(line => ({
        type: 'line', runs: line ? [{ text: line, hl: null }] : [],
      }));
      while (blocks.length && !blocks[blocks.length - 1].runs.length) blocks.pop();
    }
    if (!blocks.length) return;
    document.execCommand('insertHTML', false, blocksHtml(bracketsToSections(blocks)));
    flattenBlocks();
    changed();
  });

  // Keeps every line and section a direct child of the editor: pasting can
  // leave blocks nested in the line they went into, and loose text at the
  // top level gets a line of its own. The caret stays where it was.
  function flattenBlocks() {
    const sel = selectionInBody();
    const caret = sel && sel.isCollapsed ? [sel.anchorNode, sel.anchorOffset] : null;
    let moved = true;
    while (moved) {
      moved = false;
      let looseLine = null;
      for (const child of [...body.childNodes]) {
        const isBlock = child.nodeType === Node.ELEMENT_NODE && BLOCK_TAGS.has(child.tagName);
        if (!isBlock) {
          // Loose text or inline elements next to each other share a line.
          const joins = looseLine && child.previousSibling === looseLine;
          if (child.nodeType !== Node.ELEMENT_NODE && !child.data.trim() && !joins) continue;
          if (!joins) {
            looseLine = document.createElement('div');
            body.insertBefore(looseLine, child);
          }
          looseLine.appendChild(child);
          moved = true;
          continue;
        }
        if (![...child.children].some(c => BLOCK_TAGS.has(c.tagName))) continue;
        // A block holding blocks: lift them out, with any text between
        // them in lines of their own.
        const outerTag = /^H[1-6]$/.test(child.tagName) ? 'h3' : 'div';
        let pending = null;
        for (const node of [...child.childNodes]) {
          if (node.nodeType === Node.ELEMENT_NODE && BLOCK_TAGS.has(node.tagName)) {
            body.insertBefore(node, child);
            pending = null;
          } else if (node.nodeType === Node.ELEMENT_NODE || node.data.trim() || pending) {
            if (!pending) {
              pending = document.createElement(outerTag);
              body.insertBefore(pending, child);
            }
            pending.appendChild(node);
          }
        }
        child.remove();
        moved = true;
      }
    }
    if (caret && body.contains(caret[0])) {
      const range = document.createRange();
      range.setStart(caret[0], Math.min(caret[1], caret[0].length ?? caret[0].childNodes.length));
      range.collapse(true);
      getSelection().removeAllRanges();
      getSelection().addRange(range);
    }
  }

  // Text dropped in from elsewhere comes in as plain text.
  body.addEventListener('drop', e => {
    if (!e.dataTransfer || !e.dataTransfer.types.includes('text/html')) return;
    const text = e.dataTransfer.getData('text/plain');
    e.preventDefault();
    if (text) document.execCommand('insertText', false, text);
  });

  body.addEventListener('input', () => {
    // Deleting everything can leave the editor without a line to type in.
    if (!body.firstElementChild) {
      renderBlocks([]);
      caretToEnd(body.firstChild);
    }
    changed();
  });

  /* ---------- Title, artist, key ---------- */

  function fieldText(el) { return el.textContent.replace(/\s+/g, ' ').trim(); }

  function singleLineField(el, next) {
    el.addEventListener('keydown', e => {
      if (e.key !== 'Enter') return;
      e.preventDefault();
      next();
    });
    el.addEventListener('paste', e => {
      e.preventDefault();
      const text = (e.clipboardData.getData('text/plain') || '').replace(/\s+/g, ' ');
      document.execCommand('insertText', false, text);
    });
    el.addEventListener('input', () => {
      // An emptied field may keep a stray <br>; drop it so the placeholder shows.
      if (!el.textContent) el.textContent = '';
      changed();
    });
  }
  singleLineField(titleEl, () => artistEl.focus());
  singleLineField(artistEl, () => { body.focus(); caretToEnd(body.firstElementChild || body); });
  keySelect.addEventListener('change', () => { syncKeyLabel(); changed(); });

  function syncKeyLabel() { keyLabel.classList.toggle('is-empty', !keySelect.value); }

  function updateTitle() {
    document.title = `${fieldText(titleEl) || 'New lyrics'} · leadsheets.dk`;
  }

  /* ---------- One page or more ---------- */

  // One printed A4 page, or a longer page that says it'll run onto a
  // second printed one (see LyricsRender.fit).
  // On a phone the page is laid out at its A4 size and scaled down to the
  // screen's width, like a lead sheet (fit needs it unscaled).
  let layoutFrame = 0;
  function layoutPages() {
    sheet.style.transform = '';
    const long = LyricsRender.fit(sheet);
    longNote.hidden = !long || viewerMQ.matches;
    body.classList.toggle('is-empty', !body.textContent.trim() && body.querySelectorAll('div, h3').length <= 1);
    if (viewerMQ.matches) {
      const scale = pageBox.clientWidth / sheet.offsetWidth;
      sheet.style.transform = `scale(${scale})`;
      pageBox.style.height = `${sheet.offsetHeight * scale}px`;
    } else {
      pageBox.style.height = '';
    }
  }
  function queueLayout() {
    cancelAnimationFrame(layoutFrame);
    layoutFrame = requestAnimationFrame(layoutPages);
  }
  addEventListener('resize', queueLayout);
  addEventListener('beforeprint', layoutPages);
  if (document.fonts) document.fonts.ready.then(queueLayout);

  /* ---------- Saving ---------- */

  // The phone viewer's PDF, fetched for Share (see "Phone viewer").
  let pdfFile = null;

  function setStatus(text, error = false) {
    statusEl.textContent = text;
    statusEl.classList.toggle('save-status--error', error);
  }

  function changed() {
    pdfFile = null;
    updateTitle();
    queueLayout();
    saver.schedule();
  }

  function payload() {
    return {
      title: fieldText(titleEl),
      artist: fieldText(artistEl),
      key: keySelect.value,
      blocks: serialize(body),
    };
  }

  // What's on the page when it opens counts as saved (see Start), so nothing
  // is stored until something is typed. The first save also connects the
  // lyrics to the song they were made for.
  const saver = UI.autosave({
    snapshot: () => JSON.stringify(payload()),
    initial: null,
    blocked: () => !fieldText(titleEl) && 'Add a title to save',
    send: async (snapshot, opts) => {
      try {
        await store.save('lyrics', doc.id, JSON.parse(snapshot), opts);
        return { ok: true };
      } catch (err) {
        if (store.onServer) throw err;
        return { ok: false, status: 400, text: async () => "Couldn't save in this browser (storage full or blocked)." };
      }
    },
    saved: async () => {
      if (stored) return;
      stored = true;
      history.replaceState(null, '', `/lyrics/edit#${encodeURIComponent(doc.id)}`);
      deleteBtn.hidden = false;
      showVersions();
      try {
        // A version's go with the version, and the song has the original's.
        if (song && !version) await Library.connectNew('lyrics', doc, song);
      } catch (err) { UI.toast("Couldn't connect the song.", true); }
    },
    status: setStatus,
    readOnly: Library.readOnly,
    delay: SAVE_DELAY,
    retry: store.onServer ? RETRY_DELAY : 0,
  });

  /* ---------- Links and versions ---------- */

  const linksBox = document.getElementById('lyrics-links');
  const linksList = document.getElementById('lyrics-links-list');
  const versionsBox = document.getElementById('lyrics-versions');

  // The lead sheet's versions, or none for lyrics that aren't stored yet:
  // the versions have nothing to be the same as before that.
  function versionsOfThese() {
    if (!version && !stored) return [];
    const sheetOf = version
      ? library.sheets.find(s => Library.versionsOf(library, s).includes(version))
      : Library.sheetOfLyrics(library, doc, song);
    return sheetOf ? Library.versionsOf(library, sheetOf) : [];
  }
  const nameOf = v => String(v.version_name || '').trim() || 'Untitled version';

  // The YouTube and Spotify links of the lead sheet (a version's its own).
  async function showLinks() {
    const links = Library.readOnly ? window.LYRICS_LINKS
      : await Library.practiceLinks(version || (song && Library.docOf(library, 'sheet', song)));
    linksList.replaceChildren(...links.map(link => {
      const a = document.createElement('a');
      a.className = 'practice-link';
      a.href = link.url;
      a.target = '_blank';
      a.rel = 'noopener';
      a.textContent = link.label;
      return a;
    }));
    showVersions();
  }

  // Listed as beside the lead sheet: "Original" first, then the versions by
  // name, the one on the page highlighted.
  function showVersions() {
    const versions = versionsOfThese();
    const originalDoc = version ? original : doc;
    const entries = versions.map(v => [nameOf(v), v]);
    if (originalDoc) entries.unshift(['Original', originalDoc]);
    document.getElementById('lyrics-versions-list').replaceChildren(...entries.map(([name, target]) => {
      const a = document.createElement('a');
      a.className = 'practice-link';
      a.classList.toggle('practice-link--current', target.id === doc.id);
      a.href = Library.lyricsHref(target);
      a.textContent = name;
      // It may be the same as this one, so it has to be opened after the last
      // change here is stored.
      a.addEventListener('click', async e => {
        if (saver.isSaved() || e.metaKey || e.ctrlKey || e.shiftKey) return;
        e.preventDefault();
        await saver.settled();
        location.href = a.href;
      });
      return a;
    }));
    document.getElementById('lyrics-follows').hidden = !original || stored;
    versionsBox.hidden = !versions.length;
    if (versions.length && !linksList.firstChild) {
      const none = document.createElement('div');
      none.className = 'eb-hint';
      none.textContent = 'No links yet.';
      linksList.appendChild(none);
    }
    linksBox.hidden = !linksList.firstChild;
  }

  if (version && original) {
    const link = document.getElementById('lyrics-based-on-link');
    link.href = Library.lyricsHref(original);
    link.textContent = original.title;
    document.getElementById('lyrics-based-on').hidden = false;
  }

  /* ---------- Delete ---------- */
  // A version's lyrics can't be without any while the original has some, so
  // there it's a way back to those.

  const deleteBtn = document.getElementById('lyrics-delete');
  const deleteModal = document.getElementById('delete-modal');
  const deleteOk = document.getElementById('delete-ok');
  if (original) deleteBtn.textContent = deleteOk.textContent = 'Reset to original';

  // The versions that have lyrics of their own now. They go with the
  // original's, since there's no way to them without it.
  async function changedVersions() {
    if (version) return [];
    const ids = new Set((await store.list('lyrics')).map(d => d.id));
    return versionsOfThese().filter(v => ids.has(v.id));
  }

  deleteBtn.addEventListener('click', async () => {
    const title = fieldText(titleEl) || 'Untitled';
    let detail = '';
    if (original) {
      detail = 'What was changed in this version will be deleted.';
    } else {
      try {
        const names = (await changedVersions()).map(v => `"${nameOf(v)}"`);
        if (names.length) detail = `The lyrics of its version${names.length === 1 ? '' : 's'} ${names.join(', ')} will be deleted too.`;
      } catch (err) {
        UI.toast("Couldn't look up its versions. Try again.", true);
        return;
      }
    }
    document.getElementById('delete-text').textContent = original
      ? `Reset the lyrics of "${title}${versionName && ` (${versionName})`}"?`
      : `Delete the lyrics of "${title}"?`;
    document.getElementById('delete-detail').textContent = detail;
    document.getElementById('delete-detail').hidden = !detail;
    deleteModal.hidden = false;
    deleteOk.focus();
  });
  deleteOk.addEventListener('click', async () => {
    UI.closeModal(deleteModal);
    try {
      // A save on its way would bring them back.
      await saver.settled();
      for (const v of await changedVersions()) await store.remove('lyrics', v.id);
      await store.remove('lyrics', doc.id);
      if (original) location.reload();
      else location.replace('/lyrics');
    } catch (err) {
      UI.toast("Couldn't delete the lyrics.", true);
    }
  });

  /* ---------- Print ---------- */

  document.getElementById('lyrics-print').addEventListener('click', () => {
    layoutPages();
    print();
  });

  /* ---------- Phone viewer ---------- */
  // Below 700px the lyrics can't be edited, as on a lead sheet's phone
  // viewer: the song's title with a PDF button on top, the page scaled to
  // the screen, and a Share button under it (where the browser can share
  // files). The PDF is drawn on the server from what's on the page, since
  // a visitor's lyrics are only in their browser.

  const viewerPdfBtn = document.getElementById('viewer-pdf-btn');
  const viewerShareBtn = document.getElementById('viewer-share-btn');
  const canShareFiles = (() => {
    try {
      return !!(navigator.canShare && navigator.canShare({ files: [new File([''], 'x.pdf', { type: 'application/pdf' })] }));
    } catch (err) { return false; }
  })();

  // A viewer's page (Library.readOnly) is locked the same way at any
  // width, but keeps the computer layout above the phone breakpoint.
  function applyViewerMode() {
    const on = viewerMQ.matches;
    const locked = on || Library.readOnly;
    document.body.classList.toggle('lyrics-viewer', on);
    titleEl.contentEditable = locked ? 'false' : 'plaintext-only';
    artistEl.contentEditable = locked ? 'false' : 'plaintext-only';
    body.contentEditable = locked ? 'false' : 'true';
    keySelect.disabled = locked;
    if (locked) {
      if (selectionInBody() || document.activeElement === titleEl || document.activeElement === artistEl) {
        document.activeElement.blur();
      }
    }
    if (on) {
      document.getElementById('viewer-version').textContent = versionName;
      document.getElementById('viewer-title').textContent = fieldText(titleEl) || 'Untitled';
      document.getElementById('viewer-artist').textContent = fieldText(artistEl);
    }
    // Lyrics not saved yet have no PDF. (A version's may be the original's.)
    const written = stored || !!original;
    viewerPdfBtn.disabled = !written;
    document.getElementById('viewer-share').hidden = !canShareFiles || !written;
    queueLayout();
  }
  viewerMQ.addEventListener('change', applyViewerMode);

  // The tab is opened by the tap itself, or the browser would block it, and
  // gets the PDF when it's ready.
  viewerPdfBtn.addEventListener('click', async () => {
    const tab = window.open('', '_blank');
    try {
      const url = URL.createObjectURL(await getPdfFile());
      if (tab) tab.location.replace(url);
      else location.href = url;
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (err) {
      if (tab) tab.close();
      UI.toast("Couldn't make the PDF.", true);
    }
  });

  async function getPdfFile() {
    if (pdfFile) return pdfFile;
    const resp = await fetch('/lyrics/pdf', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(Object.assign(payload(), { version_name: versionName })),
    });
    if (!resp.ok) throw new Error("Couldn't make the PDF.");
    const name = (fieldText(titleEl) || 'Lyrics').replace(/[\\/:*?"<>|]+/g, '').trim() || 'Lyrics';
    pdfFile = new File([await resp.blob()], `${name}.pdf`, { type: 'application/pdf' });
    return pdfFile;
  }

  async function sharePdf(file) {
    try {
      await navigator.share({ files: [file], title: fieldText(titleEl) || 'Lyrics' });
    } catch (err) {
      // Fetching the PDF took longer than the browser lets a tap count as
      // "the user asked to share". It's ready now, so the next tap shares
      // straight away. (AbortError is just the share sheet being dismissed.)
      if (err.name === 'NotAllowedError') viewerShareBtn.textContent = 'Tap to share';
    }
  }

  viewerShareBtn.addEventListener('click', async () => {
    if (pdfFile) { viewerShareBtn.textContent = 'Share'; sharePdf(pdfFile); return; }
    if (viewerShareBtn.disabled) return;
    viewerShareBtn.disabled = true;
    viewerShareBtn.textContent = 'Preparing…';
    try {
      const file = await getPdfFile();
      viewerShareBtn.textContent = 'Share';
      await sharePdf(file);
    } catch (err) {
      viewerShareBtn.textContent = 'Share';
      UI.toast("Couldn't make the PDF.", true);
    } finally {
      viewerShareBtn.disabled = false;
    }
  });

  /* ---------- Start ---------- */

  document.execCommand('defaultParagraphSeparator', false, 'div');
  titleEl.textContent = doc.title || '';
  artistEl.textContent = doc.artist || '';
  const versionEl = document.getElementById('lyrics-version');
  versionEl.textContent = versionName;
  versionEl.hidden = !versionName;
  syncKeyLabel();
  renderBlocks(doc.blocks || []);
  deleteBtn.hidden = !stored || Library.readOnly;
  showLinks();
  updateTitle();
  applyViewerMode();
  layoutPages();
  saver.markSaved(JSON.stringify(payload()));
  // New lyrics of no song: the first thing typed replaces "Title".
  if (!stored && !song && !viewerMQ.matches) {
    titleEl.focus();
    getSelection().selectAllChildren(titleEl);
  }
})();
