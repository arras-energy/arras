# pylint: disable=line-too-long
# (the markdown table in the docstring is kept one row per line)
"""Arras URL access

The `arras.urls` module downloads the files that models, modules, and
projects name by URL, so that every part of `arras` reads URLs the same
way, with the same limits and the same switch to turn URL access off.

Syntax
------

    import arras.urls
    arras.urls.enabled()
    arras.urls.is_url(text)
    arras.urls.raw(url)
    arras.urls.basename(url, [default])
    arras.urls.extension(url)
    arras.urls.github_archive(url)
    arras.urls.fetch(url, [limit])
    arras.urls.fetch_text(url, [limit])
    arras.urls.download(url, path, [overwrite], [limit])
    arras.urls.localfile(url, [name], [refresh])

Arguments
---------
- `text`: text that may be a URL
- `url`: an `http` or `https` URL
- `default`: file name used when the URL path has none
- `limit`: largest download in bytes (default `maxsize()`)
- `path`: file to write
- `overwrite`: replace an existing file
- `name`: file name of the local copy (default `basename(url)`)
- `refresh`: download again when this process already has a copy

Description
-----------

The functions are expected to satisfy:

1. `is_url(text)` is true only for text that starts with `http://` or
   `https://` (letter case ignored) and names a host; other schemes
   (`file:`, `ftp:`) are not URLs here.
2. `raw(url)` returns the URL of the file itself for a GitHub page that
   shows a file (`https://github.com/OWNER/REPO/blob/REF/PATH` or
   `.../raw/REF/PATH`), which is
   `https://raw.githubusercontent.com/OWNER/REPO/REF/PATH`; any other URL
   is returned unchanged. Every download uses `raw()`, so a GitHub page
   URL can be given wherever a file URL is expected.
3. `basename(url)` is the last segment of the URL path, unquoted, without
   the query or fragment, or `default` when the path ends in `/`;
   `extension(url)` is its extension in lower case with the dot (`.glm`),
   `.tar.gz` and `.tar.bz2` included, or `""`.
4. `github_archive(url)` returns `(ARCHIVE, FOLDER, NAME)` for a GitHub
   repository URL (`https://github.com/OWNER/REPO`, with or without
   `.git`, or `.../tree/REF[/PATH]`): the zip archive of the repository at
   `REF` (`HEAD` by default), the folder `PATH` inside it (`""` for the
   whole repository), and a name for it (the last segment of `PATH`, else
   `REPO`). It returns `None` for any other URL. A `REF` that contains `/`
   cannot be told apart from `PATH`; the first segment is taken as `REF`.
5. `fetch(url)` returns the bytes at `url`, following redirects, within
   `timeout()` seconds. It raises `UrlError` when URL access is off
   (`enabled()` is false), the text is not a URL, the server cannot be
   reached or answers with an error, or the data is larger than `limit`
   bytes. `fetch_text(url)` decodes the bytes as UTF-8.
6. `download(url, path)` writes the bytes at `url` to `path` and returns
   `path`; it does not replace an existing file unless `overwrite` is
   true, and it leaves no partial file when the download fails.
7. `localfile(url)` returns the path of a copy of the file at `url` in the
   user folder (`arras.folders.userdir("tmp", "url")`, in a subfolder
   named for a hash of the URL), named `name` or `basename(url)`. The
   first call for a URL in a process downloads it, replacing the copy that
   an earlier process left; later calls return the same path without
   downloading, unless `refresh` is true.
8. URL access is on unless the environment variable `ARRAS_URL_ACCESS` is
   `0`, `no`, `false`, or `off` (`enabled()`). `ARRAS_URL_TIMEOUT` sets the
   timeout in seconds (default `URL_TIMEOUT`) and `ARRAS_URL_MAXSIZE` the
   largest download in bytes (default `URL_MAXSIZE`).

Where `arras` reads URLs
------------------------

| Where | What | See |
|---|---|---|
| `arras.model.Model.read()`, `read_glm()`, `read_json()`, `arras --run URL` | `.glm` and `.json` models | `arras.model` |
| GLM `#include "URL"`, `#include [URL]`, a relative `#include` in GLM read from a URL, `#wget`, `#curl` | included GLM, downloaded files | `arras.model` |
| GLM `module NAME @ "URL";` | a module's distribution, or its Python file `NAME.py` | `arras.model.install_module()` |
| `arras.folders.findfile(URL)` | data files that module packages find with it | `arras.folders` |
| `arras.editor.project.Workspace.download()`, `arras -P URL` | projects | `arras.editor.project` |
| `arras.editor.project.Project.import_url()` | model and data files of a project | `arras.editor.project` |

Examples
--------

    >>> import arras.urls
    >>> arras.urls.is_url("https://example.com/ieee13.glm"), arras.urls.is_url("ieee13.glm")
    (True, False)
    >>> arras.urls.raw("https://github.com/arras-energy/arras/blob/main/README.md")
    'https://raw.githubusercontent.com/arras-energy/arras/main/README.md'
    >>> arras.urls.basename("https://example.com/data/load%20shape.csv?v=2")
    'load shape.csv'
    >>> arras.urls.extension("https://example.com/projects/ieee13.tar.gz")
    '.tar.gz'
    >>> arras.urls.github_archive("https://github.com/arras-energy/examples/tree/main/ieee13")
    ('https://github.com/arras-energy/examples/archive/main.zip', 'ieee13', 'ieee13')
    >>> arras.urls.github_archive("https://example.com/ieee13.zip") is None
    True

Caveats
-------

- A downloaded model can run code: GLM macros and `${SHELL ...}`
  expansions run commands, and a module from a URL is Python code that
  `arras` installs and imports. Read and load only URLs whose contents
  are trusted, or set `ARRAS_URL_ACCESS=0`.
- Downloads use the proxies of the environment (`HTTPS_PROXY`,
  `HTTP_PROXY`, `NO_PROXY`), as `urllib.request` does. No credentials are
  sent, so private repositories and pages behind a sign-in cannot be read.
- `localfile()` copies stay in the user folder after the process ends;
  delete `~/.arras/tmp/url/` to remove them.

Differences from gridlabd (as of gridlabd master 076e78a, 2026-08-16)
-----------------------------------------------------------------

1. gridlabd downloads `#include [URL]`, `#wget`, and `#curl` URLs with
   libcurl (`GldCurl`), with no size limit and no way to turn them off,
   and reads no other URL. `arras` downloads with `urllib.request` and
   reads the URLs of the table above.
2. GitHub page URLs are rewritten to their raw files (`raw()`); gridlabd
   downloads the page.

References
----------

- `arras-energy/gridlabd`: `source/load.cpp` (`#include [URL]`, `#wget`,
  `#curl`), `source/http_client.cpp` (`http_saveas()`)
"""

