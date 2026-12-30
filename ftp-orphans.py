"""List (and optionally delete) files on the FTP server that are not part of the local site build.

Credentials come from ~/.netrc (same as deploy.py), so they never appear on the command line.

Usage: python3 -I ftp-orphans.py <ftp-host> <remote-dir> --site <folder> --login <user> [--keep <prefix> ...] [--delete]
  remote-dir: the folder on the server that mirrors <folder> (e.g. / for 42volt, /wordpress/new for the campuswoche test)
  --keep:     remote paths (relative to remote-dir) that are never touched, e.g. .well-known or stats
  --delete:   actually delete the listed files and then remove directories that became empty
Without --delete it only prints what would be removed.
"""
import ftplib
import os
import sys

host, remote = sys.argv[1], "/" + sys.argv[2].strip("/")
remote = remote.rstrip("/") or "/"
site = os.path.join(os.path.dirname(os.path.abspath(__file__)), sys.argv[sys.argv.index("--site") + 1])
login = sys.argv[sys.argv.index("--login") + 1]
keep = [sys.argv[i + 1].strip("/") for i, a in enumerate(sys.argv) if a == "--keep"]
delete = "--delete" in sys.argv
# the images site keeps photos and settings only on the server: never treat them as leftovers
if os.path.basename(site.rstrip("/")) == "images":
    keep += [p for b in ("", "new/") for p in (b + "data", b + "config.php")] + ["old", ".well-known"]

local = set()
for d, _, files in os.walk(site):
    for f in files:
        if f != ".DS_Store":
            local.add(os.path.relpath(os.path.join(d, f), site).replace(os.sep, "/"))

auth = None
# the netrc module keeps only one entry per host; read all entries to find the wanted login
with open(os.path.expanduser("~/.netrc")) as fh:
    tok = fh.read().split()
i = 0
while i < len(tok):
    if tok[i] == "machine" and tok[i + 1] == host:
        entry, j = {}, i + 2
        while j < len(tok) and tok[j] != "machine":
            entry[tok[j]] = tok[j + 1]
            j += 2
        if entry.get("login") == login:
            auth = entry
            break
        i = j
    else:
        i += 1
if not auth:
    sys.exit(f"no ~/.netrc entry for {login}@{host}")

ftp = ftplib.FTP_TLS(host, timeout=60)
ftp.login(auth["login"], auth["password"])
ftp.prot_p()

remote_files, remote_dirs = [], []


def walk(path, rel):
    for name, facts in ftp.mlsd(path, facts=["type"]):
        if name in (".", ".."):
            continue
        r = f"{rel}/{name}".lstrip("/")
        if any(r == k or r.startswith(k + "/") for k in keep):
            continue
        full = f"{path.rstrip('/')}/{name}"
        if facts.get("type") == "dir":
            remote_dirs.append((full, r))
            walk(full, r)
        elif facts.get("type") == "file":
            remote_files.append((full, r))


walk(remote, "")
orphans = [(full, r) for full, r in remote_files if r not in local]
print(f"{len(remote_files)} files on the server, {len(local)} in {os.path.basename(site)}, {len(orphans)} not in the build")
for _, r in sorted(orphans, key=lambda x: x[1]):
    print("  ", r)

if delete and orphans:
    for full, r in orphans:
        ftp.delete(full)
    # remove directories that are empty now (deepest first)
    removed = 0
    for full, r in sorted(remote_dirs, key=lambda x: -x[1].count("/")):
        try:
            if not [n for n in ftp.nlst(full) if os.path.basename(n) not in (".", "..")]:
                ftp.rmd(full)
                removed += 1
        except ftplib.error_perm:
            pass
    print(f"deleted {len(orphans)} files, removed {removed} empty directories")
ftp.quit()
