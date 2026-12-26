/* Song keys, the same helpers and fixed spellings as chords.py: a song's
 * key is one of 24, a lead sheet's is free text that readKey() makes sense
 * of. MatRevy's band page has copies of the lists (BAND_MAJOR_KEYS); keep
 * them in sync.
 */
(function () {
  // One spelling per pitch class (C = 0).
  const MAJOR_KEYS = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B'];
  const MINOR_KEYS = ['Cm', 'C#m', 'Dm', 'Ebm', 'Em', 'Fm', 'F#m', 'Gm', 'G#m', 'Am', 'Bbm', 'Bm'];
  const KEYS = MAJOR_KEYS.concat(MINOR_KEYS);
  const LETTER_PC = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11, H: 11 };
  const FLAT_MAJOR_ROOTS = [1, 3, 5, 8, 10]; // Db Eb F Ab Bb

  // { pc, minor } of a sheet's free-text key ("F# minor", "Hm"), or null.
  // Mirrors chords.read_key.
  function readKey(text) {
    const m = /^\s*([A-Ha-h])([#b♯♭]?)\s*(m(?!aj)|min|-)?/i.exec(String(text || '').split('/')[0]);
    if (!m) return null;
    const acc = { '#': 1, '♯': 1, b: -1, '♭': -1 }[m[2]] || 0;
    return { pc: (LETTER_PC[m[1].toUpperCase()] + acc + 12) % 12, minor: !!m[3] };
  }
  function keyList(minor) { return minor ? MINOR_KEYS : MAJOR_KEYS; }
  // A free-text key in its fixed spelling ("Gb" is "F#"), or ''.
  function keyName(text) {
    const k = readKey(text);
    return k ? keyList(k.minor)[k.pc] : '';
  }
  // Which spelling a key is written in, by its relative major (Ebm counts
  // as flat although its major is Gb) -- like the editor's semitonePrefersFlats.
  function prefersFlats(pc, minor) {
    const major = minor ? (pc + 3) % 12 : pc;
    return FLAT_MAJOR_ROOTS.includes(major) || (minor && major === 6);
  }
  function shorterWay(diff) {
    const up = ((diff % 12) + 12) % 12;
    return up > 6 ? up - 12 : up;
  }
  // How far to move a sheet from its own key to `key`: the shorter way round (-5..+6).
  function semitonesTo(sheetKey, key) {
    return shorterWay(keyList(sheetKey.minor).indexOf(key) - sheetKey.pc);
  }
  // How far apart two free-text keys are, compared by their relative major
  // (Fm and Ab count as the same); 0 when either can't be read.
  function semitonesBetween(from, to) {
    const a = readKey(from), b = readKey(to);
    if (!a || !b) return 0;
    const major = k => (k.minor ? k.pc + 3 : k.pc);
    return shorterWay(major(b) - major(a));
  }

  function makeKeySelect(value) {
    const select = document.createElement('select');
    select.className = 'key-select';
    select.appendChild(new Option('', ''));
    [['Major', MAJOR_KEYS], ['Minor', MINOR_KEYS]].forEach(([label, keys]) => {
      const group = document.createElement('optgroup');
      group.label = label;
      keys.forEach(k => group.appendChild(new Option(k, k)));
      select.appendChild(group);
    });
    select.value = KEYS.includes(value) ? value : '';
    return select;
  }

  window.Keys = {
    KEYS, MAJOR_KEYS, MINOR_KEYS,
    readKey, keyList, keyName, prefersFlats, semitonesTo, semitonesBetween, makeKeySelect,
  };
})();
