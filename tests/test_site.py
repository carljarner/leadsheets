"""The running site: who can get at what, limits, mails and deleting."""

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from helpers import KEY, TMP, App, Browser, Scaleway, finish, ok, on_disk

mails = Scaleway()
MAIL = {"MAIL_API_URL": mails.url, "MAIL_API_KEY": "mail-key", "MAIL_PROJECT_ID": "project"}


def put_json(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc))


# What the admin has: a sheet with arrangements, a version, a song, lyrics and
# a setlist with a share link. The members use the same ids.
data = TMP / "data"
put_json(data / "leadsheets/autumn-leaves.json", {"id": "autumn-leaves", "title": "Autumn Leaves", "artist": "K", "key": "G", "elements": [], "updated_at": "2026-01-01"})
put_json(data / "users/admin/sheets/version-a.json", {"id": "version-a", "title": "Autumn Leaves", "version_name": "Admins", "based_on": {"id": "autumn-leaves", "title": "Autumn Leaves", "source": "archive"}, "elements": [], "updated_at": "2026-01-01"})
put_json(data / "users/admin/repertoire/song-a.json", {"id": "song-a", "title": "Autumn Leaves", "artist": "K", "key": "G", "sheet": {"id": "autumn-leaves", "source": "archive"}, "lyrics": "lyrics-a", "updated_at": "2026-01-01"})
put_json(data / "users/admin/lyrics/lyrics-a.json", {"id": "lyrics-a", "title": "Autumn Leaves", "artist": "K", "key": "G", "blocks": [], "updated_at": "2026-01-01"})
put_json(data / "users/admin/setlists/setlist-a.json", {"id": "setlist-a", "name": "Admins gig", "date": "", "notes": "", "rows": [{"type": "song", "id": "autumn-leaves", "key": "G"}], "updated_at": "2026-01-01"})
IDS = {"sheets": ["autumn-leaves", "version-a"], "repertoire": ["song-a"], "lyrics": ["lyrics-a"], "setlists": ["setlist-a"]}

# ── Without DATA_KEY the site is as it always was ──
app = App(data)
visitor = Browser(app)
page = visitor.get("/login")
ok(page.status == 200 and 'name="password"' in page.text and "email" not in page.text.lower(), "without accounts /login is the admin's")
for path in ("/account", "/account/move", "/welcome", "/login/code", "/privacy", "/login/link/x"):
    ok(visitor.get(path).status == 404, f"without accounts there's no {path}")
ok(visitor.post("/login", email="a@example.com").status == 404, "nor anything to send an address to")
ok("/login" not in visitor.get("/sheets").text, "and no Log in on the pages")
admin = Browser(app).admin()
ok(admin.whose() == "admin" and "Admins gig" in admin.get("/setlist").text, "the admin has their things")
folder = admin.ask("POST", "/arrangements/autumn-leaves/folders", body={"name": "Band"}).json()
part = admin.ask("POST", f"/arrangements/autumn-leaves/folders/{folder['id']}/files?name=part.pdf", body="%PDF-1.4 part").json()
PART = f"/arrangements/autumn-leaves/files/{part['id']}"
share = admin.ask("POST", "/me/setlists/setlist-a/share").json()["path"]
ok(visitor.get(share).status == 200 and visitor.get(share + PART).text == "%PDF-1.4 part", "the share link works, with the song's arrangements")
app.stop()
admins = {path: path.read_bytes() for path in data.rglob("*") if path.is_file()}

# ── Open for everyone ──
app = App(data, DATA_KEY=KEY, SIGNUPS="open", **MAIL)
visitor = Browser(app)
page = visitor.get("/sheets")
ok('href="/login"' in page.text and "make an account" in page.text and visitor.whose() is None, "a visitor is offered an account")
ok("There is no password" in visitor.get("/login").text and 'name="password"' in visitor.get("/login/admin").text, "/login is the members', /login/admin the admin's")

