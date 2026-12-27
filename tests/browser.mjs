// The pages in a browser: from songs in the browser to an account with them,
// a second device, what happens to a tab when somebody logs out, and deleting.
// Starts the app itself, with a stand-in for Scaleway. SHOTS=<folder> saves
// pictures of the pages.
import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import http from 'node:http';
import net from 'node:net';
import fs from 'node:fs';

const pw = createRequire(import.meta.url)(process.env.PLAYWRIGHT || '/Users/carljarner/.npm/_npx/361ceb562f3b3235/node_modules/playwright');
const { REPO, TMP, SHOTS } = process.env;

let good = 0, bad = 0;
const ok = (is, what) => { if (is) good++; else { bad++; console.log(`FAIL ${what}`); } };

const mails = [];
const scaleway = http.createServer((req, res) => {
  let body = ''; req.on('data', d => { body += d; }); req.on('end', () => { mails.push(JSON.parse(body)); res.end('{}'); });
});
await new Promise(r => scaleway.listen(0, '127.0.0.1', r));
const last = to => mails.filter(m => m.to[0].email === to).pop();
const codeFor = to => /\b(\d{6})\b/.exec(last(to).text)[1];
const linkFor = to => /\/login\/link\/\S+/.exec(last(to).text)[0];

const port = await new Promise(r => { const s = net.createServer().listen(0, '127.0.0.1', () => { const { port: p } = s.address(); s.close(() => r(p)); }); });
const B = `http://127.0.0.1:${port}`;
const app = spawn(`${REPO}/.venv/bin/uvicorn`, ['app:app', '--port', port, '--no-access-log'], {
  cwd: REPO, stdio: ['ignore', fs.openSync(`${TMP}/app.log`, 'w'), fs.openSync(`${TMP}/app.err`, 'w')],
  env: { ...process.env, ADMIN_PASSWORD: 'a', SESSION_SECRET: 's', API_TOKEN: 't', DATA_DIR: `${TMP}/data`, DATA_KEY: '5a'.repeat(32),
    SIGNUPS: 'open', SITE_URL: B, MAIL_API_URL: `http://127.0.0.1:${scaleway.address().port}/`, MAIL_API_KEY: 'k', MAIL_PROJECT_ID: 'p' },
});
for (let i = 0; i < 100; i++) { if (await fetch(`${B}/login`).then(() => true, () => false)) break; await new Promise(r => setTimeout(r, 100)); }

const chromium = await pw.chromium.launch();
const errors = [];
async function device(options = { viewport: { width: 1400, height: 900 } }) {
  const ctx = await chromium.newContext({ reducedMotion: 'reduce', ...options });
  ctx.setDefaultTimeout(8000);
  ctx.on('page', p => {
    p.on('pageerror', e => errors.push(`${p.url()} ${e.message}`));
    p.on('console', m => { if (m.type() === 'error' && !/status of (400|403|404|409)/.test(m.text())) errors.push(`${p.url()} ${m.text()}`); });
  });
  return { ctx, page: await ctx.newPage() };
}
const idle = p => p.waitForLoadState('networkidle');
const shot = async (p, name) => { if (SHOTS) await p.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true }); };
const send = (p, text) => Promise.all([p.waitForNavigation(), p.click(`main button[type=submit]:has-text("${text}")`)]);
const titles = (p, kind) => p.evaluate(async k => (await leadsheetStore.list(k)).map(d => d.title || d.name).sort().join(), kind);
// Logs in, or signs up when there's a username.
async function enter(p, email, username) {
  await askFor(p, email);
  await p.fill('input[name=code]', codeFor(email)); await send(p, 'Log in');
  if (username) { await p.fill('input[name=username]', username); await send(p, 'Make account'); }
  await p.waitForURL(`${B}/sheets`); await idle(p);
}
const LIBRARY = [
  ['repertoire', 'song-one', { title: 'First song', artist: 'A', key: 'C' }],
  ['repertoire', 'song-two', { title: 'Second song', artist: 'B', key: 'D' }],
  ['sheets', 'draft-one', { title: 'First song', artist: 'A', key: 'C', elements: [] }],
  ['sheets', 'draft-two', { title: 'First song', artist: 'A', key: 'C', elements: [], version_name: 'Short', based_on: { id: 'draft-one', title: 'First song', source: 'local' } }],
  ['lyrics', 'lyrics-one', { title: 'First song', artist: 'A', key: 'C', blocks: [{ type: 'line', runs: [{ text: 'La la la', hl: null }] }] }],
  ['setlists', 'setlist-one', { name: 'Wedding', date: '2030-05-01', notes: '', rows: [{ type: 'song', id: 'draft-one', key: 'E', source: 'local' }] }],
];
const fill = p => p.evaluate(async all => { for (const [kind, id, doc] of all) await leadsheetStore.save(kind, id, doc); }, LIBRARY);
async function askFor(p, email) { await p.goto(`${B}/login`); await p.fill('input[name=email]', email); await send(p, 'Send'); }

