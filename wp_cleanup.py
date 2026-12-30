"""Remove the last WordPress traces from a built static site (shared by both build scripts).

tidy(out, ...) runs on the finished output folder:
  * media files: no WordPress size suffix (-300x200), no year/month folders, no "cropped-" or
    "nggallery_import"; where WordPress kept several sizes of one picture only the largest stays
  * generated images: the same clean names
  * every reference in HTML, CSS, JS, XML and JSON is rewritten
  * WordPress classes (alignleft, ...) become our own, WordPress image ids are removed
It returns (old path, new path) pairs of the renamed media files, for redirects.
"""
import os
import re
import subprocess
import shutil
import urllib.parse

SIZE = re.compile(r"-(\d{2,4})x(\d{2,4})(?=\.\w+$)")
TEXT = (".html", ".css", ".js", ".xml", ".txt", ".json")
CLASSES = {"alignleft": "img-left", "alignright": "img-right", "aligncenter": "img-center", "alignnone": "img-plain"}


def clean_file_name(name):
    n = re.sub(r"^cropped-Icon-(\d+)x\d+(\.\w+)$", r"icon-\1\2", name)
    n = re.sub(r"^cropped-", "", n)
    n = n.replace("nggallery_import_", "").replace("nggallery_import-", "").replace("ngg_featured_", "")
    return SIZE.sub("", n)


def clean_img_name(name):
    """Generated WebP names: "<path parts>_<stem>.<ext>-<mode><w>.webp" (campuswoche) or "<stem>-<w>.webp" (42volt)."""
    n = re.sub(r"^(?:media_)?uploads_(?:\d{4}_\d{2}_|ngg_featured_)?", "", name)
    n = re.sub(r"^media_", "", n)
    n = n.replace("nggallery_import_", "")
    n = re.sub(r"^cropped-", "", n)
    n = re.sub(r"-\d{2,4}x\d{2,4}(?=\.(?:jpe?g|png|gif)-)", "", n, flags=re.I)
    n = re.sub(r"-\d{2,4}x\d{2,4}(?=-\d+\.webp$)", "", n)
    n = re.sub(r"\.(?:jpe?g|png|gif)(?=-[a-z]?\d+(?:x\d+)?\.webp$)", "", n, flags=re.I)
    return n


def area(name):
    m = SIZE.search(name)
    return int(m.group(1)) * int(m.group(2)) if m else 10 ** 9   # no suffix: the original, largest


def tidy(out, img_old="media/img", img_new="media/img", flatten=("media/uploads",), keep=("media/gallery", "media/flyer")):
    files = []
    for d, _, fs in os.walk(out):
        for f in fs:
            files.append(os.path.relpath(os.path.join(d, f), out).replace(os.sep, "/"))
    fixed = set(files)
    plan = {}   # old rel -> new rel

    # media files (not the generated images)
    groups = {}
    for rel in files:
        if not rel.startswith("media/") or rel.startswith(img_old + "/") or rel.startswith(tuple(k + "/" for k in keep)):
            continue
        base = rel.rsplit("/", 1)[-1]
        folder = "media" if rel.startswith(tuple(f + "/" for f in flatten)) or rel.count("/") == 1 else rel.rsplit("/", 1)[0]
        groups.setdefault(f"{folder}/{clean_file_name(base)}", []).append(rel)
    for new, members in groups.items():
        if new in fixed and new not in members:      # would overwrite a file we do not touch
            continue
        rep = max(members, key=lambda r: area(r.rsplit("/", 1)[-1]))
        for r in members:
            plan[r] = new if r == rep else ("@" + rep)   # "@": dropped, points to the representative

    # generated images
    seen = {}
    for rel in sorted(files):
        if rel.startswith(img_old + "/"):
            new = img_new + "/" + clean_img_name(rel[len(img_old) + 1:])
            if new in seen:
                plan[rel] = "@" + seen[new]
            else:
                seen[new] = rel
                plan[rel] = new

    final = {}
    for old, new in plan.items():
        final[old] = plan[new[1:]] if new.startswith("@") else new
    # move representatives, drop the rest
    for old, new in plan.items():
        if new.startswith("@"):
            os.remove(os.path.join(out, old))
    tmp = {}
    for old, new in plan.items():
        if not new.startswith("@") and old != new:
            t = os.path.join(out, old) + ".tidy-tmp"
            os.replace(os.path.join(out, old), t)
            tmp[t] = os.path.join(out, new)
    for t, dst in tmp.items():
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.replace(t, dst)
    for d, dirs, fs in sorted(os.walk(out), key=lambda x: -x[0].count(os.sep)):
        if d != out and not os.listdir(d):
            os.rmdir(d)

    # rewrite references
    urlmap = {}
    for old, new in final.items():
        if old != new:
            urlmap["/" + old] = "/" + new
            q = urllib.parse.quote("/" + old)
            if q != "/" + old:
                urlmap[q] = urllib.parse.quote("/" + new)
    rx = re.compile("(" + "|".join(re.escape(k) for k in sorted(urlmap, key=len, reverse=True)) + r")(?=[\"'\s),?#]|$)") if urlmap else None
    ids = re.compile(r'\s(?:id|aria-describedby)="(?:caption-)?attachment[-_]\d+"')
    cls = re.compile(r'class="([^"]*)"')
    for d, _, fs in os.walk(out):
        for f in fs:
            if not f.endswith(TEXT):
                continue
            fp = os.path.join(d, f)
            t = open(fp, encoding="utf-8").read()
            n = rx.sub(lambda m: urlmap[m.group(1)], t) if rx else t
            if f.endswith(".html"):
                n = ids.sub("", n)
                n = cls.sub(lambda m: 'class="' + " ".join(CLASSES.get(c, c) for c in m.group(1).split()) + '"', n)
            if n != t:
                open(fp, "w", encoding="utf-8").write(n)
    renamed = sum(1 for o, n in final.items() if o != n)
    dropped = sum(1 for n in plan.values() if n.startswith("@"))
    print(f"tidy: {renamed} files renamed, {dropped} duplicate sizes dropped")
    return [(o, n) for o, n in final.items() if o != n and not o.startswith(img_old + "/")]


