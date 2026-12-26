/* The admin's Share link button on a setlist's page: the setlist's link for
 * the band (/me/setlists/<id>/share), made the first time. Turn off asks
 * first: the band's link stops working, and Create link then makes a new one.
 */
window.wireShareLink = function (button, setlistId) {
  const url = `/me/setlists/${encodeURIComponent(setlistId)}/share`;
  const modal = document.getElementById('share-modal');
  const input = document.getElementById('share-url');
  const status = document.getElementById('share-status');
  const linkRow = document.getElementById('share-link');
  const copyBtn = document.getElementById('share-copy');
  const createBtn = document.getElementById('share-create');
  const offBtn = document.getElementById('share-off');
  const actions = document.getElementById('share-actions');
  const confirm = document.getElementById('share-confirm');
  const confirmOk = document.getElementById('share-confirm-ok');
  let link = null;

  function show(text, error) {
    status.textContent = text || '';
    status.hidden = !text;
    status.classList.toggle('share-box__status--error', !!error);
  }
  function render() {
    linkRow.hidden = offBtn.hidden = !link;
    createBtn.hidden = !!link;
    input.value = link || '';
  }
  async function call(method) {
    const resp = await fetch(url, { method });
    if (!resp.ok) throw new Error((await resp.text()) || `Server error ${resp.status}`);
    const path = method === 'DELETE' ? null : (await resp.json()).path;
    return path && location.origin + path;
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      show('Copied. Send it to the band.');
      input.select();
    } catch (err) {
      input.select();
      show('Copy the link above.');
    }
  }
  async function run(fn) {
    const buttons = [copyBtn, createBtn, offBtn, confirmOk];
    buttons.forEach(b => { b.disabled = true; });
    try { await fn(); } catch (err) { show(`Couldn't change the link: ${err.message}`, true); }
    buttons.forEach(b => { b.disabled = false; });
  }

  button.addEventListener('click', () => run(async () => {
    show('');
    modal.hidden = false;
    link = await call('GET');
    render();
  }));
  copyBtn.addEventListener('click', copy);
  createBtn.addEventListener('click', () => run(async () => {
    link = await call('POST');
    render();
    await copy();
  }));

  function askConfirm(asking) {
    confirm.hidden = !asking;
    actions.hidden = asking;
  }
  const closeConfirm = () => askConfirm(false);
  offBtn.addEventListener('click', () => { show(''); askConfirm(true); });
  document.getElementById('share-confirm-cancel').addEventListener('click', closeConfirm);
  confirmOk.addEventListener('click', () => run(async () => {
    closeConfirm();
    await call('DELETE');
    link = null;
    render();
    show('The link is turned off.');
  }));

  const close = () => { closeConfirm(); modal.hidden = true; };
  document.getElementById('share-close').addEventListener('click', close);
  modal.addEventListener('click', e => { if (e.target === modal) close(); });
  // Esc closes the question first, then the dialog.
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    if (!confirm.hidden) closeConfirm();
    else if (!modal.hidden) close();
  });
};
