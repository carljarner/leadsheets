"""accounts.py, vault.py and user_store.py by themselves, with a clock that
can be moved."""

import logging
import os
import shutil
import sys
import threading

sys.path.insert(0, os.path.dirname(__file__))
from helpers import KEY, REPO, TMP, finish, ok, on_disk, refuses

os.environ |= {"DATA_DIR": str(TMP / "data"), "DATA_KEY": KEY, "SIGNUPS": "open"}
sys.path.insert(0, str(REPO))
import accounts
import data_store
import shares
import user_store
import vault
from errors import NotFound, Refused

logging.disable()  # a damaged record is logged, and there is one below
clock = [1_800_000_000]
accounts._now = lambda: clock[0]
DAY = 86400
accounts.start()


def sign_up(email, username):
    _, code = accounts.ask("login", email, email, may_sign_up=True)
    assert accounts.log_in_with_code(email, code) is None
    return accounts.sign_up(email, username)


def who(token):
    account, _ = accounts.by_session(token)
    return account and account["username"]


# ── Codes and links ──
link, code = accounts.ask("login", "browser-1", "anna@example.com", True)
wrong = f"{(int(code) + 1) % 1_000_000:06d}"
ok(refuses(lambda: accounts.log_in_with_code("browser-2", code), Refused), "a code only works in the browser that asked")
ok(refuses(lambda: accounts.log_in_with_code("browser-1", wrong), accounts.WrongCode), "a wrong code is refused")
ok(refuses(lambda: accounts.log_in_with_code("browser-1", ""), accounts.WrongCode), "no code is a wrong code")
ok(refuses(lambda: accounts.sign_up("browser-1", "anna"), Refused), "no account before the address is proven")
ok(accounts.log_in_with_code("browser-1", f" {code[:3]} {code[3:]} ") is None, "the right code, with spaces, leads to picking a name")
ok(refuses(lambda: accounts.log_in_with_code("browser-1", code), Refused), "and works once")
ok(accounts.link_email(link) is None, "and so does its link")
anna = accounts.sign_up("browser-1", "Anna")
ok(who(anna) == "Anna", "signing up logs in")
ok(refuses(lambda: accounts.sign_up("browser-1", "anna2"), Refused), "one proven address makes one account")

link, code = accounts.ask("login", "b", "anna@example.com")
for i in range(accounts._CODE_TRIES):
    ok(refuses(lambda: accounts.log_in_with_code("b", wrong if wrong != code else "000000"), accounts.WrongCode), f"wrong try {i + 1}")
ok(refuses(lambda: accounts.log_in_with_code("b", code), Refused), "after 5 wrong tries the right code is refused too")
ok(accounts.link_email(link) == "anna@example.com" and accounts.link_email(link) == "anna@example.com", "looking at a link doesn't use it up")
token = accounts.log_in_with_link(link, "phone")
ok(who(token) == "Anna", "the link still logs in")
ok(refuses(lambda: accounts.log_in_with_link(link, "phone"), Refused), "once")

link, code = accounts.ask("login", "stranger", "anna@example.com")
accounts.log_in_with_link(link, "annas-phone")
ok(refuses(lambda: accounts.log_in_with_code("stranger", code), Refused) and accounts.asked_for("login", "stranger") is None,
   "a link opened elsewhere doesn't let the browser that asked in")
link, code = accounts.ask("login", "stranger", "new@example.com", True)
accounts.log_in_with_link(link, "news-phone")
ok(accounts.signing_up("stranger") is None and accounts.signing_up("news-phone") == "new@example.com", "nor when it's for a new account")

link, code = accounts.ask("login", "c", "anna@example.com")
clock[0] += 15 * 60
ok(refuses(lambda: accounts.log_in_with_code("c", code), Refused) and accounts.link_email(link) is None, "both stop after 15 minutes")
ok(refuses(lambda: accounts.log_in_with_link(link, "c"), Refused), "also for a link that was open already")
first, first_code = accounts.ask("login", "d", "anna@example.com")
second, second_code = accounts.ask("login", "d", "anna@example.com")
ok(accounts.link_email(first) is None and who(accounts.log_in_with_code("d", second_code)) == "Anna", "asking again replaces the one before")

