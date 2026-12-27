---
paths:
  - "accounts.py"
  - "vault.py"
  - "mail.py"
  - "manage.py"
  - "limits.py"
  - "routes/account.py"
  - "static/account.js"
  - "templates/account.html"
  - "templates/_plain_page.html"
  - "templates/login_email.html"
  - "templates/code.html"
  - "templates/welcome.html"
  - "templates/move.html"
  - "templates/privacy.html"
  - "scripts/backup-accounts"
  - "tests/**"
---

# Members' accounts (`accounts.py`, `vault.py`, `mail.py`, `routes/account.py`)

- **Run `tests/run.sh` after any change here**, to `web.py`, `user_store.py`,
  `routes/me.py` or `static/user-store.js`. A mistake shows somebody else's
  songs, and clicking around doesn't show it. A new route that gives or takes
  data gets a line in `tests/test_site.py`.
- **There are accounts once `DATA_KEY` is set.** Without it `/login` is the
  admin's and the other pages are 404. `SIGNUPS` (`off`, `invite`, `open`) only
  says who can make a new one. On the live site it's `open` since 27 December
  2026: Carl wanted no invite period. `invite` still works, but isn't used.
- **No passwords** (Carl's decision). A login is a mail with a link and a
  6-digit code. The link works in any browser, but only after a button is
  pressed (mail programs open links by themselves), and logs in *that*
  browser. The code only works in the browser that asked. The browser that
  asked is never logged in because the link was used elsewhere: a stranger
  could type someone's address and wait.
- **The login page never says whether an address has an account.** Everybody
  gets the same page and a mail (`mail.send_no_account` when there's nothing
  to log in to). Keep it so, also for errors.
- **Another address takes a code from the one there is, then one from the
  new** (`leave_email`, `change_email`): the address is all there is to log in
  with. Who can't read the old mailbox exports a backup and imports it in a new
  account, or is helped with `manage.py email`.
- **Secrets are only stored as hashes** (the session cookie, the link, the
  code with a key). Nothing about anyone is logged or put in a mail's subject:
  no address, code or link. Links in mails start with `SITE_URL`, never with
  the request's host.
- **Limits** are at the top of `routes/account.py`: mails per address, per IP
  address and in all, tries per code, and wrong codes per address over all its
  mails.
- **`vault.py`** seals each record with AES-256-GCM, a key per account
  (HKDF from `DATA_KEY`), and the account and record name as sealed-in data.
  Members' records never go through `data_store.load_json`, which keeps what it
  read in memory. The app doesn't start when `DATA_KEY` doesn't open
  `accounts/key-check`.
- **Never make a page or command that shows what a member has saved**, and
  never let the site say that Carl can't read it: the server has the key.
- **The database** (`accounts/accounts.db`): only ever add to `_SCHEMA`, since
  two versions run side by side during a deploy. What depends on what's there
  is looked up inside the same `_change()` that uses it.
- **Share links** (`accounts.share` and those after it, used by `shares.py`) are a
  table in the same database, so they go with the account and are backed up with it.
  A token is found by its hash, and kept sealed as well, since the setlist's page
  shows the link again. What a link opens is in `setlists.md`.
- **Deleting** first writes the id in `deleted-accounts.json`, then removes the
  row (its logins and share links go with it) and the folder. `accounts.start()` does it again
  for those ids, so neither a crash nor a restored backup brings an account
  back. A folder without an account is left alone if its id isn't there: then
  it may be the database that was lost.
- **Members' data is backed up apart** (`scripts/backup-accounts`, README), and
  is left out of the nightly job, which keeps things for a year. The privacy
  page promises 40 days: 28 in restic, and 7 more before Backblaze throws
  removed files away. The script on web-1 is a copy, so a change here has to be
  copied there too. Anything new with members' data in it must be inside
  `accounts/`, or the shared backup keeps it for a year.
- **Whose page is it?** `base.html` sets `LEADSHEETS_OWNER`, the store sends it
  as `X-Leadsheets-User` with every `/me` request, and `web.require_owner`
  answers 409 when that isn't who's logged in now. Otherwise a tab from before
  would save one person's songs into another's account. The store shows a bar
  (`.logged-out`) for that and for a login that's over (403); autosaves are
  tried again when the tab gets focus.
- **One of three at a time**: logging in as a member ends the admin's session
  in that browser, and the other way round.
- **Moving a browser's things to an account** (`store.moveFromBrowser`, asked by
  `static/account.js` at `/account/move` and `/account`) is never done unasked:
  they may be somebody else's who uses the computer. A record is removed from
  the browser only once it has been read back from the server. What others
  point at goes first (`mergeInto`), since it can stop halfway. `/account` can
  also delete them from the browser (`store.deleteFromBrowser`), after a
  question, since there's no other copy.
- `templates/privacy.html` says what is stored, by whom and for how long. When
  any of that changes, change it too.
- The words: people with an account are "members" in the code. Don't say "the
  band" about them; that's James Band.
