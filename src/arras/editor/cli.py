# pylint: disable=line-too-long
"""Command line of the Arras Energy model editor (`arras --edit`)

See `arras.editor` for the syntax. `arras.main.main()` calls `main()` with
the arguments that follow `--edit`.

Examples
--------

    arras --edit
    arras --edit -P ieee13
    arras --edit --root ~/studies -p 8070 --no-browser

`arras --edit` prints the page URL and opens it in a browser; if an Arras
Energy server is already running on the port, it opens the page there
instead of starting another server. Module editors open only in the page
(decision 16.1): `arras --edit FILE` is refused with a message saying so.
"""

import os
import sys
import json
import argparse
import logging
import threading
import webbrowser
import urllib.parse
import urllib.request
import importlib.metadata

from arras.editor import Editor

_logger = logging.getLogger(__file__)

DEFAULT_ROOT = os.environ.get("ARRAS_PROJECTS", "~/arras-projects")
"""Default projects folder (`ARRAS_PROJECTS` environment variable, else `~/arras-projects`)"""

DEFAULT_PORT = 8070
"""Default port of the Arras Energy page server"""

def _local_url(host:str, port:int) -> str:
    return f"http://{'localhost' if host in ('127.0.0.1', '0.0.0.0') else host}:{port}/"

def running_server(host:str, port:int) -> dict|None:
    """Return `GET /api/meta` of an Arras Energy server on `host`:`port`, or
    `None` if nothing answers there as one"""
    url = _local_url(host, port) + "api/meta"
    try:
        with urllib.request.urlopen(url, timeout=1) as res:
            meta = json.load(res)
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) and meta.get("application") == "arras" and "root" in meta else None

def serve(root:str, host:str="127.0.0.1", port:int=DEFAULT_PORT, project:str|None=None,
        browser:bool=True) -> int:
    """Open the Arras Energy page on the server at `host`:`port`, starting
    the server if none is running there

    Arguments
    ---------
    - `root`: projects folder (used only when a server is started)
    - `host`, `port`: server interface and port
    - `project`: project to open (must exist)
    - `browser`: open the page in a web browser

    Returns
    -------
    - `int`: exit code (0 on success)

    Exceptions
    ----------
    - `ValueError`, `ProjectError`: unknown `project`
    - `OSError`: the port is in use by something other than an Arras Energy server
    """
    # pylint: disable=import-outside-toplevel
    base = _local_url(host, port)
    page = f"#{urllib.parse.quote(project)}" if project else ""
    meta = running_server(host, port)
    if meta:
        if project:
            try:
                with urllib.request.urlopen(base+"api/projects/"+urllib.parse.quote(project), timeout=5):
                    pass
            except OSError as err:
                raise ValueError(f"project '{project}' not found in {meta['root']}") from err
        print(f"arras: using the Arras Energy server already running at {base}")
        print(f"    Projects... {meta['root']}")
        print(f"    URL........ {base+page}")
        if browser:
            webbrowser.open(base+page)
        return 0

    from werkzeug.serving import make_server
    from arras.editor.project import Workspace
    from arras.editor.server import create_app
    from arras.editor.servers import EditorServers
    if project:
        Workspace(root).get(project) # raises ProjectError if missing
    server = None
    local = host in ("127.0.0.1", "localhost", "::1")
    servers = EditorServers("127.0.0.1" if local else host)
    app = create_app(root, allow_remote=not local, shutdown=lambda: server.shutdown(), servers=servers)
    server = make_server(host, port, app, threaded=True)
    print("")
    print("Arras Energy: create and edit models in your browser")
    print("")
    print(f"    Projects... {app.config['WORKSPACE'].root}")
    print(f"    URL........ {base+page}")
    print("")
    print("    Ctrl-C to stop server")
    if browser:
        threading.Timer(1.0, lambda: webbrowser.open(base+page)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servers.stop_all()
        server.server_close()
    print("")
    print("Arras Energy: thanks for using Arras Energy!")
    print("")
    return 0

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

def main(argv:list[str]|None=None) -> int:
    """Command line entry point of `arras --edit`

    Arguments
    ---------
    - `argv`: the arguments that follow `--edit` (default `sys.argv[1:]`
      without `--edit`)

    Returns
    -------
    - `int`: exit code (0 on success, 1 on error)
    """
    if argv is None:
        argv = [x for x in sys.argv[1:] if x != "--edit"]
    parser = argparse.ArgumentParser(prog="arras --edit",
        description="Arras Energy projects and model editors in your browser",
        epilog="See https://arras-energy.github.io/arras/arras/editor.html for full documentation.")
    parser.add_argument("file", nargs="?", help=argparse.SUPPRESS) # removed (16.1): refused with a message
    parser.add_argument("-P", "--project", help="project to open")
    parser.add_argument("-r", "--root", default=DEFAULT_ROOT,
        help=f"projects folder (default {DEFAULT_ROOT}; set ARRAS_PROJECTS to change)")
    parser.add_argument("-p", "--port", type=int,
        help=f"server port (default {DEFAULT_PORT})")
    parser.add_argument("--host", default="127.0.0.1", help="interface to listen on (default 127.0.0.1)")
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser")
    parser.add_argument("--debug", action="store_true", help="debug messages and tracebacks")
    args = parser.parse_args(argv)
    logging.basicConfig()
    logging.getLogger().setLevel(logging.DEBUG if args.debug else logging.WARNING)
    logging.getLogger("werkzeug").setLevel(logging.INFO if args.debug else logging.WARNING)
    try:
        if args.file:
            raise ValueError(f"arras --edit does not open '{args.file}' on its own: module editors open only "
                "in the Arras Energy page; run arras --edit and add the file to a project")
        return serve(args.root, args.host, args.port or DEFAULT_PORT, args.project, not args.no_browser)
    except Exception as err: # pylint: disable=broad-exception-caught
        if args.debug:
            raise
        print(f"ERROR [arras --edit]: {err}", file=sys.stderr)
        return 1
