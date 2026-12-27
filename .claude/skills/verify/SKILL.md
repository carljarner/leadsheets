---
name: verify
description: How to run and verify leadsheets.dk locally (uvicorn + headless Chromium)
---

# Verifying Lead Sheets changes

Verification = run the app and drive its pages in headless Chromium,
collecting console errors and `pageerror` events. Only the accounts have tests:
run `tests/run.sh` as well when a change touches logging in, who sees what, or
how things are saved (`SHOTS=<folder> tests/run.sh browser` saves pictures of the
account pages).

## Run

```bash
# from the repo root; background it
ADMIN_PASSWORD=a SESSION_SECRET=s API_TOKEN=t \
  .venv/bin/uvicorn app:app --port 10001
```

- No `.venv`? `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`.
- Data is `./data` (gitignored). For real sheets first run
  `rsync -a --exclude accounts web-1:/srv/leadsheets/data/ data/`. Local saves only touch
  `./data`, never the live site.
- Stop it afterwards (`pkill -f 'uvicorn app:app --port 10001'`). In a script, wait for the
  tests by their own PIDs: a bare `wait` also waits for the server.

## Drive

Playwright is in the npx cache, not installed globally:

```js
const pw = require('/Users/carljarner/.npm/_npx/361ceb562f3b3235/node_modules/playwright');
const browser = await pw.chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
// phone: browser.newContext({ ...pw.devices['iPhone SE'] })
const page = await ctx.newPage();
const errors = [];
page.on('pageerror', e => errors.push(`${page.url()} ${e.message}`));
page.on('console', m => { if (m.type() === 'error') errors.push(`${page.url()} ${m.text()}`); });
// Log in for real: the form is plain, the session is a cookie.
await page.goto('http://127.0.0.1:10001/login/admin');
await page.fill('input[name=password]', 'a');
await Promise.all([page.waitForURL('**/sheets'), page.click('main button[type=submit]')]);
```

Check each role that the change touches: **visitor** (a fresh context, no
login) and **admin** (`a`). Visitors' sheets live in that
context's localStorage, the admin's in `./data/users/admin/`. A **member** only
exists with `DATA_KEY` and `SIGNUPS=open` set (`CLAUDE.md`, local development);
the mail with the code is printed by the app.

## Pages

`/sheets`, `/sheets/<id>` (Practice) and `/sheets/<id>?mode=edit`,
`/draft?mode=edit#new`, `/setlist`, `/setlist/edit#<id>`, `/setlist/view#<id>` (and `#new`),
`/setlist/live#<id>`, `/lyrics`, `/lyrics/edit#new`, `/repertoire`,
`/arrangements`, and a share link `/gig/<token>` (and its `/live`) if the
change touches gig pages. Probe the API with
`curl -H 'Authorization: Bearer t' 127.0.0.1:10001/api/sheets`.

## Gotchas

- Safari's engine (`pw.webkit`) only starts from the Playwright copy that
  matches the installed WebKit (`ls ~/Library/Caches/ms-playwright`). In
  December 2026 that was `_npx/e41f203b7505f1fb`. On plain http it logs
  "Prefetch request denied", which is fine.
- Open contexts with `reducedMotion: 'reduce'`. Otherwise the cross-fade
  between pages stops headless Chromium's animation frames after a link is
  followed, and every later click times out.
- After 10 wrong passwords the login is closed for 15 minutes, also to the
  right one. Restarting the app opens it.
- www (`routes/www.py`) goes by the `Host` header. In Chromium,
  `launch({ args: ['--host-resolver-rules=MAP *.leadsheets.test 127.0.0.1, MAP leadsheets.test 127.0.0.1'] })`
  makes `http://www.leadsheets.test:10001` and `http://leadsheets.test:10001`
  two addresses of one site, as on the real one. WebKit has no such flag and
  needs a small proxy. Check both: Safari is the strictest about storage.
- To leave `./data` alone, copy it and set `DATA_DIR` to the copy.
- The editor is Practice-only under 1200 px wide: use a wide viewport to
  test Edit mode.
- PDFs and the setlist bundle render through an off-screen sheet page and
  wait for the MuseJazz fonts; give them a few seconds before asserting.
- After a change to the editor files, MatRevy's and James Band's copies are
  out of date until each one's `scripts/sync-leadsheets.sh` runs. Say so;
  don't run them unasked.