import os
import re
import shutil
import hashlib
import logging
import tempfile
import importlib.metadata
import urllib.error
import urllib.parse
import urllib.request

import arras.folders
from arras.exceptions import ArrasException

_logger = logging.getLogger(__file__)

URL_ACCESS = "ARRAS_URL_ACCESS"
"""Environment variable that turns URL access off when set to `0`, `no`,
`false`, or `off`"""

URL_TIMEOUT = 60
"""Seconds a download may wait for the server (environment variable
`ARRAS_URL_TIMEOUT` changes it)"""

URL_MAXSIZE = 256 * 1024 * 1024
"""Largest download in bytes (environment variable `ARRAS_URL_MAXSIZE`
changes it)"""

SCHEMES = ("http", "https")
"""URL schemes that `arras` downloads"""

ARCHIVES = (".zip", ".tar.gz", ".tgz", ".tar.bz2", ".tar")
"""Archive extensions that `extension()` returns whole"""

_GITHUB_FILE = re.compile(r"https?://(?:www\.)?github\.com/([^/]+)/([^/]+)/(?:blob|raw)/(.+)$", re.IGNORECASE)
_GITHUB_REPO = re.compile(r"https?://(?:www\.)?github\.com/([^/?#]+)/([^/?#]+?)(?:\.git)?/?(?:/tree/([^?#]+?))?/?(?:[?#].*)?$", re.IGNORECASE)
_copies: dict[tuple[str,str],str] = {}

