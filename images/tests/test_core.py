"""End-to-end tests of the images site against the local test server (see docker-compose.yml).

Usage: DOCKER_HOST=unix://$HOME/.rd/docker.sock python3 -I tests/test_core.py
Resets the test database and the test photos. Never point this at the real site.
"""
import base64
import hmac
import http.client
import json
import re
import struct
import subprocess
import sys
import time
import urllib.parse

W, D = "images-test-web-1", "images-test-db-1"
KEY = "test-show-key-1234"
fails, count = [], 0


def sh(cmd, inp=None, c=W):
    r = subprocess.run(["docker", "exec", "-i", c, "sh", "-c", cmd], input=inp, capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode()[:400])
    return r.stdout


def sql(s):
    return sh("mariadb --default-character-set=utf8mb4 -uroot -ptest images -N", s.encode(), D).decode().strip()


def ok(name, cond, info=""):
    global count
    count += 1
    if not cond:
        fails.append(name)
        print("FAIL", name, info)


class Phone:
    """One browser with its own cookies."""
    def __init__(self):
        self.c = {}

    def req(self, method, path, body=None, head=None, js=False):
        h = {"Cookie": "; ".join(f"{k}={v}" for k, v in self.c.items())}
        if js:
            h["Accept"] = "application/json"
        h.update(head or {})
        con = http.client.HTTPConnection("127.0.0.1", 8700, timeout=60)
        con.request(method, path, body, h)
        r = con.getresponse()
        self.head = dict((k.lower(), v) for k, v in r.getheaders())
        for k, v in r.getheaders():
            if k.lower() == "set-cookie":
                n, x = v.split(";")[0].split("=", 1)
                self.c[n] = x
        self.body = r.read()
        self.code = r.status
        return r.status

    def get(self, path, **k):
        self.req("GET", path, **k)
        return self.body.decode("utf-8", "replace")

    def csrf(self, page):
        t = self.get(page)
        m = re.search(r'data-csrf="(\w+)"', t) or re.search(r'name="csrf" value="(\w+)"', t)
        return m.group(1) if m else ""

    def form(self, path, data, page=None, csrf=None):
        data = {"csrf": self.csrf(page or path) if csrf is None else csrf, **data}
        return self.req("POST", path, urllib.parse.urlencode(data), {"Content-Type": "application/x-www-form-urlencoded"})

    def login(self, number, year):
        self.form("/login", {"number": number, "year": year})
        return self.code == 303

    def upload(self, blob, name="p.jpg"):
        b = "xxBOUNDxx"
        body = f'--{b}\r\nContent-Disposition: form-data; name="photo"; filename="{name}"\r\nContent-Type: image/jpeg\r\n\r\n'.encode() + blob + f"\r\n--{b}--\r\n".encode()
        self.req("POST", "/upload", body, {"Content-Type": f"multipart/form-data; boundary={b}", "X-CSRF": self.csrf("/")}, js=True)
        try:
            return json.loads(self.body)
        except ValueError:
            return {"error": self.body[:200]}

    def act(self, pid, action, reason=""):
        self.req("POST", "/review", urllib.parse.urlencode({"id": pid, "action": action, "reason": reason}),
                 {"Content-Type": "application/x-www-form-urlencoded", "X-CSRF": self.csrf("/")}, js=True)
        return self.code


def ticket(n, year, **k):
    p = lambda title, v: {"fieldId": "1", "value": v, "localizedInfos": [{"locale": "de", "title": title}]}
    return {"id": n, "categoryId": 1, "cancelled": k.get("cancelled", False), "price": 1, "currency": "EUR",
            "personalizations": ([p("Geburtsjahr", year)] if year else []) + ([p("Vorname", k["first"])] if "first" in k else []) + ([p("Fotos von mir", k["photo"])] if "photo" in k else [])}


def fake(tickets):
    orders = [{"id": str(1000 + i), "type": "shop_order", "orderDate": "2027-04-01T10:00:00Z", "customer": {"email": "secret@example.org", "firstname": "Petra", "lastname": "Geheim"}, "tickets": [t]} for i, t in enumerate(tickets)]
    sh("cat > /testdata/fake.json", json.dumps(orders).encode())


def allow_sync():
    sql("UPDATE state SET value='0' WHERE name='sync_started'")


def calm():
    sql("DELETE FROM attempts")


def jpeg(w, h, seed=0):
    return sh(f"""php -r '$i=imagecreatetruecolor({w},{h});imagefill($i,0,0,imagecolorallocate($i,220,{seed % 200},20));imagefilledrectangle($i,{w}/2,0,{w},{h},imagecolorallocate($i,20,20,220));imagejpeg($i,null,90);'""")


