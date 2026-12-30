"""Build the modern 42volt site.

Reads  42volt-modern-src/content/      texts (*.html), site.json, images.json, video-posters/
       42volt-modern-src/assets/       site.css, site.js, theme.js
       42volt-modern-src/htaccess
       42volt-modern-src/content/uploads/  images of new articles, linked as /wp-content/uploads/<name>
       42volt-modern-src/originals/     original images, downloads and fonts from the old site
Writes 42volt-modern/                  the finished site, ready to upload

Generated WebP files are cached in 42volt-modern-src/.imgcache, so only new or
changed images are processed again. Needs macOS (Swift, Core Image) and cwebp.

Usage: python3 -I build-42volt.py
"""
import html
import json
import os
import re
import shutil
import sys
import subprocess
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "42volt")   # sources, backup and build of this site
SRC = os.path.join(ROOT, "42volt-modern-src")
CONTENT = os.path.join(SRC, "content")
ORIGINALS = os.path.join(SRC, "originals")   # images, downloads and fonts from the old site
OUT = os.path.join(ROOT, "42volt-modern")
CACHE = os.path.join(SRC, ".imgcache")
SITE = "https://42volt.de"
ASSET_VERSION = "10"
WIDTHS = (480, 960, 1600)

site = json.load(open(os.path.join(CONTENT, "site.json"), encoding="utf-8"))
images = json.load(open(os.path.join(CONTENT, "images.json"), encoding="utf-8"))
copy_files = set()   # site paths copied 1:1 from the originals


def source(site_path):
    """File behind a site path: new uploads live in content/uploads, everything else in originals."""
    rel = site_path.lstrip("/")
    if rel.startswith("wp-content/uploads/"):
        new = os.path.join(CONTENT, "uploads", rel[len("wp-content/uploads/"):])
        if os.path.exists(new):
            return new
    return os.path.join(ORIGINALS, rel.removeprefix("wp-content/"))


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def esc(s):
    return html.escape(s, quote=True)


def text_of(fragment):
    t = re.sub(r"<[^>]+>", " ", fragment)
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def excerpt(fragment, limit):
    for p in re.findall(r"<p[^>]*>(.*?)</p>", fragment, flags=re.S):
        t = text_of(p)
        if len(t) > 40:
            if len(t) <= limit:
                return t
            return t[:limit].rsplit(" ", 1)[0].rstrip(",.;:") + " …"
    return ""


# ---------------------------------------------------------------- image processing

def imgtool():
    src = os.path.join(SRC, "tools", "imgtool.swift")
    exe = os.path.join(CACHE, "imgtool")
    if not os.path.exists(exe) or os.path.getmtime(exe) < os.path.getmtime(src):
        os.makedirs(CACHE, exist_ok=True)
        subprocess.run(["swiftc", "-O", src, "-o", exe], check=True)
    return exe


TOOL = None


def run(*args):
    subprocess.run([str(a) for a in args], check=True, capture_output=True)


def to_webp(png, out, photo):
    q = "80" if photo else "88"
    run("cwebp", "-quiet", "-q", q, "-m", "6", "-sharp_yuv", "-metadata", "none", png, "-o", out)


def dims(path):
    w, h = subprocess.run([TOOL, "info", path], capture_output=True, text=True, check=True).stdout.split()
    return int(w), int(h)


def cached(name, make):
    """Return the cache path for name, creating it with make(tmp_png) if needed."""
    path = os.path.join(CACHE, name)
    if not os.path.exists(path):
        tmp = path + ".png"
        make(tmp)
        to_webp(tmp, path, not name.endswith("-n.webp"))
        os.remove(tmp)
    return path


def publish(cache_path, site_path):
    dst = os.path.join(OUT, site_path.lstrip("/"))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy(cache_path, dst)
    return site_path


def stem_of(path):
    return re.sub(r"-\d+x\d+$", "", os.path.splitext(os.path.basename(path))[0])


