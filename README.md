# leadsheets.dk

A lead sheet editor and setlist tool, split out of the James Band intern
app. The tool is public and needs no login, but people can make an account to
have their things on every device (see "Accounts"). The archive of sheets is
private: only the admin sees it. The admin logs in at `/login/admin`, which
nothing links to. After 10 wrong passwords from the same IP address it
refuses every login from there for 15 minutes.

How the code works (internals, contracts, landmines) is in `CLAUDE.md` and
`.claude/rules/`; this file is about what the site does and how it's run.

The tabs are Setlist, Lyrics, Lead Sheets, Arrangements (admin only) and
Repertoire, and for everyone but the admin How it works. The **repertoire** is the list of songs you play, and the
other tabs mirror it: **Repertoire** (the songs that have one) and
**Missing** (the songs that don't, each a link to make it). New songs are
only added under Repertoire, so Lyrics and Lead Sheets have no **+**. Lyrics
or sheets that belong to no song are listed last, under **Not connected**,
which is only there when there are any.

- **Setlist** (`/setlist`): your setlists as gig cards (name, date, number
  of songs), upcoming and past. A card opens the setlist's own page
  (`/setlist/view`), laid out like a gig on the James Band intern app, and
  **+** opens that of a new one: date, venue (the setlist's name) and notes,
  which save by themselves, next to the songs with artist, key and the key
  they're played in. A song opens its lead sheet in Practice mode in the
  setlist's key (`?key=`). **Edit** opens the editor (`/setlist/edit`): pick
  from your own sheets (and, for the admin, the archive), put them in order
  (with pauses between sets) and choose each one's key; **View** goes back.
  **Lead sheets** makes one PDF of every sheet in order: in the original
  keys, in the setlist's keys (transposed), or as a whole setlist
  (transposed, after a setlist page and with a page before each set).
  **Custom** does it for the songs you pick.
  - **Live mode** (`/setlist/live`): the gig on stage, one song at a time,
    as lead sheets or lyrics, in the setlist's keys. Arrow keys, a page-turn
    pedal, swipes or clicks change song, `L` switches between sheets and
    lyrics, `F` is fullscreen. Everything is loaded at the start, so it
    keeps working without a network.
  - **Share links** (with an account, and the admin): **Share link** on a
    setlist's page makes a secret link, `/gig/<token>`, for those who play the gig.
    Anyone with it, logged in or not, sees
    that page read-only, without the tabs: the details and notes, the lead
    sheets in the setlist's key, the PDFs, and live mode with the songs'
    lyrics. **Lyrics** downloads one PDF of all the songs' lyrics, each in
    the setlist's key, after a page listing the songs without any.
    **Overview** and **Arrangements**, above the songs, switch between the
    list and cards with the songs' Arrangements files. Only the admin's setlists
    have that switch, since members have no Arrangements. Nothing outside the
    setlist is served, and a link that no longer works says "Link is
    expired". **Turn off** removes the link (as does deleting the setlist);
    **Create link** then makes a new one; the old one stays off. The admin's
    tokens live in `DATA_DIR/shares.json`, a member's with their account
    (`shares.py`), and go when it's deleted. `/gig/` pages send `noindex` and
    `no-referrer`.
- **Lyrics** (`/lyrics`): an A4 page in two columns per song, with section
  headings and blue or red highlights. Saves by itself. On a phone they can
  only be read, shared and saved as a PDF. When a lead sheet has versions, its
  lyrics have the same ones, listed beside the page. They're the same as the
  original's until you change them there, and a setlist with the version plays
  its lyrics. **Reset to original** undoes the changes. Versions are only made
  on the lead sheet (**Customize**).
- **Lead Sheets** (`/sheets`): your sheets, with **Export** and
  **Import** for a backup. A song under **Missing** opens a new sheet for it. A sheet
  belongs to the song it was made for or added with (**Add from lead
  sheets**), or else to the one with the same title; lyrics work the same
  way. Open one to transpose it, follow its links and print it or save it as
  a PDF. In a bar's chord box, `-` is a rest and `r` repeats the bar before.
  `r-` with `r` in the next bar makes one 2-bar repeat across both, and `--`
  with `-` one long rest (add more bars with `-` for a longer one). `-4` is a
  4-bar rest inside one bar. **Customize** makes your own version of a sheet
  to change as you like, with lyrics of its own too. If the original is
  deleted, its versions become sheets of their own.
  To anyone but the admin, `/sheets/{id}` and `/sheets/{id}/json`
  return 404 (the "Link is expired" page in a browser).
- **Arrangements** (`/arrangements`, admin only): sheet music for each repertoire song, and for the admin's sheets that belong to
  none. A card holds named, collapsible folders (e.g. "MatRevy 26 - 0.5 op")
  of PDF and MuseScore files, up to 15 MB each. Deleting a sheet deletes its
  arrangements.
- **Repertoire** (`/repertoire`): your songs with title, artist and key, and
  an icon for each thing a song has: lyrics (a paper), a lead sheet (a note)
  and arrangements (a clef). The icon opens it. Saves by itself.
  The **+** at the top asks for a new song's title and artist, the one under
  the table adds a row to type them in, and **Add from lead sheets** adds the
  songs of sheets you already have.
  Everything else hangs on the repertoire, so removing a song (**×**) also
  deletes its lead sheet with your versions of it, its lyrics and its
  arrangements. It asks twice first.
- **How it works** (`/how-it-works`, not for the admin): what each tab does, with
  the lead sheet editor's keyboard shortcuts at the end.
- **Making lead sheets** (from a song under **Missing**; the old `/new`
  redirects to Repertoire):
  - **Admin**: all sheets are in one place, the archive, from their first
    save, so other sites (the API) see them too. Edit mode saves or deletes
    them. **Replace original**, on a version made with Customize, puts it in
    the original's place.
  - **Everyone else** gets the full editor, but their sheets are saved only
    in their own browser. The server refuses every write to the archive
    with a 403.

- **API** (`/api/sheets`, `/api/sheets/{id}`): read-only JSON for other
  sites, such as the James Band intern app. Send
  `Authorization: Bearer <token>`. It is meant to be called server to
  server, so it has no CORS.

### Your own things

Everyone's own sheets (for the admin only versions made with Customize),
setlists, repertoire and lyrics go through `static/user-store.js`, which has
two backends with the same methods:

- **Admin:** on the server, as
  `DATA_DIR/users/admin/{sheets,setlists,repertoire,lyrics}/<id>.json`
  (`user_store.py`, served at `/me/<kind>/<id>`), so they're the same on
  every device. The first visit after logging in copies up whatever that
  browser held.
- **Members:** on the server too, encrypted (see "Accounts"). After logging
  in they're asked whether to move what the browser holds to the account.
- **Everyone else:** in their browser's localStorage. These don't sync between devices, and clearing site data deletes
  them. Safari also deletes them after 7 days of use without a visit.
  **Export** and **Import** (the Backup box) move them between browsers or restore
  them. Import merges by id, and of two copies the newer one wins.

### Accounts

Anyone can make one since 27 December 2026. (The code has accounts once
`DATA_KEY` is set. Without it nothing about them shows.)

- **Logging in and signing up** is the same page, `/login`. There are no
  passwords: people type their email and get a mail with a link and a 6-digit
  code, which work once, for 15 minutes. The first time they pick a username. A
  login lasts 90 days from the last visit, on each device.
- **Moving songs:** a browser that has songs from before is asked whether to
  move them to the account. After Not now, the account page still offers it, or
  to delete them from the browser.
- **The account page** (`/account`, the username in the top right corner): log
  out, here or everywhere, change username or email address, Export and Import a
  backup, and **Delete account**, which asks for a code from a mail.
- **What Carl can see:** who has an account, when they last used it and how
  much space it takes. What they save is encrypted on the disk, and nothing on
  the site or the server shows it. The app has the key, so it isn't
  impossible, and the privacy page (`/privacy`) says so.
- Members can share a setlist with a link (see "Setlist"). They don't have
  Arrangements, and don't see the archive.

**On the server** (`ssh web-1`), in the app's container:

```bash
app=$(docker ps -q --filter label=caddy_0=https://leadsheets.dk)
docker exec -it $app python manage.py accounts                    # who, and how much space
docker exec -it $app python manage.py delete anna@example.com
docker exec -it $app python manage.py email anna@example.com new@example.com
docker exec -it $app python manage.py check                       # can every record be opened?
```

Only change someone's address when you're sure who they are: it gives away the
account.

**How it's set up** (all of it done on 27 December 2026)

1. **Scaleway** (organization WebCarl, project Lead Sheets) sends the mails. The
   domain `mail.leadsheets.dk` is added under Transactional Email (plan
   Essential), with the DNS records it lists (SPF, DKIM, DMARC, MX) at
   Simply.com. The API key belongs to the IAM application `leadsheets`, whose
   policy only allows `TransactionalEmailEmailApiCreate` in that project: it can
   send mail and nothing else.
2. **Mail to kontakt@leadsheets.dk:** Forward Email passes it on, as on
   jamesband.dk. The DNS records go on `leadsheets.dk` itself: MX
   `mx1.forwardemail.net` and `mx2.forwardemail.net`, and a TXT
   `forward-email=kontakt:<your address>`. The privacy page names both.
3. **Backup.** The accounts have their own, since the shared one keeps things for
   up to a year and people are promised that what they delete is gone within 40
   days:
   - `/usr/local/bin/backup-srv` (all of `/srv`, 03:30) leaves them out with
     `--exclude /srv/leadsheets/data/accounts`.
   - `/usr/local/bin/backup-accounts` (04:15, `/etc/cron.d/backup-accounts`) is
     a copy of `scripts/backup-accounts`; copy it over again after a change. It
     keeps 28 days and writes to `/var/log/backup-accounts.log`. Backblaze keeps
     removed files for 7 days more, so deleted things are gone after about 35.
   - `/root/.restic-accounts-env` (mode 600) has its repository, the folder
     `leadsheets-accounts` in the bucket `carl-web1-backup`, and its own
     `RESTIC_PASSWORD`.
4. **Coolify** has the variables below. When they change, press Redeploy. The app
   doesn't start when one is missing or wrong, and then the version before goes
   on running.
5. **The password manager** has `DATA_KEY`, the `RESTIC_PASSWORD` of the accounts'
   backup, and Scaleway's secret key. **Without `DATA_KEY` every member's songs
   are lost for good**, also in the backups.
6. **Data processing agreements** (GDPR, article 28): Hetzner's is accepted in its
   customer account, at `https://accounts.hetzner.com/account/dpa` (done on 27
   December 2026, filled in for leadsheets.dk only). Backblaze's and Scaleway's are part of the terms one
   accepts with the account.

**Who can sign up** is `SIGNUPS`. On the site it's `open`. `off` stops new accounts
(if someone misuses it, say), and those there are go on working. `invite` with an
`INVITE_CODE` lets in only those who are sent
`https://leadsheets.dk/login?invite=<code>`, and a new code stops the old link.

**Once a month:** `ssh web-1 tail -20 /var/log/backup-accounts.log` should end with
`no errors were found`.

**Restoring the accounts:** stop the app, then

```bash
. /root/.restic-accounts-env
restic restore latest --target /tmp/restore
cd /tmp/restore/srv/leadsheets/data/accounts && mv accounts.copy.db accounts.db
```

Put the folder back at `/srv/leadsheets/data/accounts` and start the app. It
deletes the accounts again that were deleted since the backup. `manage.py check`
says whether everything can be opened. On a new server, make
`/root/.restic-accounts-env` again first: the repository above, a key from
Backblaze and the password from the password manager. The app needs the same
`DATA_KEY` as before.

**A new mail key every year.** Scaleway's keys last a year at most, and this one
was made on 27 December 2026. When it runs out, no mail is sent: nobody can log
in or sign up (those already logged in don't notice), and the app's log says
`A mail couldn't be sent: 401` or `403`. Before then, in early December, make a new
key for the application `leadsheets` in Scaleway (IAM & API keys → API keys),
put its secret key in `MAIL_API_KEY` in Coolify and redeploy, log in once to see
that the mail comes, and delete the old key.

**If data gets out** that shouldn't have, Datatilsynet has to be told within 72
hours if it's a risk to anyone, and in serious cases so do they.

### www.leadsheets.dk

It only leads to leadsheets.dk, at the same page. Until December 2026 it was
the site too, and a browser keeps what is made at each of the two apart. So
the page there first copies the visitor's things across (nothing is deleted at
www). If that fails it says so and offers **Export backup**. That is why both
addresses must stay on the app in Coolify, with Coolify's own redirect between
them off.

### Embedding the editor

Another site can run the editor with its own storage. matematikrevy.dk's band
page does, and the James Band intern app shows its lead sheets with it. Both
copy these files unchanged with their own `scripts/sync-leadsheets.sh`, so
keep this contract stable:

- Files: `static/leadsheet-editor.js`, `static/style.css` and
  `static/fonts/` (the stylesheet finds the fonts at `fonts/` next to
  itself), plus the markup in `templates/_leadsheet_editor_body.html` (plain
  HTML apart from Jinja `{# … #}` comments, which the host strips).
- Before the script loads, set the globals `initialSheet` (the sheet),
  `leadsheetId` and `window.LEADSHEET_CONFIG`, with
  `storage: 'host'`, `save: async (model) => ({ ok, message })`,
  `canEdit`, `canCopy: false`, `canDelete: false`,
  `fontBase` (the fonts' URL, ending in `/`) and `fontType` (`'otf'`, or
  `'woff2'` for a site that has the fonts as that).
- A site with its own look can leave out `style.css` and take just the part
  of it between the `>>> drawing` and `<<< drawing` marks: the styles of
  what's on a sheet (the James Band app does). It then loads the fonts and
  styles the page around the sheet itself.
- With `window.LEADSHEET_BUNDLE_PAGE = true` the markup stays off screen and
  the script draws sheets for the page instead of opening one:
  - `buildLeadSheetBundle(plan, onProgress)` makes a PDF `File` of
    `plan.pages` (`{ sheet, semitones, flats }`, and optionally `singer`,
    written top left, and `set`, which puts a "Set 1" page before each set).
    Before them come `plan.front` (canvases the site has drawn itself, as
    whole pages) and a setlist page when there are `plan.sets`
    (`{ title, key }` per song) with `plan.subtitle`. `plan.filename` names
    the file.
  - `renderLeadSheetMarkup(page)` gives one of those pages as SVG markup.
- `?mode=edit` opens Edit mode (when `canEdit`), `?key=E` opens it
  transposed.

### Where the archive is

Sheets are stored as `DATA_DIR/leadsheets/<id>.json`. Their arrangements are
in `DATA_DIR/arrangements/<id>/`: an `index.json` of folders and files, and
the files themselves. The ids match the James Band intern app's.

## Environment

| Variable | |
|---|---|
| `ADMIN_PASSWORD` | Admin login (comma-separated for several) |
| `SESSION_SECRET` | A long random string: `python3 -c "import secrets; print(secrets.token_hex(32))"` |
| `API_TOKEN` | Tokens for the read API, comma-separated, one per consumer |
| `DATA_DIR` | `/data` in production. Defaults to `./data` |
| `SECURE_COOKIES` | `1` in production (HTTPS-only session cookie) |

Only for accounts (all of them when `DATA_KEY` is set, except as noted):

| Variable | |
|---|---|
| `DATA_KEY` | Encrypts what members save. 64 hexadecimal characters: `python3 -c "import secrets; print(secrets.token_hex(32))"`. Never change it, and never lose it |
| `SIGNUPS` | Who can make an account: `off` (the default), `invite` or `open` |
| `INVITE_CODE` | Only for `invite`, so not set now: a random code, or several separated by commas: `python3 -c "import secrets; print(secrets.token_urlsafe(12))"` |
| `MAIL_API_KEY` | The secret key of a Scaleway API key. It runs out after a year (see above) |
| `MAIL_PROJECT_ID` | The Scaleway project the mail domain is in |
| `MAIL_FROM` | Optional. The sender, `login@mail.leadsheets.dk` by default |
| `SITE_URL` | Optional. Where links in mails lead, `https://leadsheets.dk` by default. Set it to try accounts out locally |

## Tests

`tests/run.sh` tests the accounts: that nobody gets at anybody else's things,
the login mails, limits, deleting, and the pages in a browser. It uses made up
data and sends no mail. The rest of the site has no tests; the `verify` skill
says how to check it.

## Local development

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
ADMIN_PASSWORD=a SESSION_SECRET=s API_TOKEN=t \
  .venv/bin/uvicorn app:app --reload --port 10001
```

## Going live (one-time)

1. **GitHub:** create `carljarner/leadsheets` and push this folder.
2. **DNS (Simply.com):** add A records for `leadsheets.dk` and `www` pointing
   to `web-1`'s IPv4 address. Add AAAA records too if you want IPv6.
3. **Server:** create the data folder and copy the intern sheets across:
   ```bash
   ssh web-1 'mkdir -p /srv/leadsheets/data/leadsheets && cp -a /srv/jamesband/data/leadsheets/. /srv/leadsheets/data/leadsheets/'
   ```
4. **Deploy key:** in Coolify, **Keys & Tokens → Private Keys → + Add**, generate
   a key named `leadsheets-deploy` and copy its public key. On GitHub, add it
   under the repo's **Settings → Deploy keys**, read-only (write access off).
5. **Coolify:** in the project, choose **+ New → Private Repository (with Deploy Key)**,
   key `leadsheets-deploy`, repo `git@github.com:carljarner/leadsheets.git`,
   branch `main`.
   - Build Pack: Dockerfile. Ports Exposes: `10000`.
   - Persistent Storage: directory mount from `/srv/leadsheets/data` to `/data`.
   - Environment variables: the ones in the table above, with
     `DATA_DIR=/data` and `SECURE_COOKIES=1`.
   - Domains: `https://leadsheets.dk,https://www.leadsheets.dk`. Direction:
     **Allow www & non-www**, since the app leads www on by itself (see
     "www.leadsheets.dk" above).
6. **Auto-deploy:** a deploy key gets no push webhook by itself. Copy the URL
   and secret from the resource's **Webhooks** tab into the repo's
   **Settings → Webhooks** on GitHub (content type `application/json`).
7. **Backups:** the nightly restic job (`/usr/local/bin/backup-srv`) backs up
   all of `/srv`, so `/srv/leadsheets` is included. Run it once and check with
   `restic ls latest /srv/leadsheets`. Add an UptimeRobot check for
   `https://leadsheets.dk/sheets`.
