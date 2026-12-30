"""Build the static campuswoche.de site.

Reads  campuswoche-src/content/   texts (seiten/, news/, rueckblicke/), site.json, news.json,
                                   galerien.json, projekte-<year>.json, programm-<year>.json, sponsoren.json
       campuswoche-src/assets/    site.css, site.js, theme.js
       campuswoche-src/htaccess
       campuswoche-src/originals/  original images and files from the old site (gallery photos at most 1600 px wide)
Writes campuswoche-modern/        the finished site, ready to upload

Registration, newsletter signup and the contact form stay on the slim WordPress
(URLs in site.json); this site only links to them.

Images are converted to WebP and cached in campuswoche-src/.imgcache.
Needs macOS (Swift, Core Image) and cwebp.

Usage: python3 -I build-campuswoche.py
"""
import concurrent.futures
import html
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "campuswoche")   # sources, backup and builds of this site
SRC = os.path.join(ROOT, "campuswoche-src")
CONTENT = os.path.join(SRC, "content")
ORIGINALS = os.path.join(SRC, "originals")   # /wp-content/<folder>/... in the texts is originals/<folder>/...
# --base /new builds a test copy that runs in a subfolder next to the old site (output: campuswoche-new)
BASE = "/" + sys.argv[sys.argv.index("--base") + 1].strip("/") if "--base" in sys.argv else ""
OUT = os.path.join(ROOT, "campuswoche-" + BASE.strip("/")) if BASE else os.path.join(ROOT, "campuswoche-modern")
CACHE = os.path.join(SRC, ".imgcache")
SITE = "https://campuswoche.de" + BASE
ASSET_VERSION = "38"
WIDTHS = (480, 960, 1600)
MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
DAYS = ["Sonntag", "Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag"]


def load(name):
    return json.load(open(os.path.join(CONTENT, name), encoding="utf-8"))


site = load("site.json")
YEAR = site["current_year"]
copy_files = set()


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def esc(s):
    return html.escape(s or "", quote=True)


def text_of(fragment):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def excerpt(fragment, limit):
    for p in re.findall(r"<p[^>]*>(.*?)</p>", fragment, flags=re.S):
        t = text_of(p)
        if len(t) > 40:
            return t if len(t) <= limit else t[:limit].rsplit(" ", 1)[0].rstrip(",.;:") + " …"
    t = text_of(fragment)
    return t if len(t) <= limit else t[:limit].rsplit(" ", 1)[0] + " …"


def slugify(s):
    s = s.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def de_date(iso):
    y, m, d = iso.split("-")
    months = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
    return f"{int(d)}. {months[int(m) - 1]} {y}"


# ---------------------------------------------------------------- images

TOOL = None


def imgtool():
    src = os.path.join(SRC, "tools", "imgtool.swift")
    exe = os.path.join(CACHE, "imgtool")
    if not os.path.exists(exe) or os.path.getmtime(exe) < os.path.getmtime(src):
        os.makedirs(CACHE, exist_ok=True)
        subprocess.run(["swiftc", "-O", src, "-o", exe], check=True)
    return exe


def run(*args):
    subprocess.run([str(a) for a in args], check=True, capture_output=True)


_dims = {}


def dims(path):
    if path not in _dims:
        out = subprocess.run([TOOL, "info", path], capture_output=True, text=True, check=True).stdout.split()
        _dims[path] = (int(out[0]), int(out[1]))
    return _dims[path]


def static_path(url):
    rel = urllib.parse.unquote(url).lstrip("/")
    if rel.startswith("media/"):                     # own files (e.g. galleries from 2024 on)
        return os.path.join(SRC, rel)
    return os.path.join(ORIGINALS, rel.removeprefix("wp-content/"))


def original_of(url):
    """Largest available version of an uploaded image (WordPress adds -WxH copies)."""
    url = re.sub(r"\?.*$", "", url)
    cands = [re.sub(r"-\d+x\d+(\.\w+)$", r"\1", url), re.sub(r"-scaled(\.\w+)$", r"\1", url), url]
    for c in cands:
        if os.path.isfile(static_path(c)):
            return c
    return None


def cache_name(url, w, mode):
    base = re.sub(r"[^A-Za-z0-9._-]", "_", urllib.parse.unquote(url).strip("/"))
    return f"{base}-{mode}{w}.webp"


def make_webp(src, out, w, mode, h=None):
    tmp = out + ".png"
    if mode == "c":
        run(TOOL, "cover", src, tmp, w, h, 0.5, 0.5, 0)
    else:
        run(TOOL, "fit", src, tmp, w, 0)
    run("cwebp", "-quiet", "-q", "80", "-m", "5", "-sharp_yuv", "-metadata", "none", tmp, "-o", out)
    os.remove(tmp)


jobs = {}   # cache path -> (src, w, mode, h)


def webp(url, w, mode="f", h=None):
    """Plan a WebP version of url; returns its public URL. Files are made in render_images()."""
    name = cache_name(url, w, mode)
    jobs[os.path.join(CACHE, name)] = (static_path(url), w, mode, h, "/media/img/" + name)
    return "/media/img/" + name