class UrlError(ArrasException):
    """URL access error"""

def enabled() -> bool:
    """Whether URL access is on (`ARRAS_URL_ACCESS` is not `0`, `no`,
    `false`, or `off`)"""
    return os.environ.get(URL_ACCESS, "").strip().lower() not in ("0", "no", "false", "off")

def timeout() -> float:
    """Seconds a download may wait (`ARRAS_URL_TIMEOUT`, else `URL_TIMEOUT`)"""
    return _number("ARRAS_URL_TIMEOUT", URL_TIMEOUT)

def maxsize() -> int:
    """Largest download in bytes (`ARRAS_URL_MAXSIZE`, else `URL_MAXSIZE`)"""
    return int(_number("ARRAS_URL_MAXSIZE", URL_MAXSIZE))

def _number(name:str, default:float) -> float:
    try:
        value = float(os.environ.get(name, default))
    except ValueError:
        return default
    return value if value > 0 else default

def is_url(text:object) -> bool:
    """Whether `text` is an `http` or `https` URL with a host"""
    if not isinstance(text, str) or "://" not in text[:10]:
        return False
    parts = urllib.parse.urlsplit(text.strip())
    return parts.scheme.lower() in SCHEMES and bool(parts.netloc)

def raw(url:str) -> str:
    """URL of the file that a GitHub file page shows; other URLs unchanged"""
    match = _GITHUB_FILE.match(url)
    if match is None:
        return url
    return f"https://raw.githubusercontent.com/{match.group(1)}/{match.group(2)}/{match.group(3)}"

def basename(url:str, default:str="") -> str:
    """Last segment of the URL path (unquoted), or `default` when it is empty"""
    path = urllib.parse.urlsplit(url).path
    name = urllib.parse.unquote(path.rsplit("/", 1)[-1])
    return name or default

def extension(url:str) -> str:
    """Extension of `basename(url)` in lower case with the dot, archive
    extensions such as `.tar.gz` whole, or `""`"""
    name = basename(url).lower()
    for ext in ARCHIVES:
        if name.endswith(ext):
            return ext
    return os.path.splitext(name)[1]

def github_archive(url:str) -> tuple[str,str,str]|None:
    """`(ARCHIVE, FOLDER, NAME)` of a GitHub repository or folder URL, else `None`"""
    match = _GITHUB_REPO.match(url.strip())
    if match is None or match.group(2).lower() in ("blob", "raw", "tree"):
        return None
    owner, repo, tree = match.group(1), match.group(2), match.group(3)
    ref, folder = "HEAD", ""
    if tree:
        ref, _, folder = tree.partition("/")
        folder = folder.strip("/")
    name = folder.rsplit("/", 1)[-1] if folder else repo
    return f"https://github.com/{owner}/{repo}/archive/{ref}.zip", folder, name

def _user_agent() -> str:
    try:
        return f"arras/{importlib.metadata.version('arras')}"
    except importlib.metadata.PackageNotFoundError:
        return "arras/dev"

def _open(url:str):
    if not enabled():
        raise UrlError(f"cannot download '{url}': URL access is turned off ({URL_ACCESS})")
    if not is_url(url):
        raise UrlError(f"'{url}' is not an http or https URL")
    source = raw(url.strip())
    request = urllib.request.Request(source, headers={"User-Agent": _user_agent()})
    try:
        return urllib.request.urlopen(request, timeout=timeout()) # nosec: the caller names the URL
    except urllib.error.HTTPError as err:
        raise UrlError(f"cannot download '{url}': HTTP {err.code} {err.reason}") from err
    except (OSError, ValueError) as err:
        reason = getattr(err, "reason", err)
        raise UrlError(f"cannot download '{url}': {reason}") from err