def redirect_rules(pairs, prefix_map):
    """RewriteRules for renamed media files. prefix_map: old rel prefix -> public URL prefix it had, e.g. {"media/": "wp-content/uploads/"}."""
    rules = []
    for old, new in sorted(pairs):
        for p, public in prefix_map.items():
            if old.startswith(p):
                src = public + old[len(p):]
                rules.append(f"RewriteRule ^{re.escape(src).replace(chr(92) + '-', '-')}$ /{new} [R=301,L]")
    return "\n".join(rules) + ("\n" if rules else "")


# ---------------------------------------------------------------- metadata

JPEG_DROP = {0xE1, 0xEC, 0xED, 0xFE}   # APP1 (EXIF, XMP), APP12, APP13 (IPTC/Photoshop), COM; APP2 (ICC colour profile) stays
PNG_DROP = {b"tEXt", b"zTXt", b"iTXt", b"eXIf", b"tIME"}


def jpeg_orientation(data):
    i = 2
    while i + 4 <= len(data) and data[i] == 0xFF:
        marker, size = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
        if marker == 0xE1 and data[i + 4:i + 10] == b"Exif\0\0":
            t = data[i + 10:i + 2 + size]
            le = t[:2] == b"II"
            u16 = lambda b: int.from_bytes(b, "little" if le else "big")
            ifd = int.from_bytes(t[4:8], "little" if le else "big")
            for k in range(u16(t[ifd:ifd + 2])):
                e = t[ifd + 2 + 12 * k:ifd + 14 + 12 * k]
                if u16(e[:2]) == 0x0112:
                    return u16(e[8:10])
        if marker in (0xDA, 0xD9):
            break
        i += 2 + size
    return 1


def strip_metadata(path, tool):
    """Remove camera, GPS and editing metadata from a copied JPEG or PNG; the image data stays untouched."""
    data = open(path, "rb").read()
    ext = path.lower().rsplit(".", 1)[-1]
    if ext in ("jpg", "jpeg") and data[:2] == b"\xff\xd8":
        if jpeg_orientation(data) != 1:      # bake the rotation in first, otherwise the photo would stand on its side
            subprocess.run([tool, "fit", path, path + ".png", "4000", "0"], check=True, capture_output=True)
            subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "90", path + ".png", "--out", path], check=True, capture_output=True)
            os.remove(path + ".png")
            data = open(path, "rb").read()
        out, i = bytearray(data[:2]), 2
        while i + 4 <= len(data) and data[i] == 0xFF:
            marker, size = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
            if marker == 0xDA:                   # start of scan: the rest is image data
                out += data[i:]
                break
            if marker not in JPEG_DROP:
                out += data[i:i + 2 + size]
            i += 2 + size
        else:
            return False
        if bytes(out) != data:
            open(path, "wb").write(bytes(out))
            return True
    elif ext == "png" and data[:8] == b"\x89PNG\r\n\x1a\n":
        out, i = bytearray(data[:8]), 8
        while i + 8 <= len(data):
            size = int.from_bytes(data[i:i + 4], "big")
            kind = data[i + 4:i + 8]
            if kind not in PNG_DROP:
                out += data[i:i + 12 + size]
            i += 12 + size
        if bytes(out) != data:
            open(path, "wb").write(bytes(out))
            return True
    return False