_, code = accounts.ask("login", "e", "nobody@example.com", False)
ok(refuses(lambda: accounts.log_in_with_code("e", code), Refused) and accounts.signing_up("e") is None, "who may not sign up can't, even with the code")
_, code = accounts.ask("delete", "account x", "anna@example.com")
ok(refuses(lambda: accounts.log_in_with_code("account x", code), Refused), "a code for deleting doesn't log in")

# ── Usernames and addresses ──
sign_up("bo@example.com", "bo_1")
for name in ("ANNA", "anna", "Admin", "ab", "a" * 21, "-anna", "an na", "ånna", "<b>x</b>", "", "Leadsheets"):
    ok(refuses(lambda: sign_up(f"{abs(hash(name))}@example.com", name), Refused), f"the name {name!r} is refused")
for email in ("", "x", "a@b", "a b@example.com", "a@example.com\nBcc: x@example.com", "a@example.com,b@example.com", "å@example.com", "a" * 250 + "@example.com"):
    ok(refuses(lambda: accounts.clean_email(email), Refused), f"the address {email[:30]!r} is refused")
ok(accounts.clean_email("  Anna@Example.COM ") == "anna@example.com", "capitals in an address don't matter")

results = []
asks = [f"r{i}" for i in range(20)]
for a in asks:
    _, code = accounts.ask("login", a, f"{a}@example.com", True)
    accounts.log_in_with_code(a, code)
def race(a):
    try:
        results.append(accounts.sign_up(a, "Wanted"))
    except Refused:
        pass
threads = [threading.Thread(target=race, args=(a,)) for a in asks]
[t.start() for t in threads]; [t.join() for t in threads]
ok(len(results) == 1, f"of 20 who want the same name at the same moment one gets it ({len(results)})")

bo = accounts.by_email("bo@example.com")
_, code = accounts.ask("email", f"account {bo['id']}", "anna@example.com")
ok(refuses(lambda: accounts.change_email(bo["id"], code), Refused, saying="already an account"), "an address with an account can't be taken over")
_, code = accounts.ask("email", f"account {bo['id']}", "bo@new.example.com")
ok(refuses(lambda: accounts.change_email(accounts.by_email("anna@example.com")["id"], code), Refused), "nor can someone else use the code")
accounts.change_email(bo["id"], code)
ok(accounts.by_email("bo@example.com") is None and accounts.by_email("bo@new.example.com")["id"] == bo["id"], "a new address replaces the old one")
_, code = accounts.ask("leave", f"account {bo['id']}", "bo@new.example.com", new_email="x@example.com")
ok(refuses(lambda: accounts.change_email(bo["id"], code), Refused), "the code from the old address isn't one from the new")
ok(accounts.leave_email(bo["id"], code) == "x@example.com" and accounts.by_email("bo@new.example.com")["id"] == bo["id"], "it only leads on to the new one")
accounts.rename(bo["id"], "BO_1")
ok(refuses(lambda: accounts.rename(bo["id"], "anna"), Refused), "renaming to someone else's name is refused, to other capitals isn't")

# ── How long a login lasts ──
token = sign_up("cyd@example.com", "cyd")
for _ in range(5):
    clock[0] += 80 * DAY
    account, renewed = accounts.by_session(token)
    ok(account and renewed, "every visit within 90 days makes it last longer")
ok(not accounts.by_session(token)[1], "but only once a day")
ok(accounts.by_email("cyd@example.com")["last_used_on"] == accounts._today(), "the day it was last used is kept")
clock[0] += 90 * DAY
ok(accounts.by_session(token) == (None, False), "after 90 days without a visit it's over")
one, two = [accounts._log_in(accounts._hash(x)) for x in "xy" if accounts.ask("login", x, "cyd@example.com")]
accounts.log_out(one)
ok(who(one) is None and who(two) == "cyd", "logging out logs out one device")
accounts.log_out_everywhere(accounts.by_email("cyd@example.com")["id"])
ok(who(two) is None, "logging out everywhere all of them")

