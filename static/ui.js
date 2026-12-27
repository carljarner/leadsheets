/* Shared page bits, for the pages that load it: all but those with just the
 * lead sheet editor, which has its own.
 *
 * Modals: every .modal-overlay closes on its × (.modal-close), on Escape
 * (the topmost open one) and on a click outside its box. Delete
 * confirmations have a Cancel button (.modal-cancel) instead of the ×. A
 * page that needs to know listens for 'modal:closed' on the overlay; one
 * that must stay open for now cancels 'modal:close'. An overlay
 * with data-manual-close handles all of this itself.
 *
 * UI.toast(message, isError): the message at the bottom of the screen.
 * UI.toastNext(message): the same on the page that loads next.
 * UI.autosave({...}): a page's save queue (see autosave below).
 * UI.download(file): hands the browser a file to save.
 */
(function () {
  function closeModal(modal) {
    if (!modal || modal.hidden) return false;
    if (!modal.dispatchEvent(new Event('modal:close', { cancelable: true }))) return false;
    modal.hidden = true;
    modal.dispatchEvent(new Event('modal:closed'));
    return true;
  }

  const managed = el => el && el.classList.contains('modal-overlay') && !('manualClose' in el.dataset);

  // A click outside the box counts only when it also started there, so
  // selecting text in a field and letting go outside doesn't close it.
  let downOnOverlay = null;
  document.addEventListener('pointerdown', e => {
    downOnOverlay = managed(e.target) ? e.target : null;
  });
  document.addEventListener('click', e => {
    const close = e.target.closest('.modal-close, .modal-cancel');
    if (close) {
      const modal = close.closest('.modal-overlay');
      if (managed(modal)) closeModal(modal);
      return;
    }
    if (managed(e.target) && e.target === downOnOverlay) closeModal(e.target);
  });
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    const open = [...document.querySelectorAll('.modal-overlay')].filter(m => !m.hidden && managed(m));
    if (!open.length) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    closeModal(open[open.length - 1]);
  });

  let toastEl = null;
  let toastTimer = null;
  function toast(message, isError) {
    if (!toastEl) {
      toastEl = document.createElement('div');
      toastEl.className = 'toast';
      toastEl.setAttribute('role', 'status');
      toastEl.hidden = true;
      document.body.appendChild(toastEl);
    }
    clearTimeout(toastTimer);
    toastEl.textContent = message;
    toastEl.classList.toggle('toast--error', !!isError);
    toastEl.hidden = false;
    requestAnimationFrame(() => toastEl.classList.add('toast--visible'));
    toastTimer = setTimeout(() => {
      toastEl.classList.remove('toast--visible');
      toastTimer = setTimeout(() => { toastEl.hidden = true; }, 200);
    }, Math.max(isError ? 4000 : 2500, message.length * 60)); // time to read a long one
  }

  const NEXT_KEY = 'leadsheets:toast';
  function toastNext(message) {
    try { sessionStorage.setItem(NEXT_KEY, message); } catch (e) { /* not shown, then */ }
  }
  try {
    const waiting = sessionStorage.getItem(NEXT_KEY);
    sessionStorage.removeItem(NEXT_KEY);
    if (waiting) toast(waiting);
  } catch (e) { /* storage blocked */ }

  /* Autosave: what a page shows is saved by itself, a moment after typing
   * stops (or at once with save()). Saves go one at a time: a change made
   * while one is on its way queues exactly one more, so a new record is
   * created only once and the server ends up with the latest version.
   * Leaving the page sends a waiting change with keepalive, and warns
   * while a save is still on its way.
   *
   *   snapshot()      what would be saved now, as a string
   *   send(body, opts) the fetch that saves it; opts carries keepalive
   *   saved(resp, body) after a save went through (optional)
   *   blocked()       why it can't save yet, shown as the status (optional)
   *   canLeaveSave()  whether a keepalive save on leaving is possible,
   *                   e.g. not before the record exists (optional)
   *   status(text, isError)
   *   initial         the snapshot already on the server (default: the
   *                   current one; null when nothing is saved yet)
   *   delay, retry    ms; with retry, failures other than a refusal (400)
   *                   are tried again after that long
   */
  function autosave(opts) {
    const { snapshot, send, status, delay = 600, retry = 0 } = opts;
    let last = 'initial' in opts ? opts.initial : snapshot();
    let timer = null;
    let inFlight = null;
    let again = false;
    let failed = false;

    function schedule() {
      clearTimeout(timer);
      timer = setTimeout(save, delay);
    }

    function save(keepalive = false) {
      clearTimeout(timer);
      timer = null;
      if (inFlight) { again = true; return inFlight; }
      const why = opts.blocked && opts.blocked();
      if (why) { status(why, false); return Promise.resolve(); }
      const body = snapshot();
      if (body === last) return Promise.resolve();
      status('Saving…', false);
      inFlight = (async () => {
        try {
          const resp = await send(body, { keepalive });
          if (!resp.ok) {
            const text = await resp.text();
            fail(text || "Couldn't save.", resp.status === 400);
            return;
          }
          last = body;
          failed = false;
          if (opts.saved) await opts.saved(resp, body);
          status(snapshot() === body ? 'Saved' : '', false);
        } catch (err) {
          fail("Couldn't save.", false);
        }
      })().finally(() => {
        inFlight = null;
        if (again) { again = false; save(); }
      });
      return inFlight;
    }

    function fail(message, refused) {
      failed = !refused;
      if (retry && !refused) {
        status("Couldn't save. Trying again…", true);
        timer = setTimeout(save, retry);
      } else {
        status(message, true);
      }
    }

    // Resolves once every queued change has reached the server.
    async function settled() {
      await save();
      while (inFlight) await inFlight;
    }

    function saveOnLeave() {
      if (!timer || (opts.canLeaveSave && !opts.canLeaveSave())) return;
      save(true);
    }
    addEventListener('pagehide', saveOnLeave);
    // Back from logging in again in another tab, or online again.
    addEventListener('focus', () => { if (failed) save(); });
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'hidden') saveOnLeave();
    });
    addEventListener('beforeunload', e => {
      const waiting = timer && opts.canLeaveSave && !opts.canLeaveSave();
      if (inFlight || waiting) { e.preventDefault(); e.returnValue = ''; }
    });

    return {
      schedule,
      save: () => save(),
      settled,
      isSaved: () => !timer && !inFlight && snapshot() === last,
      // What's on the server now, when the page knows better than `initial`.
      markSaved(body) { last = body; },
      // Drops a waiting change, e.g. when its record was just deleted.
      cancel() { clearTimeout(timer); timer = null; },
    };
  }

  // Hands the browser a File (or Blob with a name) to save.
  function download(file, name = file.name) {
    const url = URL.createObjectURL(file);
    const a = document.createElement('a');
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }

  window.UI = { closeModal, toast, toastNext, autosave, download };
})();
