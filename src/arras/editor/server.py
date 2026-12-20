# pylint: disable=line-too-long,too-many-lines
"""Arras Energy page server

`create_app` returns the Flask application behind `arras --edit`: the
projects page (`arras/editor/static/`), a JSON API over the projects of one
`arras.editor.project.Workspace`, the module editor launcher
(`arras.editor.servers.EditorServers`), the text editor, and the planned
tools' pages mounted at `/data/`, `/run/`, and `/output/`.

API
---

When the app is created with a `token` (`arras --edit` always makes one),
every request must carry it: as the `token` query parameter of the page URL
that `arras --edit` prints and opens, which sets the session cookie
(`token_cookie()`, HttpOnly, SameSite=Strict) and is redirected to the same
URL without the token, then as that cookie; other requests get status 403.

All `POST` requests must carry the header `X-Arras: 1` and a JSON body
(except `upload`, which is `multipart/form-data`); errors return
`{"error": message}` with status 400 (or 403/404).

  - `GET /api/meta`: `application` (`arras`), `version`, `protocol` (the
    page protocol, `arras.editor.PROTOCOL`), `exit_token` (for
    `/api/exit/beacon`), `root`, `home`, `tools`
    (`arras.editor.servers.TOOLS`), `folders` (`arras.editor.project.FOLDERS`),
    `model_formats`, `text_formats`, `editors` (`Editor.to_dict()` of each
    installed module editor), `installs` (whether module installs are on),
    `urls` (whether URL access is on, `arras.urls.enabled()`), `console`
    (whether the server takes terminal commands, `arras.editor.console`)
  - `GET /api/about?project=NAME`: `{"application", "project", "modules"}`
    for the About box (decision 16.26): `application` is `about("arras")`
    (`distribution`, `version`, `license`, `copyright`, `summary`,
    `homepage`), and `modules` lists the modules of project `NAME` (those
    its record lists or its active model uses), or every installed module
    without `project`, each `{module, installed, editor}` plus `about()` of
    the distribution that provides it
  - `POST /api/root`: `{"root"}` -> `{"root"}`: use another projects folder
    (created if missing); stops every editor server
  - `POST /api/folders`: `{"path"?}` -> `{"path", "parent", "folders",
    "projects"}`: the subfolders of a folder on the server machine (default
    the projects folder), for the projects folder chooser; `projects` counts
    the subfolders that are projects
  - `GET /api/projects`: `{"projects": [record, ...]}`
  - `POST /api/projects/new`: `{"name", "description"?}` -> project
  - `POST /api/projects/download`: `{"url", "name"?, "description"?,
    "reuse"?}` -> the new project, downloaded from an archive, a GitHub
    repository or folder, or a `.glm` or `.json` model
    (`Workspace.download()`, decision 16.27); with `reuse`, the project
    already downloaded from `url`, if there is one
  - `POST /api/projects/upload`: form fields `file` (a zip archive) and
    `name`? -> the new project, extracted from the archive
    (`Workspace.unarchive()`, decision 16.33; `name` defaults to the
    archive's file name without `.zip`)
  - `GET /api/projects/<name>/archive`: `NAME.zip`, a zip archive of the
    project (`Project.archive()`, decision 16.33), sent as a download
  - `GET /api/projects/<name>`: project (`Project.to_dict()`; each file of
    `models` also has `modules`, the modules it uses, `editors`, the modules
    whose editors open it, and `missing`, the modules no installed
    distribution provides; `model` is the active model file and `module`
    the active module, or `null`; `modules` lists the project's modules,
    each `{name, added, used, installed, distribution, version, editor,
    title, embeds, hint}`)
  - `POST /api/projects/<name>/update`: `{"description"}` -> project
  - `POST /api/projects/<name>/rename-project`: `{"new"}` -> project (stops
    the project's editor servers)
  - `POST /api/projects/<name>/copy`: `{"new"}` -> the new project
  - `POST /api/projects/<name>/delete`: `{"confirm": name}` -> `{"deleted": name}`
  - `POST /api/projects/<name>/active`: `{"model"?, "module"?}` -> project
  - `POST /api/projects/<name>/modules/add`: `{"module", "url"?}` -> project
    (installs the module's distribution when it is missing and installs
    are on, from `url` when it is given, which the record keeps in
    `module_urls`, decision 16.28; creates the active model
    `models/NAME.glm` when the project has none)
  - `POST /api/projects/<name>/modules/import`: `{"module"}` -> project:
    make a module of the project (one its record lists or its active model
    uses) available, installing its distribution when it is missing and
    installs are on (from the record's `module_urls` URL, if any), without
    changing the record or the active module; the page calls it for each
    module of the project when it loads the project
  - `POST /api/projects/<name>/modules/remove`: `{"module", "confirm"?}` ->
    `{"confirm": true, "objects": {file: [names]}}` when objects need the
    module and `confirm` is not set; otherwise project, after deleting them
    (`arras.editor.remove_module()`) and stopping the project's editors
  - `GET /api/projects/<name>/globals?module=M`: `arras.editor.module_info()`
    of the active model (`M` `arras`: the globals that belong to no module);
    for an active model that is not a `.glm` or `.json` file, those of its
    generated `runs/STEM.glm` (converted first when missing or older,
    16.35), with `runfile` set to its name
  - `POST /api/projects/<name>/globals`: `{"module", "values"}` -> the new
    `module_info()`, after `arras.editor.set_globals()` on the active model
    (stops the project's editors); for an active model that is not a
    `.glm` or `.json` file, on its generated `runs/STEM.glm`, and the
    values are kept in the record's `globals`, which every new conversion
    of the model applies (the model and its editors are unchanged)
  - `POST /api/projects/<name>/upload`: form fields `folder`, `overwrite`?,
    files `file` (one or more) -> project
  - `POST /api/projects/<name>/import`: `{"folder", "url", "file"?,
    "overwrite"?}` -> project, after downloading the file at `url` into
    `folder` as `file` (default the URL's file name;
    `Project.import_url()`, decision 16.28)
  - `POST /api/projects/<name>/rename`: `{"folder", "file", "new"}` -> project
  - `POST /api/projects/<name>/remove`: `{"folder", "file"}` -> project
  - `GET /api/projects/<name>/file/<folder>/<file>`: the file (download)
  - `POST /api/projects/<name>/models/convert`: `{"file", "overwrite"?}`
    writes `models/FILE` (not `.glm` or `.json`, e.g. a PYPOWER `.py` case)
    as `models/STEM.glm` with `arras.model` (in a separate process, with
    the *Settings* globals recorded for it) and makes it the active model
    -> `{"project", "file", "objects"}`; status 409 with `"exists"` when
    `models/STEM.glm` exists and `overwrite` is not set (decision 16.37)
  - `POST /api/projects/<name>/models/new`: `{"file", "editor"?, "template"?}`
    (`editor` a module whose editor creates the file, from `template`, or
    `""` for an empty GLM model) -> project
  - `GET /api/projects/<name>/text/<folder>/<file>`: `{"text", "modules"}`
  - `POST /api/projects/<name>/text/save`: `{"folder", "file", "text"}` -> project
  - `POST /api/projects/<name>/text/check`: `{"folder", "file"}` -> `{"ok",
    "objects", "modules", "problems", "error"}` (`arras.editor._check`)
  - `POST /api/projects/<name>/qsts`: `{"mode"}` -> `{"run"}`: start a
    quasi-steady time series run of the project's active model in a
    separate process (decisions 16.12, 16.35); a model in another format
    (e.g. a PYPOWER `.py` case) is converted to `runs/STEM.glm`, written
    when it is missing or older than the model, and that file is run: `mode`
    `timeseries` runs from `starttime` to `stoptime` with dynamic time
    steps, `realtime` runs from now with 1 s steps locked to the wall
    clock (`-D run_realtime=TRUE`); the model is written to
    `runs/MODEL_MODE.json` when the run ends. Status 409 while a run of
    the project is running
  - `GET /api/projects/<name>/qsts` -> `{"run"}`: the project's running or
    last run, or `null`: `mode`, `model`, `output`, `status` (`running`,
    `done`, `fail`, or `stopped`), `started`, `ended`, `stage`, `clock`,
    `timestamp`, `percent`, `steps`, `metric` (`realtime_metric`),
    `runfile` (the converted GLM file in `runs/`, or `null`),
    `returncode`, `stdout` and `stderr` (the newest lines)
  - `POST /api/projects/<name>/qsts/stop` -> `{"stopped", "run"}`: stop
    the project's run at its next time step (`stopped` is `false` when no
    run is running)
  - `POST /api/modules/install`: `{"module", "url"?}` -> `{"installed": bool, "editors"}`
  - `POST /api/editor/open`: `{"project", "module", "file"?, "parent"?}`
    (`file` default the active model; `parent` the page origin) -> `{"url",
    "embed_url", "embeds", "port", "module", "title", "file"}`; status 409
    with `{"error", "convert": {"file", "target", "exists"}, "module",
    "title"}` when the module's editor is the default editor and the model
    is not a `.glm` or `.json` file (decision 16.37)
  - `GET /api/editor`: `{"running": [{"project", "file", "module", "title", "url", "port"}, ...]}`
  - `POST /api/editor/stop`: `{"project", "file"?, "module"?}` -> `{"stopped": bool}`
    (without `file`, every editor server of the project)
  - `POST /api/exit`: stop the editor servers and the page server
  - `GET /api/commands?client=ID&after=N`: terminal commands for the
    page `ID` numbered after `N` (decision 16.34,
    `arras.editor.console.Commands.poll()`): `{"commands": [{"id",
    "type", ...}], "last"}`, waiting up to 20 s for one; without `after`,
    none and the current number, at once. Status 404 when the server takes
    no terminal commands
  - `POST /api/commands/reply`: `{"client", "id", "reply"}` -> the page's
    answer to command `id`
  - `POST /api/commands/leave`: `{"token", "client"}` (`exit_token` of
    `/api/meta`; sent with `navigator.sendBeacon()` when the page
    unloads) -> page `client` no longer counts as open
  - `POST /api/exit/beacon`: `{"token"}` (`exit_token` of `/api/meta`) ->
    `{"exit": true}`: what the page sends with `navigator.sendBeacon()` when
    the user closes or leaves its window (after the browser asked); stops
    the servers after `EXIT_GRACE` seconds unless another request comes
    first (a reload). It needs no `X-Arras` header (a beacon cannot send
    one), but its JSON body must carry the token, which only the page can
    read

Pages: `/` (the Arras Energy page), `/text/?project=P&folder=F&file=NAME` (text editor),
and the planned tools at `/data/`, `/run/`, `/output/`.

Security
--------

Requests whose `Host` is not a loopback name are refused unless
`allow_remote=True`, and `POST` requests need the `X-Arras` header, which a
cross-origin page cannot send without a CORS preflight (never granted).
Every request must carry the session token (`token`, decision 16.23).
With `allow_remote=True`, `allow_from` (`parse_mask()`) limits the client
addresses accepted (decision 16.30): a request from an address outside
every network of the list gets status 403; loopback clients are always
accepted, and `None` accepts every address. File names are confined to
the standard project folders (`Project.resolve`). Module editor servers
listen on the page server's interface (loopback unless remote access is
on) and require their token.

Caveats
-------

  - The page and module editors use plain HTTP: the session token is
    visible to anyone who can read the network traffic, so remote access
    is meant for trusted networks.

  - `allow_from` applies to the page server only. Module editor servers
    are separate processes that the page starts (`arras.editor.servers`);
    with remote access on, they listen on the same interface, require
    their own token, and accept any client address.

  - The client address is the TCP peer address (`request.remote_addr`); a
    reverse proxy in front of the server makes every client appear as the
    proxy's address.
"""

