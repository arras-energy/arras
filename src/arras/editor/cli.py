# pylint: disable=line-too-long
"""Command line of the Arras Energy model editor (`arras`, `arras --edit`)

See `arras.editor` for the syntax. `arras.main.main()` calls `main()` with
the arguments that follow `--edit`.

Examples
--------

    arras
    arras ieee13
    arras https://github.com/OWNER/REPO/tree/main/ieee13
    arras -P ieee13
    arras ~/Downloads/ieee13.zip
    arras --root ~/studies -p 8070 --no-browser
    arras --remote
    arras --remote 192.168.1.0/24,10.0.0.5
    arras --docker
    arras --no-input

`arras` opens the page unless `--run` is given (`arras.main`); `--edit` is
accepted and ignored.

`arras --edit` prints the page URL, with the server's session token
(`?token=...`, which every request must carry; `arras.editor.server`), and
opens it in a browser; if an Arras Energy server is already running on the
port, it opens the page there, with that server's token (`token_file()`),
instead of starting another server. Module editors open only in the page
(decision 16.1): `arras --edit FILE` is refused with a message saying so.

`arras PROJECT` opens project `PROJECT`, as `-P PROJECT` does (decision
16.29); an argument that is an existing file or a `.glm` or `.json` file
name (and not a URL or a `.zip` file) is taken for a model file and
refused, as above.
`PROJECT` and `-P` together are refused.

`-P URL` (or `arras URL`) downloads the project at an `http` or `https` URL into the
projects folder (of the running server, if there is one) and opens it
(`arras.editor.project.Workspace.download()`, decision 16.27); when a
project downloaded from the same URL is already there, it opens that one.

`-P FILE.zip` (or `arras FILE.zip`) unpacks a project archive into a new
project of the projects folder (of the running server, if there is one)
and opens it (`open_archive()`, decision 16.38). The project is named for
the file; an existing project of that name is not replaced, and the
command fails.

`--remote [MASK]` lets browsers on other machines open the page (decision
16.30): the server listens on every interface (`--host` defaults to
`0.0.0.0`) and accepts clients whose address is in `MASK`
(`arras.editor.server.parse_mask()`; default: any address), and loopback
clients always. It prints a second URL, with the machine's host name, for
remote browsers. A non-loopback `--host` without `--remote` accepts any
address, as `--remote` alone does; `--remote` with a loopback `--host` is
refused. `--remote` is ignored when a running server is reused.

`--docker` runs the server in a Docker container made from the latest
Arras Energy image instead of in this Python, and opens the page in a
browser when the server answers (`arras.editor.container`, decision
16.31); `--image IMAGE` and `--no-pull` choose the image. `--host` and a
`--remote` mask are refused with `--docker`.

While the server runs, the terminal takes commands (decision 16.34,
`arras.editor.console`): `open` opens the page again, `close` closes the
open pages, `save [NAME]` saves the open project (as project `NAME`),
`shell [ARGS ...]` opens a shell, or runs `ARGS` in it, in the server's
environment and projects folder (decision 16.36), and
`quit [--force|--save]` stops the server; Ctrl-C must be pressed twice.
`--no-input`, or a standard input or output that is not a terminal (a
service, a container), turns them off: a single Ctrl-C stops the server.

The environment variable `ARRAS_TOKEN` gives the session token of a
server that `serve()` starts (at least 16 characters; default: a new
random token); `arras --docker` uses it to give the container's server a
token made on the host.
"""

import os
import sys
import json
import socket
import secrets
import zipfile
import argparse
import logging
import threading
import webbrowser
import urllib.parse
import urllib.error
import urllib.request
import importlib.metadata

import arras.urls
from arras.editor import Editor

_logger = logging.getLogger(__file__)

DEFAULT_ROOT = os.environ.get("ARRAS_PROJECTS", "~/arras-projects")
"""Default projects folder (`ARRAS_PROJECTS` environment variable, else `~/arras-projects`)"""

