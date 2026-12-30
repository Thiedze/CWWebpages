"""Load test on the local test server, limited to 5 processes like the hosting: 50 people browse while 10 upload.

Usage: DOCKER_HOST=unix://$HOME/.rd/docker.sock python3 -I images/tests/load.py   (after demo.py)
"""
import os
import re
import subprocess
import threading
import time

here = os.path.dirname(os.path.abspath(__file__))
core = os.path.join(here, "test_core.py")
exec(compile(open(core, encoding="utf-8").read().split("# ---- clean start")[0], core, "exec"))


def limit(text):
    """The files in public/assets are served by the same 5 processes here, so this is stricter than the hosting."""
    sh("cat > /etc/apache2/conf-enabled/zz-load.conf && apache2ctl graceful 2>/dev/null; sleep 1", text.encode())


calm()
base = Phone()
assert base.login("DEMODEMO2345", "2008"), "run demo.py first"
times = {"page": [], "thumbnail": [], "upload": []}
errors = []
stop = time.time() + 25


def timed(kind, f):
    t = time.time()
    code = f()
    times[kind].append(time.time() - t)
    if code != 200:
        errors.append((kind, code))


def browse():
    b = Phone()
    b.c = dict(base.c)
    while time.time() < stop:
        timed("page", lambda: b.req("GET", "/"))
        for u in re.findall(rb"/photo/\w{32}/s", b.body)[:8]:
            timed("thumbnail", lambda: b.req("GET", u.decode()))
        time.sleep(3)              # people look at the photos; phones have cached them by then, this test does not


def send(n):
    b = Phone()
    b.c = dict(base.c)
    csrf = b.csrf("/")
    i = 0
    while time.time() < stop:
        body = b'--B\r\nContent-Disposition: form-data; name="photo"; filename="p.jpg"\r\nContent-Type: image/jpeg\r\n\r\n' + big + b"%d-%d" % (n, i) + b"\r\n--B--\r\n"
        timed("upload", lambda: b.req("POST", "/upload", body, {"Content-Type": "multipart/form-data; boundary=B", "X-CSRF": csrf}, js=True))
        i += 1


try:
    big = sh("php -r '$i=imagecreatetruecolor(2560,1920);for($k=0;$k<6000;$k++)imagefilledellipse($i,rand(0,2560),rand(0,1920),rand(5,120),rand(5,120),rand(0,16777215));imagejpeg($i,null,88);'")
    limit("KeepAlive Off\n<IfModule mpm_prefork_module>\nStartServers 5\nServerLimit 5\nMaxRequestWorkers 5\n</IfModule>\n")
    sql("UPDATE state SET value='0' WHERE name LIKE 'job_%'")
    print(f"photo size {len(big) / 1e6:.1f} MB")
    threads = [threading.Thread(target=browse) for _ in range(50)] + [threading.Thread(target=send, args=(n,)) for n in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
finally:
    limit("")
for k, v in times.items():
    v.sort()
    print(f"{k:10} {len(v):5} requests, typical {v[len(v) // 2]:.2f} s, slowest 5% {v[int(len(v) * .95)]:.2f} s, worst {v[-1]:.2f} s")
print("errors", len(errors), errors[:5])
