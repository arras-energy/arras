# pylint: disable=line-too-long
"""Arras Energy page server in a Docker container (`arras --docker`)

`arras --docker [PROJECT] [OPTIONS]` runs the Arras Energy page server in a
container made from the Arras Energy image (`IMAGE`, the latest image built
from `main` by `.github/workflows/docker.yaml`) instead of in the local
Python, then opens the page in a browser (decision 16.31). Only Docker is
needed on the host: `arras`, its dependencies, `git`, and the module
distributions are in the image.

`run()` does, in order:

  1. checks that the `docker` command is on the `PATH`;
  2. pulls the image (`docker pull`), unless `pull` is false, so the
     latest image is used;
  3. creates the projects folder on the host if it is missing, and
     unpacks a project archive (`arras --docker FILE.zip`) into it, since
     the container cannot read the file (decision 16.38);
  4. runs the container in the foreground (`docker_command()`), with:
     - the host projects folder mounted on `CONTAINER_ROOT`;
     - the host user's numeric user and group IDs (Linux and macOS), so
       the files of the projects stay owned by the user;
     - the page port and `EDITOR_PORT_COUNT` module editor ports after it
       published on `127.0.0.1` (every interface with `remote`), with the
       same number on both sides, since the page gives the browser the
       editors' URLs with the container's port numbers;
     - the session token, made on the host, passed in the environment
       variable `ARRAS_TOKEN` (`docker run -e ARRAS_TOKEN` copies it from
       the environment of the `docker` command, so it is not on any command
       line), and `ARRAS_EDITOR_PORTS` (`arras.editor.servers.editor_ports()`);
     - `--rm` (the container is removed when it stops) and `--init` (a
       small init process that stops the editor processes with the server);
  5. waits until the page server answers `GET /api/meta` with the token
     (`wait_for_server()`), prints the page URL, and opens it in a browser
     unless `browser` is false;
  6. waits for the container to stop: Ctrl-C stops the server (Docker sends
     the signal on to it), which stops the container.

Examples
--------

    arras --docker
    arras --docker ieee13
    arras --docker --root ~/studies -p 8080 --no-browser
    arras --docker --image ghcr.io/arras-energy/arras:26.12.0 --no-pull

Caveats
-------

  - `--docker --remote` publishes the ports on every interface of the host,
    and the container's server accepts every client address: a `MASK` is
    refused, because Docker's port forwarding can replace the client
    address with the address of the container network's gateway.

  - The image installs the module distributions named by its build
    argument `ARRAS_MODULES` (`pypower` by default); other modules are
    installed in the container when a model loads them
    (`arras.model.install_module()`), which needs the network, and are lost
    when the container stops.

  - A project at a URL (`arras --docker URL`) is downloaded by the server in
    the container before it starts; the page then opens without a project,
    and the downloaded project is in the *Open* list.

  - Nothing checks for an Arras Energy server already running on the port:
    `docker run` fails when the port is in use.
"""

import os
import sys
import json
import time
import shutil
import socket
import secrets
import threading
import subprocess
import webbrowser
import urllib.parse
import urllib.request

IMAGE = os.environ.get("ARRAS_IMAGE", "ghcr.io/arras-energy/arras:latest")
"""Image that `arras --docker` runs (`ARRAS_IMAGE` environment variable, else
the latest image built from `main`)"""

CONTAINER_ROOT = "/home/arras/arras-projects"
"""Projects folder in the container, on which the host projects folder is mounted"""

EDITOR_PORT_COUNT = 20
"""Number of ports after the page port that module editor servers may use"""

STARTUP_TIMEOUT = 120.0
"""Seconds to wait for the page server in the container to answer"""

class ContainerError(Exception):
    """`arras --docker` cannot run the container"""

def docker_command(root:str, port:int, image:str=IMAGE, project:str|None=None, # pylint: disable=too-many-arguments,too-many-positional-arguments
        remote:bool=False, debug:bool=False, user:str|None=None, name:str|None=None) -> list[str]:
    """The `docker run` command of `arras --docker`

    Arguments
    ---------
    - `root`: absolute path of the host projects folder
    - `port`: page port, on the host and in the container
    - `image`: image to run
    - `project`: project, or URL of a project, to open
    - `remote`: publish the ports on every interface instead of `127.0.0.1`
    - `debug`: run the server with `--debug`
    - `user`: `UID:GID` to run the container as (default: the image's user)
    - `name`: container name (default `arras-PORT`)

    Returns
    -------
    - `list[str]`: the command

    Examples
    --------

        >>> print(" ".join(docker_command("/home/me/arras-projects", 8070, user="1000:1000")))
        docker run --rm --init --name arras-8070 -e ARRAS_TOKEN -e ARRAS_EDITOR_PORTS=8071-8090 -v /home/me/arras-projects:/home/arras/arras-projects -p 127.0.0.1:8070:8070 -p 127.0.0.1:8071-8090:8071-8090 --user 1000:1000 ghcr.io/arras-energy/arras:latest --host 0.0.0.0 --remote --no-browser --port 8070 --root /home/arras/arras-projects
    """
    editors = f"{port+1}-{port+EDITOR_PORT_COUNT}"
    bind = "" if remote else "127.0.0.1:"
    cmd = ["docker", "run", "--rm", "--init", "--name", name or f"arras-{port}",
        "-e", "ARRAS_TOKEN", # the value is in the environment of the docker command
        "-e", f"ARRAS_EDITOR_PORTS={editors}",
        "-v", f"{root}:{CONTAINER_ROOT}",
        "-p", f"{bind}{port}:{port}", "-p", f"{bind}{editors}:{editors}"]
    if user:
        cmd += ["--user", user]
    cmd += [image, "--host", "0.0.0.0", "--remote", "--no-browser", "--port", str(port), "--root", CONTAINER_ROOT]
    if debug:
        cmd.append("--debug")
    if project:
        cmd += ["--project", project]
    return cmd