DEFAULT_PORT = 8070
"""Default port of the Arras Energy page server"""

LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
"""`--host` values that accept local connections only"""

ALL_INTERFACES = ("0.0.0.0", "::", "")
"""`--host` values that listen on every interface"""

TOKEN = "ARRAS_TOKEN"
"""Environment variable that gives the session token of a server that
`serve()` starts (`session_token()`, decision 16.31)"""

def session_token() -> str:
    """Session token of a new server: `ARRAS_TOKEN`, or a new random token

    Exceptions
    ----------
    - `ValueError`: `ARRAS_TOKEN` is set but shorter than 16 characters
    """
    token = os.environ.get(TOKEN, "")
    if not token:
        return secrets.token_urlsafe(16)
    if len(token) < 16:
        raise ValueError(f"{TOKEN} must be at least 16 characters long")
    return token

def _local_url(host:str, port:int) -> str:
    return f"http://{'localhost' if host in ('127.0.0.1', '::1') + ALL_INTERFACES else host}:{port}/"

def remote_url(host:str, port:int) -> str:
    """Base URL of the page for browsers on other machines: `host`, or the
    machine's host name when the server listens on every interface"""
    name = socket.gethostname() if host in ALL_INTERFACES else host
    if ":" in name and not name.startswith("["):
        name = f"[{name}]" # IPv6 address
    return f"http://{name}:{port}/"

def token_file(port:int) -> str:
    """File where the Arras Energy server on `port` keeps its session token
    while it runs (`~/.arras/var/editor-PORT.json`, readable only by the
    user), so that `arras --edit` can open the page of a running server"""
    from arras.folders import userdir # pylint: disable=import-outside-toplevel
    return userdir("var", f"editor-{port}.json")

def _write_token(port:int, token:str, root:str) -> str:
    path = token_file(port)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        os.remove(path)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump({"token": token, "pid": os.getpid(), "root": root}, fh)
    return path

def _read_token(port:int) -> str|None:
    try:
        with open(token_file(port), encoding="utf-8") as fh:
            return str(json.load(fh)["token"])
    except (OSError, ValueError, KeyError, TypeError):
        return None

def running_server(host:str, port:int) -> dict|None:
    """Return `GET /api/meta` of an Arras Energy server on `host`:`port`, with
    `token` added (its session token, from `token_file()`), or `None` if
    nothing answers there as one

    Exceptions
    ----------
    - `OSError`: an Arras Energy server runs there, but its token is unknown
    """
    token = _read_token(port)
    url = _local_url(host, port) + "api/meta" + (f"?token={urllib.parse.quote(token)}" if token else "")
    try:
        with urllib.request.urlopen(url, timeout=1) as res:
            meta = json.load(res)
    except urllib.error.HTTPError as err:
        if err.code == 403 and b"session token" in err.read():
            raise OSError(f"an Arras Energy server runs on port {port}, but its session token is unknown "
                f"({token_file(port)}); stop it or use another port (-p)") from err
        return None
    except (OSError, ValueError):
        return None
    if not (isinstance(meta, dict) and meta.get("application") == "arras" and "root" in meta):
        return None
    return meta | {"token": token}