// Signing up, and moving what the browser holds.
async function moving() {
  const { page } = await device();
  await page.goto(`${B}/sheets`); await idle(page);
  await fill(page);
  await page.evaluate(async () => { for (let i = 0; i < 40; i++) await leadsheetStore.save('repertoire', `song-n${i}`, { title: `Song ${i}`, artist: '', key: '' }); });
  await page.goto(`${B}/repertoire`); await idle(page); await shot(page, 'visitor');
  ok(await page.isVisible('text=make an account'), 'the Backup box suggests an account');
  await page.click('.topbar >> text=Log in'); await shot(page, 'login');
  await page.fill('input[name=email]', 'nope'); await send(page, 'Send');
  ok(await page.isVisible('.error') && await page.inputValue('input[name=email]') === 'nope', 'a bad address is said on the page, and stays in the field');
  await page.fill('input[name=email]', 'Anna@example.com'); await send(page, 'Send'); await shot(page, 'code');
  await page.fill('input[name=code]', '12'); await send(page, 'Log in'); await shot(page, 'code-wrong');
  await page.fill('input[name=code]', codeFor('anna@example.com')); await send(page, 'Log in'); await shot(page, 'welcome');
  await page.fill('input[name=username]', 'Anna'); await send(page, 'Make account');
  await page.waitForSelector('#move-box:not([hidden])'); await shot(page, 'move');
  ok(await page.textContent('#move-what') === '42 songs, 2 lead sheets, 1 set of lyrics and 1 setlist', `it says what the browser has (${await page.textContent('#move-what')})`);

  // Not now leaves it all, and the account page offers it again.
  await page.click('#move-later'); await idle(page);
  ok(await titles(page, 'repertoire') === '' && await page.evaluate(() => !!localStorage.getItem('leadsheets:song:song-one')), 'Not now moves nothing');
  await page.goto(`${B}/account`); await page.waitForSelector('#move-box:not([hidden])'); await shot(page, 'account');
  // One that changes in another tab meanwhile stays; one the server can't have too.
  await page.evaluate(() => {
    const put = doc => { localStorage.setItem(`leadsheets:lyric:${doc.id}`, JSON.stringify(doc)); localStorage.setItem('leadsheets:lyrics', JSON.stringify([doc].concat(JSON.parse(localStorage.getItem('leadsheets:lyrics'))))); };
    put({ id: 'Not A Slug', title: 'Odd', artist: '', key: '', updated_at: '2026-01-01T00:00:00.000Z' });
  });
  const order = [];
  page.on('request', r => { if (r.method() === 'PUT') order.push(r.url().split('/me/')[1].split('?')[0]); });
  await page.click('#move-ok'); await page.waitForSelector('#move-status.error, .toast--visible');
  const kinds = order.map(o => o.split('/')[0]).filter((k, i, all) => k !== all[i - 1]).join();
  ok(order[0] === 'sheets/draft-one' && order[1] === 'sheets/draft-two' && kinds === 'sheets,lyrics,repertoire,setlists', `what others point at is moved first (${kinds})`);
  const said = await page.textContent('#move-status').catch(() => '');
  ok(/still in this browser/.test(said), `what can't be moved is said, and the rest is moved (${said})`);
  ok(await page.evaluate(() => Object.keys(localStorage).filter(k => /^leadsheets:(song|draft|setlist|lyric):/.test(k)).join()) === 'leadsheets:lyric:Not A Slug', 'only that is still in the browser');
  await page.evaluate(() => { localStorage.removeItem('leadsheets:lyric:Not A Slug'); localStorage.setItem('leadsheets:lyrics', '[]'); });
  await page.goto(`${B}/account/move`); await page.waitForURL(`${B}/sheets`); await idle(page);
  ok(true, 'with nothing in the browser the question is skipped');
  ok(await titles(page, 'sheets') === 'First song,First song' && await titles(page, 'setlists') === 'Wedding' && (await titles(page, 'repertoire')).split(',').length === 42, 'all of it is in the account');
  ok(await page.evaluate(async () => (await leadsheetStore.get('sheets', 'draft-two')).based_on.id === 'draft-one' && (await leadsheetStore.get('lyrics', 'lyrics-one')).blocks[0].runs[0].text === 'La la la'), 'whole, with versions and lyrics');
  await page.goto(`${B}/sheets`); await idle(page); await shot(page, 'member-sheets');
  ok(!await page.locator('#backup-export').count(), 'members have no Backup box on the pages');
  ok((await page.textContent('.topbar__account')).trim() === 'Anna', 'only their name is in the corner');
  await page.goto(`${B}/account`);
  ok((await page.textContent('.topbar__account')).trim() === 'Anna' && await page.isVisible('.account-head >> text=Log out'), 'also on the account page, which has Log out itself');
}