def _copy(url:str, response, out, limit:int) -> int:
    """Copy the response body to `out`, at most `limit` bytes"""
    length = response.headers.get("Content-Length")
    if length is not None and length.isdigit() and int(length) > limit:
        raise UrlError(f"cannot download '{url}': {int(length)} bytes is more than the limit of {limit} bytes")
    total = 0
    try:
        while True:
            chunk = response.read(65536)
            if not chunk:
                return total
            total += len(chunk)
            if total > limit:
                raise UrlError(f"cannot download '{url}': more than the limit of {limit} bytes")
            out.write(chunk)
    except OSError as err:
        raise UrlError(f"cannot download '{url}': {err}") from err

class _Buffer(list):
    def write(self, chunk:bytes) -> None:
        """Keep a chunk"""
        self.append(chunk)

def fetch(url:str, limit:int|None=None) -> bytes:
    """The bytes at `url`

    Exceptions
    ----------
    - `UrlError`: URL access is off, `url` is not a URL, the download
      fails, or it is larger than `limit` (default `maxsize()`) bytes
    """
    with _open(url) as response:
        buffer = _Buffer()
        _copy(url, response, buffer, maxsize() if limit is None else limit)
    _logger.debug("downloaded %s", url)
    return b"".join(buffer)

def fetch_text(url:str, limit:int|None=None) -> str:
    """The text at `url`, decoded as UTF-8

    Exceptions
    ----------
    - `UrlError`: as `fetch()`, or the data is not UTF-8 text
    """
    data = fetch(url, limit)
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as err:
        raise UrlError(f"'{url}' is not UTF-8 text ({err})") from err

def download(url:str, path:str, overwrite:bool=False, limit:int|None=None) -> str:
    """Write the bytes at `url` to the file `path` and return `path`

    Exceptions
    ----------
    - `UrlError`: as `fetch()`, `path` exists and `overwrite` is false, or
      the file cannot be written
    """
    if os.path.exists(path) and not overwrite:
        raise UrlError(f"cannot download '{url}': '{path}' already exists")
    folder = os.path.dirname(os.path.abspath(path))
    try:
        os.makedirs(folder, exist_ok=True)
        handle, temp = tempfile.mkstemp(prefix=".download-", dir=folder)
    except OSError as err:
        raise UrlError(f"cannot download '{url}' to '{path}': {err}") from err
    try:
        with os.fdopen(handle, "wb") as out, _open(url) as response:
            _copy(url, response, out, maxsize() if limit is None else limit)
        os.replace(temp, path)
    except OSError as err:
        raise UrlError(f"cannot download '{url}' to '{path}': {err}") from err
    finally:
        if os.path.exists(temp):
            os.remove(temp)
    _logger.debug("downloaded %s to %s", url, path)
    return path

def localfile(url:str, name:str|None=None, refresh:bool=False) -> str:
    """Path of a local copy of the file at `url` (in `~/.arras/tmp/url/`)

    Exceptions
    ----------
    - `UrlError`: as `download()`, or the name is not a file name
    """
    name = name or basename(url, "index")
    if name in (".", "..") or "/" in name or os.sep in name:
        raise UrlError(f"'{name}' is not a file name for '{url}'")
    key = (url, name)
    if not refresh and key in _copies and os.path.isfile(_copies[key]):
        return _copies[key]
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    path = arras.folders.userdir("tmp", "url", digest, name)
    download(url, path, overwrite=True)
    _copies[key] = path
    return path

def clear() -> None:
    """Forget the copies `localfile()` made in this process and delete the
    copy folder (`~/.arras/tmp/url/`)"""
    _copies.clear()
    shutil.rmtree(arras.folders.userdir("tmp", "url"), ignore_errors=True)
