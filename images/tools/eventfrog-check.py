"""Check whether Eventfrog tickets can be used as the login for the images site. Read only.

Prints no names, no ticket numbers and no key.
Key: environment variable EVENTFROG_TOKEN, or the file ~/.config/eventfrog/token (chmod 600).

Usage: python3 -I images/tools/eventfrog-check.py [--compare]
  --compare: asks for a number printed on a ticket (hidden input) and looks it up in the API
"""
import collections
import getpass
import json
import math
import os
import sys
import urllib.error
import urllib.request

EVENT = "https://api.eventfrog.net/organizer/v1/events/7529288689089820077"


def token():
    t = os.environ.get("EVENTFROG_TOKEN", "").strip()
    path = os.path.expanduser("~/.config/eventfrog/token")
    if not t and os.path.exists(path):
        t = open(path, encoding="utf-8").read().strip()
    return t or sys.exit("No API key: set EVENTFROG_TOKEN or write it to ~/.config/eventfrog/token")


def get(path):
    req = urllib.request.Request(EVENT + path, headers={"Authorization": "Bearer " + KEY, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"{path or '/'}: HTTP {e.code}. The key may not read this.")


def patterns(ids):
    """Look for fixed positions, counters and a small alphabet. Returns a list of warnings."""
    warn = []
    if len({len(i) for i in ids}) > 1:
        warn.append("different lengths")
    n = min(map(len, ids))
    fixed = [p + 1 for p in range(n) if len({i[p] for i in ids}) == 1]
    if fixed:
        warn.append(f"same character in every ticket at position {fixed}")
    if all(i.isdigit() for i in ids):
        gaps = [int(b) - int(a) for a, b in zip(sorted(ids, key=int), sorted(ids, key=int)[1:])]
        warn.append("digits only" + (", numbers close together: probably a counter" if gaps and min(gaps) < 1000 else ""))
    bits = sum(math.log2(max(len({i[p] for i in ids}), 1)) for p in range(n))
    print(f"  seen variety: at least {bits:.0f} bits with {len(ids)} tickets (grows with more tickets)")
    return warn


if __name__ == "__main__":
    KEY = token()
    print("1. Booking form fields")
    fields = get("/personalizationfields").get("data", [])
    for f in fields:
        c = f["typeConfiguration"]
        print("  ", "/".join(i.get("title") or "" for i in f["localizedInfos"]), "| type", c.get("contactFieldType") or c["type"],
              "| per ticket", f["perTicket"], "| printed on ticket", f["printOnTicket"])
    if not fields:
        print("   none")
    print("2. Ticket sales")
    tickets, page = [], 1
    while True:
        d = get(f"/tickettransactions?perPage=100&page={page}")["data"]
        tickets += [t for r in d for t in r["tickets"]]
        if len(d) < 100:
            break
        page += 1
    ids = sorted({t["id"] for t in tickets})
    print(f"   readable, {len(ids)} tickets, lengths {dict(collections.Counter(map(len, ids)))}")
    print("3. Can the number be guessed?")
    if len(ids) < 10:
        print("   needs at least 10 test tickets from separate orders")
    else:
        print("   " + ("; ".join(patterns(ids)) or "no pattern found"))
    if "--compare" in sys.argv:
        n = getpass.getpass("Number printed on the ticket (hidden): ").replace(" ", "").replace("-", "").upper()
        print("4. Printed number is the API number:", n in {i.replace("-", "").upper() for i in ids})
