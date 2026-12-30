# CWWebpages

The static websites [campuswoche.de](https://campuswoche.de) and [42volt.de](https://42volt.de).

| Path | Content |
|---|---|
| `campuswoche/campuswoche-src`, `42volt/42volt-modern-src` | Sources: texts, settings, CSS, JavaScript |
| `campuswoche/campuswoche-modern`, `42volt/42volt-modern` | Finished sites, ready to upload |
| `build-campuswoche.py`, `build-42volt.py` | Build the finished sites from the sources |
| `deploy.py` | Uploads new and changed files via FTPS |
| `ftp-orphans.py`, `ftp-backup.py` | Find leftover files on the server, download a backup |

The builds also need the original images and fonts (`campuswoche/campuswoche-static`, `42volt/42volt-static`).
They are not part of this repo, so a build only works where these folders exist.

FTP credentials are read from `~/.netrc`. This repo is public: never add credentials to it.