def download_project(url:str, root:str, base:str, meta:dict|None) -> str:
    """Download the project at `url` and return its name: through the
    running server at `base` when `meta` (its `running_server()`) is given,
    else into `root`; a project downloaded from the same URL is reused

    Exceptions
    ----------
    - `ProjectError`, `ValueError`: the download fails
    """
    # pylint: disable=import-outside-toplevel
    if meta is None:
        from arras.editor.project import Workspace
        project = Workspace(root).download(url, reuse=True)
        print(f"arras: project {project.name} in {project.path} is from {url}")
        return project.name
    request = urllib.request.Request(base + "api/projects/download"
        + f"?token={urllib.parse.quote(meta['token'] or '')}",
        data=json.dumps({"url": url, "reuse": True}).encode(),
        headers={"X-Arras": "1", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=arras.urls.timeout() * 2) as res:
            name = json.load(res)["name"]
    except urllib.error.HTTPError as err:
        try:
            message = json.load(err).get("error") or str(err)
        except ValueError:
            message = str(err)
        raise ValueError(f"cannot download the project at '{url}': {message}") from err
    except OSError as err:
        raise ValueError(f"cannot download the project at '{url}': {err}") from err
    print(f"arras: project {name} in {meta['root']} is from {url}")
    return name

def is_archive_file(arg:str) -> bool:
    """Whether the project argument of `arras` names a project archive to
    unpack (16.38), rather than a project (16.29)

    Arguments
    ---------
    - `arg`: the argument (`PROJECT` or the value of `-P`)

    Returns
    -------
    - `bool`: `True` when `arg` is not an `http` or `https` URL, ends in
      `.zip`, and is an existing file or has a folder part (which project
      names cannot have)
    """
    if arras.urls.is_url(arg) or not arg.lower().endswith(".zip"):
        return False
    return os.path.isfile(arg) or os.path.basename(arg) != arg

def _multipart(file:str) -> tuple[bytes, str]:
    """Body and content type of a `multipart/form-data` request with the
    form field `file` holding the file at path `file`"""
    boundary = secrets.token_hex(16)
    name = os.path.basename(file)
    for char, code in (('"', "%22"), ("\r", "%0D"), ("\n", "%0A")): # as browsers do
        name = name.replace(char, code)
    with open(file, "rb") as fh:
        data = fh.read()
    head = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
        "Content-Type: application/zip\r\n\r\n").encode("utf-8", "replace")
    return head + data + f"\r\n--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"

def open_archive(file:str, root:str, base:str="", meta:dict|None=None) -> str: # pylint: disable=too-many-locals
    """Unpack the project archive `file` into a new project and return its
    name (16.38): through the running server at `base` when `meta` (its
    `running_server()`) is given, else into `root`

    The project is named for the file without `.zip`
    (`arras.editor.project.Workspace.unarchive()`, 16.33).

    Exceptions
    ----------
    - `ValueError`: `file` is not found, is not a zip archive, or is
      refused (unsafe or too large), or a project of that name exists
    """
    # pylint: disable=import-outside-toplevel
    from arras.editor.project import Workspace, ProjectError, safe_name
    if not os.path.isfile(file):
        raise ValueError(f"project archive '{file}' not found")
    if not zipfile.is_zipfile(file): # before it is sent to a server
        raise ValueError(f"'{file}' is not a zip archive")
    try:
        if meta is None:
            project = Workspace(root).unarchive(file)
            name, folder = project.name, os.path.dirname(project.path)
        else:
            body, content_type = _multipart(file)
            request = urllib.request.Request(base + "api/projects/upload"
                + f"?token={urllib.parse.quote(meta['token'] or '')}",
                data=body, headers={"X-Arras": "1", "Content-Type": content_type})
            with urllib.request.urlopen(request, timeout=arras.urls.timeout() * 2) as res:
                name, folder = json.load(res)["name"], meta["root"]
    except (ProjectError, OSError, zipfile.BadZipFile) as err:
        message = str(err)
        if isinstance(err, urllib.error.HTTPError):
            try:
                message = json.load(err).get("error") or message
            except ValueError:
                pass
        if "already exists" in message:
            name = safe_name(os.path.splitext(os.path.basename(file))[0])
            message += (f"; to open that project, use arras {name}; to unpack the archive as another "
                "project, rename the file")
        raise ValueError(f"cannot open the project archive '{file}': {message}") from err
    print(f"arras: project {name} in {folder} is from {file}")
    return name

