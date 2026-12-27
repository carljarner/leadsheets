"""Commands for whoever runs the site, about the members' accounts. On the
server, in the app's container (README, "Accounts"):

    python manage.py accounts                      who there are, and the space they use
    python manage.py check                         whether every record can be opened
    python manage.py email <email or name> <new>   gives an account another address
    python manage.py delete <email or name>        deletes an account and all in it
    python manage.py copy-database <file>          a whole copy, for the backup

None of them shows what anyone has saved, and there is to be none that does.
"""

import sys
from pathlib import Path

import accounts
import user_store
from errors import Refused


def _find(name: str) -> dict:
    for account in accounts.everyone():
        if name.lower() in (account["email"], account["username"].lower()):
            return account
    sys.exit(f"There's no account called {name}.")


def _records(account: dict) -> int:
    return sum(1 for _ in accounts.folder(account["id"]).glob("*/*.enc"))


def show() -> None:
    everyone = accounts.everyone()
    total = 0
    for account in everyone:
        size = user_store.space_used(account["id"])
        total += size
        print(
            f"{account['username']:<20}  {account['email']:<40}  made {account['created_on']}"
            f"  used {account['last_used_on']}  {_records(account):>5} records  {size / 1e6:6.1f} MB"
        )
    print(f"{len(everyone)} accounts, {total / 1e6:.1f} MB. SIGNUPS={accounts.SIGNUPS}")


def check() -> None:
    bad = 0
    for account in accounts.everyone():
        damaged = user_store.damaged(account["id"])
        bad += damaged
        if damaged:
            print(f"{account['username']}: {damaged} of {_records(account)} records can't be opened")
    sys.exit("Something is damaged. Restore those from a backup." if bad else "Every record can be opened.")


def set_email(name: str, email: str) -> None:
    account = _find(name)
    print(f"Whoever has {email} gets into {account['username']}'s account with everything in it.")
    if input("Are you sure who they are? Type yes: ") != "yes":
        sys.exit("Nothing is changed.")
    accounts.set_email(account["id"], accounts.clean_email(email))
    accounts.log_out_everywhere(account["id"])
    print("Changed, and logged out everywhere.")


def delete(name: str) -> None:
    account = _find(name)
    print(f"This deletes {account['username']} ({account['email']}) and {_records(account)} records for good.")
    if input("Type the username to go on: ") != account["username"]:
        sys.exit("Nothing is deleted.")
    accounts.delete(account["id"])
    print("Deleted.")


COMMANDS = {
    "accounts": (show, 0),
    "check": (check, 0),
    "email": (set_email, 2),
    "delete": (delete, 1),
    "copy-database": (lambda file: accounts.copy_database(Path(file)), 1),
}

if __name__ == "__main__":
    command, *values = sys.argv[1:] or [""]
    run, count = COMMANDS.get(command, (None, 0))
    if run is None or len(values) != count:
        sys.exit(__doc__)
    if not accounts.on():
        sys.exit("The site has no accounts (DATA_KEY isn't set).")
    try:
        run(*values)
    except Refused as exc:
        sys.exit(str(exc))
