/* The account page (account.html), and the question after logging in
 * (move.html): moving what this browser holds from before to the account, or
 * deleting it (_move.html).
 */
(function () {
  const store = window.leadsheetStore;

  /* ---------- Moving ---------- */
  const NAMES = {
    repertoire: ['song', 'songs'],
    sheets: ['lead sheet', 'lead sheets'],
    lyrics: ['set of lyrics', 'sets of lyrics'],
    setlists: ['setlist', 'setlists'],
  };
  // "12 songs, 3 lead sheets and 1 setlist"
  function amounts(counts) {
    const parts = Object.keys(NAMES).filter(kind => counts[kind])
      .map(kind => `${counts[kind]} ${NAMES[kind][counts[kind] === 1 ? 0 : 1]}`);
    return parts.length > 1 ? `${parts.slice(0, -1).join(', ')} and ${parts[parts.length - 1]}` : parts.join('');
  }

  const box = document.getElementById('move-box');
  const moveBtn = document.getElementById('move-ok');
  const later = document.getElementById('move-later');
  const forgetBtn = document.getElementById('move-delete');
  const status = document.getElementById('move-status');
  function say(text, isError) {
    status.textContent = text;
    status.hidden = !text;
    status.classList.toggle('error', !!isError);
    status.classList.toggle('muted', !isError);
  }

  (async function () {
    const what = amounts(await store.inBrowser());
    if (!what) return;
    document.getElementById('move-what').textContent = what;
    box.hidden = false;
  })();

  let moving = false;
  moveBtn.addEventListener('click', async () => {
    moving = true;
    moveBtn.disabled = true;
    if (later) later.hidden = true;
    if (forgetBtn) forgetBtn.disabled = true;
    say('Moving…');
    try {
      const { left } = await store.moveFromBrowser((done, all) => say(`Moving ${done} of ${all}…`));
      moving = false;
      if (!left) {
        window.UI.toastNext('Everything is in your account now.');
        location.replace('/sheets');
        return;
      }
      say(`${left} of them couldn't be moved, and ${left === 1 ? 'is' : 'are'} still in this browser. The rest is in your account.`, true);
    } catch (err) {
      moving = false;
      // 403 and 409: logged out, or someone else is logged in by now.
      say([403, 409].includes(err.status) ? err.message : "Couldn't move all of it. Nothing is lost. Try again.", true);
    }
    moveBtn.disabled = false;
    if (later) later.hidden = false;
    if (forgetBtn) forgetBtn.disabled = false;
  });
  addEventListener('beforeunload', e => {
    if (moving) { e.preventDefault(); e.returnValue = ''; }
  });

  /* ---------- Deleting them instead ---------- */
  if (forgetBtn) {
    const modal = document.getElementById('move-delete-modal');
    const forgetOk = document.getElementById('move-delete-ok');
    forgetBtn.addEventListener('click', async () => {
      // Counted again: some may have been moved since the page was opened.
      const what = amounts(await store.inBrowser());
      if (!what) { box.hidden = true; return; }
      document.getElementById('move-delete-text').textContent = `Delete ${what} from this browser?`;
      modal.hidden = false;
      forgetOk.focus();
    });
    forgetOk.addEventListener('click', async () => {
      window.UI.closeModal(modal);
      try {
        await store.deleteFromBrowser();
        box.hidden = true;
        window.UI.toast('Deleted from this browser.');
      } catch (err) {
        window.UI.toast("Couldn't delete all of it. Try again.", true);
      }
    });
  }

  /* ---------- Deleting the account ---------- */
  const deleteBtn = document.getElementById('account-delete');
  if (deleteBtn) {
    deleteBtn.addEventListener('click', () => {
      document.getElementById('delete-modal').hidden = false;
      document.getElementById('delete-ok').focus();
    });
  }
})();