// Deleting what the browser holds instead of moving it.
async function forgetting() {
  const { page } = await device();
  await page.goto(`${B}/sheets`); await idle(page); await fill(page);
  await askFor(page, 'finn@example.com');
  await page.fill('input[name=code]', codeFor('finn@example.com')); await send(page, 'Log in');
  await page.fill('input[name=username]', 'Finn'); await send(page, 'Make account');
  await page.waitForSelector('#move-box:not([hidden])');
  const box = id => page.locator(id).boundingBox();
  const [move, later] = [await box('#move-ok'), await box('#move-later')];
  ok(move.width === later.width && move.height === later.height, `Move and Not now are the same size (${move.width}x${move.height}, ${later.width}x${later.height})`);
  ok(!await page.locator('#move-delete').count(), 'the question after logging in has no Delete');
  await page.click('#move-later'); await idle(page);
  // One with the same id in the account, which must stay.
  await page.evaluate(() => leadsheetStore.save('repertoire', 'song-one', { title: 'In the account', artist: '', key: '' }));
  await page.goto(`${B}/account`); await page.waitForSelector('#move-box:not([hidden])'); await shot(page, 'account-delete-or-move');
  const [left, right, all] = [await box('#move-delete'), await box('#move-ok'), await box('#move-box')];
  ok(left.width === right.width && left.y === right.y && left.x - all.x < 40 && all.x + all.width - right.x - right.width < 40, 'Delete is in the left corner and Move in the right, the same width');
  const held = () => page.evaluate(() => Object.keys(localStorage).filter(k => /^leadsheets:(song|draft|setlist|lyric):/.test(k)).length);
  await page.click('#move-delete'); await shot(page, 'account-delete-from-browser');
  ok(await page.textContent('#move-delete-text') === 'Delete 2 songs, 2 lead sheets, 1 set of lyrics and 1 setlist from this browser?', 'it asks first, and says what');
  await page.click('#move-delete-modal .modal-cancel');
  ok(await held() === 6 && await page.isVisible('#move-box'), 'Cancel deletes nothing');
  await page.click('#move-delete'); await page.click('#move-delete-ok'); await page.waitForSelector('.toast--visible');
  ok(await held() === 0 && await page.isHidden('#move-box'), 'then it is all gone from the browser, and so is the section');
  await page.reload(); await idle(page);
  ok(await page.isHidden('#move-box'), 'also after a reload');
  ok(await titles(page, 'repertoire') === 'In the account', 'what is in the account is still there');
}

