"""Create images/config.php for the server and generate all secrets.

Usage: python3 -I images/tools/make-config.py [--old-database]
  --old-database: take the database login of the old picture site from backups/bilder-2026-12-30/inc/db.php (nothing is shown)
  without it, the login is asked for (password hidden)
The file is ignored by git and by deploy.py. It is uploaded once by hand, see the printed command.
"""
import getpass
import os
import re
import secrets
import sys

here = os.path.dirname(os.path.abspath(__file__))
target = os.path.join(here, "..", "config.php")
EVENT = "7529288689089820077"


def php(s):
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def ask(text, hidden=False):
    v = (getpass.getpass if hidden else input)(text + ": ").strip()
    return v or sys.exit("Nothing entered, no file written.")


if __name__ == "__main__":
    if os.path.exists(target):
        sys.exit("images/config.php exists already. Its 'secret' must not change once people have logged in, so it is not overwritten.")
    path = os.path.expanduser("~/.config/eventfrog/token")
    token = open(path, encoding="utf-8").read().strip() if os.path.exists(path) else sys.exit("~/.config/eventfrog/token is missing")
    if "--old-database" in sys.argv:
        old = open(os.path.join(here, "../../backups/bilder-2026-12-30/inc/db.php"), encoding="utf-8").read()
        m = re.search(r"^\s*\$db\s*=\s*new mysqli\(" + r"\s*,\s*".join([r"'((?:[^'\\]|\\.)*)'"] * 4) + r"\)", old, re.M)
        if not m:
            sys.exit("No database login found in the backup.")
        host, user, password, name = (re.sub(r"\\([\\'])", r"\1", x) for x in m.groups())
    else:
        host = ask("Database host (konsoleH, for example sql123.example.com)")
        name = ask("Database name")
        user = ask("Database user")
        password = ask("Database password (hidden)", True)
    if re.search(r"[;\s]", host + name):
        sys.exit("Host or name contains characters that are not possible there.")
    setup, show = secrets.token_urlsafe(18), secrets.token_urlsafe(18)
    t = open(os.path.join(here, "..", "config.example.php"), encoding="utf-8").read()
    for a, b in [
        ("// Copy to config.php on the server and fill in. config.php is never committed.", "// Created by tools/make-config.py. Contains secrets: never commit or share this file."),
        ("'mysql:host=DB_HOST;dbname=DB_NAME;charset=utf8mb4'", php(f"mysql:host={host};dbname={name};charset=utf8mb4")),
        ("'DB_USER'", php(user)), ("'DB_PASSWORD'", php(password)),
        ("'secret' => ''", "'secret' => " + php(secrets.token_hex(32))),
        ("'setup_key' => ''", "'setup_key' => " + php(setup)),
        ("'token' => '', 'event' => ''", f"'token' => {php(token)}, 'event' => '{EVENT}'"),
        ("'show_key' => ''", "'show_key' => " + php(show)),
    ]:
        if t.count(a) != 1:
            sys.exit("config.example.php does not match this script: " + a[:30])
        t = t.replace(a, b)
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(t)
    print("\nimages/config.php written. Upload it with:\n")
    print("  curl --netrc --ssl-reqd -T images/config.php ftp://<ftp-user>@<ftp-host>/config.php\n")
    print("Keep in your password manager:")
    print("  Setup key (once, for /setup):", setup)
    print("  Monitor address: https://bilder.campuswoche.de/show?lang=de&key=" + show)