def responsive(master):
    """WebP versions of a content image. Returns (srcset, largest url, width, height)."""
    info = images.get(master, {})
    enhance = info.get("enhance", False)
    src = source(master)
    W, H = dims(src)
    widths = sorted({w for w in WIDTHS if w < W} | {min(W, WIDTHS[-1])})
    stem = stem_of(master)
    tag = "e" if enhance else "n"
    parts = []
    for w in widths:
        c = cached(f"{stem}-{w}-{tag}.webp", lambda tmp, w=w: run(TOOL, "fit", src, tmp, w, int(enhance)))
        parts.append((publish(c, f"/img/{stem}-{w}.webp"), w))
    srcset = ", ".join(f"{u} {w}w" for u, w in parts)
    return srcset, parts[-1][0], W, H


def cover(slug, source, fx, fy, enhance):
    """3:2 card image cropped around the focus point."""
    srcpath = source
    W, _ = dims(srcpath)
    out = []
    for w in (480, 960):
        if w > W and out:
            break
        h = round(w * 2 / 3)
        key = f"cover-{slug}-{w}-{fx}-{fy}-{'e' if enhance else 'n'}-{os.path.basename(srcpath)}.webp"
        c = cached(key, lambda tmp, w=w, h=h: run(TOOL, "cover", srcpath, tmp, w, h, fx, fy, int(enhance)))
        out.append((publish(c, f"/img/cover/{slug}-{w}.webp"), w))
    return out, W < 480


def poster(video_id):
    """Trimmed YouTube poster image (stored in content/video-posters)."""
    src = os.path.join(CONTENT, "video-posters", video_id + ".jpg")
    trimmed = os.path.join(CACHE, f"poster-{video_id}.png")
    if not os.path.exists(trimmed):
        run(TOOL, "trim", src, trimmed)
    return trimmed


# ---------------------------------------------------------------- content transform

IMG_RE = re.compile(r'(?:<a href="([^"]*)"[^>]*>\s*)?(<img [^>]*>)(\s*</a>)?')


def master_for(href, tag):
    src = re.search(r'src="([^"]+)"', tag).group(1)
    cands = []
    if href and re.search(r"\.(jpe?g|png|gif)$", href, re.I):
        cands.append(href)
    cands.append(re.sub(r"-\d+x\d+(\.\w+)$", r"\1", src))
    ss = re.search(r'srcset="([^"]+)"', tag)
    if ss:
        cands += [p.strip().split(" ")[0] for p in ss.group(1).split(",")]
    cands.append(src)
    best = None
    for c in cands:
        if c in images:
            return c
        p = source(c)
        if c.startswith("/wp-content/uploads/") and os.path.exists(p):
            w = dims(p)[0]
            if not best or w > best[1]:
                best = (c, w)
    return best[0] if best else None


def attr(tag, name):
    m = re.search(rf'{name}="([^"]*)"', tag)
    return m.group(1) if m else None


def picture(m):
    href, tag = m.group(1), m.group(2)
    master = master_for(href, tag)
    src = attr(tag, "src")
    if not master:
        return m.group(0)
    srcset, largest, W, H = responsive(master)
    width, height = attr(tag, "width"), attr(tag, "height")
    if not width or not height:
        width, height = str(min(W, 300)), str(round(min(W, 300) * H / W))
    copy_files.add(src)
    cls = attr(tag, "class")
    alt = images.get(master, {}).get("alt", attr(tag, "alt") or "")
    sizes = f"(max-width: 640px) calc(100vw - 2.5rem), {width}px"
    return (f'<a href="{largest}" class="zoom{(" " + cls) if cls else ""}">'
            f'<picture><source type="image/webp" srcset="{srcset}" sizes="{sizes}">'
            f'<img src="{src}" width="{width}" height="{height}" alt="{esc(alt)}" loading="lazy" decoding="async"></picture></a>')