// The same things on a computer and a phone, and deleting the account.
async function devices() {
  const { page } = await device();
  await enter(page, 'dee@example.com', 'Dee'); await fill(page);
  const phone = await device(pw.devices['iPhone SE']);
  await askFor(phone.page, 'dee@example.com'); await shot(phone.page, 'phone-code');
  ok(await phone.page.evaluate(() => document.documentElement.scrollWidth <= innerWidth && document.querySelector('.login-card').getBoundingClientRect().left >= 8), 'the login fits a phone');
  await phone.page.goto(B + linkFor('dee@example.com')); await shot(phone.page, 'phone-link');
  await send(phone.page, 'Log in'); await phone.page.waitForURL(`${B}/sheets`); await idle(phone.page);
  ok(await titles(phone.page, 'setlists') === 'Wedding', 'another device has the same');
  await phone.page.goto(`${B}/setlist/live#setlist-one`); await idle(phone.page);
  await phone.page.goto(`${B}/account`); await idle(phone.page); await shot(phone.page, 'phone-account');
  ok(await phone.page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'the account page fits a phone');
  ok(await phone.page.isHidden('#move-box') && await phone.page.isHidden('#delete-modal'), 'and offers to move nothing when there is nothing');
  await phone.page.goto(`${B}/repertoire`); await idle(phone.page); await shot(phone.page, 'phone-repertoire');
  await phone.page.goto(`${B}/privacy`); await shot(phone.page, 'phone-privacy');

  // Deleting.
  const p2 = phone.page;
  await p2.goto(`${B}/account`); await idle(p2); await p2.click('#account-delete'); await shot(p2, 'phone-delete');
  await Promise.all([p2.waitForNavigation(), p2.click('#delete-ok')]); await shot(p2, 'phone-delete-code');
  await p2.fill('input[name=code]', codeFor('dee@example.com')); await send(p2, 'Delete account'); await shot(p2, 'phone-deleted');
  ok(/is deleted/.test(await p2.textContent('main h1')), 'the account is deleted');
  await p2.goto(`${B}/sheets`); await idle(p2);
  ok(await p2.isVisible('text=Log in') && await titles(p2, 'sheets') === '', 'and the browser is a visitor again');
}

// Every page a member has, and what they change there.
async function pagesOfAMember() {
  const { page } = await device();
  await enter(page, 'eve@example.com', 'Eve'); await fill(page);
  for (const path of ['/setlist', '/lyrics', '/repertoire', '/setlist/view#setlist-one', '/setlist/edit#setlist-one', '/setlist/live#setlist-one', '/draft#draft-one', '/draft?mode=edit#draft-one', '/lyrics/edit#lyrics-one', '/how-it-works', '/privacy']) {
    await page.goto('about:blank'); await page.goto(B + path); await idle(page);
  }
  await page.goto(`${B}/draft?mode=edit#draft-one`); await idle(page);
  await page.fill('#sheet-artist', 'New artist'); await page.click('#save-btn');
  await page.waitForFunction(() => /Saved/i.test(document.getElementById('save-status').textContent));
  ok(await page.evaluate(async () => (await leadsheetStore.get('sheets', 'draft-one')).artist) === 'New artist', 'a member edits a lead sheet');
}