import os
import sys
import json
import signal
import atexit
import logging
import hashlib
import secrets
import ipaddress
import tempfile
import threading
import subprocess
import urllib.parse
import importlib.metadata

from flask import Flask, Response, jsonify, redirect, request, send_file, send_from_directory, abort

import arras.urls

from arras.editor import (Editor, EditorError, PROTOCOL, editors, editors_for, model_modules,
    module_info, set_globals, remove_module)
from arras.editor.project import Workspace, Project, ProjectError, FOLDERS, check_name
from arras.editor.servers import TOOLS, EditorServers
from arras.editor.console import Commands
from arras.editor._qsts import QstsRuns, MODES as QSTS_MODES, RUN_FORMATS

_logger = logging.getLogger(__file__)

STATIC = os.path.join(os.path.dirname(__file__), "static")
"""Folder of the page files"""

TEXT_FORMATS = ["glm", "json", "csv", "player", "txt", "py", "md"]
"""File extensions the text editor opens"""

TEXT_LIMIT = 8 * 1024 * 1024
"""Largest file the text editor opens, in bytes"""

CHECK_TIMEOUT = 120
"""Seconds a text editor check may take"""

EXIT_GRACE = 3.0
"""Seconds `POST /api/exit/beacon` waits before it stops the server; any
other request in that time (the page reloading) cancels it"""

MAX_UPLOAD = 512 * 1024 * 1024
"""Largest accepted upload request, in bytes"""

