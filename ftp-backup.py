"""Download a folder from the FTP server (a backup copy), several files at once, resumable.

Credentials come from ~/.netrc (same as deploy.py and ftp-orphans.py).

Usage: python3 -I ftp-backup.py <ftp-host> <remote-dir> <local-dir> --login <user> [--skip <remote path> ...] [--jobs N]
  Files that already exist locally with the same size are skipped, so an interrupted run can simply be started again.
  The modification time from the server is kept.
"""
import calendar
import concurrent.futures
import ftplib
import os
import sys
import threading
import time

host, remote, local = sys.argv[1], "/" + sys.argv[2].strip("/"), os.path.abspath(sys.argv[3])
login = sys.argv[sys.argv.index("--login") + 1]
skip = ["/" + sys.argv[i + 1].strip("/") for i, a in enumerate(sys.argv) if a == "--skip"]
jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 6

auth = None
with open(os.path.expanduser("~/.netrc")) as fh:
    tok = fh.read().split()
for i, t in enumerate(tok):
    if t == "machine" and i + 1 < len(tok) and tok[i + 1] == host:
        entry, j = {}, i + 2
        while j < len(tok) and tok[j] != "machine":
            entry[tok[j]] = tok[j + 1]
            j += 2
        if entry.get("login") == login:
            auth = entry
if not auth:
    sys.exit(f"no ~/.netrc entry for {login}@{host}")


def connect():
    f = ftplib.FTP_TLS(host, timeout=300)
    f.login(auth["login"], auth["password"])
    f.prot_p()
    return f


files = []   # (remote path, size, mtime)


def walk(ftp, path):
    try:
        entries = list(ftp.mlsd(path, facts=["type", "size", "modify"]))
    except ftplib.error_perm as e:   # folder vanished while walking (cache folders of a running WordPress)
        print(f"skipped {path}: {e}", flush=True)
        return
    for name, facts in entries:
        if name in (".", ".."):
            continue
        full = f"{path.rstrip('/')}/{name}"
        if any(full == s or full.startswith(s + "/") for s in skip):
            continue
        if facts.get("type") == "dir":
            walk(ftp, full)
        elif facts.get("type") == "file":
            m = facts.get("modify", "")[:14]
            mtime = calendar.timegm(time.strptime(m, "%Y%m%d%H%M%S")) if len(m) == 14 else None
            files.append((full, int(facts.get("size", 0)), mtime))


ftp = connect()
walk(ftp, remote)
ftp.quit()
total = sum(s for _, s, _ in files)
todo = []
for r, s, m in files:
    dst = os.path.join(local, os.path.relpath(r, remote))
    if not (os.path.isfile(dst) and os.path.getsize(dst) == s):
        todo.append((r, s, m, dst))
print(f"{len(files)} files, {total / 1e9:.2f} GB on the server; {len(todo)} to download ({sum(t[1] for t in todo) / 1e9:.2f} GB), {jobs} at a time", flush=True)

local_conn = threading.local()
lock = threading.Lock()
done = {"n": 0, "bytes": 0, "failed": []}
t0 = time.time()


def get(item):
    r, s, m, dst = item
    for attempt in range(3):
        try:
            if not hasattr(local_conn, "ftp"):
                local_conn.ftp = connect()
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            tmp = dst + ".part"
            with open(tmp, "wb") as fh:
                local_conn.ftp.retrbinary(f"RETR {r}", fh.write, blocksize=1 << 20)
            os.replace(tmp, dst)
            if m:
                os.utime(dst, (m, m))
            break
        except (ftplib.all_errors) as e:
            old = getattr(local_conn, "ftp", None)
            if old:
                try:
                    old.close()
                except Exception:
                    pass
                del local_conn.ftp
            if attempt == 2:
                with lock:
                    done["failed"].append(f"{r}: {e}")
    with lock:
        done["n"] += 1
        done["bytes"] += s
        if done["n"] % 500 == 0 or done["n"] == len(todo):
            el = time.time() - t0
            print(f"  {done['n']}/{len(todo)} files, {done['bytes'] / 1e9:.2f} GB, {done['bytes'] / 1e6 / max(el, 1):.1f} MB/s", flush=True)


with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as ex:
    list(ex.map(get, todo))
print(f"done in {time.time() - t0:.0f} s, {len(done['failed'])} failed")
for f in done["failed"]:
    print("FAILED", f)
sys.exit(1 if done["failed"] else 0)