// A member's share link: made on the setlist's page, opened by someone without
// an account on a phone, and turned off.
async function sharing() {
  const { ctx, page } = await device();
  await ctx.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: B });
  await enter(page, 'gro@example.com', 'Gro'); await fill(page);
  await page.goto(`${B}/setlist/view#new`); await idle(page);
  ok(await page.isHidden('#gig-link'), 'a new setlist has no Share link before there is something in it');
  await page.goto('about:blank'); await page.goto(`${B}/setlist/view#setlist-one`); await idle(page);
  await page.click('#gig-link'); await page.waitForSelector('#share-create:not([hidden])'); await shot(page, 'share-none');
  ok(/lead sheets and lyrics, without/.test(await page.textContent('.share-box__note')), 'it says what others will see, and no arrangements');
  await page.click('#share-create'); await page.waitForSelector('#share-link:not([hidden])'); await page.waitForSelector('#share-status:not([hidden])'); await shot(page, 'share-made');
  const link = await page.inputValue('#share-url');
  ok(link.startsWith(`${B}/gig/`) && await page.evaluate(() => navigator.clipboard.readText()) === link, `the link is made and copied (${link})`);
  await page.click('#share-close'); await page.click('#gig-link'); await page.waitForSelector('#share-link:not([hidden])');
  ok(await page.inputValue('#share-url') === link, 'and is the same the next time');
  await page.goto(`${B}/setlist`); await idle(page); await shot(page, 'share-list');
  ok(await page.isVisible('.setlist-card__shared'), 'the list of setlists says it is shared');

  for (const [name, options] of [['computer', undefined], ['phone', pw.devices['iPhone SE']]]) {
    const { page: guest } = await device(options);
    await guest.goto(link); await idle(guest); await shot(guest, `gig-${name}`);
    ok(await guest.textContent('#gig-name') === 'Wedding' && await guest.textContent('.gig-song') === 'First song' && /E \(2 ↑\)/.test(await guest.textContent('#gig-songs')), `it opens without an account, with the songs in their keys (${name})`);
    ok(!await guest.locator('#gig-show, #gig-edit, #gig-link, .main-nav').count() && await guest.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `with no Arrangements and nothing to edit (${name})`);
    const [lyrics] = await Promise.all([guest.waitForEvent('download'), guest.click('#gig-lyrics')]);
    ok(lyrics.suggestedFilename() === 'Wedding, lyrics.pdf', 'the lyrics are a PDF');
    await guest.click('#leadsheets-btn');
    const [sheets] = await Promise.all([guest.waitForEvent('download'), guest.click('#leadsheets-menu [data-mode=setlist]')]);
    ok(sheets.suggestedFilename() === 'Wedding, lead sheets.pdf', 'and so are the lead sheets');
    await guest.click('.gig-song'); await idle(guest); await shot(guest, `gig-${name}-sheet`);
    ok(/Key: E \(2 ↑\)/.test(await guest.textContent('#sheet-svg')) && !await guest.locator('#practice-links a[href^="javascript"]').count(), 'a song opens its lead sheet in the setlist\'s key');
    await guest.click('.back'); await guest.waitForURL(link); await idle(guest);
    await guest.click('#gig-live'); await guest.waitForSelector('#live-sheet svg'); await shot(guest, `gig-${name}-live`);
    await guest.keyboard.press('l'); await guest.waitForSelector('#live-sheet .lyrics-sheet'); await shot(guest, `gig-${name}-live-lyrics`);
    ok(/La la la/.test(await guest.textContent('#live-sheet')), 'live mode has the lead sheet and the lyrics');
    ok(await guest.evaluate(() => document.cookie === '' && !Object.keys(localStorage).some(k => /^leadsheets:(song|draft|setlist|lyric):/.test(k))), 'nothing is left in their browser');
  }

  // Turned off.
  await page.goto('about:blank'); await page.goto(`${B}/setlist/view#setlist-one`); await idle(page);
  await page.click('#gig-link'); await page.click('#share-off'); await shot(page, 'share-off');
  await page.click('#share-confirm-ok'); await page.waitForSelector('#share-create:not([hidden])');
  const { page: late } = await device();
  await late.goto(link); await shot(late, 'gig-off');
  ok(/Link is expired/i.test(await late.textContent('main')), 'after Turn off the link is dead');
  const { page: visitor } = await device();
  await visitor.goto(`${B}/setlist`); await idle(visitor); await fill(visitor);
  await visitor.goto(`${B}/setlist/view#setlist-one`); await idle(visitor);
  ok(await visitor.isVisible('#gig-live') && !await visitor.locator('#gig-link').count(), 'a visitor, whose setlists are in the browser, has no Share link');
  await visitor.goto(`${B}/how-it-works`); await shot(visitor, 'how-it-works');
}