def serve(root:str, host:str="127.0.0.1", port:int=DEFAULT_PORT, project:str|None=None, # pylint: disable=too-many-locals,too-many-statements,too-many-arguments,too-many-positional-arguments,too-many-branches
        browser:bool=True, remote:str|None=None, console:bool|None=None) -> int:
    """Open the Arras Energy page on the server at `host`:`port`, starting
    the server if none is running there

    Arguments
    ---------
    - `root`: projects folder (used only when a server is started)
    - `host`, `port`: server interface and port
    - `project`: project to open (must exist), or the URL of a project to
      download and open (`download_project()`), or a project archive to
      unpack and open (`open_archive()`)
    - `browser`: open the page in a web browser
    - `remote`: client address mask of `--remote`
      (`arras.editor.server.parse_mask()`; `"any"` or `""`: every address),
      or `None` without `--remote`; ignored when a running server is reused
    - `console`: take terminal commands (`arras.editor.console`, decision
      16.34); `None` (default): when standard input and output are
      terminals; `False` (`--no-input`): only Ctrl-C stops the server

    Returns
    -------
    - `int`: exit code (0 on success)

    Exceptions
    ----------
    - `ValueError`, `ProjectError`: unknown `project`, or one that cannot
      be downloaded or unpacked
    - `ValueError`: `remote` is not a valid mask, or `remote` is given with
      a loopback `host`
    - `OSError`: the port is in use by something other than an Arras Energy server
    """
    # pylint: disable=import-outside-toplevel
    from arras.editor.server import parse_mask
    local = host in LOOPBACK_HOSTS
    if remote is not None and local:
        raise ValueError(f"--remote accepts connections from other machines, which --host {host} does not; "
            "omit --host or give a non-loopback interface")
    allow_from = parse_mask(remote) # None: any address (16.30)
    base = _local_url(host, port)
    meta = running_server(host, port)
    if project and arras.urls.is_url(project):
        project = download_project(project, root, base, meta)
    elif project and is_archive_file(project): # 16.38
        project = open_archive(project, root, base, meta)
    page = f"#{urllib.parse.quote(project)}" if project else ""
    if meta:
        url = f"{base}?token={urllib.parse.quote(meta['token'])}{page}"
        if project:
            try:
                with urllib.request.urlopen(base+"api/projects/"+urllib.parse.quote(project)
                        +f"?token={urllib.parse.quote(meta['token'])}", timeout=5):
                    pass
            except OSError as err:
                raise ValueError(f"project '{project}' not found in {meta['root']}") from err
        if remote is not None:
            print("arras: --remote is ignored, since the server is already running")
        print(f"arras: using the Arras Energy server already running at {base}")
        print(f"    Projects... {meta['root']}")
        print(f"    URL........ {url}")
        if browser:
            webbrowser.open(url)
        return 0

    from werkzeug.serving import make_server
    from arras.editor.project import Workspace
    from arras.editor.server import create_app
    from arras.editor.servers import EditorServers
    if project:
        Workspace(root).get(project) # raises ProjectError if missing
    server = None
    from arras.editor.console import Commands, Console
    if console is None:
        console = sys.stdin is not None and sys.stdin.isatty() and sys.stdout.isatty()
    commands = Commands() if console else None
    servers = EditorServers("127.0.0.1" if local else host)
    token = session_token()
    url = f"{base}?token={token}{page}"
    app = create_app(root, allow_remote=not local, shutdown=lambda: server.shutdown(), servers=servers, token=token,
        allow_from=allow_from, commands=commands)
    server = make_server(host, port, app, threaded=True)
    tokens = _write_token(port, token, app.config["WORKSPACE"].root)
    print("")
    print("Arras Energy: create and edit models in your browser")
    print("")
    print(f"    Projects... {app.config['WORKSPACE'].root}")
    print(f"    URL........ {url}")
    if not local:
        print(f"    Remote..... {remote_url(host, port)}?token={token}{page}")
        print(f"    Clients.... {'any address' if allow_from is None else ', '.join(str(x) for x in allow_from)}"
            " (and this machine)")
        print("    Remote access uses plain HTTP: use it on trusted networks only")
    print("")
    if console:
        print("    Type help for the commands; Ctrl-C twice to stop server")
    else:
        print("    Ctrl-C to stop server")
    if browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        if console:
            run_console(server, Console(commands, url, root=app.config['WORKSPACE'].root))
        else:
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if commands:
            commands.close()
        servers.stop_all()
        server.server_close()
        if _read_token(port) == token:
            os.remove(tokens)
    print("")
    print("Arras Energy: thanks for using Arras Energy!")
    print("")
    return 0