BEACONS = ("/api/exit/beacon", "/api/commands/leave")
"""Requests that `navigator.sendBeacon()` sends: they carry the
`exit_token` of `/api/meta` instead of the `X-Arras` header"""

_LOOPBACK = {"localhost", "127.0.0.1", "[::1]", "::1"}

ANY_ADDRESS = "any"
"""Mask of `parse_mask()` that accepts every client address (the default of `arras --remote`)"""

def parse_mask(text:str|None) -> list[ipaddress.IPv4Network|ipaddress.IPv6Network]|None:
    """Parse the client address mask of `arras --remote MASK` (decision 16.30)

    Arguments
    ---------
    - `text`: comma-separated items, each an IPv4 or IPv6 address
      (`192.168.1.20`), a CIDR network (`192.168.1.0/24`, `fd00::/8`), or an
      IPv4 network with a netmask (`10.0.0.0/255.0.0.0`); host bits are
      ignored (`192.168.1.20/24` is `192.168.1.0/24`). `None`, an empty
      string, or `any` (`ANY_ADDRESS`) accept every address

    Returns
    -------
    - `list|None`: the networks, or `None` for every address

    Exceptions
    ----------
    - `ValueError`: an item is not an address or a network

    Examples
    --------

        >>> parse_mask("192.168.1.0/24, 10.0.0.5")
        [IPv4Network('192.168.1.0/24'), IPv4Network('10.0.0.5/32')]
        >>> parse_mask("10.0.0.0/255.0.0.0")
        [IPv4Network('10.0.0.0/8')]
        >>> parse_mask("any") is None
        True
    """
    if text is None or text.strip().lower() in ("", ANY_ADDRESS):
        return None
    result = []
    for item in text.split(","):
        item = item.strip()
        if not item:
            continue
        try:
            result.append(ipaddress.ip_network(item, strict=False))
        except ValueError as err:
            raise ValueError(f"invalid client address mask '{item}': give an address, "
                "a network such as 192.168.1.0/24, or 'any'") from err
    if not result:
        raise ValueError(f"invalid client address mask '{text}': give an address, "
            "a network such as 192.168.1.0/24, or 'any'")
    return result

def client_allowed(address:str|None, networks:list|None) -> bool:
    """Whether a client at `address` may connect (decision 16.30)

    Arguments
    ---------
    - `address`: client IP address (`request.remote_addr`); an IPv4-mapped
      IPv6 address (`::ffff:192.168.1.20`) is taken as its IPv4 address
    - `networks`: `parse_mask()` result (`None`: every address)

    Returns
    -------
    - `bool`: `True` when `networks` is `None`, the address is a loopback
      address, or it is in one of `networks`; `False` for an address that
      cannot be read

    Examples
    --------

        >>> nets = parse_mask("192.168.1.0/24")
        >>> client_allowed("192.168.1.7", nets), client_allowed("10.1.1.1", nets)
        (True, False)
        >>> client_allowed("::ffff:192.168.1.7", nets), client_allowed("127.0.0.1", nets)
        (True, True)
    """
    if networks is None:
        return True
    try:
        client = ipaddress.ip_address((address or "").split("%")[0])
    except ValueError:
        return False
    if isinstance(client, ipaddress.IPv6Address) and client.ipv4_mapped is not None:
        client = client.ipv4_mapped
    return client.is_loopback or any(client.version == x.version and client in x for x in networks)

def _shutdown():
    if signal.getsignal(signal.SIGINT) is signal.SIG_IGN:
        os._exit(0) # pylint: disable=protected-access
    os.kill(os.getpid(), signal.SIGINT)

def _version() -> str:
    try:
        return importlib.metadata.version("arras")
    except importlib.metadata.PackageNotFoundError:
        return "dev"

def _module_installed(module:str) -> bool:
    return any(True for _ in importlib.metadata.entry_points(group="arras.modules", name=module))

def _distribution(module:str) -> tuple[str|None, str|None]:
    """(name, version) of the distribution that provides `module`, or (None, None)"""
    for entry in importlib.metadata.entry_points(group="arras.modules", name=module):
        dist = getattr(entry, "dist", None)
        return (dist.name, dist.version) if dist else (f"arras-{module}", None)
    return None, None

def _license(dist:importlib.metadata.Distribution) -> str|None:
    """License of a distribution: `License-Expression`, a short `License`, or the license classifier"""
    meta = dist.metadata
    text = meta.get("License-Expression") or meta.get("License")
    if text and "\n" not in text.strip() and len(text) <= 80:
        return text.strip()
    for item in meta.get_all("Classifier") or []:
        if item.startswith("License ::"):
            return item.split("::")[-1].strip()
    return None

def _copyright(dist:importlib.metadata.Distribution) -> str|None:
    """First `Copyright` line of the distribution's license files, or `None`"""
    names = {os.path.basename(x) for x in dist.metadata.get_all("License-File") or []} or {"LICENSE"}
    for file in dist.files or []:
        if os.path.basename(str(file)) not in names:
            continue
        try:
            text = file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for line in (text or "").splitlines():
            if line.strip().lower().startswith("copyright"):
                return line.strip()
    return None

def about(dist_name:str|None) -> dict:
    """`{distribution, version, license, copyright, summary, homepage}` of an installed distribution
    (each `None` when unknown); used by `GET /api/about`"""
    result = {"distribution": dist_name, "version": None, "license": None, "copyright": None,
        "summary": None, "homepage": None}
    if not dist_name:
        return result
    try:
        dist = importlib.metadata.distribution(dist_name)
    except importlib.metadata.PackageNotFoundError:
        return result
    urls = dict(x.split(",", 1) for x in dist.metadata.get_all("Project-URL") or [] if "," in x)
    result.update(version=dist.version, license=_license(dist), copyright=_copyright(dist),
        summary=dist.metadata.get("Summary"),
        homepage=(urls.get("Homepage") or dist.metadata.get("Home-page") or "").strip() or None)
    return result

def model_formats(available:dict[str, Editor]) -> list[str]:
    """Model file extensions: `glm`, `json`, and those of the module editors"""
    result = ["glm", "json"]
    for editor in available.values():
        result.extend(x for x in editor.formats if x not in result)
    return result

def token_cookie(token:str) -> str:
    """Name of the session cookie for `token`: `arras_` and the first 12 hex
    digits of the SHA-256 of the token (browsers share `localhost` cookies
    across ports, so each server has its own cookie)"""
    return "arras_" + hashlib.sha256(token.encode()).hexdigest()[:12]

class _CommandError(Exception):
    """A refused terminal command request (`/api/commands`), with its HTTP status"""
    def __init__(self, message:str, status:int):
        super().__init__(message)
        self.status = status