# ── Records ──
anna, bo = accounts.by_email("anna@example.com")["id"], bo["id"]
SECRET = "Hemmelig sang æøå"
sheet = {"title": SECRET, "elements": [{"text": "Skjult akkord"}]}
user_store.save_doc(anna, "sheets", "one", sheet)
user_store.save_doc(anna, "lyrics", "one", {"title": SECRET, "blocks": [{"type": "line", "runs": [{"text": "Skjult linje"}]}]})
user_store.save_doc(bo, "sheets", "one", {"title": "Bo's"})
ok(user_store.get_doc(anna, "sheets", "one")["elements"] == sheet["elements"], "what's saved comes back")
ok(user_store.get_doc(bo, "sheets", "one")["title"] == "Bo's", "the same id is another record for someone else")
ok(refuses(lambda: user_store.get_doc(bo, "lyrics", "one"), NotFound), "and theirs isn't found")
ok("elements" not in user_store.summaries(anna, "sheets")[0], "lists leave out the long fields")
found = on_disk(TMP / "data", SECRET, "Hemmelig", "Skjult akkord", "Skjult linje", link, code)
ok(not found, f"nothing of it can be read on the disk {found}")
ok(not any(str(accounts.FOLDER) in str(path) for path in data_store._parsed), "or is kept in memory")
for bad in ("../../x", "..", "a/b", "", "A", "x.enc"):
    ok(refuses(lambda: user_store.get_doc(anna, "sheets", bad), NotFound), f"the id {bad!r} names nothing")
for bad in ("../users/admin", "admin/..", "", "x" * 20):
    ok(refuses(lambda: user_store.list_docs(bad, "sheets"), ValueError), f"the account {bad!r} names nothing")

one, other = accounts.folder(anna) / "sheets/one.enc", accounts.folder(bo) / "sheets/one.enc"
kept = other.read_bytes()
shutil.copy(one, other)
ok(refuses(lambda: user_store.get_doc(bo, "sheets", "one"), vault.Damaged), "a file moved to another account doesn't open")
other.write_bytes(kept)
shutil.copy(one, one.with_name("two.enc"))
ok(refuses(lambda: user_store.get_doc(anna, "sheets", "two"), vault.Damaged), "nor under another name")
ok(len(user_store.list_docs(anna, "sheets")) == 1 and user_store.damaged(anna) == 1, "the others in the list still do")
one.with_name("two.enc").unlink()
sealed = bytearray(one.read_bytes()); sealed[-1] ^= 1
ok(refuses(lambda: vault.unseal(anna, "sheets/one", bytes(sealed)), vault.Damaged), "nor when a bit of it is changed")
ok(vault.seal(anna, "x", b"same") != vault.seal(anna, "x", b"same"), "the same content is never sealed the same way twice")

one.write_bytes(b"\x01broken")
user_store.save_doc(anna, "sheets", "one", sheet)
ok(user_store.get_doc(anna, "sheets", "one")["title"] == SECRET, "a damaged record can be saved over")
for user in (anna, user_store.ADMIN):
    ok(refuses(lambda: user_store.save_doc(user, "sheets", "half", {"title": "half an emoji \ud83d"}), Refused), "what can't be written is refused, not an error")

user_store.MAX_RECORDS = 3
for i in range(2):
    user_store.save_doc(anna, "setlists", f"s{i}", {"name": "x"})
user_store.save_doc(anna, "setlists", "s2", {"name": "x"})
ok(refuses(lambda: user_store.save_doc(anna, "setlists", "s3", {"name": "x"}), Refused), "there's a most records")
user_store.save_doc(anna, "setlists", "s2", {"name": "changed"})
ok(user_store.get_doc(anna, "setlists", "s2")["name"] == "changed", "at which those there are can still be changed")
user_store.MAX_BYTES = user_store.space_used(anna) + 100
ok(refuses(lambda: user_store.save_doc(anna, "setlists", "s2", {"name": "x" * 500}), Refused, saying="full"), "and a most space")