def host_user() -> str|None:
    """`UID:GID` of the user running `arras` (Linux and macOS), or `None`
    (Windows, or the root user, for whom the image's user is kept)"""
    if not hasattr(os, "getuid") or os.getuid() == 0:
        return None
    return f"{os.getuid()}:{os.getgid()}"

def port_free(port:int) -> bool:
    """Whether TCP `port` is free on `127.0.0.1` now"""
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True

def wait_for_server(port:int, token:str, proc:subprocess.Popen|None=None, timeout:float=STARTUP_TIMEOUT) -> bool:
    """Wait until the Arras Energy server on `localhost`:`port` answers
    `GET /api/meta` with `token`

    Returns
    -------
    - `bool`: `True` when it answers, `False` when `proc` (the `docker run`
      process) exits first or `timeout` seconds pass
    """
    url = f"http://localhost:{port}/api/meta?token={urllib.parse.quote(token)}"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc is not None and proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(url, timeout=1) as res:
                if json.load(res).get("application") == "arras":
                    return True
        except (OSError, ValueError, AttributeError):
            pass
        time.sleep(0.5)
    return False

def run(root:str, port:int, project:str|None=None, browser:bool=True, remote:str|None=None, # pylint: disable=too-many-locals,too-many-arguments,too-many-positional-arguments
        image:str|None=None, pull:bool=True, debug:bool=False) -> int:
    """Run the Arras Energy page server in a container and open the page
    (`arras --docker`; see the module documentation for the steps)

    Arguments
    ---------
    - `root`: host projects folder (created when missing)
    - `port`: page port; the `EDITOR_PORT_COUNT` ports after it are
      published for module editor servers
    - `project`: project, URL of a project, or project archive (a `.zip`
      file on the host), to open
    - `browser`: open the page in a web browser
    - `remote`: `--remote` value: `None` (local browsers only) or `"any"`
      (publish on every interface); a mask is refused
    - `image`: image to run (default `IMAGE`)
    - `pull`: pull the image first
    - `debug`: run the server with `--debug`

    Returns
    -------
    - `int`: exit code of `docker run` (0 when the server stopped normally)

    Exceptions
    ----------
    - `ContainerError`: `docker` is not found, `remote` is a mask, the
      ports are out of range or the page port is in use, or the image
      cannot be pulled
    - `ValueError`: the project archive cannot be unpacked
    """
    from arras.editor.cli import is_archive_file, open_archive # pylint: disable=import-outside-toplevel,cyclic-import
    if remote not in (None, "", "any"):
        raise ContainerError(f"--docker does not accept a --remote mask ('{remote}'): Docker's port forwarding can hide the "
            "client address; use --docker --remote to accept any address, or run arras without --docker")
    if not 1 <= port <= 65535 - EDITOR_PORT_COUNT:
        raise ContainerError(f"--docker needs port {port} and the {EDITOR_PORT_COUNT} ports after it; choose a port up to {65535-EDITOR_PORT_COUNT}")
    docker = shutil.which("docker")
    if docker is None:
        raise ContainerError("--docker needs Docker: the docker command is not on the PATH (see https://docs.docker.com/get-docker/)")
    if not port_free(port):
        raise ContainerError(f"port {port} is in use; stop the server there or choose another port (-p)")
    image = image or IMAGE
    if pull:
        print(f"arras: pulling {image}")
        if subprocess.run([docker, "pull", image], check=False).returncode != 0:
            raise ContainerError(f"cannot pull {image}; use --no-pull to run the image already on this machine")
    root = os.path.abspath(os.path.expanduser(root))
    os.makedirs(root, exist_ok=True)
    if project and is_archive_file(project): # 16.38
        project = open_archive(project, root)
    token = secrets.token_urlsafe(16)
    cmd = docker_command(root, port, image=image, project=project, remote=remote is not None, debug=debug, user=host_user())
    cmd[0] = docker
    page = f"#{urllib.parse.quote(project)}" if project and not project.startswith(("http://", "https://")) else ""
    url = f"http://localhost:{port}/?token={token}{page}"
    with subprocess.Popen(cmd, env=os.environ | {"ARRAS_TOKEN": token}) as proc:
        def _open():
            if not wait_for_server(port, token, proc):
                if proc.poll() is None:
                    print(f"arras: the server in the container did not answer in {STARTUP_TIMEOUT:.0f} seconds", file=sys.stderr)
                return
            print("")
            print(f"Arras Energy in a container ({image})")
            print("")
            print(f"    Projects... {root}")
            print(f"    URL........ {url}")
            print("")
            print("    Ctrl-C to stop server")
            if browser:
                webbrowser.open(url)
        threading.Thread(target=_open, daemon=True).start()
        try:
            return proc.wait()
        except KeyboardInterrupt: # docker run sends the signal on to the container
            try:
                return proc.wait(30)
            except (KeyboardInterrupt, subprocess.TimeoutExpired):
                subprocess.run([docker, "stop", f"arras-{port}"], check=False, capture_output=True)
                return proc.wait()