anna = Browser(app)
answer = anna.post("/login", email=" Anna@Example.com ")
ok(answer.to == "/login/code" and any("HttpOnly" in c and "SameSite=lax" in c for c in answer.cookies), "asking for a mail leads to typing the code")
path, headers, body = mails.requests[-1]
ok(headers.get("X-Auth-Token") == "mail-key" and body["project_id"] == "project" and body["from"]["email"] == "login@mail.leadsheets.dk"
   and body["to"] == [{"email": "anna@example.com"}] and {"key": "Reply-To", "value": "kontakt@leadsheets.dk"} in body["additional_headers"], "Scaleway gets what it asks for")
code = mails.code("anna@example.com")
ok(len(body["subject"]) >= 10 and code not in body["subject"] and code in body["html"] and "https://leadsheets.dk/login/link/" in body["html"] + body["text"], "the code is in the mail, and not in its subject")
page = anna.get("/login/code")
ok("anna@example.com" in page.text and page.headers["Cache-Control"] == "no-store" and "noindex" in page.headers["X-Robots-Tag"], "the page says where it went, and isn't kept")
ok(anna.post("/login/code", code="000000" if code != "000000" else "111111").status == 400, "a wrong code is refused")
other = Browser(app)
ok(other.post("/login/code", code=code).status == 400, "and the right one in another browser")
ok(anna.post("/login/code", code=code).to == "/welcome", "the right one leads to a username")
ok(anna.whose() is None and anna.get("/account").to == "/login", "until there is one nobody is logged in")
ok("taken" in anna.post("/welcome", username="admin").text and anna.post("/welcome", username="<i>").status == 400, "a name that can't be is refused")
answer = anna.post("/welcome", username="Anna")
ok(answer.to == "/account/move" and any("HttpOnly" in c for c in answer.cookies), "then they're logged in")
anna.user = anna.whose()
ok(re.fullmatch(r"[0-9a-f]{20}", anna.user or ""), "with a random id")
ok(">Anna</span>" in anna.get("/sheets").text and "Backup" not in anna.get("/sheets").text and anna.get("/sheets").headers["Cache-Control"] == "no-store", "their name is at the top, no Backup box, and nothing is kept")

link_phone = Browser(app)
anna.post("/logout")
ok(anna.whose() is None and anna.get("/account").to == "/login", "logging out does")
anna.post("/login", email="anna@example.com")
link = mails.link("anna@example.com")
pages = [link_phone.get(link) for _ in range(3)]
ok(all(p.status == 200 and "anna@example.com" in p.text for p in pages) and pages[0].headers["Referrer-Policy"] == "no-referrer", "opening the link asks first, however often it's opened")
ok(link_phone.whose() is None, "and logs nobody in")
ok(link_phone.post(link).to == "/account/move" and link_phone.whose() == anna.user, "pressing the button does")
ok(anna.whose() is None and anna.get("/login/code").to == "/login", "but not the browser that asked")
ok(Browser(app).post(link).status == 400 and Browser(app).get(link).status == 400, "and the link is used up")
ok(Browser(app).get("/login/link/" + "x" * 43).status == 400, "a made up link does nothing")
anna.log_in(mails, "anna@example.com")

# ── Who can get at what ──
bo = Browser(app).sign_up(mails, "bo@example.com", "bob")
SECRET = "Hemmelig sang"
docs = {
    "sheets": {"title": SECRET, "elements": [{"text": "Skjult akkord"}]},
    "repertoire": {"title": SECRET, "artist": "Skjult kunstner", "key": ""},
    "lyrics": {"title": SECRET, "artist": "", "key": "", "blocks": [{"type": "line", "runs": [{"text": "Skjult linje", "hl": None}]}]},
    "setlists": {"name": SECRET, "date": "", "notes": "Skjult note", "rows": []},
}
for kind, doc in docs.items():
    ok(anna.put(f"/me/{kind}/annas-own", doc).status == 200, f"a member saves {kind}")
    ok(anna.get(f"/me/{kind}/annas-own").json().get("title" if kind != "setlists" else "name") == SECRET, "and gets them back")
    for someone, name in ((bo, "another member"), (Browser(app).admin(), "the admin")):
        ok(someone.get(f"/me/{kind}/annas-own").status == 404 and someone.delete(f"/me/{kind}/annas-own").status == 404
           and SECRET not in someone.get(f"/me/{kind}?whole=1").text, f"{name} doesn't find their {kind}")
    ok(Browser(app).get(f"/me/{kind}/annas-own").status == 403 and Browser(app).put(f"/me/{kind}/annas-own", doc).status == 403, f"nor does a visitor ({kind})")