# ── Share links ──
TOKEN = shares.create(bo, "gig")
ok(shares.resolve(TOKEN) == (bo, "gig") and shares.token_for(bo, "gig") == TOKEN and shares.shared_ids(bo) == ["gig"], "a setlist's link can be found and shown again")
annas = shares.create(anna, "gig")
ok(shares.token_for(anna, "gig") == annas != TOKEN and shares.token_for(user_store.ADMIN, "gig") is None, "the same id is another setlist for someone else")
shares.revoke(anna, "gig")
ok(refuses(lambda: shares.resolve(annas), NotFound) and shares.resolve(TOKEN) == (bo, "gig"), "and turning one off leaves the other")
annas = shares.create(anna, "gig")
ok(not on_disk(data_store.DATA_DIR, TOKEN, annas), "no link can be read on the disk")
with accounts._change() as db:
    db.execute("UPDATE shares SET token = (SELECT token FROM shares WHERE account_id = ?) WHERE account_id = ?", (anna, bo))
ok(refuses(lambda: shares.token_for(bo, "gig"), vault.Damaged), "a link put in someone else's place isn't shown to them")
TOKEN = shares.create(bo, "gig")

# ── Deleting ──
backup = TMP / "backup"
shutil.copytree(accounts.FOLDER, backup)
_, code = accounts.ask("delete", f"account {anna}", "anna@example.com")
accounts.ask("login", "z", "anna@example.com")
session = accounts.log_in_with_link(accounts.ask("login", "q", "anna@example.com")[0], "q")
accounts.ask("login", "z", "anna@example.com")
ok(refuses(lambda: accounts.delete_with_code(bo, code), Refused) and accounts.exists(bo), "someone else can't use the code to delete")
accounts.delete_with_code(anna, code)
ok(not accounts.exists(anna) and who(session) is None and not accounts.folder(anna).exists(), "the account, its logins and its folder are gone")
ok(refuses(lambda: shares.resolve(annas), NotFound) and shares.resolve(TOKEN) == (bo, "gig"), "its share links open nothing any more, and nobody else's are gone")
ok(refuses(lambda: shares.create(anna, "gig"), NotFound), "and it can't make another")
found = on_disk(accounts.FOLDER, "anna@example.com", "Anna", anna)
ok(not found, f"and nothing of it is left in the database {found}")
ok(accounts.exists(bo) and user_store.get_doc(bo, "sheets", "one"), "the others are still there")
ok(refuses(lambda: user_store.save_doc(anna, "sheets", "late", sheet), NotFound) and not accounts.folder(anna).exists(),
   "a save that was on its way doesn't bring the folder back")
ok(sign_up("anna@example.com", "Anna") and accounts.by_email("anna@example.com")["id"] != anna, "the name and address are free again, for a new account")

shutil.rmtree(accounts.FOLDER)
shutil.copytree(backup, accounts.FOLDER)
ok(accounts.exists(anna) and accounts.folder(anna).exists(), "(a backup brings it back)")
accounts.start()
ok(not accounts.exists(anna) and not accounts.folder(anna).exists() and accounts.exists(bo), "and the next start deletes it again, and only that")

cy = accounts.by_email("cyd@example.com")["id"]
user_store.save_doc(cy, "sheets", "one", sheet)
real, accounts._remove = accounts._remove, lambda account_id: (_ for _ in ()).throw(OSError("the server stopped"))
ok(refuses(lambda: accounts.delete(cy), OSError) and accounts.folder(cy).exists(), "(stopped halfway)")
accounts._remove = real
accounts.start()
ok(not accounts.exists(cy) and not accounts.folder(cy).exists(), "what was stopped halfway is finished by the next start")

lost = accounts.FOLDER / ("ab" * 10) / "sheets"
lost.mkdir(parents=True)
accounts.start()
ok(lost.exists(), "a folder that has no account isn't touched: the database may be what was lost")
clock[0] += 41 * DAY
accounts.start()
ok(data_store.load_json(accounts._DELETED) == {}, "the ids of deleted accounts are forgotten after 40 days")

copy = TMP / "copy.db"
accounts.copy_database(copy)
accounts._DB, live = copy, accounts._DB
ok(accounts.exists(bo), "the copy for the backup has the accounts")
accounts._DB = live
finish()