def with_posters(c):
    def add(m):
        vid = m.group(2)
        srcset = []
        for w in (480, 960):
            key = f"poster-{vid}-{w}.webp"
            cp = cached(key, lambda tmp, w=w: run(TOOL, "fit", poster(vid), tmp, w, 0))
            srcset.append(f"{publish(cp, f'/img/poster/{vid}-{w}.webp')} {w}w")
        img = (f'<img class="video-poster" src="/img/poster/{vid}-480.webp" srcset="{", ".join(srcset)}" '
               f'sizes="(max-width: 820px) 100vw, 780px" alt="" loading="lazy" decoding="async">')
        return m.group(1) + img
    return re.sub(r'(<a class="video-load" href="https://www\.youtube\.com/watch\?v=([A-Za-z0-9_-]+)"[^>]*>)', add, c)


def transform(c):
    c = IMG_RE.sub(picture, c)
    return with_posters(c)


# ---------------------------------------------------------------- templates

def head(title, desc, path, image=None):
    img = SITE + (image or "/wp-content/uploads/cropped-Icon-192x192.png")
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
<meta name="theme-color" content="#ff5400">
<meta property="og:type" content="website">
<meta property="og:locale" content="de_DE">
<meta property="og:site_name" content="42Volt">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{SITE}{path}">
<meta property="og:image" content="{esc(img)}">
<link rel="icon" href="/wp-content/uploads/cropped-Icon-32x32.png" sizes="32x32">
<link rel="icon" href="/wp-content/uploads/cropped-Icon-192x192.png" sizes="192x192">
<link rel="apple-touch-icon" href="/wp-content/uploads/cropped-Icon-180x180.png">
<link rel="stylesheet" href="/assets/site.css?v={v}">
<script src="/assets/theme.js?v={v}"></script>
<script src="/assets/site.js?v={v}" defer></script>
</head>
"""


def header(active):
    def item(href, label, key):
        cur = ' aria-current="page"' if key == active else ""
        return f'<li><a href="{href}"{cur}>{label}</a></li>'
    return f"""<body>
<a class="skip" href="#main">Zum Inhalt springen</a>
<header class="site-header">
  <div class="wrap bar">
    <a class="brand" href="/" aria-label="42Volt Startseite"><span class="brand-num">42</span>VOLT</a>
    <nav aria-label="Hauptnavigation">
      <ul>
        {item("/#projekte", "Projekte", "projekte")}
        {item("/#ueber-uns", "Über uns", "ueber")}
        {item("/impressum/", "Impressum", "impressum")}
      </ul>
    </nav>
    <button class="theme-toggle" type="button" aria-label="Hell oder dunkel umschalten" title="Hell oder dunkel umschalten">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a9 9 0 1 0 9 9 7 7 0 0 1-9-9z"/></svg>
    </button>
  </div>
</header>
<main id="main">
"""


def footer():
    return f"""</main>
<footer class="site-footer">
  <div class="wrap footer-grid">
    <div>
      <p class="footer-brand"><span class="brand-num">42</span>VOLT</p>
      <p class="muted">Die Anlaufstelle für Projekte am Campus Bocholt.</p>
    </div>
    <div>
      <h2 class="footer-title">Kontakt</h2>
      <address>{site["contact"]}</address>
    </div>
    <div>
      <h2 class="footer-title">Links</h2>
      <ul class="footer-links">
        <li><a href="/#projekte">Alle Projekte</a></li>
        <li><a href="https://www.campuswoche.de" rel="noopener" target="_blank">Campuswoche</a></li>
        <li><a href="https://moodle.w-hs.de/course/view.php?id=1022" rel="noopener" target="_blank">Kursanmeldung Ersties</a></li>
        <li><a href="/impressum/">Impressum</a></li>
        <li><a href="/datenschutz/">Datenschutz</a></li>
      </ul>
    </div>
  </div>
  <div class="wrap footer-bottom">
    <span>RT 42: <span class="rt42" data-rt42>&nbsp;</span></span>
  </div>
