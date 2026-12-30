# CWWebpages

The static websites [campuswoche.de](https://campuswoche.de) and [42volt.de](https://42volt.de).

| Path | Content |
|---|---|
| `campuswoche/campuswoche-src`, `42volt/42volt-modern-src` | Sources: texts, original images, settings, CSS, JavaScript |
| `campuswoche/campuswoche-modern`, `42volt/42volt-modern` | Finished sites, ready to upload |
| `build-campuswoche.py`, `build-42volt.py` | Build the finished sites from the sources |
| `deploy.py` | Uploads new and changed files via FTPS |
| `ftp-orphans.py`, `ftp-backup.py` | Find leftover files on the server, download a backup |

The builds need nothing outside this repo. They run on macOS with the Xcode command line tools (`swiftc`),
Python 3 and `cwebp`:

```
python3 -I build-campuswoche.py
python3 -I build-42volt.py
```

Converted images are cached in `.imgcache`, so only the first build takes long.
`campuswoche-src/originals` and `42volt-modern-src/originals` hold the original images, downloads and fonts;
the Campuswoche gallery photos are reduced to at most 1600 pixels wide.

FTP credentials are read from `~/.netrc`. This repo is public: never add credentials to it.