// Logged out in another tab while there's a page open.
async function tabs() {
  const { ctx, page } = await device();
  await enter(page, 'flo@example.com', 'Flo'); await fill(page);
  await page.goto(`${B}/repertoire`); await idle(page);
  const field = page.locator('#repertoire-body tr:has(input) input[data-field=artist]').first();
  const tab = await ctx.newPage();
  await tab.goto(`${B}/account`); await tab.click('.account-head >> text=Log out'); await idle(tab);
  await field.fill('Typed while logged out');
  await page.waitForSelector('.logged-out'); await shot(page, 'logged-out');
  ok(/logged out/.test(await page.textContent('.logged-out')) && await field.inputValue() === 'Typed while logged out', 'the page says it cannot save, and keeps what was typed');
  await askFor(tab, 'flo@example.com'); await tab.fill('input[name=code]', codeFor('flo@example.com')); await send(tab, 'Log in');
  await page.evaluate(() => dispatchEvent(new Event('focus')));
  await page.waitForFunction(() => document.getElementById('save-status').textContent === 'Saved');
  ok(!await page.locator('.logged-out').count(), 'back on it after logging in again, it saves by itself');

  // Someone else logs in here: this tab can't save into their account.
  await tab.goto(`${B}/account`); await tab.click('.account-head >> text=Log out'); await idle(tab);
  await askFor(tab, 'bob@example.com'); await tab.fill('input[name=code]', codeFor('bob@example.com')); await send(tab, 'Log in');
  await tab.fill('input[name=username]', 'Bob'); await send(tab, 'Make account'); await tab.waitForURL(`${B}/sheets`); await idle(tab);
  await field.fill('For the wrong person');
  await page.waitForSelector('.logged-out'); await shot(page, 'someone-else');
  ok(/Someone else/.test(await page.textContent('.logged-out')) && await titles(tab, 'repertoire') === '', "a tab from before can't save into somebody else's account");

}

// The admin as before, and a visitor whose address bar has an old link.
async function others() {
  const { page } = await device();
  await page.goto(`${B}/login/admin`); await page.fill('input[name=password]', 'a'); await send(page, 'Log in'); await page.waitForURL(`${B}/sheets`); await idle(page);
  await page.goto(`${B}/repertoire`); await idle(page);
  await page.click('#new-song'); await page.fill('#song-title', 'Admin song'); await page.click('#song-ok');
  await page.waitForFunction(async () => (await leadsheetStore.list('repertoire')).some(s => s.title === 'Admin song'));
  await page.reload(); await idle(page);
  ok(await titles(page, 'repertoire') === 'Admin song' && await page.isVisible('text=Arrangements'), 'the admin works as before');
  await page.evaluate(() => leadsheetStore.save('setlists', 'admins-gig', { name: 'Admin gig', date: '', notes: '', rows: [] }));
  await page.goto(`${B}/setlist/view#admins-gig`); await idle(page);
  await page.click('#gig-link'); await page.click('#share-create'); await page.waitForSelector('#share-link:not([hidden])'); await shot(page, 'share-admin');
  ok(/lyrics and arrangements/.test(await page.textContent('.share-box__note')), 'also sharing a setlist, with the arrangements');
  await page.goto(await page.inputValue('#share-url')); await idle(page);
  ok(await page.textContent('#gig-name') === 'Admin gig', 'and the link opens it');
  const old = await device();
  await old.page.goto(`${B}/login/link/${'x'.repeat(43)}`); await shot(old.page, 'old-link');
  ok(/doesn't work/.test(await old.page.textContent('main h1')), 'an old link says so');
  await old.page.goto(`${B}/privacy`); await shot(old.page, 'privacy');
}

try {
  await Promise.all([moving(), forgetting(), devices(), pagesOfAMember(), sharing(), tabs(), others()]);
} catch (err) { ok(false, err.message.split('\n').slice(0, 4).join(' ') + (err.stack.match(/browser\.mjs:\d+/) || [''])[0]); }
ok(!errors.length, `no script errors: ${errors.join(' | ')}`);
ok(!/Traceback/.test(fs.readFileSync(`${TMP}/app.err`, 'utf8')), 'the app logged no errors');
await chromium.close(); app.kill(); scaleway.close();
console.log(`${good} ok, ${bad} failed`);
process.exit(bad ? 1 : 0);