def run_console(server, console) -> str:
    """Run `server` (a werkzeug server) in a thread and `console` (an
    `arras.editor.console.Console`) in this one, until a terminal command
    or Ctrl-C twice stops the server, or it stops on its own (the page's
    *Exit*); return how it stopped (`Console.run()`)"""
    stopped = threading.Event()
    def serve_forever():
        try:
            server.serve_forever()
        finally:
            stopped.set()
    thread = threading.Thread(target=serve_forever, name="arras-server", daemon=True)
    thread.start()
    how = console.run(stopped)
    if how == "interrupt":
        print("")
        console.stop_pages(timeout=1.0) # the pages say that the server stopped
    if not stopped.is_set():
        server.shutdown()
    thread.join(5)
    return how

def without_editor(modules:list[str]|None, available:dict[str, Editor]) -> str|None:
    """How to get an editor for modules whose installed distribution has none
    (shown in the page's module list)

    Arguments
    ---------
    - `modules`: the modules a model uses (`None`: every installed module,
      for a new model)
    - `available`: the installed editors (`editors()`)

    Returns
    -------
    - `str|None`: the distributions (name and version) that provide some
      of `modules` but no editor, and the `pip` command that upgrades them
      from their repositories (`arras.model.MODULE_REPOSITORY`), or `None`
      when there are none
    """
    # pylint: disable=import-outside-toplevel
    from arras.model import MODULE_ENTRY_POINTS, MODULE_REPOSITORY
    entries = importlib.metadata.entry_points(group=MODULE_ENTRY_POINTS)
    found = {}
    for entry in sorted(entries, key=lambda x: x.name):
        if entry.name in available or (modules is not None and entry.name not in modules):
            continue
        dist = getattr(entry, "dist", None)
        name = dist.name if dist else f"arras-{entry.name}"
        found.setdefault(name, (entry.name, dist.version if dist else None))
    if not found:
        return None
    repository = os.environ.get("ARRAS_MODULE_REPOSITORY", MODULE_REPOSITORY)
    listed = ", ".join(f"{name} {version} (module {module})" if version else f"{name} (module {module})"
        for name, (module, version) in found.items())
    command = " ".join(f'"{name} @ git+{repository.replace("{name}", module)}"'
        for name, (module, _) in found.items())
    return (f"the installed {listed} provide{'s' if len(found) == 1 else ''} no editor; "
        f"a newer version may: python -m pip install --upgrade --force-reinstall --no-deps {command}")

MODEL_FORMATS = ("glm", "json")
"""Extensions of the model files that `arras FILE` refuses (decision 16.1)"""

def is_model_file(arg:str) -> bool:
    """Whether the positional argument of `arras ARG` names a model file,
    which is refused (decision 16.1), rather than a project (16.29)

    Arguments
    ---------
    - `arg`: the positional argument

    Returns
    -------
    - `bool`: `True` when `arg` is not an `http` or `https` URL or a
      project archive (`is_archive_file()`) and is an existing file or a
      file name ending in `.glm` or `.json`
    """
    if arras.urls.is_url(arg) or is_archive_file(arg):
        return False
    return os.path.isfile(arg) or os.path.splitext(arg)[1][1:].lower() in MODEL_FORMATS

