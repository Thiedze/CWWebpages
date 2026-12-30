"""Upload a static site via FTPS: only new or changed files, several at once.

Credentials are read by curl from ~/.netrc, so they never appear on the
command line or in this script.

Usage: python3 -I deploy.py <ftp-host> <remote-dir> --site <folder> [--login <user>]
                            [--jobs N] [--all] [--mark-uploaded] [--implicit]
  remote-dir:      the web root as seen by the FTP login
  --site:          folder to upload, relative to this script (42volt/42volt-modern or campuswoche/campuswoche-modern)
  --login:         FTP user; picks that user's entry in ~/.netrc when the host has several
  --jobs:          parallel transfers (default 6)
  --all:           upload every file, not only the changed ones
  --mark-uploaded: upload nothing, just record the current files as uploaded
                   (use once when the server is known to match the local folder)
  --implicit:      use implicit FTPS (port 990) instead of explicit (port 21)

What was uploaded is remembered per login, host and remote folder in .deploy-state/
(content hashes). Delete that file or pass --all if the server was changed by hand.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
host, remote = sys.argv[1], "/" + sys.argv[2].strip("/")
implicit = "--implicit" in sys.argv
scheme = "ftps" if implicit else "ftp"
if "--site" not in sys.argv:
    sys.exit("--site <folder> is missing")
folder = sys.argv[sys.argv.index("--site") + 1]
site = os.path.join(HERE, folder)
if not os.path.isdir(site):
    sys.exit(f"folder not found: {site}")
login = sys.argv[sys.argv.index("--login") + 1] if "--login" in sys.argv else None
jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 6
userpart = urllib.parse.quote(login, safe="") + "@" if login else ""

state_dir = os.path.join(HERE, ".deploy-state")
state_file = os.path.join(state_dir, f"{login or 'default'}@{host}{remote.replace('/', '_')}.json")
state = {} if "--all" in sys.argv or not os.path.exists(state_file) else json.load(open(state_file))


def sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


ignore_file = os.path.join(site, ".deployignore")   # optional: paths inside the site that are never uploaded
ignored = [l.strip().strip("/") for l in open(ignore_file)] if os.path.exists(ignore_file) else []
ignored = [i for i in ignored if i and not i.startswith("#")]

current = {}
for d, _, files in os.walk(site):
    for f in files:
        if f != ".DS_Store":
            local = os.path.join(d, f)
            rel = os.path.relpath(local, site).replace(os.sep, "/")
            if not any(rel == i or rel.startswith(i + "/") for i in ignored):
                current[rel] = sha1(local)


def save(st):
    os.makedirs(state_dir, exist_ok=True)
    json.dump(st, open(state_file, "w"), indent=0, sort_keys=True)


if "--mark-uploaded" in sys.argv:
    save(current)
    print(f"Recorded {len(current)} files as uploaded ({os.path.relpath(state_file, HERE)})")
    sys.exit(0)

todo = sorted(rel for rel, h in current.items() if state.get(rel) != h)
if not todo:
    print(f"Nothing to upload: all {len(current)} files are unchanged.")
    sys.exit(0)

by_url, lines = {}, []
for rel in todo:
    url = f"{scheme}://{userpart}{host}{urllib.parse.quote(remote.rstrip('/') + '/' + rel)}"
    by_url[url] = rel
    lines.append(f'upload-file = "{os.path.join(site, rel)}"\nurl = "{url}"\n')

with tempfile.NamedTemporaryFile("w", suffix=".curlrc", delete=False) as cfg:
    cfg.write("".join(lines))

print(f"Uploading {len(todo)} of {len(current)} files (changed or new) to {scheme}://{userpart}{host}{remote}, {jobs} at a time ...", flush=True)
t0 = time.time()
cmd = ["curl", "--netrc", "--ssl-reqd", "--ftp-create-dirs", "--ftp-pasv",
       "-sS", "--retry", "2", "--parallel", "--parallel-max", str(jobs), "-K", cfg.name,
       "-w", "%{response_code} %{url_effective}\n"]
res = subprocess.run(cmd, capture_output=True, text=True)
os.unlink(cfg.name)

ok, bad = [], []
for line in res.stdout.splitlines():
    if not line:
        continue
    code, _, url = line.partition(" ")
    (ok if code == "226" else bad).append(url if code == "226" else line)

# remember what arrived, so the next run only sends what changed after that
for url in ok:
    rel = by_url.get(url) or by_url.get(urllib.parse.unquote(url))
    if rel:
        state[rel] = current[rel]
for rel in list(state):
    if rel not in current:
        del state[rel]
save(state)

print(f"{len(ok)} of {len(todo)} uploaded in {time.time() - t0:.0f} s")
for l in bad:
    print("FAILED", l)
if res.stderr.strip():
    print(res.stderr.strip())
sys.exit(0 if len(ok) == len(todo) else 1)