for path in ("/sheets", "/repertoire", "/lyrics", "/setlist", "/setlist/edit", "/setlist/view", "/setlist/live", "/draft", "/lyrics/edit", "/account"):
    page = anna.get(path)
    ok(page.status == 200 and page.headers["Cache-Control"] == "no-store" and not re.search("Autumn|Admins|HAS_ARCHIVE = true|arrangements", page.text), f"a member's {path} has nothing of the admin's")
    ok(SECRET not in bo.get(path).text and SECRET not in Browser(app).get(path).text, f"and nobody else's {path} has theirs")

for path in ("/sheets/autumn-leaves", "/sheets/autumn-leaves/json", "/sheets/new", "/setlist/sheets/autumn-leaves", "/arrangements", "/me/sheets/version-a", "/me/setlists/setlist-a", "/me/repertoire/song-a", "/me/lyrics/lyrics-a"):
    ok(anna.get(path).status == 404, f"a member finds no {path}")
for method, path in (("POST", "/sheets"), ("POST", "/sheets/autumn-leaves"), ("POST", "/sheets/autumn-leaves/delete"),
                     ("POST", "/me/sheets/version-a/replace-original"), ("GET", "/me/setlists/setlist-a/share"),
                     ("POST", "/me/setlists/setlist-a/share"),
                     ("POST", "/arrangements/autumn-leaves/folders")):
    ok(anna.ask(method, path, body={"title": "x", "name": "x", "elements": []}).status in (403, 404), f"a member can't {method} {path}")
ok(anna.get("/api/sheets").status == 401, "a login isn't an API token")
for kind, ids in IDS.items():
    for doc_id in ids:
        ok(anna.put(f"/me/{kind}/{doc_id}", docs[kind]).status == 200, f"a member may use the id {doc_id}")
        if kind == "setlists":
            ok(anna.ask("POST", f"/me/setlists/{doc_id}/share").json()["path"] != share and anna.delete(f"/me/setlists/{doc_id}/share").status == 204, "also to share it, and to stop")
        ok(anna.delete(f"/me/{kind}/{doc_id}").status == 204, "and delete it again")
now = {path: path.read_bytes() for path in admins}
ok(now == admins and Browser(app).get(share).status == 200, "and everything of the admin's is as it was, the share link too")
ok(anna.get(share).status == 200 and SECRET not in anna.get(share).text, "a member can open a share link like anyone")

# ── Members' share links ──
def gig_of(answer):
    """What a share link's page gets (window.SHARED_GIG)."""
    found = re.search(r"window\.SHARED_GIG = (\{.*\});?", answer.text)
    return json.loads(found[1]) if found else None


# The setlist names its own songs, and everything of the admin's it can think of.
LINE = [{"type": "line", "runs": [{"text": "Delt linje", "hl": None}]}]
anna.put("/me/sheets/shared-one", {"title": "Shared song", "artist": "A", "key": "C", "elements": [{"type": "text", "text": "Delt akkord"}, "odd"],
                                   "youtube_url": "javascript://x%0aalert(1)", "spotify_url": " JavaScript:alert(1)", "lyrics_url": "example.com/words", "private": "Intern"})