def exif(blob, orientation):
    """Add an EXIF block with rotation, a GPS position and a marker text."""
    ent = lambda tag, typ, n, v: struct.pack(">HHI", tag, typ, n) + v
    gps_at = 8 + 2 + 3 * 12 + 4 + 12
    ifd0 = struct.pack(">H", 3) + ent(0x10F, 2, 12, struct.pack(">I", gps_at - 12)) + ent(0x112, 3, 1, struct.pack(">HH", orientation, 0)) + ent(0x8825, 4, 1, struct.pack(">I", gps_at)) + b"\0" * 4
    gps = struct.pack(">H", 2) + ent(1, 2, 2, b"N\0\0\0") + ent(2, 5, 3, struct.pack(">I", gps_at + 2 + 24 + 4)) + b"\0" * 4 + struct.pack(">6I", 51, 1, 50, 1, 20, 1)
    t = b"Exif\0\0MM\0*" + struct.pack(">I", 8) + ifd0 + b"SECRETCAM12\0" + gps
    return blob[:2] + b"\xff\xe1" + struct.pack(">H", len(t) + 2) + t + blob[2:]



SECRET = {}


def totp(secret, step=0):
    """The same calculation as an authenticator app, written independently of the PHP code."""
    k = base64.b32decode(secret)
    h = hmac.new(k, struct.pack(">Q", int(time.time()) // 30 + step), "sha1").digest()
    o = h[-1] & 15
    return str((struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % 1000000).zfill(6)


def fresh():
    """Tests log in more often than every 30 seconds, so forget which code was used last."""
    sh("sed -i -E 's/\"last\":[0-9]+/\"last\":1/g' /testdata/admins.json")


def admin(phone, name="Chef", password="richtig langes Passwort"):
    """Log in as admin with both steps; sets up the second factor the first time."""
    phone.form("/team/login", {"name": name, "password": password})
    if phone.head.get("location") == "/team/code":
        fresh()
        phone.form("/team/code", {"code": totp(SECRET[name])})
        return phone.code == 303
    m = re.search(r"<code>([A-Z2-7 ]{39})</code>", phone.get("/two-factor"))
    SECRET[name] = m.group(1).replace(" ", "")
    phone.form("/two-factor", {"code": totp(SECRET[name])})
    phone.recovery = re.findall(r"<code>([a-z2-7]{5}-[a-z2-7]{5})</code>", phone.body.decode())
    return phone.code == 200 and len(phone.recovery) == 8


# ---- clean start
sql("SET FOREIGN_KEY_CHECKS=0; " + " ".join(f"DROP TABLE IF EXISTS `{t}`;" for t in sql("SHOW TABLES").split()))
sh("rm -rf /testdata/* /testdata/.htaccess; chown www-data /testdata")
if b"no" in sh("php -r 'echo @fsockopen(\"127.0.0.1\",9000)?\"yes\":\"no\";'"):
    subprocess.run(["docker", "exec", "-d", W, "php", "-S", "127.0.0.1:9000", "/var/www/html/tests/fake-eventfrog.php"], check=True)
    time.sleep(1)
fake([ticket("4SFN7YQWM49D", "2009", first="Zoë Marie", photo="Nein"), ticket("AAAABBBBCCC2", "2008", first="Jörg"), ticket("CANCELLED234", "2008", cancelled=True), ticket("NOYEARNOYEAR", None)])

# ---- setup and admin
a = Phone()
ok("setup opens", "Setup key" in a.get("/setup"))
ok("setup wrong key", a.form("/setup", {"key": "x" * 20, "name1": "Chef", "password1": "a" * 14}) == 200 and "wrong" in a.body.decode())
ok("setup short password", a.form("/setup", {"key": "test-setup-key-1234", "name1": "Chef", "password1": "short"}) == 200)
ok("setup works", a.form("/setup", {"key": "test-setup-key-1234", "name1": "Chef", "password1": "richtig langes Passwort"}) == 303, a.body[:300])
ok("setup closed", a.req("GET", "/setup") == 404)
ok("admin wrong password", a.form("/team/login", {"name": "Chef", "password": "falsch"}) == 422)
sh("touch /testdata/offline")
ok("admin without Eventfrog", a.form("/team/login", {"name": "Chef", "password": "richtig langes Passwort"}) == 303)
ok("no admin work before the second factor", a.req("GET", "/review") == 303 and a.head["location"] == "/two-factor" and a.req("GET", "/people") == 303 and a.req("GET", "/zip") == 303)
ok("wrong code does not switch it on", a.form("/two-factor", {"code": "000000"}) == 422)
ok("second factor set up", admin(a))
rec = a.recovery
sh("rm /testdata/offline")
b2 = Phone()
b2.form("/team/login", {"name": "Chef", "password": "richtig langes Passwort"})
ok("password alone is not enough", b2.head["location"] == "/team/code" and b2.req("GET", "/review") == 303 and b2.head["location"] == "/login" and "images" not in b2.c)
fresh()
c1 = totp(SECRET["Chef"])
ok("wrong code refused", b2.form("/team/code", {"code": str((int(c1) + 7) % 1000000).zfill(6)}) == 422)
ok("right code", b2.form("/team/code", {"code": c1}) == 303 and b2.req("GET", "/review") == 200)
b3 = Phone()
b3.form("/team/login", {"name": "Chef", "password": "richtig langes Passwort"})
ok("the same code does not work twice", b3.form("/team/code", {"code": c1}) == 422)
ok("old code refused", b3.form("/team/code", {"code": totp(SECRET["Chef"], -4)}) == 422)
ok("recovery code", b3.form("/team/code", {"code": rec[0].upper()}) == 303 and b3.req("GET", "/review") == 200)
b4 = Phone()
b4.form("/team/login", {"name": "Chef", "password": "richtig langes Passwort"})
ok("recovery code works once", b4.form("/team/code", {"code": rec[0]}) == 422)
good_step = b4.c["step"]
until, who_, sig = good_step.split(".")
for name, v in (("other name", f"{until}.{'Eve'.encode().hex()}.{sig}"), ("longer time", f"{int(until) + 999}.{who_}.{sig}"), ("nonsense", "x")):
    b5 = Phone()
    b5.c["step"] = v
    ok("forged step cookie: " + name, b5.req("GET", "/team/code") == 303 and b5.head["location"] == "/team/login")
for i in range(12):
    b4.form("/team/code", {"code": "123456"})
fresh()
ok("guessing codes is blocked, even with the right one", b4.form("/team/code", {"code": totp(SECRET["Chef"])}) == 422)
calm()
raw = sh("cat /testdata/admins.json").decode()
ok("secret and recovery codes are not readable in the file", SECRET["Chef"] not in raw and rec[1] not in raw and rec[1].replace("-", "") not in raw and base64.b32decode(SECRET["Chef"]).hex() not in raw)
fresh()
ok("new recovery codes replace the old ones", a.form("/two-factor", {"code": totp(SECRET["Chef"]), "action": "codes"}) == 200 and rec[1] not in a.body.decode() and len(re.findall(r"<code>[a-z2-7]{5}-", a.body.decode())) == 8)
ok("old file format still works", sh("""php -r 'define("IMAGES",1);putenv("IMAGES_CONFIG=/var/www/html/tests/config.test.php");require "/var/www/html/src/core.php";require "/var/www/html/src/auth.php";file_put_contents("/tmp/x","");$f=json_decode(file_get_contents("/testdata/admins.json"),true);$f["admins"]["Alt"]=password_hash("altes langes Passwort",PASSWORD_DEFAULT);file_put_contents("/testdata/admins.json",json_encode($f));echo admins()["Alt"]["hash"][0];'; chown www-data /testdata/admins.json""") == b"$" and Phone().form("/team/login", {"name": "Alt", "password": "altes langes Passwort"}) == 303)
ok("admin sees review", "Review" in a.get("/review") and a.code == 200)

# ---- participant login
calm()
allow_sync()
p = Phone()
ok("no csrf refused", Phone().form("/login", {"number": "4SFN7YQWM49D", "year": "2009"}, csrf="0" * 64) == 400)
ok("new ticket found by sync", p.login("4sfn 7yqw-m49d", "2009"), p.body[:300])
ok("nothing personal stored", not re.search("4SFN|Geheim|secret@|Petra|Jörg|Zoë", sh("mariadb-dump -uroot -ptest images", c=D).decode()))
for name, n, y in [("cancelled", "CANCELLED234", "2008"), ("without year", "NOYEARNOYEAR", "2008"), ("unknown", "ZZZZZZZZZZZZ", "2008")]:
    x = Phone()
    ok("refused: " + name, not x.login(n, y) and "did not work" in x.body.decode())
calm()
x = Phone()
for _ in range(3):
    x.login("AAAABBBBCCC2", "1999")
calm()
ok("three wrong years lock", not x.login("AAAABBBBCCC2", "2008"))
sql("UPDATE tickets SET locked_until='2000-01-01'")
ok("open again after the lock", x.login("AAAABBBBCCC2", "2008"))
calm()
y = Phone()
for i in range(6):
    y.login("WRONGNUMBER" + str(i), "2008")
ok("a few mistakes do not lock out the others on the Wi-Fi", Phone().login("AAAABBBBCCC2", "2008"))
calm()
for i in range(10):
    y.login("WRONGNUMBER" + str(i), "2008")
ok("eleventh try from one address blocked", not Phone().login("AAAABBBBCCC2", "2008") and "15 minutes" in (y.login("AAAABBBBCCC2", "2008") or y.body.decode()))
t0 = time.time()
ok("team login still possible and fast", Phone().form("/team/login", {"name": "Chef", "password": "richtig langes Passwort"}) == 303 and time.time() - t0 < 1)
for i in range(20):
    y.form("/team/login", {"name": "Chef", "password": "wrong"})
ok("password guessing blocked", Phone().form("/team/login", {"name": "Chef", "password": "richtig langes Passwort"}) == 422)
calm()
sh("touch /testdata/offline")
ok("known ticket while Eventfrog is down", Phone().login("AAAABBBBCCC2", "2008"))
sh("rm /testdata/offline")

calm()
import threading
got = []


def guess(i):
    z = Phone()
    c = z.csrf("/login")
    z.form("/login", {"number": "AAAABBBBCCC2", "year": str(1960 + i)}, csrf=c)
    got.append(z.code)


th = [threading.Thread(target=guess, args=(i,)) for i in range(30)]
[t.start() for t in th]
[t.join() for t in th]
calm()
ok("30 guesses at once: ticket locked, nobody in", 303 not in got and not Phone().login("AAAABBBBCCC2", "2008"))
sql("UPDATE tickets SET wrong_years=0, locked_until=NULL")
calm()
day = time.strftime("eventfrog_%Y%m%d")
sql(f"REPLACE INTO state VALUES ('{day}','900')")
allow_sync()
Phone().login("ABCDEFGH1234", "2008")
ok("unknown numbers cannot use up Eventfrog", sql(f"SELECT value FROM state WHERE name='{day}'") == "900")
sql("DELETE FROM state WHERE name LIKE 'job_%'")
allow_sync()
ok("regular sync goes on", "sync" in sh("php /var/www/html/bin/cron.php; chown -R www-data /testdata").decode())
sql(f"DELETE FROM state WHERE name='{day}'")
calm()
for bad in ("images[]=1", "pre[]=1", "lang[]=1"):
    z = Phone()
    ok("strange cookie " + bad, z.req("GET", "/login", head={"Cookie": bad}) == 200)

# ---- roles and addresses
ok("participant not in review", p.req("GET", "/review") == 403)
for u in ("/", "/upload", "/review"):
    z = Phone()
    ok("login needed " + u, z.req("GET", u) == 303 and z.head["location"].endswith("/login"))
for u in ("/config.php", "/src/core.php", "/src/schema/001.sql", "/data/admins.json", "/tests/config.test.php", "/bin/", "/.htaccess", "/public/../src/core.php", "/config.example.php", "/tools/hosting-check/index.php"):
    z = Phone()
    ok("no address " + u, z.req("GET", u) in (303, 400, 403, 404) and b"<?php" not in z.body and b"CREATE" not in z.body, z.code)

# ---- upload
photo = exif(jpeg(3000, 1500), 6)
ok("positive control: test photo has GPS", b"SECRETCAM" in photo and "GPS" in sh("cat > /tmp/t.jpg; php -r 'echo implode(\",\",array_keys(exif_read_data(\"/tmp/t.jpg\",null,true)));'", photo).decode())
ok("name from the booking", "Photo by Zoë<" in p.get("/upload") and 'name="name"' not in p.get("/upload"))
p.form("/name", {"name": "Batman", "display_name": "Batman", "hide": "0"}, page="/upload")
ok("name cannot be changed", sql("SELECT display_name FROM people") == "Zoë", sql("SELECT display_name FROM people"))
r = p.upload(photo)
pid = r.get("id", "")
ok("upload accepted", r.get("status") == "waiting", r)
ok("same photo again is not doubled", p.upload(photo).get("id") == pid)
sh(f"cp /testdata/photos/{pid}_l.jpg /tmp/o.jpg")
size = sh("php -r '$i=imagecreatefromjpeg(\"/tmp/o.jpg\");$t=imagecolorat($i,10,10);echo imagesx($i),\"x\",imagesy($i),\" \",$t>>16&255;'").decode()
ok("rotated upright and scaled", size.startswith("1280x2560") and int(size.split()[1]) > 180, size)
stored = sh(f"cat /testdata/photos/{pid}_l.jpg /testdata/photos/{pid}_s.webp")
ok("metadata gone", b"Exif" not in stored and b"SECRETCAM" not in stored)
for name, blob in [("php file", b"<?php echo 1;"), ("broken jpeg", jpeg(400, 300)[:200]), ("gif with php", b"GIF89a<?php system(1);"), ("svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>")]:
    ok("refused upload: " + name, "error" in p.upload(blob, "x.php"))
ok("no csrf no upload", Phone().req("POST", "/upload", b"", js=True) == 401)

# ---- visibility
fake([ticket("4SFN7YQWM49D", "2009", first="Zoë Marie"), ticket("AAAABBBBCCC2", "2008")])
ok("no name in the booking: buyer is not used", "without a name" in x.get("/upload") and "Petra" not in x.body.decode())
z = Phone()
ok("waiting: owner sees it", p.req("GET", f"/photo/{pid}/s") == 200)
ok("waiting: others do not", x.req("GET", f"/photo/{pid}/l") == 404)
ok("photo needs login", z.req("GET", f"/photo/{pid}/l") == 303)
feed = lambda k=KEY, l="en": json.loads(z.get(f"/show/feed?key={k}&lang={l}", js=True))
ok("waiting: not on monitors", feed()["photos"] == [] and z.req("GET", f"/show/photo/{pid}?key={KEY}") == 404)
ok("participant cannot approve", p.act(pid, "approve") == 403)
ok("reject needs a reason", a.act(pid, "reject") == 422)
ok("approve", a.act(pid, "approve") == 200)
ok("approved: others see it", x.req("GET", f"/photo/{pid}/l") == 200 and pid in x.get("/"))
ok("gallery shows no name", "Zoë" not in x.get("/"))
ok("monitor feed only id and name", feed()["photos"] == [{"id": pid, "name": "Photo by Zoë"}], feed())
ok("monitor in German", feed(l="de")["photos"][0]["name"] == "Foto von Zoë")
ok("monitor photo", z.req("GET", f"/show/photo/{pid}?key={KEY}") == 200)
ok("monitor wrong key", z.req("GET", "/show?key=wrong") == 403 and z.req("GET", "/show") == 403 and z.req("GET", "/show/feed?key=wrong") == 403)
p.form("/name", {"hide": "1"}, page="/upload")
ok("name hidden", feed()["photos"][0]["name"] == "")
p.form("/name", {"hide": "0"}, page="/upload")
ok("name shown again", feed()["photos"][0]["name"] == "Photo by Zoë")
ok("undo takes it off", a.act(pid, "undo") == 200 and feed()["photos"] == [] and x.req("GET", f"/photo/{pid}/l") == 404)
ok("reject with reason", a.act(pid, "reject", "no_photos") == 200 and "does not want" in p.get("/upload"))
ok("stranger cannot delete", x.form("/photo/delete", {"id": pid}, page="/upload") == 404 and sql("SELECT COUNT(*) FROM photos") == "1")
ok("owner deletes", p.form("/photo/delete", {"id": pid}, page="/upload") == 303 and sql("SELECT COUNT(*) FROM photos") == "0" and not sh("ls /testdata/photos").strip())

# ---- reports
calm()
fake([ticket("4SFN7YQWM49D", "2009", first="Zoë Marie", photo="Nein"), ticket("AAAABBBBCCC2", "2008"), ticket("REPORTER2345", "2007", first="Max"), ticket("NOYEARNOYEAR", None, first="Noah")])
allow_sync()
m = Phone()
ok("reporter logs in", m.login("REPORTER2345", "2007"))
own = lambda n: sql(f"SELECT owner FROM sessions WHERE token_hash=SHA2('{n.c['images']}',256)")
pics = [p.upload(jpeg(300 + 2 * i, 200, i))["id"] for i in range(6)]
for i in pics:
    a.act(i, "approve")


def rep(who, pid, reason="me"):
    who.req("POST", "/report", urllib.parse.urlencode({"id": pid, "reason": reason}), {"Content-Type": "application/x-www-form-urlencoded", "X-CSRF": who.csrf("/")}, js=True)
    return who.code, json.loads(who.body)


st = lambda i: sql(f"SELECT status FROM photos WHERE id='{i}'")
badge = lambda: int(re.search(r'id="waiting"[^>]*>(\d+)', a.get("/review")).group(1))
ok("report hides at once", rep(m, pics[0])[1].get("hidden") is True and st(pics[0]) == "hidden" and pics[0] not in m.get("/") and pics[0] not in str(feed()))
ok("badge counts the report", badge() == 1, badge())
rep(m, pics[1]); rep(m, pics[2])
ok("fourth report is only listed", rep(m, pics[3])[1].get("hidden") is False and st(pics[3]) == "approved")
ok("unknown reason refused", rep(m, pics[4], "xxx")[0] == 404)
ok("team sees the list", "Reported by ticket" in a.get("/reports") and "4 open, 4 in total, 0" in a.body.decode())
ok("participant does not", m.req("GET", "/reports") == 403)
ok("keep restores", a.act(pics[0], "approve") == 200 and st(pics[0]) == "approved")
ok("kept photo is not hidden again", rep(x, pics[0])[1].get("hidden") is False and st(pics[0]) == "approved")
ok("remove rejects", a.act(pics[1], "reject", "no_photos") == 200 and st(pics[1]) == "rejected" and sql(f"SELECT result FROM reports WHERE photo_id='{pics[1]}'") == "removed")
ok("restore all", a.form("/reports", {"owner": own(m), "action": "restore"}, page="/") == 303 and st(pics[2]) == "approved" and sql(f"SELECT COUNT(*) FROM reports WHERE owner='{own(m)}' AND result='open'") == "0")
ok("switch reporting off", a.form("/reports", {"owner": own(m), "action": "report_off"}, page="/") == 303)
ok("direct request refused too", rep(m, pics[4])[0] == 403 and st(pics[4]) == "approved" and "mailto:test@example.org" in m.get("/") and "data-report>" not in m.body.decode())
ok("others can still report", rep(x, pics[4])[1].get("hidden") is True)
a.form("/reports", {"owner": own(m), "action": "report_on"}, page="/")
ok("reporting on again", "data-report" in m.get("/"))
ok("deleting a photo removes its reports", p.form("/photo/delete", {"id": pics[4]}, page="/upload") == 303 and sql(f"SELECT COUNT(*) FROM reports WHERE photo_id='{pics[4]}'") == "0")

ok("every icon button has a label", all('aria-label="' in b for page in ("/review?tab=approved", "/reports", "/review?tab=rejected") for b in re.findall(r'<button class="icon[^>]*>', a.get(page))) and 'class="icon"' in a.get("/review?tab=approved"))

# ---- names, only for the team
a.req("POST", "/name/show", urllib.parse.urlencode({"owner": own(m)}), {"Content-Type": "application/x-www-form-urlencoded", "X-CSRF": a.csrf("/")}, js=True)
ok("show name", json.loads(a.body) == {"name": "Max"}, a.body)
ok("participant cannot look up names", m.form("/name/show", {"owner": own(p)}, page="/") == 403 and m.req("GET", "/people") == 403)
ok("search by first name", "Max" in a.get("/people?q=ma") and "Zoë" not in a.body.decode() and "Geheim" not in a.body.decode())
ok("search by number", "Zoë Marie" in a.get("/people?q=4sfn-7yqw-m49d") and "Does not want to be photographed" in a.body.decode())
ok("no photos list", "Zoë Marie · Illumigon" in a.get("/people?no_photos"))

# ---- team
code = lambda b: re.search(r"/join/([0-9a-f]{32})", b.decode()).group(1)
tid = lambda n: own(n).split(":")[1]
ok("participant cannot promote", m.form("/people", {"action": "add", "id": tid(m)}, page="/") == 403)
a.form("/people", {"action": "add", "id": tid(m)}, page="/")
j = code(a.body)
n = Phone()
ok("invitation shows the login name", "login name is Max" in n.get("/join/" + j))
ok("opening does not use it up", "login name is Max" in Phone().get("/join/" + j))
ok("short password", n.form("/join/" + j, {"password": "short"}) == 422)
ok("joined", n.form("/join/" + j, {"password": "zwölf Zeichen!"}) == 303 and n.req("GET", "/review") == 200)
ok("invitation works once", Phone().req("GET", "/join/" + j) == 404 and Phone().form("/join/" + j, {"password": "zwölf Zeichen!"}, page="/login") == 404)
ok("team member can review", n.act(pics[5], "hide") == 200 and st(pics[5]) == "hidden")
ok("team member cannot promote, block or remove", n.form("/people", {"action": "add", "id": tid(p)}, page="/") == 403 and n.form("/people", {"action": "add_helper", "name": "Eve"}, page="/") == 403 and n.form("/people", {"action": "block", "id": tid(p)}, page="/") == 403 and n.form("/people", {"action": "remove", "id": "1"}, page="/") == 403)
ok("not twice", a.form("/people", {"action": "add", "id": tid(m)}, page="/") == 422)
ok("ticket alone gives no team rights", Phone().login("REPORTER2345", "2007") and m.req("GET", "/review") == 403)
n2 = Phone()
ok("team login with password", n2.form("/team/login", {"name": "Max", "password": "zwölf Zeichen!"}) == 303)
a.form("/people", {"action": "add_helper", "name": "Max"}, page="/")
j = code(a.body)
h = Phone()
ok("helper without a ticket, free name", "login name is Max2" in h.get("/join/" + j) and h.form("/join/" + j, {"password": "noch ein Passwort"}) == 303)
a.form("/people", {"action": "add_helper", "name": "Spät"}, page="/")
j = code(a.body)
sql("UPDATE invites SET expires_at='2000-01-01'")
ok("invitation expires", Phone().req("GET", "/join/" + j) == 404)
ok("removed member is out at once", a.form("/people", {"action": "remove", "id": sql("SELECT id FROM team WHERE name='Max'")}, page="/") == 303 and n.req("GET", "/review") == 303 and n2.req("GET", "/review") == 303 and h.req("GET", "/review") == 200)

# ---- help with the login
nid = sql("SELECT id FROM tickets WHERE year_hash IS NULL AND cancelled=0 LIMIT 1")
h.form("/people", {"action": "login_code", "id": nid}, page="/")
ok("code page shows the first name", "QR code: Noah<" in h.body.decode(), re.search("<h1>.*?</h1>", h.body.decode()))
j = code(h.body)
k = Phone()
ok("one-time login without a year", k.form("/join/" + j, {}) == 303 and k.req("GET", "/") == 200 and k.req("GET", "/review") == 403)
ok("one-time login works once", Phone().req("GET", "/join/" + j) == 404)
ok("block ticket", a.form("/people", {"action": "block", "id": nid}, page="/") == 303 and k.req("GET", "/") == 303)
ok("no code for a blocked ticket", h.form("/people", {"action": "login_code", "id": nid}, page="/") == 422)
ok("log names the admin", "Chef" in a.get("/people") and "removed Max" in a.body.decode())
sh("touch /testdata/offline")
ok("search while Eventfrog is down", "cannot be reached" in a.get("/people?q=max") and a.code == 200)
sh("rm /testdata/offline")

# ---- jobs and ZIP
import io
import zipfile
cron = lambda: sh("php /var/www/html/bin/cron.php; chown -R www-data /testdata").decode().split()
undue = lambda: sql("DELETE FROM state WHERE name LIKE 'job_%'")
zips = lambda b: zipfile.ZipFile(io.BytesIO(b))
sql("UPDATE photos SET status='rejected' WHERE status IN ('waiting','hidden')")
undue()
allow_sync()
ok("cron does all jobs", cron() == ["sync", "cleanup", "zip"])
ok("cron does nothing twice", cron() == [])
good = set(sql("SELECT id FROM photos WHERE status='approved'").split())
p.req("GET", "/zip")
ok("zip has exactly the approved photos", p.code == 200 and zips(p.body).testzip() is None and {n[-12:-4] for n in zips(p.body).namelist()} == {g[:8] for g in good}, p.code)
ok("zip needs login", Phone().req("GET", "/zip") == 303)
ok("gallery offers it", f"Download all {len(good)} photos" in p.get("/"))
bad = sorted(good)[0]
a.act(bad, "hide")
ok("zip with a hidden photo is not handed out", p.req("GET", "/zip") == 503 and "being prepared" in p.body.decode())
time.sleep(1)
p.req("GET", "/zip")
ok("rebuilt after the page view, without cron", p.code == 200 and bad[:8] not in str(zips(p.body).namelist()), p.code)
ok("only one zip is kept", sh("ls /testdata/zip/*.zip | wc -l").strip() == b"1")
lock = subprocess.Popen(["docker", "exec", D, "mariadb", "-uroot", "-ptest", "images", "-e", "SELECT GET_LOCK('images_zip_1',0),GET_LOCK('images_zip_2',0),SLEEP(3)"], stdout=subprocess.DEVNULL)
time.sleep(1)
ok("third download has to wait", p.req("GET", "/zip") == 503 and "two minutes" in p.body.decode() and p.req("GET", "/") == 200)
lock.wait()
ok("free again", p.req("GET", "/zip") == 200)
sh("touch /testdata/over")
undue()
rejected = sql("SELECT id FROM photos WHERE status='rejected'").split()
cron()
ok("rejected photos are deleted after the season", rejected and sql("SELECT COUNT(*) FROM photos WHERE status='rejected'") == "0" and rejected[0].encode() not in sh("ls /testdata/photos"))
sh("rm /testdata/over")

# ---- archive and end of the year
ok("archive only for admins", h.req("GET", "/archive") == 403 and p.req("GET", "/archive/zip") == 403)
star = sorted(good)[1]
a.act(star, "best")
ok("build archive", a.form("/archive", {"action": "build"}) == 303)
ok("no wipe before the end", a.form("/archive", {"typed": "DELETE 2027"}) == 422 and sql("SELECT COUNT(*)>0 FROM photos") == "1")
sh("touch /testdata/closed")
ok("reminder for the admin", "2027 is over" in a.get("/review"))
ok("no wipe without a download", a.form("/archive", {"typed": "DELETE 2027"}) == 422 and "download the archive first" in a.body.decode())
a.req("GET", "/archive/zip")
names = zips(a.body).namelist()
ok("archive has best folder and list, no names", any(n == f"best/{x}" for n in names for x in [y.split("/")[1] for y in names if star[:8] in y and not y.startswith("best")]) and b"yes" in zips(a.body).read("photos.csv") and not re.search(b"Lena|Zo|Max", zips(a.body).read("photos.csv")))
ok("wrong word deletes nothing", a.form("/archive", {"typed": "delete"}) == 422 and sql("SELECT COUNT(*)>0 FROM photos") == "1")
a.act(star, "best")
ok("changed after the download: wipe refused", a.form("/archive", {"typed": "DELETE 2027"}) == 422 and sql("SELECT COUNT(*)>0 FROM photos") == "1")
a.form("/archive", {"action": "build"})
a.req("GET", "/archive/zip")
ok("wipe", a.form("/archive", {"typed": "DELETE 2027"}) == 303)
left = {t: sql(f"SELECT COUNT(*) FROM {t}") for t in ("photos", "tickets", "people", "team", "reports", "invites", "attempts")}
ok("nothing personal is left", set(left.values()) == {"0"} and sql("SELECT COUNT(*) FROM sessions WHERE role<>'admin'") == "0" and not sh("ls /testdata/photos /testdata/zip | grep -E 'jpg|webp|zip$|json' || true").strip(), left)
ok("admin still works, team is out", a.req("GET", "/review") == 200 and h.req("GET", "/review") == 303 and "2027 is over" not in a.get("/review"))
sh("rm /testdata/closed")
fake([ticket("4SFN7YQWM49D", "2009", first="Zoë Marie"), ticket("AAAABBBBCCC2", "2008")])
calm()
ok("next year starts by itself", p.login("4SFN7YQWM49D", "2009") and x.login("AAAABBBBCCC2", "2008") and p.upload(photo).get("status") == "waiting")

# ---- language, headers, sessions
ok("english first", 'lang="en"' in Phone().get("/login"))
g = Phone()
g.get("/lang?lang=de&back=/login")
ok("german remembered", "Ticketnummer" in g.get("/login"))
g.get("/lang?lang=de&back=//evil.example")
ok("no open redirect", g.head["location"] == "/", g.head["location"])
ok("headers", "default-src 'none'" in g.head.get("content-security-policy", "") and "noindex" in g.head.get("x-robots-tag", ""))
fake([ticket("4SFN7YQWM49D", "2009", cancelled=True), ticket("AAAABBBBCCC2", "2008")])
allow_sync()
calm()
Phone().login("SOMETHINGNEW", "2008")
ok("cancelled ticket is out at once", p.req("GET", "/") == 303)
sql("UPDATE tickets SET blocked=1")
ok("blocked ticket is out at once", x.req("GET", "/") == 303)
sql("UPDATE tickets SET blocked=0")
sh("touch /testdata/closed")
ok("season over", x.req("GET", "/") == 303 and not Phone().login("AAAABBBBCCC2", "2008") and a.req("GET", "/review") == 200)
sh("rm /testdata/closed")
a.form("/logout", {}, page="/")
ok("logout", a.req("GET", "/review") == 303)

print(f"{count - len(fails)} of {count} passed")
sys.exit(bool(fails))