</footer>
</body>
</html>
"""


def card(p):
    if p["cover"]:
        srcset = ", ".join(f"{u} {w}w" for u, w in p["cover"])
        pix = ' class="pixelated"' if p["cover_small"] else ""
        media = (f'<img src="{p["cover"][0][0]}" srcset="{srcset}" sizes="(min-width: 1100px) 340px, (min-width: 640px) 45vw, 100vw" '
                 f'width="480" height="320" alt=""{pix} loading="lazy" decoding="async">')
    else:
        media = f'<span class="card-placeholder" aria-hidden="true">{esc(p["title"][:2])}</span>'
    return f"""<li class="card" data-cat="{p["cat_slug"]}">
  <a href="{p["url"]}">
    <div class="card-media">{media}</div>
    <div class="card-body">
      <span class="chip">{esc(p["cat"])}</span>
      <h3>{esc(p["title"])}</h3>
      <p>{esc(p["excerpt"])}</p>
    </div>
  </a>
</li>"""


def filters():
    btns = ['<button type="button" data-filter="all" aria-pressed="true">Alle</button>']
    btns += [f'<button type="button" data-filter="{c["slug"]}" aria-pressed="false">{esc(c["name"])}</button>' for c in site["categories"]]
    return f'<div class="filters" role="group" aria-label="Projekte nach Kategorie filtern">{"".join(btns)}</div>'


# ---------------------------------------------------------------- build

def main():
    global TOOL
    TOOL = imgtool()
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)

    projects = []
    for cat in site["categories"]:
        for slug in cat["projects"]:
            meta = site["projects"][slug]
            raw = read(os.path.join(CONTENT, "projekte", slug + ".html"))
            content = transform(raw)
            cov, small, og = None, False, None
            if meta["cover"]:
                fx, fy = meta["focus"]
                if meta["cover"].startswith("video:"):
                    cov, small = cover(slug, poster(meta["cover"][6:]), fx, fy, False)
                else:
                    m = meta["cover"]
                    cov, small = cover(slug, source(m), fx, fy, images.get(m, {}).get("enhance", False))
                    og = m if os.path.getsize(source(m)) < 600_000 else None
                    if og:
                        copy_files.add(og)
            projects.append({
                "slug": slug, "url": "/projekte/" + urllib.parse.quote(slug) + "/", "title": meta["title"],
                "cat": cat["name"], "cat_slug": cat["slug"], "content": content,
                "excerpt": excerpt(raw, 120), "desc": excerpt(raw, 155),
                "cover": cov, "cover_small": small, "og": og,
            })

    for p in projects:
        same = [q for q in projects if q["cat"] == p["cat"]]
        i = same.index(p)
        prev_p = same[i - 1] if i > 0 else None
        next_p = same[i + 1] if i < len(same) - 1 else None
        pn = '<nav class="pager" aria-label="Weitere Projekte">'
        pn += (f'<a class="pager-prev" href="{prev_p["url"]}"><span>Vorheriges Projekt</span>{esc(prev_p["title"])}</a>' if prev_p else "<span></span>")
        pn += (f'<a class="pager-next" href="{next_p["url"]}"><span>Nächstes Projekt</span>{esc(next_p["title"])}</a>' if next_p else "<span></span>")
        pn += "</nav>"
        body = f"""<article class="wrap article">
  <nav class="crumbs" aria-label="Brotkrumen"><a href="/#projekte">Projekte</a><span aria-hidden="true">/</span><a href="/#projekte-{p["cat_slug"]}">{esc(p["cat"])}</a></nav>
  <h1>{esc(p["title"])}</h1>
  <div class="prose">
{p["content"]}
  </div>
  {pn}
</article>
"""
        write(os.path.join(OUT, "projekte", p["slug"], "index.html"),
              head(f'{p["title"]} · 42Volt', p["desc"] or p["title"], p["url"], p["og"]) + header("projekte") + body + footer())

    # home
    intro_raw = read(os.path.join(CONTENT, "home.html"))
    body = f"""<section class="hero">
  <div class="hero-art" role="img" aria-label="Illustration: Hardies mit Tastaturen"></div>
  <div class="wrap hero-text">
    <h1><span class="brand-num">42</span>VOLT</h1>
    <p>Die Anlaufstelle für Projekte am Campus Bocholt</p>
    <a class="button" href="#projekte">Projekte ansehen</a>
  </div>