anna.put("/me/sheets/version-a", {"title": "Shared song", "version_name": "Short", "elements": [], "based_on": {"id": "autumn-leaves", "title": "x", "source": "archive"}})
anna.put("/me/lyrics/shared-one", {"title": "Shared song", "artist": "A", "key": "C", "blocks": LINE})
anna.put("/me/setlists/shared-gig", {"name": "Byfest", "date": "2030-05-01", "notes": "Kom til tiden", "private": "Intern", "rows": [
    {"type": "song", "id": "shared-one", "key": "D", "source": "local"}, {"type": "break"},
    {"type": "song", "id": "version-a", "key": "", "source": "local"},
    {"type": "song", "id": "autumn-leaves", "key": "G"}, {"type": "song", "id": "autumn-leaves", "key": "G", "source": "local"},
    {"type": "song", "id": "../../users/admin/sheets/version-a", "source": "local"}, {"type": "song", "id": ["x"]}, "odd", None]})
ok(anna.get("/me/setlists/shared-gig/share").json() == {"path": None}, "a member's setlist has no link until they make one")
ok(bo.ask("POST", "/me/setlists/shared-gig/share").status == 404 and bo.get("/me/setlists/shared-gig/share").status == 404, "which only they can")
ok(Browser(app).ask("POST", "/me/setlists/shared-gig/share").status == 403, "a visitor can't share")
ok(anna.ask("POST", "/me/setlists/shared-gig/share", headers={"X-Leadsheets-User": bo.user}).status == 409, "nor can a page that was someone else's")
link = anna.ask("POST", "/me/setlists/shared-gig/share").json()["path"]
ok(anna.get("/me/setlists/shared-gig/share").json()["path"] == link and '["shared-gig"]' in anna.get("/setlist").text
   and '"shared-gig"' not in bo.get("/setlist").text, "then their pages show it")
for someone, name in ((Browser(app), "a visitor"), (bo, "another member"), (Browser(app).admin(), "the admin")):
    page = someone.get(link)
    gig = gig_of(page)
    ok(page.status == 200 and gig["setlist"] == {"name": "Byfest", "date": "2030-05-01", "notes": "Kom til tiden", "rows": [
        {"type": "song", "id": "shared-one", "key": "D", "source": "local"}, {"type": "break"}, {"type": "song", "id": "version-a", "key": "", "source": "local"}]},
       f"{name} sees the setlist, and only the songs in it that are the member's")
    ok(gig["archive"] == {} and "Autumn" not in page.text and "Admins" not in page.text and gig["local"]["version-a"]["version_name"] == "Short", f"nothing of the admin's ({name})")
    ok("rrangements" not in page.text and 'id="gig-edit"' not in page.text and 'id="gig-link"' not in page.text, f"no arrangements, and nothing to change it with ({name})")
    ok(not re.search(f"{anna.user}|Anna|anna@|Intern|{SECRET}", page.text, re.I), f"nor whose it is, or anything else they have ({name})")
sheet = gig["local"]["shared-one"]
ok(sheet["elements"] == [{"type": "text", "text": "Delt akkord"}] and sheet["lyrics_url"] == "https://example.com/words" and "youtube_url" not in sheet
   and sheet["spotify_url"] == "https://JavaScript:alert(1)",
   "a link that would run a script isn't passed on")
visitor = Browser(app)
page = visitor.get(link + "/sheets/shared-one?key=D")
ok(page.status == 200 and "Delt akkord" in page.text and '"javascript:' not in page.text.lower() and '"canEdit":false' in page.text, "a song's sheet opens")
live = gig_of(visitor.get(link + "/live"))
ok(live["lyrics"]["local:shared-one"]["blocks"] == LINE and list(live["lyrics"]) == ["local:shared-one", "local:version-a"], "live mode has the lyrics")
pdf = visitor.get(link + "/lyrics")
ok(pdf.status == 200 and pdf.text.startswith("%PDF") and "Byfest, lyrics.pdf" in pdf.headers["Content-Disposition"], "and they're there as a PDF")
for path in ("/sheets/autumn-leaves", "/sheets/annas-own", PART, PART.replace("autumn-leaves", "version-a")):
    ok(visitor.get(link + path).status == 404, f"what isn't in the setlist, or is the admin's, isn't found {path}")