def create_app(root:str, allow_remote:bool=False, shutdown=None, servers:EditorServers|None=None, # pylint: disable=too-many-arguments,too-many-positional-arguments
        token:str|None=None, allow_from:list|None=None, commands:Commands|None=None) -> Flask:
    """Create the page application

    Arguments
    ---------
    - `root`: projects folder (created if missing)
    - `allow_remote`: accept requests whose `Host` is not a loopback name
    - `shutdown`: function called by `POST /api/exit` after the editor
      servers are stopped (default: raise `SIGINT` in the server process)
    - `servers`: editor server manager (default: a new `EditorServers`)
    - `token`: session token every request must carry (the `token` query
      parameter of the page URL, then the session cookie it sets), or `None`
      for none (tests)
    - `allow_from`: client networks accepted when `allow_remote` is `True`
      (`parse_mask()`; `None`: every address); loopback clients are always
      accepted
    - `commands`: terminal commands sent to the pages
      (`arras.editor.console.Commands`), or `None` when the server takes
      none

    Returns
    -------
    - `Flask`: the application; `app.config["WORKSPACE"]` is the
      `Workspace` (replaced by `POST /api/root`) and `app.config["SERVERS"]`
      the `EditorServers`; `app.config["EDITORS"]` is a function returning
      the module editors (default `arras.editor.editors()`; tests replace it)
    """
    # pylint: disable=too-many-locals,too-many-statements
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD
    app.json.sort_keys = False # keep FOLDERS and TOOLS in workflow order
    servers = servers or EditorServers()
    atexit.register(servers.stop_all)
    runs = QstsRuns()
    atexit.register(runs.stop_all)
    app.config["WORKSPACE"] = Workspace(root)
    app.config["SERVERS"] = servers
    app.config["RUNS"] = runs
    app.config["SHUTDOWN"] = shutdown or _shutdown
    app.config["EDITORS"] = editors
    app.config["EXIT_GRACE"] = EXIT_GRACE
    exit_token = secrets.token_urlsafe(16)
    pending_exit = {"timer": None}
    cookie = token_cookie(token) if token is not None else None

    def _set_token(res):
        res.set_cookie(cookie, token, httponly=True, samesite="Strict", path="/")
        return res

    from arras.editor._stub import blueprints # pylint: disable=import-outside-toplevel
    for bp in blueprints():
        app.register_blueprint(bp, url_prefix=f"/{bp.name[5:]}")

    def available() -> dict[str, Editor]:
        return app.config["EDITORS"]()

    def workspace() -> Workspace:
        return app.config["WORKSPACE"]

    @app.before_request
    def _guard(): # pylint: disable=too-many-return-statements,too-many-branches
        host = request.host or ""
        host = host.split("]")[0]+"]" if host.startswith("[") else host.rsplit(":", 1)[0]
        if not allow_remote and host not in _LOOPBACK:
            return jsonify(error="remote access is disabled"), 403
        if allow_remote and not client_allowed(request.remote_addr, allow_from):
            _logger.warning("refused a request from %s (not in the client address mask)", request.remote_addr)
            return jsonify(error=f"connections from {request.remote_addr} are not allowed"), 403
        if token is not None:
            given = request.args.get("token")
            if given is not None and secrets.compare_digest(given.encode(), token.encode()):
                if request.method == "GET" and not request.path.startswith("/api/"):
                    # the page URL: set the cookie and drop the token from the address bar
                    query = urllib.parse.urlencode([(k, v) for k, v in request.args.items(multi=True) if k != "token"])
                    return _set_token(redirect(request.path + ("?" + query if query else ""), code=303))
            elif not secrets.compare_digest(request.cookies.get(cookie, "").encode(), token.encode()):
                message = "missing or invalid session token: open the URL that arras --edit printed"
                if request.path.startswith("/api/"):
                    return jsonify(error=message), 403
                return Response(message + "\n", status=403, mimetype="text/plain")
        if pending_exit["timer"] is not None and request.path not in BEACONS:
            pending_exit["timer"].cancel() # the page came back (a reload): keep running
            pending_exit["timer"] = None
        if request.method == "POST" and request.path in BEACONS:
            sent = str((request.get_json(silent=True) or {}).get("token", ""))
            if not request.is_json or not secrets.compare_digest(sent, exit_token):
                return jsonify(error="invalid exit token"), 403
            return None
        if request.method == "POST":
            if request.headers.get("X-Arras") != "1":
                return jsonify(error="missing X-Arras header"), 403
            if not request.is_json and not request.path.endswith("/upload"):
                return jsonify(error="request body must be JSON"), 403
        return None

    @app.errorhandler(ProjectError)
    def _project_error(err):
        return jsonify(error=str(err)), 400

    @app.errorhandler(EditorError)
    def _editor_error(err):
        return jsonify(error=str(err)), 400

    @app.errorhandler(KeyError)
    def _key_error(err):
        return jsonify(error=f"missing field {err}"), 400

    def body() -> dict:
        return request.get_json(silent=True) or {}

    def browser_host() -> str:
        host = request.host
        return host.split("]")[0]+"]" if host.startswith("[") else host.rsplit(":", 1)[0]

    def locate(path:str) -> tuple[str, str]|None:
        """(project, file) of a model path in the workspace, or None"""
        rel = os.path.relpath(path, workspace().root).split(os.sep)
        if len(rel) == 3 and rel[1] == "models":
            return rel[0], rel[2]
        return None

    def stop_project(name:str) -> None:
        """Stop every editor server of project `name`"""
        for item in servers.running():
            if (locate(item["path"]) or ("",))[0] == name:
                servers.stop(item["path"])

    def active_model(project:Project, editors_now:dict[str, Editor]|None=None) -> str|None:
        """The active model file of `project`: the record's `model` if it is
        in `models/`, else its first `.glm`, `.json`, or other model file"""
        return project.active_model(model_formats(editors_now if editors_now is not None else available()))

    def overrides(project:Project, model:str) -> dict:
        """The globals set on the Settings tab for `model`, a model that is
        not a `.glm` or `.json` file (record field `globals`, 16.35)"""
        found = (project.record.get("globals") or {}).get(model) or {}
        return found if isinstance(found, dict) else {}

    def model_runfile(project:Project, model:str) -> str:
        """The file whose globals the Settings tab shows and changes and that
        QSTS runs: the model itself when it is a `.glm` or `.json` file, else
        `runs/STEM.glm`, converted from it (with the recorded globals) when
        missing or older, in a separate process (16.35)"""
        path = project.resolve("models", model)
        if os.path.splitext(model)[1][1:].lower() in RUN_FORMATS:
            return path
        env = dict(os.environ)
        from arras.model import Model # pylint: disable=import-outside-toplevel
        if Model.module_installer is None:
            env["ARRAS_MODULE_INSTALL"] = "0"
        try:
            result = subprocess.run([sys.executable, "-m", "arras.editor._qsts", "--convert", project.resolve("runs"),
                "--globals", json.dumps(overrides(project, model)), path], cwd=os.path.dirname(path), env=env,
                capture_output=True, text=True, timeout=CHECK_TIMEOUT, check=False)
        except subprocess.TimeoutExpired as err:
            raise ProjectError(f"converting 'models/{model}' to GLM did not finish in {CHECK_TIMEOUT} s") from err
        try:
            data = json.loads(result.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError) as err:
            lines = result.stderr.strip().splitlines()
            raise ProjectError(f"converting 'models/{model}' to GLM failed: {lines[-1] if lines else result.returncode}") from err
        if data.get("error"):
            raise ProjectError(data["error"])
        return data["runfile"]

    def ensure_model(project:Project) -> str:
        """The active model of `project`, creating `models/NAME.glm` (loading
        the project's modules) when it has none"""
        name = active_model(project)
        if name is None:
            name = f"{project.name}.glm"
            modules = "".join(f"module {x};\n" for x in project.record.get("modules") or [])
            if not os.path.exists(project.resolve("models", name)):
                project.write("models", name, f"// {project.name}: Arras Energy model\n\n{modules}".encode())
            project.update(model=name)
        return name

    def module_rows(project:Project, used:list[str], editors_now:dict[str, Editor]) -> list[dict]:
        added = [str(x) for x in project.record.get("modules") or []]
        rows = []
        for name in list(dict.fromkeys(added + used)):
            editor = editors_now.get(name)
            dist, version = _distribution(name)
            hint = None
            if editor is None and dist is not None:
                from arras.editor.cli import without_editor # pylint: disable=import-outside-toplevel
                hint = without_editor([name], editors_now)
            rows.append({"name": name, "added": name in added, "used": name in used,
                "installed": dist is not None, "distribution": dist, "version": version,
                "editor": editor is not None, "title": editor.title or name if editor else None,
                "embeds": bool(editor and editor.embeds), "hint": hint})
        return rows

    def project_dict(project:Project) -> dict:
        data = project.to_dict()
        editors_now = available()
        for item in data["folders"]["models"]:
            path = project.resolve("models", item["name"])
            try:
                modules = model_modules(path)
            except EditorError:
                modules = []
            item["modules"] = modules
            item["editors"] = [x.module for x in editors_for(path, modules, editors_now)]
            item["missing"] = [x for x in modules if not _module_installed(x)]
        model = active_model(project, editors_now)
        used = next((x["modules"] for x in data["folders"]["models"] if x["name"] == model), [])
        data["model"] = model
        data["modules"] = module_rows(project, used, editors_now)
        names = [x["name"] for x in data["modules"]]
        module = project.record.get("module")
        data["module"] = module if module in names else next(
            (x["name"] for x in data["modules"] if x["editor"]), names[0] if names else None)
        return data

    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.get("/text/")
    def text_page():
        return send_from_directory(STATIC, "text.html")

    @app.get("/static/<path:name>")
    def static_file(name):
        return send_from_directory(STATIC, name)

    @app.get("/api/meta")
    def meta():
        from arras.model import Model # pylint: disable=import-outside-toplevel
        editors_now = available()
        return jsonify(application="arras", version=_version(), protocol=PROTOCOL, exit_token=exit_token, root=workspace().root,
            home=os.path.expanduser("~"), tools=TOOLS, folders=FOLDERS, model_formats=model_formats(editors_now),
            text_formats=TEXT_FORMATS, editors=[x.to_dict() for x in editors_now.values()],
            installs=Model.module_installer is not None, urls=arras.urls.enabled(), console=commands is not None)

    @app.get("/api/about")
    def about_page():
        name = request.args.get("project")
        if name:
            modules = [x["name"] for x in project_dict(workspace().get(name))["modules"]]
        else:
            modules = sorted({x.name for x in importlib.metadata.entry_points(group="arras.modules")})
        editors_now = available()
        rows = []
        for module in modules:
            dist, _ = _distribution(module)
            editor = editors_now.get(module)
            rows.append({"module": module, "installed": dist is not None,
                "editor": (editor.title or module) if editor else None, **about(dist)})
        return jsonify(application=about("arras"), project=name or None, modules=rows)

    @app.post("/api/root")
    def set_root():
        folder = str(body()["root"]).strip()
        if not folder:
            raise ProjectError("the projects folder is empty")
        try:
            new = Workspace(folder)
        except OSError as err:
            raise ProjectError(f"cannot use '{folder}' as the projects folder: {err}") from err
        servers.stop_all()
        runs.stop_all()
        app.config["WORKSPACE"] = new
        return jsonify(root=new.root)

    @app.post("/api/folders")
    def folders():
        path = os.path.abspath(os.path.expanduser(str(body().get("path") or workspace().root)))
        if not os.path.isdir(path):
            raise ProjectError(f"'{path}' is not a folder")
        try:
            names = sorted((x for x in os.listdir(path) if not x.startswith(".")
                and os.path.isdir(os.path.join(path, x))), key=str.lower)
        except OSError as err:
            raise ProjectError(f"cannot list '{path}': {err}") from err
        count = sum(1 for x in names if os.path.isfile(os.path.join(path, x, "arras-project.json")))
        parent = os.path.dirname(path)
        return jsonify(path=path, parent=parent if parent != path else None, folders=names, projects=count)

    @app.get("/api/projects")
    def projects():
        result = []
        for project in workspace().projects():
            try:
                result.append({**project.record, "name": project.name})
            except ProjectError as err:
                result.append({"name": project.name, "error": str(err)})
        return jsonify(projects=result)

    @app.post("/api/projects/new")
    def new_project():
        data = body()
        project = workspace().create(data["name"], str(data.get("description", "")))
        return jsonify(project_dict(project))

    @app.post("/api/projects/download")
    def download_project():
        data = body()
        name = str(data.get("name") or "").strip() or None
        description = data.get("description")
        project = workspace().download(str(data["url"]), name,
            None if description is None or str(description).strip() == "" else str(description),
            reuse=bool(data.get("reuse")))
        return jsonify(project_dict(project))

    @app.post("/api/projects/upload")
    def upload_project():
        item = request.files.get("file")
        if item is None:
            raise ProjectError("no archive uploaded")
        name = str(request.form.get("name") or "").strip() or None
        project = workspace().unarchive(item.stream, name, filename=os.path.basename(item.filename or "") or None)
        return jsonify(project_dict(project))

    @app.get("/api/projects/<name>/archive")
    def archive_project(name):
        project = workspace().get(name)
        out = tempfile.TemporaryFile() # pylint: disable=consider-using-with # closed by Flask after the response
        try:
            project.archive(out)
            out.seek(0)
        except BaseException:
            out.close()
            raise
        return send_file(out, mimetype="application/zip", as_attachment=True,
            download_name=f"{project.name}.zip", max_age=0)

    @app.get("/api/projects/<name>")
    def get_project(name):
        return jsonify(project_dict(workspace().get(name)))

    @app.post("/api/projects/<name>/update")
    def update_project(name):
        project = workspace().get(name)
        project.update(description=str(body().get("description", "")))
        return jsonify(project_dict(project))

    @app.post("/api/projects/<name>/rename-project")
    def rename_project(name):
        new = check_name(str(body()["new"]), "project name")
        workspace().get(name)
        stop_project(name)
        runs.forget(name)
        return jsonify(project_dict(workspace().rename(name, new)))

    @app.post("/api/projects/<name>/copy")
    def copy_project(name):
        new = check_name(str(body()["new"]), "project name")
        return jsonify(project_dict(workspace().copy(name, new)))

    @app.post("/api/projects/<name>/delete")
    def delete_project(name):
        if body().get("confirm") != name:
            raise ProjectError("deleting a project needs {\"confirm\": NAME}")
        stop_project(name)
        runs.forget(name)
        workspace().delete(name)
        return jsonify(deleted=name)

    @app.post("/api/projects/<name>/active")
    def set_active(name):
        data = body()
        project = workspace().get(name)
        fields = {}
        if "model" in data:
            model = str(data["model"])
            if not os.path.isfile(project.resolve("models", model)):
                raise ProjectError(f"'models/{model}' not found")
            fields["model"] = model
        if "module" in data:
            fields["module"] = str(data["module"])
        if fields:
            project.update(**fields)
        return jsonify(project_dict(project))

    def install(module:str, url:str|None=None) -> bool:
        """Install the distribution of `module` when no installed one provides
        it, from `url` when it is given; True when it was installed now
        (`ProjectError` when it cannot be)"""
        from arras.model import Model, ModelError # pylint: disable=import-outside-toplevel
        if _module_installed(module):
            return False
        installer = Model.module_installer
        if installer is None:
            raise ProjectError(f"no installed distribution provides module '{module}', and module installs are turned off")
        try:
            if not (installer(module) if url is None else installer(module, url)):
                raise ProjectError(f"no distribution of module '{module}' was found ("
                    + (f"arras-{module})" if url is None else f"from {url})"))
        except ModelError as err:
            raise ProjectError(str(err)) from err
        return True

    def module_url(data:dict) -> str|None:
        """The `url` of a module request, or `None`"""
        url = str(data.get("url") or "").strip()
        if not url:
            return None
        if not arras.urls.is_url(url[4:] if url.startswith("git+") else url):
            raise ProjectError(f"'{url}' is not an http, https, or git+ URL")
        if arras.urls.extension(url) == ".py":
            raise ProjectError(f"'{url}' is a Python file: load it in the model with module NAME @ \"URL\";")
        return url

    @app.post("/api/projects/<name>/modules/add")
    def module_add(name):
        data = body()
        module = check_name(str(data["module"]).strip(), "module name")
        url = module_url(data)
        project = workspace().get(name)
        install(module, url)
        record = project.record
        modules = [str(x) for x in record.get("modules") or []]
        if module not in modules:
            modules.append(module)
        fields = {"modules": modules, "module": module}
        if url is not None:
            fields["module_urls"] = {**(record.get("module_urls") or {}), module: url}
        project.update(**fields)
        ensure_model(project)
        return jsonify(project_dict(project))

    @app.post("/api/projects/<name>/modules/import")
    def module_import(name):
        module = check_name(str(body()["module"]).strip(), "module name")
        project = workspace().get(name)
        data = project_dict(project)
        if module not in [x["name"] for x in data["modules"]]:
            raise ProjectError(f"module '{module}' is not a module of project '{name}'")
        if not install(module, (project.record.get("module_urls") or {}).get(module) or None):
            return jsonify(data)
        return jsonify(project_dict(project))

    @app.post("/api/projects/<name>/modules/remove")
    def module_remove(name):
        data = body()
        module = str(data["module"])
        project = workspace().get(name)
        confirm = bool(data.get("confirm"))
        paths = [project.resolve("models", x["name"]) for x in project.files("models")
            if x["ext"] in ("glm", "json")]
        found = {}
        if not confirm:
            for path in paths:
                if module in model_modules(path):
                    objects = remove_module(path, module)["objects"]
                    if objects:
                        found[os.path.basename(path)] = objects
            if found:
                return jsonify(confirm=True, objects=found)
        stop_project(name)
        for path in paths:
            if module in model_modules(path):
                remove_module(path, module, confirm=True)
        modules = [str(x) for x in project.record.get("modules") or [] if x != module]
        fields = {"modules": modules}
        urls = project.record.get("module_urls") or {}
        if module in urls:
            fields["module_urls"] = {key: value for key, value in urls.items() if key != module}
        if project.record.get("module") == module:
            fields["module"] = None
        project.update(**fields)
        return jsonify(project_dict(project))

    @app.get("/api/projects/<name>/globals")
    def get_globals(name):
        project = workspace().get(name)
        module = request.args.get("module") or ""
        if not module:
            raise ProjectError("missing module")
        model = active_model(project)
        if not model:
            return jsonify(module_info(None, module))
        path = model_runfile(project, model)
        info = module_info(path, module)
        if path != project.resolve("models", model):
            info["runfile"] = os.path.basename(path)
        return jsonify(info)

    @app.post("/api/projects/<name>/globals")
    def post_globals(name):
        data = body()
        module = str(data["module"])
        values = data.get("values") or {}
        if not isinstance(values, dict) or not values:
            raise ProjectError("values must be an object of global names and values")
        project = workspace().get(name)
        model = ensure_model(project)
        path = project.resolve("models", model)
        if os.path.splitext(model)[1][1:].lower() not in RUN_FORMATS:
            # a model in another format: set them in its generated GLM, and keep them in the
            # record so that they are set again whenever the GLM is converted anew (16.35)
            runfile = model_runfile(project, model)
            set_globals(runfile, module, values)
            kept = dict(project.record.get("globals") or {})
            mine = {key: dict(value) for key, value in overrides(project, model).items()}
            mine.setdefault(module, {}).update({str(k): str(v) for k, v in values.items()})
            kept[model] = mine
            project.update(globals=kept)
            info = module_info(runfile, module)
            info["runfile"] = os.path.basename(runfile)
            return jsonify(info)
        stop_project(name)
        set_globals(path, module, values)
        project.update()
        return jsonify(module_info(path, module))

    @app.post("/api/projects/<name>/upload")
    def upload(name):
        project = workspace().get(name)
        folder = request.form.get("folder", "")
        overwrite = request.form.get("overwrite") in ("1", "true", "yes")
        files = request.files.getlist("file")
        if not files:
            raise ProjectError("no files uploaded")
        for item in files:
            project.write(folder, os.path.basename(item.filename or ""), item.read(), overwrite=overwrite)
        return jsonify(project_dict(project))

    @app.post("/api/projects/<name>/import")
    def import_url(name):
        data = body()
        project = workspace().get(name)
        folder, file = str(data["folder"]), str(data.get("file") or "").strip() or None
        overwrite = bool(data.get("overwrite"))
        if folder == "models" and file is not None and overwrite:
            servers.stop(project.resolve("models", file))
        project.import_url(folder, str(data["url"]), file, overwrite=overwrite)
        return jsonify(project_dict(project))

    @app.post("/api/projects/<name>/rename")
    def rename(name):
        data = body()
        project = workspace().get(name)
        if data["folder"] == "models":
            servers.stop(project.resolve("models", data["file"]))
        project.rename(data["folder"], data["file"], data["new"])
        if data["folder"] == "models" and project.record.get("model") == data["file"]:
            project.update(model=data["new"])
        return jsonify(project_dict(project))

    @app.post("/api/projects/<name>/remove")
    def remove(name):
        data = body()
        project = workspace().get(name)
        if data["folder"] == "models":
            servers.stop(project.resolve("models", data["file"]))
        project.delete(data["folder"], data["file"])
        if data["folder"] == "models" and project.record.get("model") == data["file"]:
            project.update(model=None)
        return jsonify(project_dict(project))

    @app.get("/api/projects/<name>/file/<folder>/<file>")
    def download(name, folder, file):
        path = workspace().get(name).resolve(folder, file)
        if not os.path.isfile(path):
            abort(404)
        return send_from_directory(os.path.dirname(path), os.path.basename(path),
            as_attachment=request.args.get("download") == "1")

    @app.post("/api/projects/<name>/models/new")
    def new_model(name):
        data = body()
        project = workspace().get(name)
        path = project.resolve("models", data["file"])
        ext = os.path.splitext(path)[1][1:].lower()
        if os.path.exists(path):
            raise ProjectError(f"'models/{data['file']}' already exists")
        module = data.get("editor") or ""
        if module:
            editor = available().get(module)
            if editor is None:
                raise ProjectError(f"no editor is installed for module '{module}'")
            if ext not in editor.new_formats:
                raise ProjectError(f"{editor.title} creates {', '.join('.'+x for x in editor.new_formats) or 'no'} files")
            editor.new_model(path, data.get("template") or None)
        else:
            if ext != "glm":
                raise ProjectError("an empty model file must end in .glm")
            base = os.path.splitext(os.path.basename(path))[0]
            project.write("models", data["file"], f"// {base}: Arras Energy model\n\n".encode())
        project.update(model=data["file"])
        return jsonify(project_dict(project))

    def text_path(project, folder:str, file:str) -> str:
        path = project.resolve(folder, file)
        if os.path.splitext(path)[1][1:].lower() not in TEXT_FORMATS:
            raise ProjectError(f"the text editor opens {', '.join('.'+x for x in TEXT_FORMATS)} files")
        return path

    @app.get("/api/projects/<name>/text/<folder>/<file>")
    def text_get(name, folder, file):
        path = text_path(workspace().get(name), folder, file)
        if not os.path.isfile(path):
            raise ProjectError(f"'{folder}/{file}' not found")
        if os.path.getsize(path) > TEXT_LIMIT:
            raise ProjectError(f"'{folder}/{file}' is larger than {TEXT_LIMIT//1024//1024} MB")
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        return jsonify(text=text, modules=model_modules(path, text))

    @app.post("/api/projects/<name>/text/save")
    def text_save(name):
        data = body()
        project = workspace().get(name)
        text_path(project, data["folder"], data["file"])
        text = data["text"]
        if not isinstance(text, str):
            raise ProjectError("text must be a string")
        project.write(data["folder"], data["file"], text.encode("utf-8"), overwrite=True)
        return jsonify(project_dict(project))

    @app.post("/api/projects/<name>/text/check")
    def text_check(name):
        data = body()
        path = text_path(workspace().get(name), data["folder"], data["file"])
        if os.path.splitext(path)[1][1:].lower() not in ("glm", "json"):
            raise ProjectError("only .glm and .json models are checked")
        if not os.path.isfile(path):
            raise ProjectError(f"'{data['folder']}/{data['file']}' not found")
        from arras.model import Model # pylint: disable=import-outside-toplevel
        env = dict(os.environ)
        if Model.module_installer is None: # installs turned off here: also in the check
            env["ARRAS_MODULE_INSTALL"] = "0"
        try:
            result = subprocess.run([sys.executable, "-m", "arras.editor._check", path],
                cwd=os.path.dirname(path), env=env, capture_output=True, text=True,
                timeout=CHECK_TIMEOUT, check=False)
        except subprocess.TimeoutExpired as err:
            raise ProjectError(f"the check did not finish in {CHECK_TIMEOUT} s") from err
        try:
            return jsonify(json.loads(result.stdout.strip().splitlines()[-1]))
        except (ValueError, IndexError) as err:
            lines = result.stderr.strip().splitlines()
            raise ProjectError(f"the check failed: {lines[-1] if lines else result.returncode}") from err

    @app.post("/api/projects/<name>/qsts")
    def qsts_start(name):
        from arras.model import Model # pylint: disable=import-outside-toplevel
        project = workspace().get(name)
        mode = str(body().get("mode") or "")
        if mode not in QSTS_MODES:
            raise ProjectError(f"unknown QSTS mode '{mode}' (modes: {', '.join(QSTS_MODES)})")
        model = active_model(project)
        if model is None:
            raise ProjectError(f"project '{name}' has no model to run")
        path = project.resolve("models", model)
        if not os.path.isfile(path):
            raise ProjectError(f"'models/{model}' not found")
        output = project.resolve("runs", f"{os.path.splitext(model)[0]}_{mode}.json")
        os.makedirs(os.path.dirname(output), exist_ok=True)
        env = dict(os.environ)
        if Model.module_installer is None: # installs turned off here: also in the run
            env["ARRAS_MODULE_INSTALL"] = "0"
        try:
            return jsonify(run=runs.start(name, path, mode, output, env=env, overrides=overrides(project, model)))
        except ValueError as err:
            return jsonify(error=str(err)), 409

    @app.get("/api/projects/<name>/qsts")
    def qsts_status(name):
        workspace().get(name)
        return jsonify(run=runs.status(name))

    @app.post("/api/projects/<name>/qsts/stop")
    def qsts_stop(name):
        workspace().get(name)
        return jsonify(stopped=runs.stop(name), run=runs.status(name))

    @app.post("/api/modules/install")
    def module_install():
        from arras.model import Model, ModelError # pylint: disable=import-outside-toplevel
        data = body()
        module = str(data["module"])
        url = module_url(data)
        installer = Model.module_installer
        if installer is None:
            raise ProjectError("module installs are turned off")
        try:
            installed = bool(installer(module) if url is None else installer(module, url))
        except ModelError as err:
            raise ProjectError(str(err)) from err
        return jsonify(installed=installed, editors=[x.to_dict() for x in available().values()])

    @app.post("/api/editor/open")
    def editor_open():
        data = body()
        project = workspace().get(data["project"])
        module = str(data["module"])
        file = data.get("file") or ensure_model(project)
        path = project.resolve("models", file)
        if not os.path.isfile(path):
            raise ProjectError(f"'models/{file}' not found")
        editors_now = available()
        choices = {x.module: x for x in editors_for(path, available=editors_now)}
        editor = choices.get(module)
        ext = os.path.splitext(path)[1][1:].lower()
        added = [str(x) for x in project.record.get("modules") or []]
        if editor is None and module in added and module in editors_now and ext in editors_now[module].formats \
                and editors_now[module].opens(path):
            editor = editors_now[module] # a module of the project that the model does not use yet
        own = editors_now.get(module)
        if editor is None and own is not None and own.default and ext not in own.formats:
            # the default editor edits GLM and JSON models only: offer to convert the model (16.37)
            target = os.path.splitext(file)[0] + ".glm"
            return jsonify(error=f"{own.title} edits .glm and .json models, and the active model 'models/{file}' is a .{ext} file"
                " that holds only the objects of its own format", convert={"file": file, "target": target,
                "exists": os.path.exists(project.resolve("models", target))}, module=module, title=own.title), 409
        if editor is None:
            raise ProjectError(f"no editor of module '{module}' opens 'models/{file}'"
                + (f" (editors: {', '.join(choices)})" if choices else ""))
        started = servers.open(path, editor)
        host = browser_host()
        parent = str(data.get("parent") or request.host_url.rstrip("/"))
        return jsonify(url=editor.url(host, started["port"], started["token"]),
            embed_url=editor.embed_url(host, started["port"], started["token"], parent),
            embeds=bool(editor.embeds), port=started["port"], module=editor.module,
            title=editor.title or editor.module, file=file)

    @app.post("/api/projects/<name>/models/convert")
    def convert_model(name):
        """Write a model of another format (e.g. a PYPOWER `.py` case) as
        `models/STEM.glm` and make it the active model (16.37)"""
        data = body()
        project = workspace().get(name)
        file = str(data["file"])
        path = project.resolve("models", file)
        if not os.path.isfile(path):
            raise ProjectError(f"'models/{file}' not found")
        if os.path.splitext(file)[1][1:].lower() in RUN_FORMATS:
            raise ProjectError(f"'models/{file}' is already a .glm or .json model")
        target = os.path.splitext(file)[0] + ".glm"
        dest = project.resolve("models", target)
        if os.path.exists(dest) and not data.get("overwrite"):
            return jsonify(error=f"'models/{target}' exists", exists=True), 409
        from arras.editor import _helper # pylint: disable=import-outside-toplevel
        try:
            answer = _helper("arras.editor._modules", {"action": "convert", "path": path, "target": dest,
                "globals": overrides(project, file)}, os.path.dirname(path), CHECK_TIMEOUT, f"converting 'models/{file}' to GLM")
        except EditorError as err:
            raise ProjectError(str(err)) from err
        stop_project(project.name)
        project.update(model=target)
        return jsonify(project=project_dict(project), file=target, objects=answer.get("objects"))

    @app.get("/api/editor")
    def editor_running():
        result = []
        for item in servers.running():
            where = locate(item["path"])
            if where:
                result.append({"project": where[0], "file": where[1], "module": item["module"],
                    "title": item["title"], "port": item["port"],
                    "url": item["editor"].url(browser_host(), item["port"], item["token"])})
        return jsonify(running=result)

    @app.post("/api/editor/stop")
    def editor_stop():
        data = body()
        project = workspace().get(data["project"])
        if not data.get("file"):
            before = len(servers.running())
            stop_project(project.name)
            return jsonify(stopped=len(servers.running()) < before)
        path = project.resolve("models", data["file"])
        return jsonify(stopped=servers.stop(path, data.get("module") or None))

    def command_request() -> tuple[str, dict]:
        """The client id and arguments of a command request, or raise `_CommandError`"""
        if commands is None:
            raise _CommandError("this server takes no terminal commands", 404)
        data = body() if request.method == "POST" else request.args
        client = str(data.get("client") or "")
        if not client or len(client) > 64:
            raise _CommandError("missing or invalid client id", 400)
        return client, data

    @app.errorhandler(_CommandError)
    def _command_error(err):
        return jsonify(error=str(err)), err.status

    @app.get("/api/commands")
    def commands_poll():
        client, data = command_request()
        try:
            after = None if data.get("after") in (None, "") else int(data["after"])
        except ValueError as err:
            raise _CommandError("after must be an integer", 400) from err
        return jsonify(commands.poll(client, after))

    @app.post("/api/commands/reply")
    def commands_reply():
        client, data = command_request()
        try:
            command = int(data.get("id"))
        except (TypeError, ValueError) as err:
            raise _CommandError("id must be an integer", 400) from err
        reply = data.get("reply")
        commands.reply(client, command, reply if isinstance(reply, dict) else {})
        return jsonify(ok=True)

    @app.post("/api/commands/leave")
    def commands_leave():
        client, _ = command_request()
        commands.forget(client)
        return jsonify(ok=True)

    @app.post("/api/exit")
    def exit_server():
        servers.stop_all()
        runs.stop_all()
        threading.Timer(0.2, app.config["SHUTDOWN"]).start()
        return jsonify(exit=True)

    def exit_now():
        pending_exit["timer"] = None
        servers.stop_all()
        runs.stop_all()
        app.config["SHUTDOWN"]()

    @app.post("/api/exit/beacon")
    def exit_beacon():
        if pending_exit["timer"] is None:
            pending_exit["timer"] = threading.Timer(app.config["EXIT_GRACE"], exit_now)
            pending_exit["timer"].daemon = True
            pending_exit["timer"].start()
        return jsonify(exit=True)

    return app