</section>
<div class="wrap home-grid">
  <article class="prose intro" id="ueber-uns">
{transform(intro_raw)}
  </article>
  <aside class="side">
    <div class="tile tile-rt42">
      <h2 class="tile-title">RT 42</h2>
      <p class="rt42 rt42-big" data-rt42>&nbsp;</p>
      <a class="tile-link" href="/projekte/rt-zeit/">Was ist RT-Zeit?</a>
    </div>
    <a class="tile tile-img" href="https://www.campuswoche.de" target="_blank" rel="noopener">
      <h2 class="tile-title">Campuswoche</h2>
      <img class="logo-light" src="/assets/campuswoche-logo.png?v={ASSET_VERSION}" alt="Campuswoche" width="600" height="107" loading="lazy">
    </a>
    <a class="tile tile-img" href="https://moodle.w-hs.de/course/view.php?id=1022" target="_blank" rel="noopener">
      <h2 class="tile-title">Kursanmeldung Ersties</h2>
      <img src="/wp-content/uploads/moodle-300x300.png" alt="Moodle" width="120" height="120" loading="lazy">
    </a>
  </aside>
</div>
<section class="wrap projects" id="projekte">
  <div class="section-head">
    <h2>Projekte</h2>
  </div>
  {filters()}
  <ul class="cards">{"".join(card(p) for p in projects)}</ul>
</section>
"""
    write(os.path.join(OUT, "index.html"),
          head("42Volt · Die Anlaufstelle für Projekte am Campus Bocholt", excerpt(intro_raw, 155), "/") + header("home") + body + footer())

    # impressum
    body = f"""<article class="wrap article">
  <h1>Impressum</h1>
  <div class="prose">
{transform(read(os.path.join(CONTENT, "impressum.html")))}
  </div>
</article>
"""
    write(os.path.join(OUT, "impressum", "index.html"),
          head("Impressum · 42Volt", "Impressum von 42volt.de", "/impressum/") + header("impressum") + body + footer())

    # privacy policy
    body = f"""<article class="wrap article">
  <h1>Datenschutzerklärung</h1>
  <div class="prose">
{transform(read(os.path.join(CONTENT, "datenschutz.html")))}
  </div>
</article>
"""
    write(os.path.join(OUT, "datenschutz", "index.html"),
          head("Datenschutz · 42Volt", "Datenschutzerklärung von 42volt.de: keine Cookies, kein Tracking, YouTube erst nach Klick.", "/datenschutz/") + header("impressum") + body + footer())

    # 404
    body = """<div class="wrap page-head notfound">
  <p class="rt42 rt42-big">404</p>
  <h1>Seite nicht gefunden</h1>
  <p class="lead">Diese Seite gibt es nicht (mehr). Vielleicht ist das gesuchte Projekt in der Übersicht.</p>
  <p><a class="button" href="/#projekte">Alle Projekte</a></p>