page = visitor.get(link)
ok("noindex" in page.headers["X-Robots-Tag"] and page.headers["Referrer-Policy"] == "no-referrer", "it stays out of search")

ok("Arrangements" in visitor.get(share).text and visitor.get(share + PART).status == 200, "the admin's share link still has its arrangements")

new = anna.ask("POST", "/me/setlists/shared-gig/share").json()["path"]
ok(new != link and visitor.get(link).status == 404 and visitor.get(new).status == 200, "a new link replaces the old")
ok(anna.delete("/me/setlists/shared-gig/share").status == 204 and visitor.get(new).status == 404 and visitor.get(new + "/live").status == 404 and visitor.get(new + "/lyrics").status == 404, "turned off, it opens nothing")
link = anna.ask("POST", "/me/setlists/shared-gig/share").json()["path"]
doc = anna.get("/me/setlists/shared-gig").json()
anna.delete("/me/setlists/shared-gig")
ok(visitor.get(link).status == 404, "nor does it when the setlist is deleted")
anna.put("/me/setlists/shared-gig", doc)
ok(visitor.get(link).status == 404 and anna.get("/me/setlists/shared-gig/share").json() == {"path": None}, "also if it comes back from a backup")

# Whatever is in a setlist, its page answers.
for rows in (5, "x", {"a": 1}, None):
    anna.put("/me/setlists/odd", {"name": {"a": 1}, "date": 5, "rows": rows})
    odd = anna.ask("POST", "/me/setlists/odd/share").json()["path"]
    ok(visitor.get(odd).status == 200 and visitor.get(odd + "/live").status == 200 and visitor.get(odd + "/lyrics").status == 404, f"also with {rows!r} for songs")
anna.put("/me/setlists/odd", {"name": "Long", "rows": [{"type": "song", "id": "shared-one", "source": "local"}] * 15_000})
ok(visitor.get(anna.ask("POST", "/me/setlists/odd/share").json()["path"] + "/lyrics").status == 400, "a PDF that would keep the server busy is refused")
last_link = anna.ask("POST", "/me/setlists/shared-gig/share").json()["path"]
ok({path: path.read_bytes() for path in admins} == admins, "and none of it touched the admin's things")

# ── Two people on one computer ──
ok(anna.put("/me/sheets/x", docs["sheets"], headers={"X-Leadsheets-User": bo.user}).status == 409, "a page that was someone else's can't save")
ok(anna.get("/me/sheets", headers={"X-Leadsheets-User": bo.user}).status == 409 and anna.get("/me/sheets", headers={"X-Leadsheets-User": ""}).status == 409, "or read, nor one that doesn't say whose it is")
shared = Browser(app).admin()
ok(shared.whose() == "admin", "the admin logs in,")
shared.log_in(mails, "bo@example.com")
ok(shared.whose() == bo.user and shared.get("/arrangements").status == 404, "then a member, who isn't the admin,")
before = dict(shared.cookies)
shared.admin()
ok(shared.whose() == "admin", "then the admin again,")
shared.cookies = {k: v for k, v in before.items() if k == "login"}
ok(shared.whose() is None, "and the member's login is over")

# ── What other sites can make a browser do ──
for site in ("cross-site", "same-site"):
    ok(anna.put("/me/sheets/x", docs["sheets"], headers={"Sec-Fetch-Site": site}).status == 403
       and anna.ask("POST", "/account/logout-everywhere", headers={"Sec-Fetch-Site": site}).status == 403, f"nothing is done from another site ({site})")