def render_images():
    todo = [(c, j) for c, j in jobs.items() if not os.path.exists(c)]
    if todo:
        print(f"converting {len(todo)} images ...", flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as ex:
            list(ex.map(lambda cj: make_webp(cj[1][0], cj[0], cj[1][1], cj[1][2], cj[1][3]), todo))
    for c, j in jobs.items():
        dst = os.path.join(OUT, j[4].lstrip("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy(c, dst)


def responsive(url):
    """(srcset, largest url, width, height) for an uploaded image, or None."""
    orig = original_of(url)
    if not orig:
        return None
    W, H = dims(static_path(orig))
    widths = sorted({w for w in WIDTHS if w < W} | {min(W, WIDTHS[-1])})
    parts = [(webp(orig, w), w) for w in widths]
    return ", ".join(f"{u} {w}w" for u, w in parts), parts[-1][0], W, H


POSTERS = os.path.join(CONTENT, "video-posters")   # preview frames of the YouTube videos (<id>.jpg)


def with_posters(html):
    """Put the video's preview frame behind the play button (a local WebP, so nothing loads from YouTube before the click)."""
    def add(m):
        vid = m.group(2)
        src = os.path.join(POSTERS, vid + ".jpg")
        if not os.path.exists(src):
            return m.group(0)
        trimmed = os.path.join(CACHE, f"poster-{vid}.png")   # older 4:3 videos come with black bars
        if not os.path.exists(trimmed) or os.path.getmtime(trimmed) < os.path.getmtime(src):
            run(TOOL, "trim", src, trimmed)
        urls = []
        for w in (480, 960):
            name = f"video-{vid}-f{w}.webp"
            jobs[os.path.join(CACHE, name)] = (trimmed, w, "f", None, "/media/img/" + name)
            urls.append(f"/media/img/{name} {w}w")
        img = (f'<img class="video-poster" src="/media/img/video-{vid}-f480.webp" srcset="{", ".join(urls)}" '
               f'sizes="(max-width: 820px) 100vw, 780px" alt="" loading="lazy" decoding="async">')
        return m.group(1) + img
    return re.sub(r'(<a class="video-load" href="https://www\.youtube\.com/watch\?v=([A-Za-z0-9_-]+)"[^>]*>)(?!<img class="video-poster")', add, html)


def card_image(url, w=640):
    orig = original_of(url) if url else None
    if not orig:
        return None
    return webp(orig, w, "c", round(w * 2 / 3))


IMG_RE = re.compile(r'(?:<a href="([^"]*)"[^>]*>\s*)?(<img [^>]*>)(\s*</a>)?')


def attr(tag, name):
    m = re.search(rf'{name}="([^"]*)"', tag)
    return m.group(1) if m else None


def picture(m, sizes_default="(max-width: 760px) calc(100vw - 2.5rem), 720px"):
    href, tag, close = m.group(1), m.group(2), m.group(3)
    src = attr(tag, "src") or ""
    if not src.startswith("/wp-content/"):
        return m.group(0)
    r = responsive(src)
    if not r:
        return m.group(0)
    srcset, largest, W, H = r
    width, height = attr(tag, "width"), attr(tag, "height")
    if not (width and height and width.isdigit() and height.isdigit()):
        width, height = str(min(W, 720)), str(round(min(W, 720) * H / W))
    cls = attr(tag, "class")
    alt = attr(tag, "alt") or ""
    copy_files.add(re.sub(r"\?.*$", "", src))
    pic = (f'<picture><source type="image/webp" srcset="{srcset}" sizes="(max-width: 760px) calc(100vw - 2.5rem), {width}px">'
           f'<img src="{src}" width="{width}" height="{height}" alt="{esc(alt)}" loading="lazy" decoding="async"></picture>')
    link_is_image = href and re.search(r"\.(jpe?g|png|gif|webp)$", href, re.I)
    if href and not link_is_image:
        return f'<a href="{href}"{(" class=" + chr(34) + cls + chr(34)) if cls else ""}>{pic}</a>'
    return f'<a href="{largest}" class="zoom{(" " + cls) if cls else ""}">{pic}</a>'


def gallery_grid(m):
    out = []
    for a in re.finditer(r'<a href="([^"]+)"><img src="([^"]+)"[^>]*></a>', m.group(0)):
        full = a.group(1)
        if not os.path.isfile(static_path(full)):
            continue
        out.append(f'<a class="zoom" href="{webp(full, 1600)}"><img src="{card_image(full, 480)}" width="480" height="320" alt="" loading="lazy" decoding="async"></a>')
    return f'<div class="gallery">{"".join(out)}</div>'


def transform(c):
    c = re.sub(r'<div class="gallery">.*?</div>', gallery_grid, c, flags=re.S)
    parts = re.split(r'(<div class="gallery">.*?</div>)', c, flags=re.S)
    return "".join(p if p.startswith('<div class="gallery">') else IMG_RE.sub(picture, p) for p in parts)


# ---------------------------------------------------------------- templates

NAV = [
    ("/", "Die Woche", "home"),
    ("/projekte/", "Projekte", "projekte"),
    ("/programm/", "Programm", "programm"),
    ("/informationen/anmeldung/", "Anmeldung", "anmeldung"),
    ("/sponsoren/", "Sponsoren", "sponsoren"),
    ("/rueckblicke/", "Rückblicke", "rueckblicke"),
    ("https://www.textilwerbewerk.de/campus-woche-2024-shirt-shop", "Shop", "shop"),
    ("/faq/", "FAQ", "faq"),
]


def head(title, desc, path, image=None):
    img = SITE + (image or site.get("og_image") or site["logo"])   # link preview: the current flyer, 1200 x 630
    v = ASSET_VERSION
    return f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{SITE}{path}">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#16181b">
<meta property="og:type" content="website">
<meta property="og:locale" content="de_DE">
<meta property="og:site_name" content="Campuswoche">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{SITE}{path}">
<meta property="og:image" content="{esc(img)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/wp-content/uploads/2016/03/fachschaft-150x150.png">
<link rel="stylesheet" href="/assets/site.css?v={v}">
<script src="/assets/theme.js?v={v}"></script>
<script src="/assets/site.js?v={v}" defer></script>
</head>
"""


def header(active, hero=False):
    def item(h, l, k):
        cls = ' class="nav-cta"' if k == "anmeldung" else ""
        cur = ' aria-current="page"' if k == active else ""
        ext = ' target="_blank" rel="noopener"' if h.startswith("http") else ""
        return f'<li><a href="{h}"{cls}{cur}{ext}>{esc(l)}</a></li>'
    items = "".join(item(*n) for n in NAV)
    return f"""<body{' class="has-hero"' if hero else ''}>
<a class="skip" href="#main">Zum Inhalt springen</a>
<header class="site-header">
  <div class="wrap bar">
    <a class="brand" href="/" aria-label="Campuswoche Startseite"><img src="{webp(site["logo"], 480)}" alt="Campuswoche" width="160" height="28"></a>
    <button class="menu-toggle" type="button" aria-expanded="false" aria-controls="nav">Menü</button>
    <nav id="nav" aria-label="Hauptnavigation"><ul>{items}</ul></nav>
    <button class="theme-toggle" type="button" aria-label="Hell oder dunkel umschalten" title="Hell oder dunkel umschalten">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a9 9 0 1 0 9 9 7 7 0 0 1-9-9z"/></svg>
    </button>
  </div>
</header>
<main id="main">
"""


def footer():
    partners = "".join(f'<li><a href="{esc(u)}" target="_blank" rel="noopener">{esc(n)}</a></li>' for n, u in site["partners"])
    return f"""</main>
<footer class="site-footer">
  <div class="footer-band">
    <div class="wrap footer-grid">
      <div>
        <img class="footer-logo" src="{webp(site["logo"], 480)}" alt="Campuswoche" width="180" height="32" loading="lazy" decoding="async">
        <p>Die Projektwoche am Campus Bocholt der Westfälischen Hochschule.</p>
        <p><a class="button button-light button-small" href="{esc(site["newsletter_url"])}">Benachrichtigung zum Anmeldungsstart</a></p>
      </div>
      <div>
        <h2 class="footer-title">Informationen</h2>
        <ul class="footer-links">
          <li><a href="/faq/">FAQ</a></li>
          <li><a href="/informationen/teilnahmebedingungen/">Teilnahmebedingungen</a></li>
          <li><a href="/informationen/anfahrt/">Anfahrt</a></li>
          <li><a href="/rueckblicke/videos/">Videos</a></li>
          <li><a href="{esc(site["contact_url"])}">Kontakt</a></li>
          <li><a href="/informationen/impressum/">Impressum</a></li>
          <li><a href="/informationen/datenschutz/">Datenschutz</a></li>
        </ul>
      </div>
      <div>
        <h2 class="footer-title">Social Media &amp; Partner</h2>
        <ul class="footer-links">
          <li><a class="social" href="{esc(site["instagram"])}" target="_blank" rel="noopener"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.5" r="1"/></svg>Instagram</a></li>
          {partners}
        </ul>
      </div>
    </div>
  </div>
  <div class="footer-bottom"><div class="wrap">Campuswoche · Fachbereich Wirtschaft und Informationstechnik · Campus Bocholt der Westfälischen Hochschule</div></div>
</footer>
</body>
</html>
"""


def page(path, title, desc, body, active="", hero=False, image=None, full_title=None):
    out = os.path.join(OUT, path.strip("/"), "index.html") if path != "/" else os.path.join(OUT, "index.html")
    write(out, head(full_title or f"{title} · Campuswoche", desc, path, image) + header(active, hero) + with_posters(body) + footer())
    sitemap.append(path)


def article(title, content, crumbs=None, extra=""):
    cr = ""
    if crumbs:
        cr = '<nav class="crumbs" aria-label="Brotkrumen">' + '<span aria-hidden="true">/</span>'.join(f'<a href="{h}">{esc(l)}</a>' for h, l in crumbs) + "</nav>"
    return f"""<article class="wrap article">
  {cr}
  <h1>{esc(title)}</h1>
  <div class="prose">
{content}
  </div>
  {extra}
</article>
"""


def reg_button(cls, with_icon=False):
    """Ticket shop button once the Eventfrog event is published (site.json registration_open), until then the notification sign up."""
    if site.get("registration_open"):
        return f'<a class="{cls}" href="{esc(site["registration_url"])}">{icon("ticket") if with_icon else ""}Zur Anmeldung</a>'
    return f'<a class="{cls}" href="{esc(site["newsletter_url"])}">{icon("bell") if with_icon else ""}Benachrichtigung zum Anmeldungsstart</a>'


def registration_state():
    return "Die Anmeldung ist geöffnet." if site.get("registration_open") else f"Die Anmeldung ist {esc(site['registration_opens'])} geöffnet."


def cta_panel():
    if site.get("registration_open"):
        text = "Die Anmeldung ist geöffnet. Wähl dein Projekt und sichere dir deinen Platz."
    else:
        text = f"Die Anmeldung ist {esc(site['registration_opens'])} geöffnet. Trag dich ein, dann sagen wir dir Bescheid, sobald es losgeht."
    return f"""<div class="cta-panel">
  <div>
    <p class="eyebrow">Sei dabei</p>
    <h2>Eine Woche Technik zum Anfassen</h2>
    <p>{text}</p>
  </div>
  <div class="cta-buttons">
    {reg_button("button button-light")}
  </div>
</div>"""


def section_head(eyebrow, title, link=None, center=False):
    more = f'<a class="more" href="{link[0]}">{esc(link[1])}</a>' if link else ""
    return (f'<div class="section-head{" center" if center else ""}"><div><p class="eyebrow">{esc(eyebrow)}</p>'
            f'<h2>{esc(title)}</h2></div>{more}</div>')


# simple line icons (own drawings, stroke = currentColor)
ICONS = {
    "bell": '<path d="M6 9a6 6 0 0 1 12 0c0 6 2.5 8 2.5 8h-17S6 15 6 9"/><path d="M10 20.5a2.2 2.2 0 0 0 4 0"/>',
    "download": '<path d="M12 4v11"/><path d="m7 10 5 5 5-5"/><path d="M5 20h14"/>',
    "ticket": '<path d="M3 8a2 2 0 0 0 2-2h14a2 2 0 0 0 2 2v2a2 2 0 0 0 0 4v2a2 2 0 0 0-2 2H5a2 2 0 0 0-2-2v-2a2 2 0 0 0 0-4z"/><path d="M14 6v12" stroke-dasharray="2 2"/>',
    "anmelden": '<path d="M7 3h8l4 4v14H7z"/><path d="M15 3v4h4"/><path d="M10 12h6M10 16h3"/><circle cx="17" cy="18" r="3.2"/><path d="m15.7 18 1 1 1.8-2"/>',
    "unterkunft": '<path d="M3 19v-8M3 15h18v4M21 19v-6a3 3 0 0 0-3-3h-7v5"/><circle cx="7" cy="12" r="2"/>',
    "projekt": '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/><path d="m8 9 2 2-2 2M12 13h4"/>',
    "abschluss": '<circle cx="12" cy="9" r="5"/><path d="m12 6.6.8 1.6 1.8.3-1.3 1.2.3 1.8-1.6-.9-1.6.9.3-1.8-1.3-1.2 1.8-.3z"/><path d="M9 13.5 7.5 21l4.5-2 4.5 2-1.5-7.5"/>',
    "studium": '<path d="M2 9l10-5 10 5-10 5z"/><path d="M6 11v5c3 2.5 9 2.5 12 0v-5M22 9v6"/>',
    "makerspace": '<path d="M14.5 6.5a4 4 0 0 0-5.3 5.3L4 17l3 3 5.2-5.2a4 4 0 0 0 5.3-5.3l-2.4 2.4-2.6-.4-.4-2.6z"/>',
    "schule": '<path d="M4 20V9l8-5 8 5v11"/><path d="M9 20v-6h6v6M4 20h16"/>',
    "uni": '<circle cx="12" cy="7" r="3"/><path d="M5 20c0-4 3-7 7-7s7 3 7 7"/><path d="M3 10l2 1M21 10l-2 1"/>',
}


def icon(name):
    return f'<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">{ICONS[name]}</svg>'


def info_cards(items, cls="steps"):
    """items: (icon, title, paragraphs[, url]); with a url the whole card links out."""
    out = []
    for it in items:
        i, t, body = it[:3]
        url = it[3] if len(it) > 3 else None
        inner = f'{icon(i)}<h3>{esc(t)}</h3>{"".join(f"<p>{esc(x)}</p>" for x in body)}'
        if url:
            inner = f'<a href="{esc(url)}" target="_blank" rel="noopener">{inner}<span class="card-link">Mehr erfahren</span></a>'
        out.append(f'<li{" class=" + chr(34) + "linked" + chr(34) if url else ""}>{inner}</li>')
    return f'<ul class="{cls}">' + "".join(out) + "</ul>"


def project_cards(projects, year):
    cards = []
    for p in projects:
        img = card_image(p["image"])
        media = (f'<img src="{img}" width="640" height="427" alt="" loading="lazy" decoding="async">' if img
                 else f'<span class="card-placeholder" aria-hidden="true">{esc(p["name"][:2])}</span>')
        cards.append(f"""<li class="card"><a href="/projekte/{p["slug"]}/">
  <div class="card-media">{media}</div>
  <div class="card-body"><h3>{esc(p["name"])}</h3><p>{esc(excerpt(p["description_html"], 110))}</p><span class="pill">Mehr erfahren</span></div>
</a></li>""")
    return f'<ul class="cards">{"".join(cards)}</ul>'


def sponsor_wall(sponsors, links=True):
    items = []
    # d.velop always first, then alphabetical
    first = lambda s: 0 if s["name"].lower().replace(".", "").replace(" ", "").startswith("dvelop") else 1
    for s in sorted(sponsors, key=lambda s: (first(s), s["name"].lower())):
        orig = original_of(s["logo"])
        if not orig:
            continue
        img = f'<img src="{webp(orig, 400)}" alt="{esc(s["name"])}" loading="lazy" decoding="async">'
        if links and s.get("url"):
            img = f'<a href="{esc(s["url"])}" target="_blank" rel="noopener">{img}</a>'
        items.append(f"<li>{img}</li>")
    return f'<ul class="sponsor-wall">{"".join(items)}</ul>'


event_colors = set()


EV_TYPES = {"essen": "Essen", "projekt": "Projektzeit", "abend": "Abendprogramm", "orga": "Ankommen, Vorstellen, Abreisen"}
ORGA = ("anreise", "begrüßung", "präsentation", "aufräumen", "abreise")


def ev_type(title):
    t = title.lower()
    if t in ("frühstück", "mittagessen", "abendessen"):
        return "essen"
    if t == "projekte":
        return "projekt"
    if any(k in t for k in ORGA):
        return "orga"
    return "abend"


def countdown():
    """Countdown to the start of the next Campuswoche, ticked by site.js. Without JavaScript only the start date shows."""
    start = datetime.datetime.fromisoformat(site["event_start"])
    when = f'{DAYS[(start.weekday() + 1) % 7]}, {start.day}. {MONTHS[start.month - 1]} {start.year}, {start:%H:%M} Uhr'
    units = [("d", "Tage"), ("h", "Stunden"), ("m", "Minuten"), ("s", "Sekunden")]
    tiles = "".join(f'<li><b data-unit="{u}">00</b><span>{label}</span></li>' for u, label in units)
    return f"""<div class="countdown" data-start="{esc(site["event_start"])}" data-end="{esc(site["event_end"])}">
        <p class="countdown-label">Noch bis zur Campuswoche {start.year}</p>
        <ol class="countdown-tiles" role="timer">{tiles}</ol>
        <p class="countdown-live">Die Campuswoche läuft gerade. Schön, dass ihr da seid!</p>
      </div>
      <p class="countdown-start">Start: <time datetime="{esc(site["event_start"])}">{when}</time></p>"""


def program_view(prog, compact=False):
    days = []
    for d in prog["days"]:
        evs = []
        for e in d["events"]:
            kind = ev_type(e["title"])
            if compact and kind in ("essen", "projekt"):
                continue
            desc = ""
            if not compact and text_of(e.get("description_html", "")):
                desc = f'<details><summary>Details</summary><div class="prose">{e["description_html"]}</div></details>'
            sub = f'<span class="ev-sub">{esc(e["subtitle"])}</span>' if e.get("subtitle") else ""
            evs.append(f'<li class="ev ev-{kind}"><span class="ev-time"><b>{e["start"]}</b><span>bis {e["end"]}</span></span>'
                       f'<div class="ev-body"><strong>{esc(e["title"])}</strong>{sub}{desc}</div></li>')
        days.append(f'<section class="day"><h3>{esc(d["day"])}</h3><ol class="events">{"".join(evs)}</ol></section>')
    legend = "" if compact else ('<ul class="program-legend">' + "".join(
        f'<li class="ev-{k}"><i aria-hidden="true"></i>{esc(v)}</li>' for k, v in EV_TYPES.items()) + "</ul>")
    return f'{legend}<div class="program{" program-compact" if compact else ""}">{"".join(days)}</div>'


# ---------------------------------------------------------------- build

sitemap = []


def images_text(t):
    """Texts between <!-- images --> and <!-- /images --> appear once the photo site is online (site.json images_online)."""
    if site.get("images_online"):
        return re.sub(r"<!-- /?images -->", "", t)
    return re.sub(r"<!-- images -->.*?<!-- /images -->\n*", "", t, flags=re.S)


def main():
    global TOOL
    TOOL = imgtool()
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)

    pages = site["pages"]
    seite = lambda slug: images_text(read(os.path.join(CONTENT, "seiten", slug + ".html")))
    # current projects first, then a selection from earlier years (the page text speaks of "Projekte aus den letzten Jahren")
    projects = load(f"projekte-{YEAR}.json")["projects"] + [dict(p, archive=True) for p in load("projekte-archiv.json")["projects"]]
    projects = [p for p in projects if p.get("image") and original_of(p["image"])]   # only projects with a picture
    # most places first, current and older projects mixed
    projects.sort(key=lambda p: -int(p.get("max") or 0))
    prog = load(f"programm-{YEAR}.json")
    sponsors = load("sponsoren.json")["sponsors"]
    galleries = sorted(load("galerien.json"), key=lambda g: g["year"], reverse=True)
    for p in projects:
        p.setdefault("slug", slugify(p["name"]))

    # ---- home
    current = [s for s in sponsors if YEAR in s["years"]]
    year_cards, used_sizes = [], set()
    for g in galleries:
        imgs = [i for i in g["images"] if os.path.isfile(static_path(i))]
        if not imgs:
            continue
        # start a third into the gallery; skip photos that were uploaded to several years
        order = imgs[len(imgs) // 3:] + imgs[:len(imgs) // 3]
        pick = next((i for i in order if os.path.getsize(static_path(i)) not in used_sizes), order[0])
        used_sizes.add(os.path.getsize(static_path(pick)))
        cover = card_image(pick, 480)
        year_cards.append(f'<li><a href="/rueckblicke/{g["year"]}/"><img src="{cover}" width="480" height="320" alt="" loading="lazy" decoding="async"><span>{g["year"]}</span></a></li>')

    # hero collage: real photos from the 2023 week (Illumigon, electronics desk, outdoor build)
    collage_src = ["/wp-content/gallery/campuswoche-2023/raw_fa388fa66481b49d1e36b79a1cb436b8.jpg",
                   "/wp-content/gallery/campuswoche-2023/raw_d982b816cc1bdb1a9f41fc026df86242.jpg",
                   "/wp-content/gallery/campuswoche-2023/raw_7efb3a14440a1c869cd06af5f750db46.jpg"]
    collage = "".join(f'<img class="c{i}" src="{webp(original_of(u), 640, "c", 640)}" width="640" height="640" alt=""{" fetchpriority=" + chr(34) + "high" + chr(34) if i == 0 else " decoding=" + chr(34) + "async" + chr(34)}>'
                      for i, u in enumerate(collage_src) if original_of(u))
    # first video of the videos page as trailer (click to load, no YouTube before the click)
    vm = re.search(r'<div class="video[^"]*">.*?</a></div>', seite("videos"), re.S)
    trailer = vm.group(0) if vm else ""
    # homepage intro: from the first subheading up to "Teilnahme" (that part is covered by the "So läuft" band, the FAQ by /faq/)
    home_src = seite("home")
    a = home_src.find("<h3>"); b = home_src.find("<h4>Teilnahme")
    intro_src = home_src[a if a >= 0 else 0:b if b > 0 else len(home_src)]
    intro_src = re.sub(r"<(/?)h3>", r"<\1h2>", intro_src, count=2)
    intro = transform(intro_src) + '<p><a class="button" href="/faq/">Fragen und Antworten</a></p>'

    steps = info_cards([
        ("anmelden", "Ihr meldet euch an", [
            "Mitmachen könnt ihr ab 16 Jahren. Zur Auswahl stehen spannende Projekte aus Informations- und Kommunikationstechnik, Mechatronik und Bionik.",
            "Der Beitrag von 50 Euro (Ehemalige 80 Euro) deckt Material, Verpflegung und Unterkunft ab."]),
        ("unterkunft", "Teilnahme und Unterkunft", [
            "Ihr könnt die ganze Woche in der Hochschule bleiben. Geschlafen wird in den „Zimmern mit Seeblick“, unseren Seminarräumen an der Gräfte. Schlafsack und Luftmatratze bringt ihr mit.",
            "Frühstück gibt es im Küchenzelt, mittags geht es in die Mensa, abends kocht ein Caterer oder wir grillen. Vegetarisch und vegan auf Wunsch."]),
        ("projekt", "Arbeit an euren Projekten", [
            "Am Anfang lernt ihr eure Gruppe kennen, danach arbeitet ihr jeden Tag an eurem Projekt.",
            "Abends gibt es ein lockeres Programm aus Vorträgen, Events und Lagerfeuer. Eigene Projekte sind ausdrücklich willkommen."]),
        ("abschluss", "Abschluss der Woche", [
            "Am Freitagnachmittag stellen alle Gruppen ihre Projekte vor.",
            "Danach packen wir gemeinsam zusammen und räumen auf. Eure Projekte dürft ihr mit nach Hause nehmen."]),
    ])
    more = info_cards([
        ("studium", "Infos zu Studiengängen", ["Dein Studium am Campus Bocholt"], "https://www.w-hs.de/studium/studiengaenge/"),
        ("makerspace", "Studentischer Makerspace", ["Jeden Donnerstagnachmittag"], "https://www.w-hs.de/win/service/makerspace/"),
        ("schule", "Makerspace für Schüler:innen", ["Dienstags am Nachmittag"]),
        ("uni", "Junge Uni", ["Studienluft schnuppern"], "https://www.juboh.de/"),
    ], "steps steps-small")

    flyer_section = ""
    if site.get("flyer_image"):
        flyer_section = f"""<section class="wrap section flyer">
  <a class="flyer-image zoom" href="{webp(site["flyer_image"], 1600)}"><img src="{webp(site["flyer_image"], 960)}" srcset="{webp(site["flyer_image"], 480)} 480w, {webp(site["flyer_image"], 960)} 960w" sizes="(max-width: 520px) 90vw, 480px" width="480" height="666" alt="Flyer der Campuswoche {site["event_start"][:4]}: 25. bis 30. Juli, Anmeldung ab Ostern" loading="lazy" decoding="async"></a>
  <div class="flyer-copy">
    <p class="eyebrow">Sag's weiter</p>
    <h2>Der Flyer {site["event_start"][:4]}</h2>
    <p>Kennst du jemanden, der Lust auf Technik hat? Teile den Flyer oder druck ihn aus und häng ihn in deiner Schule, Uni oder im Jugendzentrum auf.</p>
    <p><a class="button" href="{esc(site["flyer_pdf"])}" download>{icon("download")}Flyer als PDF</a></p>
  </div>
</section>"""

    # the id and data attributes of the date heading are read by other software: keep them stable
    body = f"""<section class="hero">
  <div class="wrap hero-grid">
    <div class="hero-copy">
      <p class="eyebrow">Projektwoche am Campus Bocholt</p>
      <h1 id="campuswoche-date" data-start="{esc(site["event_start"])}" data-end="{esc(site["event_end"])}">{esc(site["event_date"])}</h1>
      <p class="hero-sub">Eine Woche lang bauen, löten und programmieren technikbegeisterte Schüler:innen, Studierende und Ehemalige ab 16 Jahren an der Westfälischen Hochschule in Bocholt.</p>
      <div class="cta-buttons">
        <a class="button button-light" href="#ablauf">Ablauf der Woche</a>
        {reg_button("button button-ghost")}
      </div>
      {countdown()}
    </div>
    <div class="hero-collage" aria-hidden="true">{collage}</div>
  </div>
  <svg class="hero-wave" viewBox="0 0 1440 90" preserveAspectRatio="none" aria-hidden="true"><path d="M0 60 C 360 0 720 0 1080 40 S 1440 70 1440 70 V90 H0z"/></svg>
</section>

<section class="wrap section split" id="die-woche">
  <div class="prose intro">
    <p class="eyebrow">Es bewegt sich was</p>
{intro}
  </div>
  <aside class="split-media">
    {trailer}
    <p><a class="button" href="/rueckblicke/videos/">Zu den Videos</a></p>
  </aside>
</section>

<section class="band" id="ablauf">
  <div class="wrap">
    {section_head("Seit 2007 eine Erfolgsgeschichte", "So läuft eine Campuswoche ab", center=True)}
    {steps}
  </div>
</section>

<section class="wrap section">
  {section_head("Projekte aus den vergangenen Jahren", "Projekte", ("/projekte/", "Alle Projekte"))}
  {project_cards(projects[:8], YEAR)}
</section>

<section class="wrap section">
  {section_head("Eine Woche voller Programm", "Programm", ("/programm/", "Ganzes Programm"))}
  {program_view(prog, compact=True)}
</section>

{flyer_section}

<section class="band band-alt">
  <div class="wrap">
    {section_head("Auch nach der Campuswoche", "Weitere Möglichkeiten am Campus Bocholt", center=True)}
    {more}
  </div>
</section>


<section class="wrap section">
  {section_head("Danke", "Unsere Sponsoren", ("/sponsoren/", "Mehr zu den Sponsoren"))}
  {sponsor_wall(current)}
</section>

<section class="wrap section">
  {section_head("Seit 2007", "Rückblicke", ("/rueckblicke/", "Alle Jahre"))}
  <ul class="years">{"".join(year_cards[:8])}</ul>
</section>

<section class="wrap section">{cta_panel()}</section>
"""
    page("/", "Campuswoche", excerpt(seite("home"), 155), body, "home", hero=True, full_title=f"Campuswoche · Die Projektwoche am Campus Bocholt")

    # ---- projects
    # direct link to the Eventfrog event page, which is the ticket shop (one ticket category per project)
    shop_button = f"""<div class="shop-note">
  <div><h2>Die Projekte der nächsten Campuswoche</h2>
  <p>Welche Projekte es beim nächsten Mal gibt, siehst du bei der Anmeldung. Dort wählst du direkt dein Projekt aus. {registration_state()}</p></div>
  <p class="shop-link">{reg_button("button", with_icon=True)}</p>
</div>"""
    page("/projekte/", "Projekte", "Projekte aus vergangenen Campuswochen. Die Projekte der nächsten Campuswoche findest du bei der Anmeldung.",
         f'<div class="wrap page-head"><p class="eyebrow">Rückblick</p><h1>Projekte vergangener Jahre</h1><div class="prose lead">{transform(seite("projekte"))}</div>{shop_button}</div><section class="wrap section">{project_cards(projects, YEAR)}</section>',
         "projekte")
    for i, p in enumerate(projects):
        r = responsive(p["image"]) if p.get("image") else None
        img = ""
        if r:
            srcset, largest, W, H = r
            img = f'<a class="zoom project-image" href="{largest}"><img src="{webp(original_of(p["image"]), 960)}" srcset="{srcset}" sizes="(max-width: 760px) 100vw, 720px" alt="" width="{W}" height="{H}"></a>'
        facts = ""   # no seat counts on the site: availability lives in the ticket shop
        nxt = projects[(i + 1) % len(projects)]
        extra = f'<nav class="pager"><a href="/projekte/"><span>Übersicht</span>Alle Projekte</a><a class="pager-next" href="/projekte/{nxt["slug"]}/"><span>Nächstes Projekt</span>{esc(nxt["name"])}</a></nav>'
        page(f'/projekte/{p["slug"]}/', p["name"], excerpt(p["description_html"], 155),
             article(p["name"], img + facts + p["description_html"], [("/projekte/", "Projekte")], cta_panel() + extra), "projekte")

    # ---- program
    page("/programm/", "Programm", f"Das Wochenprogramm der Campuswoche {YEAR}.",
         f'<div class="wrap page-head"><h1>Programm</h1><p class="lead">Von der Anreise am Sonntag bis zum Restegrillen am Freitag. Tipp auf „Details“ für mehr Infos.</p></div><section class="wrap section">{program_view(prog)}</section>',
         "programm")

    # ---- registration info
    page("/informationen/anmeldung/", "Anmeldung", "Anmeldung zur Campuswoche.",
         article(pages["anmeldung"]["title"], transform(seite("anmeldung")), extra=cta_panel()), "anmeldung")

    # ---- sponsors
    years = sorted({y for s in sponsors for y in s["years"]}, reverse=True)
    other = " ".join(f'<a class="chip chip-link" href="/sponsoren/{y}/">{y}</a>' for y in years if y != YEAR)
    page("/sponsoren/", "Sponsoren", "Die Sponsoren der Campuswoche.",
         article("Sponsoren", transform(seite("sponsoren")) + sponsor_wall(current) + f"<h2>Frühere Jahre</h2><p>{other}</p>"),
         "sponsoren")
    for y in years:
        if y == YEAR:
            continue
        ss = [s for s in sponsors if y in s["years"]]
        page(f"/sponsoren/{y}/", f"Sponsoren {y}", f"Die Sponsoren der Campuswoche {y}.",
             article(f"Sponsoren {y}", f"<p>Vielen Dank an alle, die die Campuswoche {y} unterstützt haben.</p>" + sponsor_wall(ss, links=False), [("/sponsoren/", "Sponsoren")]),
             "sponsoren")

    # ---- reviews and galleries
    # ---- Rückblicke: intro, best of (content/bestof.json), all years, posters and videos (no sponsors here)
    rb = seite("rueckblicke")
    m = re.match(r"\s*(<p>.*?</p>)", rb, re.S)
    rb_intro, rb_rest = (m.group(1), rb[m.end():]) if m else ("", rb)
    archive = []
    for sec in re.split(r"(?=<h2>)", rb_rest):
        h = re.search(r"<h2>(.*?)</h2>", sec, re.S)
        if not h:
            continue
        poster = re.search(r'<img[^>]*src="([^"]+)"', sec)
        video = re.search(r'<div class="video[^"]*">.*?</a></div>', sec, re.S)
        cols = ""
        if poster:
            src = re.sub(r"-\d+x\d+(\.\w+)$", r"\1", poster.group(1))
            full = src if original_of(src) else poster.group(1)
            thumb = webp(original_of(full), 480) if original_of(full) else full
            big = webp(original_of(full), 1600) if original_of(full) else full   # lightbox: WebP, not the original file
            cols += f'<a class="rb-poster zoom" href="{big}"><img src="{thumb}" alt="Plakat {esc(text_of(h.group(1)))}" loading="lazy" decoding="async"></a>'
        if video:
            cols += f'<div class="rb-video">{video.group(0)}</div>'
        archive.append(f'<article class="rb-year"><h3>{esc(text_of(h.group(1)))}</h3><div class="rb-row">{cols}</div></article>')
    best = []
    for n, b in enumerate(load("bestof.json")):
        if not original_of(b["image"]):
            continue
        big = n in (0, 9)
        thumb = card_image(b["image"], 960 if big else 480)
        best.append(f'<a{" class=" + chr(34) + "big" + chr(34) if big else ""} href="{webp(original_of(b["image"]), 1600)}">'
                    f'<img src="{thumb}" width="{960 if big else 480}" height="{640 if big else 320}" alt="Campuswoche {b["year"]}" loading="lazy" decoding="async">'
                    f'<span>{b["year"]}</span></a>')
    page("/rueckblicke/", "Rückblicke", "Bilder und Rückblicke aus allen Jahren der Campuswoche.",
         f'''<div class="wrap page-head"><h1>Rückblicke</h1><div class="prose lead">{transform(rb_intro)}</div></div>
<section class="wrap section">{section_head("Das Beste aus über 15 Jahren", "Best of")}<div class="bestof">{"".join(best)}</div></section>
<section class="wrap section">{section_head("Fotos nach Jahr", "Alle Jahre")}<ul class="years">{"".join(year_cards)}</ul></section>
<section class="wrap section">{section_head("Plakate und Videos", "Die letzten Jahre", ("/rueckblicke/videos/", "Alle Videos"))}<div class="rb-archive">{"".join(archive)}</div></section>''',
         "rueckblicke")
    for g in galleries:
        intro_file = os.path.join(CONTENT, "rueckblicke", f'{g["year"]}.html')
        intro = transform(read(intro_file)) if os.path.exists(intro_file) else ""
        grid = "".join(f'<a class="zoom" href="{webp(i, 1600)}"><img src="{card_image(i, 480)}" width="480" height="320" alt="Campuswoche {g["year"]}, Bild {n + 1}" loading="lazy" decoding="async"></a>'
                       for n, i in enumerate(g["images"]) if os.path.isfile(static_path(i)))
        page(f'/rueckblicke/{g["year"]}/', f'Bilder {g["year"]}', f'Bilder von der Campuswoche {g["year"]}.',
             article(f'Campuswoche {g["year"]}', intro + f'<div class="gallery">{grid}</div>', [("/rueckblicke/", "Rückblicke")]), "rueckblicke")

    # ---- simple pages
    for slug, path, active in [("teilnahmebedingungen", "/informationen/teilnahmebedingungen/", "faq"),
                               ("anfahrt", "/informationen/anfahrt/", "faq"),
                               ("impressum", "/informationen/impressum/", ""),
                               ("datenschutz", "/informationen/datenschutz/", ""),
                               ("videos", "/rueckblicke/videos/", "rueckblicke")]:
        c = transform(seite(slug))
        page(path, pages[slug]["title"], excerpt(c, 155) or pages[slug]["title"], article(pages[slug]["title"], c), active)

    # ---- FAQ: accordion cards, side panel, FAQPage structured data
    faq_items = re.findall(r"<details>\s*<summary>(.*?)</summary>(.*?)</details>", seite("faq"), re.S)
    acc, ld = [], []
    for n, (q, a) in enumerate(faq_items):
        q_txt = text_of(q)
        acc.append(f'<details class="faq-item"{" open" if n == 0 else ""}><summary><span class="faq-q">{esc(q_txt)}</span>'
                   f'<span class="faq-toggle" aria-hidden="true"></span></summary><div class="faq-a prose">{transform(a.strip())}</div></details>')
        ld.append({"@type": "Question", "name": q_txt, "acceptedAnswer": {"@type": "Answer", "text": text_of(a)}})
    ld_json = json.dumps({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": ld}, ensure_ascii=False).replace("</", "<\\/")
    mail = esc(site["contact_email"])
    page("/faq/", "FAQ", "Antworten auf die häufigsten Fragen zur Campuswoche: Teilnahme, Kosten, Alter, Übernachtung und Anmeldung.",
         f'''<div class="wrap page-head faq-head"><p class="eyebrow">Fragen und Antworten</p><h1>Häufige Fragen</h1>
<p class="lead">Alles Wichtige zur Campuswoche auf einen Blick. Deine Frage ist nicht dabei? Schreib uns einfach.</p></div>
<section class="wrap section faq-layout">
  <div class="faq-list">{"".join(acc)}</div>
  <aside class="faq-side">
    <div class="faq-help"><h2>Noch Fragen?</h2><p>Wir antworten meist innerhalb weniger Tage.</p>
      <p><a class="button button-light" href="mailto:{mail}">Mail an uns</a></p></div>
    <nav class="faq-links" aria-label="Weitere Informationen"><h2>Auch interessant</h2><ul>
      <li><a href="/informationen/anmeldung/">Anmeldung</a></li>
      <li><a href="/informationen/teilnahmebedingungen/">Teilnahmebedingungen</a></li>
      <li><a href="/informationen/anfahrt/">Anfahrt</a></li>
      <li><a href="/programm/">Programm</a></li></ul></nav>
  </aside>
</section>
<script type="application/ld+json">{ld_json}</script>
''', "faq")

    # ---- contact: plain mail, no form (no PHP)
    mail = esc(site["contact_email"])
    page("/informationen/kontakt/", "Kontakt", "Kontakt zur Campuswoche.",
         article("Kontakt", f'<p>Du hast Fragen zur Campuswoche, zu den Projekten oder zur Anmeldung? Schreib uns einfach eine Mail an <a href="mailto:{mail}">{mail}</a>.</p>'
                 f'<p><a class="button" href="mailto:{mail}">Mail an die Campuswoche</a></p><p>Viele Antworten findest du auch in unseren <a href="/faq/">FAQ</a>.</p>'),
         "faq")

    # ---- notification about the registration start: Brevo sign-up form (double opt-in), styled by us.
    # Without JavaScript the browser posts to Brevo directly; with it, assets/site.js sends it in the background.
    page("/informationen/benachrichtigung/", "Benachrichtigung", "Lass dich benachrichtigen, sobald die Anmeldung zur Campuswoche öffnet.",
         article("Benachrichtigung zum Anmeldungsstart",
                 f'<p>Die Anmeldung zur nächsten Campuswoche ist {esc(site["registration_opens"])} geöffnet. Wir schicken dir eine kurze Mail, sobald es losgeht. Mehr nicht.</p>'
                 f'<form class="notify-form" action="{esc(site["newsletter_form_action"])}" method="post">'
                 '<div class="notify-names">'
                 '<div><label for="notify-first">Vorname</label><input id="notify-first" type="text" name="VORNAME" required autocomplete="given-name"></div>'
                 '<div><label for="notify-last">Nachname</label><input id="notify-last" type="text" name="NACHNAME" required autocomplete="family-name"></div>'
                 '</div>'
                 '<label for="notify-email">Deine E-Mail-Adresse</label>'
                 '<div class="notify-row"><input id="notify-email" type="email" name="EMAIL" required autocomplete="email" placeholder="name@beispiel.de">'
                 '<button class="button" type="submit">Benachrichtigen</button></div>'
                 '<input class="notify-trap" type="text" name="email_address_check" value="" tabindex="-1" autocomplete="off" aria-hidden="true">'
                 '<input type="hidden" name="locale" value="de"><input type="hidden" name="html_type" value="simple">'
                 '<p class="notify-msg" role="status" aria-live="polite" hidden></p>'
                 '</form>'
                 '<p class="muted">Nach dem Absenden bekommst du eine Mail mit einem Bestätigungslink. Erst wenn du darauf klickst, bist du eingetragen. '
                 'Deine Adresse nutzen wir nur für diese Benachrichtigung und speichern sie beim Newsletterdienst Brevo '
                 '(mehr in der <a href="/informationen/datenschutz/">Datenschutzerklärung</a>). '
                 'Abmelden kannst du dich jederzeit über den Link in jeder Mail.</p>'),
         "anmeldung")

    # ---- 404
    write(os.path.join(OUT, "404.html"), head("Seite nicht gefunden · Campuswoche", "Seite nicht gefunden", "/404.html") + header("") +
          '<div class="wrap page-head notfound"><p class="big">404</p><h1>Seite nicht gefunden</h1><p class="lead">Diese Seite gibt es nicht (mehr).</p><p><a class="button" href="/">Zur Startseite</a></p></div>' + footer())

    # ---- sitemap, robots, assets, htaccess
    write(os.path.join(OUT, "sitemap.xml"), '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + "".join(f"  <url><loc>{SITE}{urllib.parse.quote(u)}</loc></url>\n" for u in sitemap) + "</urlset>\n")
    write(os.path.join(OUT, "robots.txt"), f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
    shutil.copytree(os.path.join(SRC, "assets"), os.path.join(OUT, "assets"))
    # version the CSS imports too, so a new brand colour or font is not hidden by the browser cache
    css_out = os.path.join(OUT, "assets", "site.css")
    write(css_out, re.sub(r'@import url\("(/assets/[^"?]+\.css)"\);', lambda m: f'@import url("{m.group(1)}?v={ASSET_VERSION}");', read(css_out)))
    write(os.path.join(OUT, "assets", "vars.css"), f':root {{ --brand: {site["accent"]}; }}\n'
          + "".join(f'.ev[data-color="{c[1:]}"] {{ --ev: {c}; }}\n' for c in sorted(event_colors)))
    shutil.copy(os.path.join(SRC, "htaccess"), os.path.join(OUT, ".htaccess"))
    render_images()

    # ---- files copied 1:1 (fallback images, logo, poster, downloads)
    copy_files.add(site["banner"])   # used by site.css
    copy_files.add(site["logo"])     # og:image for link previews (absolute URL, not found by the src/href scan)
    if site.get("og_image"):
        copy_files.add(site["og_image"])
    for d, _, files in os.walk(OUT):
        for f in files:
            if f.endswith(".html"):
                t = read(os.path.join(d, f))
                copy_files.update(r for r in re.findall(r'(?:src|href)="(/(?:wp-content|media)/[^"#?]+)"', t))
    missing = []
    for r in sorted(copy_files):
        dst = os.path.join(OUT, urllib.parse.unquote(r).lstrip("/"))
        if os.path.exists(dst):
            continue
        src = static_path(r)
        if os.path.isfile(src):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy(src, dst)
        else:
            missing.append(r)
    print(f"{len(sitemap)} pages, {len(jobs)} images")
    if missing:
        print("MISSING:", *missing[:30], sep="\n  ")
    sys.path.insert(0, HERE)
    import wp_cleanup
    stripped = sum(wp_cleanup.strip_metadata(os.path.join(d, f), imgtool()) for d, _, fs in os.walk(OUT) for f in fs
                   if f.lower().endswith((".jpg", ".jpeg", ".png")))
    print(f"metadata stripped from {stripped} copied images")
    leave_wordpress()
    if BASE:
        rebase()


def leave_wordpress():
    """No WordPress paths in the published site: /wp-content/... becomes /media/... and the generated
    images lose their "wp-content_" prefix. Old links are redirected in .htaccess."""
    old_dir = os.path.join(OUT, "wp-content")
    if os.path.isdir(old_dir):
        shutil.copytree(old_dir, os.path.join(OUT, "media"), dirs_exist_ok=True)
        shutil.rmtree(old_dir)
    img = os.path.join(OUT, "media", "img")
    renamed = 0
    for f in os.listdir(img):
        if f.startswith("wp-content_"):
            os.replace(os.path.join(img, f), os.path.join(img, f[len("wp-content_"):]))
            renamed += 1
    changed = 0
    for d, _, files in os.walk(OUT):
        for f in files:
            if f.endswith((".html", ".css", ".js", ".xml", ".txt", ".json")):
                fp = os.path.join(d, f)
                t = read(fp)
                n = t.replace("/media/img/wp-content_", "/media/img/").replace("/wp-content/", "/media/")
                if n != t:
                    write(fp, n)
                    changed += 1
    print(f"wp-content moved to media, {renamed} images renamed, {changed} files rewritten")
    # clean names (no WordPress size suffixes, year/month folders, nggallery_import), own CSS classes
    sys.path.insert(0, HERE)
    import wp_cleanup
    pairs = wp_cleanup.tidy(OUT, img_old="media/img", img_new="media/img", flatten=("media/uploads",), keep=("media/gallery", "media/flyer"))
    rules = wp_cleanup.redirect_rules(pairs, {"media/uploads/": "wp-content/uploads/"})
    ht = os.path.join(OUT, ".htaccess")
    write(ht, read(ht).replace("RewriteRule ^wp-content/(.+)$", "# Renamed files (WordPress year/month folders and size suffixes removed)\n" + rules + "RewriteRule ^wp-content/(.+)$", 1))


def rebase():
    """Prefix every root relative URL with BASE, so the test copy works in its subfolder."""
    attr = re.compile(r'((?:href|src|action|poster|data-src|data-full)=")/(?!/)')
    srcset = re.compile(r'(srcset=")([^"]*)"')
    css = re.compile(r"""(url\((["']?))/(?!/)""")
    for d, _, files in os.walk(OUT):
        for f in files:
            fp = os.path.join(d, f)
            if f.endswith(".html"):
                t = read(fp)
                t = attr.sub(lambda m: m.group(1) + BASE + "/", t)
                t = srcset.sub(lambda m: m.group(1) + re.sub(r'(^|,\s*)/(?!/)', lambda n: n.group(1) + BASE + "/", m.group(2)) + '"', t)
                t = css.sub(lambda m: m.group(1) + BASE + "/", t)
                t = t.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n<meta name="robots" content="noindex, nofollow">', 1)
                write(fp, t)
            elif f.endswith(".css"):
                write(fp, css.sub(lambda m: m.group(1) + BASE + "/", read(fp)))
    for f in ("sitemap.xml", "robots.txt"):
        os.remove(os.path.join(OUT, f))
    # test copy: no redirects of old WordPress URLs, keep search engines out, own 404 page
    ht = read(os.path.join(SRC, "htaccess"))
    ht = re.sub(r"# Old WordPress URLs\n.*?\n\n", "", ht, flags=re.S)
    ht = ht.replace("ErrorDocument 404 /404.html", f"ErrorDocument 404 {BASE}/404.html")
    ht = ht.replace("<IfModule mod_headers.c>\n", '<IfModule mod_headers.c>\nHeader set X-Robots-Tag "noindex, nofollow"\n', 1)
    write(os.path.join(OUT, ".htaccess"), "# Test copy of the new static site under " + BASE + "\n" + ht)
    print(f"rebased to {BASE}/ in {OUT}")


if __name__ == "__main__":
    main()