</div>
"""
    write(os.path.join(OUT, "404.html"),
          head("Seite nicht gefunden · 42Volt", "Seite nicht gefunden", "/404.html") + header("") + body + footer())

    # sitemap + robots
    urls = ["/", "/impressum/", "/datenschutz/"] + [p["url"] for p in projects]
    write(os.path.join(OUT, "sitemap.xml"),
          '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + "".join(f"  <url><loc>{SITE}{u}</loc></url>\n" for u in urls) + "</urlset>\n")
    write(os.path.join(OUT, "robots.txt"), f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")

    # assets + .htaccess
    shutil.copytree(os.path.join(SRC, "assets"), os.path.join(OUT, "assets"))
    # version the CSS imports too: CSS is cached for a year, so a changed import needs a new URL
    css_out = os.path.join(OUT, "assets", "site.css")
    css = open(css_out, encoding="utf-8").read()
    open(css_out, "w", encoding="utf-8").write(re.sub(r'@import url\("(/assets/[^"?]+\.css)"\);', lambda m: f'@import url("{m.group(1)}?v={ASSET_VERSION}");', css))
    ht = read(os.path.join(SRC, "htaccess")) + "\n# Old WordPress ?page_id= links\n"
    for pid, url in sorted(site["page_ids"].items(), key=lambda x: int(x[0])):
        ht += f"RewriteCond %{{QUERY_STRING}} (^|&)page_id={pid}(&|$)\nRewriteRule ^$ {url}? [R=301,L]\n"
    write(os.path.join(OUT, ".htaccess"), ht)

    # fonts: Montserrat Alternates + Open Sans only
    fsrc = os.path.join(ORIGINALS, "fonts")
    css = read(os.path.join(fsrc, "fonts.css"))
    fonts_css = "\n".join(b for b in re.findall(r"/\*[^*]*\*/\s*@font-face\s*\{[^}]*\}", css) if "Condensed" not in b)
    write(os.path.join(OUT, "assets", "fonts", "fonts.css"), fonts_css)
    for f in set(re.findall(r"url\(([^)]+)\)", fonts_css)):
        shutil.copy(os.path.join(fsrc, f), os.path.join(OUT, "assets", "fonts", f))

    # files copied unchanged from the originals: referenced uploads, icons, banner, downloads
    for d, _, files in os.walk(OUT):
        for f in files:
            if f.endswith((".html", ".css")):
                t = read(os.path.join(d, f))
                copy_files.update(r for r in re.findall(r'(?:src|href|poster)="(/[^"#?]+)"', t) if not r.startswith(("/img/", "/assets/")))
                copy_files.update(re.findall(r'url\("?(/wp-content/[^")]+)"?\)', t))
    copy_files.update({"/wp-content/uploads/cropped-Icon-32x32.png", "/wp-content/uploads/cropped-Icon-180x180.png",
                       "/wp-content/uploads/cropped-Icon-192x192.png"})
    missing = []
    for r in sorted(copy_files):
        path = urllib.parse.unquote(r)
        if path.endswith("/") or os.path.exists(os.path.join(OUT, path.lstrip("/"))):
            continue
        src = source(path)
        if os.path.isfile(src):
            dst = os.path.join(OUT, path.lstrip("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy(src, dst)
        else:
            missing.append(path)

    print(f"{len(projects)} projects, {sum(1 for p in projects if p['cover'])} with cover")
    if missing:
        print("MISSING:", *missing, sep="\n  ")
    sys.path.insert(0, HERE)
    import wp_cleanup
    stripped = sum(wp_cleanup.strip_metadata(os.path.join(d, f), TOOL) for d, _, fs in os.walk(OUT) for f in fs
                   if f.lower().endswith((".jpg", ".jpeg", ".png")))
    print(f"metadata stripped from {stripped} copied images")
    leave_wordpress()


def leave_wordpress():
    """No WordPress paths in the published site: /wp-content/uploads/ becomes /media/ (old links are redirected in .htaccess)."""
    old_dir = os.path.join(OUT, "wp-content", "uploads")
    if not os.path.isdir(old_dir):
        return
    shutil.copytree(old_dir, os.path.join(OUT, "media"), dirs_exist_ok=True)
    shutil.rmtree(os.path.join(OUT, "wp-content"))
    changed = 0
    for d, _, files in os.walk(OUT):
        for f in files:
            if f.endswith((".html", ".css", ".js", ".xml", ".txt")):
                fp = os.path.join(d, f)
                t = read(fp)
                if "/wp-content/uploads/" in t:
                    write(fp, t.replace("/wp-content/uploads/", "/media/"))
                    changed += 1
    print(f"wp-content/uploads moved to media, {changed} files rewritten")
    # clean names (no WordPress size suffixes, cropped-, ...), generated images to /media/img/, own CSS classes
    sys.path.insert(0, HERE)
    import wp_cleanup
    pairs = wp_cleanup.tidy(OUT, img_old="img", img_new="media/img", flatten=(), keep=())
    rules = wp_cleanup.redirect_rules(pairs, {"media/": "wp-content/uploads/"}) + wp_cleanup.redirect_rules(pairs, {"media/": "media/"})
    ht = os.path.join(OUT, ".htaccess")
    write(ht, read(ht).replace("RewriteRule ^wp-content/uploads/(.+)$", "# Renamed files (WordPress size suffixes removed)\n" + rules + "RewriteRule ^wp-content/uploads/(.+)$", 1))


if __name__ == "__main__":
    main()