ok(anna.put("/me/sheets/x", docs["sheets"], headers={"Sec-Fetch-Site": "same-origin"}).status == 200, "but from the site itself")
ok(anna.put("/me/sheets/big", {"title": "x", "elements": ["x" * 1_100_000]}).status == 400 and Browser(app).ask("POST", "/login", body="email=" + "x" * 2_100_000, headers={"Content-Type": "application/x-www-form-urlencoded"}).status == 400, "too much is refused")

# ── Limits ──
flooder = Browser(app)
answers = [flooder.post("/login", email="victim@example.com") for _ in range(6)]
ok([a.status for a in answers] == [303] * 5 + [400] and "in an hour" in answers[-1].text, "5 mails an hour to one address")
ok(Browser(app).post("/login", email="victim@example.com").status == 400, "whoever asks")
one_ip = [Browser(app, ip="10.9.9.9") for _ in range(21)]
answers = [b.post("/login", email=f"v{i}@example.com").status for i, b in enumerate(one_ip)]
ok(answers == [303] * 20 + [400], "20 from one IP address")
guess = Browser(app).sign_up(mails, "guess@example.com", "guess")
wrong = 0
for _ in range(4):
    guesser = Browser(app)
    guesser.post("/login", email="guess@example.com")
    code = mails.code("guess@example.com")
    for _ in range(5):
        wrong += guesser.post("/login/code", code="000000" if code != "000000" else "111111").status == 400
answer = guesser.post("/login/code", code=code)
ok(wrong == 20 and answer.status == 400, "20 wrong codes a day for one address, over all its mails")
ok(Browser(app).post(mails.link("guess@example.com")).to == "/account/move", "the link still works then")

# ── When mail doesn't work ──
mails.down = True
answer = Browser(app).post("/login", email="late@example.com")
ok(answer.status == 400 and "be sent" in answer.text and 'value="late@example.com"' in answer.text, "it says so when a mail can't be sent")
mails.down = False

# ── The account page ──
ok(anna.post("/account/username", username="bob").status == 400 and anna.post("/account/username", username="Anna_2").to == "/account?done=username", "the username can be changed, not to someone else's")
ok(anna.post("/account/email", email="anna@example.com").status == 400 and anna.post("/account/email", email="nope").status == 400, "the address only to another one")
def leave(who, now, new):
    """Asks for another address, and types the code from the one there is."""
    who.post("/account/email", email=new)
    return who.post("/account/email/code", code=mails.code(now))


carla = Browser(app).sign_up(mails, "carla@example.com", "carla")
sent = len(mails.mails)
carla.post("/account/email", email="thief@example.com")
ok([m["to"][0]["email"] for m in mails.mails[sent:]] == ["carla@example.com"] and "Export a backup" in carla.get("/account/email").text,
   "a new address takes a code from the one there is, so an open computer isn't enough")
ok(carla.post("/account/email/code", code="000000" if mails.code("carla@example.com") != "000000" else "111111").status == 400 and len(mails.mails) == sent + 1, "without it the new one gets nothing")
leave(carla, "carla@example.com", "bo@example.com")
ok("already an account" in carla.post("/account/email/code", code=mails.code("bo@example.com")).text, "not to one with an account")
leave(anna, "anna@example.com", "anna@new.example.com")
ok("anna@new.example.com" in anna.get("/account/email").text and "anna@example.com" in anna.get("/account").text, "it isn't changed before the code is typed")
ok(anna.post("/account/email/code", code=mails.code("anna@new.example.com")).to == "/account?done=email" and "anna@new.example.com" in anna.get("/account").text, "then it is")
ok("another email address" in mails.last("anna@example.com")["text"], "and the old address gets a mail")
ok(anna.get("/account?done=<script>").text.count("<script>") == anna.get("/account").text.count("<script>"), "nothing from the address bar gets into the page")

