"""Fill the local test server with demo photos to click through. Run it again after test_core.py, which empties everything.

Usage: DOCKER_HOST=unix://$HOME/.rd/docker.sock python3 -I images/tests/demo.py
Participants: DEMODEMO2345 / 2008 (Lena), DEMOMAXX2345 / 2007 (Max), DEMONEIN2345 / 2006 (Nora, no photos)
Admin: Chef / richtig langes Passwort. Team: Max / noch ein Passwort
"""
import glob
import os
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
core = os.path.join(here, "test_core.py")
subprocess.run([sys.executable, "-I", core], check=True)          # clean state with setup done
os.chdir(here)
exec(compile(open(core, encoding="utf-8").read().split("# ---- clean start")[0], core, "exec"))

fake([ticket("DEMODEMO2345", "2008", first="Lena"), ticket("DEMOMAXX2345", "2007", first="Max"), ticket("DEMONEIN2345", "2006", first="Nora", photo="Nein")])
allow_sync()
calm()
p, a = Phone(), Phone()
assert p.login("DEMODEMO2345", "2008"), "demo login failed"
photos = sorted(glob.glob(os.path.join(here, "../../campuswoche/campuswoche-src/media/gallery/2026/*.jpg")))[:12]
ids = [p.upload(open(f, "rb").read())["id"] for f in photos]
sh("sed -i -E 's/\"totp\":\"[^\"]*\"/\"totp\":\"\"/g' /testdata/admins.json")      # the tests have set up a phone nobody has
assert admin(a), "admin login failed"
for i in ids[:8]:
    a.act(i, "approve")
a.act(ids[8], "reject", "quality")
a.form("/people", {"action": "add_helper", "name": "Max"}, page="/")
Phone().form("/join/" + re.search(r"/join/([0-9a-f]{32})", a.body.decode()).group(1), {"password": "noch ein Passwort"})
calm()
sql("DELETE FROM state WHERE name LIKE 'job_%'")
sh("php /var/www/html/bin/cron.php; chown -R www-data /testdata")
sh("sed -i -E 's/\"totp\":\"[^\"]*\"/\"totp\":\"\"/g' /testdata/admins.json")      # so you can set up your own phone at the first login
print(f"demo ready: {len(ids)} photos")