def main(argv:list[str]|None=None) -> int:
    """Command line entry point of `arras` without `--run` (and of `arras --edit`)

    `arras PROJECT` opens `PROJECT` as `arras -P PROJECT` does (decision
    16.29); a model file in its place is refused (`is_model_file()`, 16.1).

    Arguments
    ---------
    - `argv`: the arguments of `arras` other than `--edit` (default
      `sys.argv[1:]` without `--edit`)

    Returns
    -------
    - `int`: exit code (0 on success, 1 on error)
    """
    if argv is None:
        argv = [x for x in sys.argv[1:] if x != "--edit"]
    parser = argparse.ArgumentParser(prog="arras",
        description="Arras Energy projects and model editors in your browser (the default; --edit is optional)",
        epilog="To run a simulation instead: arras --run FILE|PROJECT [OPTIONS] (see "
            "https://arras-energy.github.io/arras/arras.html). See "
            "https://arras-energy.github.io/arras/arras/editor.html for full documentation.")
    parser.add_argument("name", nargs="?", metavar="PROJECT",
        help="project to open, the URL of a project to download and open, or a project ZIP file "
            "to unpack into the projects folder and open (same as -P)")
    parser.add_argument("-P", "--project",
        help="project to open, the URL of a project to download and open, or a project ZIP file to unpack and open")
    parser.add_argument("-r", "--root", default=DEFAULT_ROOT,
        help=f"projects folder (default {DEFAULT_ROOT}; set ARRAS_PROJECTS to change)")
    parser.add_argument("-p", "--port", type=int,
        help=f"server port (default {DEFAULT_PORT})")
    parser.add_argument("--host",
        help="interface to listen on (default 127.0.0.1, or 0.0.0.0 with --remote)")
    parser.add_argument("--remote", nargs="?", const="any", metavar="MASK",
        help="accept connections from other machines whose address is in MASK: comma-separated "
            "addresses or networks such as 192.168.1.0/24 (default: any address)")
    parser.add_argument("--docker", action="store_true",
        help="run the server in a Docker container made from the latest Arras Energy image")
    parser.add_argument("--image", help="image to run with --docker (default: ARRAS_IMAGE, else "
        "ghcr.io/arras-energy/arras:latest)")
    parser.add_argument("--no-pull", action="store_true", help="with --docker, do not pull the image first")
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser")
    parser.add_argument("--no-input", action="store_true",
        help="take no commands in the terminal: only Ctrl-C stops the server")
    parser.add_argument("--debug", action="store_true", help="debug messages and tracebacks")
    args = parser.parse_args(argv)
    logging.basicConfig()
    logging.getLogger().setLevel(logging.DEBUG if args.debug else logging.WARNING)
    logging.getLogger("werkzeug").setLevel(logging.INFO if args.debug else logging.WARNING)
    try:
        project = args.project
        if args.name:
            if is_model_file(args.name): # 16.1
                raise ValueError(f"arras does not open '{args.name}' on its own: to run it, use arras --run "
                    f"{args.name}; module editors open only in the Arras Energy page (arras), where the file "
                    "can be added to a project")
            if project and project != args.name: # 16.29
                raise ValueError(f"arras opens one project, not {args.name} and {project}")
            project = args.name
        if args.docker: # 16.31
            from arras.editor import container # pylint: disable=import-outside-toplevel
            if args.host:
                raise ValueError("--docker does not accept --host: the ports are published on 127.0.0.1, "
                    "or on every interface with --remote")
            return container.run(args.root, args.port or DEFAULT_PORT, project, not args.no_browser, args.remote,
                args.image, not args.no_pull, args.debug)
        if args.image or args.no_pull:
            raise ValueError("--image and --no-pull need --docker")
        host = args.host or ("0.0.0.0" if args.remote is not None else "127.0.0.1")
        return serve(args.root, host, args.port or DEFAULT_PORT, project, not args.no_browser, args.remote,
            **({"console": False} if args.no_input else {}))
    except Exception as err: # pylint: disable=broad-exception-caught
        if args.debug:
            raise
        print(f"ERROR [arras]: {err}", file=sys.stderr)
        return 1