second = Browser(app).log_in(mails, "anna@new.example.com")
ok(second.get("/me/sheets/annas-own").json()["title"] == SECRET, "another device has the same")
anna.post("/account/logout-everywhere")
ok(anna.whose() is None and second.whose() is None and second.get("/me/sheets/annas-own").status == 403, "log out everywhere does")
anna.log_in(mails, "anna@new.example.com")

folder = data / "accounts" / anna.user
found = on_disk(data, SECRET, "Skjult akkord", "Skjult kunstner", "Skjult linje", "Skjult note", *anna.cookies.values(), mails.code("anna@new.example.com"), last_link.split("/")[-1])
ok(not found, f"nothing a member saved, no login and no share link can be read on the disk {found}")
ok(visitor.get(last_link).status == 200, "(the share link works until then)")

anna.post("/account/delete")
ok(anna.get("/account/delete").status == 200 and folder.exists(), "deleting asks for a code first")
code = mails.code("anna@new.example.com")
ok(bo.post("/account/delete/code", code=code).to == "/account" and folder.exists() and bo.whose() == bo.user, "nobody else can use it")
answer = anna.post("/account/delete/code", code=code)
ok(answer.status == 200 and "is deleted" in answer.text and not folder.exists() and anna.whose() is None, "then it's gone")
ok(visitor.get(last_link).status == 404, "and so is what they shared")
ok(not on_disk(data / "accounts", "anna@new.example.com", "Anna_2") and "has been deleted" in mails.last("anna@new.example.com")["text"], "from the database too, and a mail says so")
ok(bo.whose() == bo.user, "and nobody else is")
ok({path: path.read_bytes() for path in admins} == admins, "the admin's things are still as they were")
log = app.stop()
ok(not re.search(r"@example|@new|10\.\d+\.\d+\.\d+|login/link/\S|Traceback", log), f"the log has no addresses, links or errors:\n{log[-1500:]}")

# ── By invitation, and closed ──
app = App(data, DATA_KEY=KEY, SIGNUPS="invite", INVITE_CODE="come-in,other", **MAIL)
ok(bo.cookies and Browser(app) and setattr(bo, "app", app) is None and bo.whose() == bo.user, "logins last through a restart")
stranger = Browser(app)
page = stranger.get("/login")
ok("by invitation" in page.text and "come-in" not in page.text and "make an account" not in stranger.get("/sheets").text, "it says that accounts are by invitation")
sent = len(mails.mails)
answer = stranger.post("/login", email="stranger@example.com")
ok(answer.to == "/login/code" and len(mails.mails) == sent + 1 and "by invitation" in mails.last("stranger@example.com")["text"] and "login/link" not in mails.last("stranger@example.com")["text"], "a stranger gets the same page, and a mail that says so")
ok(stranger.post("/login", email="stranger@example.com", invite="wrong").to == "/login/code" and "login/link" not in mails.last("stranger@example.com")["text"], "also with a wrong invitation")
friend = Browser(app)
ok("invited" in friend.get("/login?invite=come-in").text and 'value="come-in"' in friend.get("/login?invite=come-in").text, "an invitation is recognised")
friend.sign_up(mails, "friend@example.com", "friend", invite="come-in")
ok(friend.whose() == friend.user, "and makes an account")
app.stop()
app = App(data, DATA_KEY=KEY, **MAIL)
ok(Browser(app).post("/login", email="late@example.com", invite="come-in").to == "/login/code" and "login/link" not in mails.last("late@example.com")["text"], "when it's off nobody new gets in")
friend.app = app
friend.post("/logout")
ok(friend.log_in(mails, "friend@example.com").whose() == friend.user, "but those who have an account do")
app.stop()

# ── With https, as on the server ──
app = App(data, DATA_KEY=KEY, SIGNUPS="open", SECURE_COOKIES="1", **MAIL)
answer = Browser(app).post("/login", email="secure@example.com")
ok(any(c.startswith("__Host-login-ask=") and "Secure" in c and "Path=/" in c and "Domain" not in c for c in answer.cookies), "the login cookies are locked to the site")
app.stop()
finish()
