# pylint: disable=line-too-long
# (the markdown table in the docstring is kept one row per line)
"""Terminal commands of the Arras Energy page server (decision 16.34)

While `arras` runs the page server in a terminal, the terminal accepts
these commands (`Console`):

| Command | Action |
|---|---|
| `open` | open the page in a browser window or tab again |
| `close` | close the open pages (asks first when a module editor has unsaved changes); the server keeps running |
| `save` | every open page saves its project (its module editors save their models) |
| `save NAME` | the open page saves its project, then saves it as the new project `NAME`, which it opens |
| `quit` | stop the server (asks first when a module editor has unsaved changes) |
| `quit --force` | stop the server without saving |
| `quit --save` | save every open project, then stop the server (not when a save fails) |
| `shell` | open an interactive shell in the server's environment, in the projects folder; exiting it returns to the commands |
| `shell ARGS ...` | run the rest of the line as a shell command line in the server's environment, in the projects folder |
| `help` | list the commands |

While `shell` runs, the commands do not read the standard input, so the
shell gets every line typed, and Ctrl-C goes to the shell or its command
only (decision 16.36). The shell is `$SHELL` (else `/bin/sh`), or
`%COMSPEC%` on Windows, given the server's environment variables. Where the
standard input cannot be shared with the shell (Windows), the interactive
`shell` is refused and `shell ARGS ...` runs with no standard input.

Ctrl-C once prints a reminder; Ctrl-C a second time stops the server
without saving, as a single Ctrl-C does without terminal commands. Typing
a command between the two starts the count again.

The server reaches the pages through `Commands`: each page polls
`GET /api/commands` (a long poll, `arras.editor.server`), runs the
commands it gets, and answers each with `POST /api/commands/reply`.

Terminal commands are on when the server's standard input and output are
terminals, and off with `arras --no-input` (only Ctrl-C stops the server)
or when the standard input ends.
"""

import os
import queue
import re
import shlex
import signal
import subprocess
import sys
import threading
import time
import webbrowser

POLL_TIMEOUT = 20.0
"""Seconds that `GET /api/commands` waits for a command before it answers
with none"""

PAGE_TIMEOUT = 30.0
"""Seconds after its last poll that a page still counts as open"""

STATE_TIMEOUT = 5.0
"""Seconds that the terminal waits for the pages to report their state or
close"""

SAVE_TIMEOUT = 300.0
"""Seconds that the terminal waits for the pages to save (the page's own
save limit)"""

HELP = """Commands:
    open               open the page in a browser
    close              close the open pages (the server keeps running)
    save [NAME]        save the open project, or save it as project NAME
    quit [--force|--save]
                       stop the server: --force without saving, --save after saving
    shell [ARGS ...]   open a shell in the server's environment, or run ARGS in it
    help               show this list
Ctrl-C twice stops the server without saving."""

class Commands:
    """Commands that the server sends to its open pages, and their replies

    A page is identified by a client id that it makes when it loads. It
    counts as open while it polls (`pages()`). Commands are numbered from 1;
    a page gets the commands numbered after the last one it saw.
    """

    def __init__(self, page_timeout:float=PAGE_TIMEOUT):
        self._cond = threading.Condition()
        self._items = [] # (id, type, data, clients or None)
        self._seq = 0
        self._seen = {} # client -> time of its last poll
        self._replies = {} # id -> {client: reply}
        self._closed = False
        self.page_timeout = page_timeout

    def post(self, kind:str, data:dict|None=None, clients:list[str]|None=None) -> int:
        """Send command `kind` with `data` to the pages `clients` (default
        every page) and return its id"""
        with self._cond:
            self._seq += 1
            self._items.append((self._seq, kind, dict(data or {}), set(clients) if clients is not None else None))
            self._items = self._items[-100:]
            self._replies[self._seq] = {}
            self._cond.notify_all()
            return self._seq

    def poll(self, client:str, after:int|None=None, timeout:float=POLL_TIMEOUT) -> dict:
        """Commands for page `client` numbered after `after`, waiting up to
        `timeout` seconds for one

        Returns
        -------
        - `dict`: `commands` (a list of `{"id", "type", ...data}`) and
          `last` (the number to give as `after` next); without `after`, no
          commands and the current number, at once
        """
        deadline = time.monotonic() + timeout
        with self._cond:
            self._seen[client] = time.monotonic()
            if after is None:
                return {"commands": [], "last": self._seq}
            while True:
                found = [{"id": i, "type": kind, **data} for i, kind, data, clients in self._items
                    if i > after and (clients is None or client in clients)]
                left = deadline - time.monotonic()
                if found or self._closed or left <= 0:
                    self._seen[client] = time.monotonic()
                    return {"commands": found, "last": self._seq}
                self._cond.wait(left)

    def reply(self, client:str, command:int, result:dict) -> None:
        """Record the reply of page `client` to command `command`"""
        with self._cond:
            if command in self._replies:
                self._replies[command][client] = dict(result or {})
                self._cond.notify_all()

    def forget(self, client:str) -> None:
        """Stop counting page `client` as open (it closed)"""
        with self._cond:
            self._seen.pop(client, None)

    def pages(self) -> list[str]:
        """Client ids of the open pages (polled within `page_timeout`)"""
        now = time.monotonic()
        with self._cond:
            return sorted(c for c, t in self._seen.items() if now - t <= self.page_timeout)

    def wait(self, command:int, clients:list[str], timeout:float) -> dict[str, dict]:
        """Wait up to `timeout` seconds for `clients` to reply to `command`
        and return the replies received, by client"""
        deadline = time.monotonic() + timeout
        with self._cond:
            while True:
                got = self._replies.get(command, {})
                left = deadline - time.monotonic()
                if all(c in got for c in clients) or self._closed or left <= 0:
                    return dict(got)
                self._cond.wait(left)

    def close(self) -> None:
        """Answer every waiting poll (the server stops)"""
        with self._cond:
            self._closed = True
            self._cond.notify_all()

class Console:
    """The terminal side of the commands: reads lines and runs them

    Arguments
    ---------
    - `commands`: the `Commands` of the server
    - `url`: the page URL, with the session token, that `open` opens
    - `read`: function returning the next line typed (without its end),
      `None` at the end of the input, or raising `queue.Empty` when no
      line came within its `timeout` argument (default: lines of standard
      input, read by a thread)
    - `write`: function that prints a line (default `print`)
    - `browser`: function that opens a URL (default `webbrowser.open`)
    - `root`: folder in which `shell` starts (default: the current folder)

    A `read` function with a true attribute `shared` reads the standard
    input only while it is called, so `shell` can give the standard input
    to the shell it starts (`stdin_reader()` on POSIX systems).
    """

    PROMPT = "arras> "

    def __init__(self, commands:Commands, url:str, read=None, write=print, browser=webbrowser.open, # pylint: disable=too-many-arguments,too-many-positional-arguments
            root:str|None=None):
        self.commands = commands
        self.root = root
        self.url = url
        self.read = read or stdin_reader()
        self.write = write
        self.browser = browser
        self.interrupted = False

    def prompt(self) -> None:
        """Show the prompt"""
        self.write(self.PROMPT, end="", flush=True)

    def run(self, stopped:threading.Event) -> str:
        """Run commands until one stops the server, Ctrl-C is pressed twice,
        or `stopped` is set (the server stopped on its own)

        Returns
        -------
        - `str`: `"quit"` (a command stopped the server), `"interrupt"`
          (Ctrl-C twice), or `"stopped"`
        """
        reading = True
        self.prompt()
        while not stopped.is_set():
            try:
                if not reading:
                    stopped.wait(0.2)
                    continue
                try:
                    line = self.read(0.2)
                except queue.Empty:
                    continue
                if line is None: # end of input: Ctrl-C only, as with --no-input
                    reading = False
                    self.write("")
                    continue
                self.interrupted = False
                if self.execute(line):
                    return "quit"
                self.prompt()
            except KeyboardInterrupt:
                if self.interrupted or not reading:
                    return "interrupt"
                self.interrupted = True
                self.write("")
                self.write("Ctrl-C again stops the server without saving; type quit to stop it, or help")
                self.prompt()
        return "stopped"

    def ask(self, question:str) -> bool:
        """Ask a yes or no question in the terminal (default no)"""
        self.write(f"{question} [y/N] ", end="", flush=True)
        while True:
            try:
                line = self.read(0.2)
            except queue.Empty:
                continue
            return line is not None and line.strip().lower() in ("y", "yes")

    def execute(self, line:str) -> bool: # pylint: disable=too-many-return-statements
        """Run the command `line`; return `True` when the server must stop"""
        found = re.match(r"\s*(\S+)(?:\s+(.*?))?\s*$", line)
        if found and found.group(1).lower() == "shell":
            self.shell(found.group(2) or None)
            return False
        try:
            words = shlex.split(line)
        except ValueError as err:
            self.write(f"arras: {err}")
            return False
        if not words:
            return False
        name, args = words[0].lower(), words[1:]
        if name in ("help", "?"):
            self.write(HELP)
        elif name == "open" and not args:
            if not self.browser(self.url):
                self.write(f"arras: no browser could be opened; open {self.url}")
        elif name == "close" and not args:
            self.close()
        elif name == "save" and len(args) <= 1:
            self.save(args[0] if args else None)
        elif name in ("quit", "exit") and set(args) <= {"--force", "--save"}:
            return self.quit("--force" in args, "--save" in args)
        else:
            self.write(f"arras: unknown command '{line.strip()}' (type help for the commands)")
        return False

    def shell(self, command:str|None=None) -> int|None:
        """Open an interactive shell, or run the shell command line
        `command`, in the server's environment and the folder `root`; return
        its exit status (`None` when it did not start)"""
        shared = bool(getattr(self.read, "shared", False))
        if command is None and not shared:
            self.write("arras: the interactive shell needs a terminal input that it can share; "
                "use shell ARGS ... to run a command")
            return None
        program = shell_command(command)
        if command is None:
            self.write(f"arras: starting {program[0]}; exit the shell to return to the arras> prompt")
        restore = None
        if threading.current_thread() is threading.main_thread() and signal.getsignal(signal.SIGINT) is not None:
            # Ctrl-C goes to the shell only: a Python handler (not SIG_IGN,
            # which the shell would inherit) is reset to the default in the
            # shell's process when it starts
            restore = signal.signal(signal.SIGINT, lambda *_: None)
        try:
            done = subprocess.run(program, cwd=self.root, env=dict(os.environ), check=False,
                stdin=None if shared else subprocess.DEVNULL)
        except OSError as err:
            self.write(f"arras: cannot run {program[0]}: {err}")
            return None
        finally:
            if restore is not None:
                signal.signal(signal.SIGINT, restore)
        if done.returncode:
            self.write(f"arras: {'shell' if command is None else 'command'} exited with status {done.returncode}")
        return done.returncode

    def state(self, pages:list[str]) -> list[str]:
        """The module editors with unsaved changes in `pages`"""
        if not pages:
            return []
        replies = self.commands.wait(self.commands.post("state", clients=pages), pages, STATE_TIMEOUT)
        return [x for reply in replies.values() for x in reply.get("dirty", [])]

    def close(self) -> None:
        """Close the open pages"""
        pages = self.commands.pages()
        if not pages:
            self.write("arras: no page is open")
            return
        dirty = self.state(pages)
        if dirty and not self.ask(f"{', '.join(dirty)} {'have' if len(dirty) > 1 else 'has'} unsaved changes. "
                "Close without saving?"):
            return
        replies = self.commands.wait(self.commands.post("close", clients=pages), pages, STATE_TIMEOUT)
        for client in replies:
            self.commands.forget(client)
        self.write(f"arras: closed {len(replies)} page{'s' if len(replies) != 1 else ''}; type open to open one again")

    def save(self, name:str|None=None) -> bool:
        """Have the open pages save their projects (as project `name` when
        given); return `True` when every page saved"""
        pages = self.commands.pages()
        if not pages:
            self.write("arras: no page is open, so nothing is unsaved (type open to open one)")
            return True
        if name and len(pages) > 1:
            self.write(f"arras: {len(pages)} pages are open; save {name} needs one (type close, then open)")
            return False
        command = self.commands.post("save", {"name": name} if name else None, clients=pages)
        try:
            replies = self.commands.wait(command, pages, SAVE_TIMEOUT)
        except KeyboardInterrupt:
            self.write("")
            self.write("arras: stopped waiting for the pages to save")
            return False
        ok = len(replies) == len(pages)
        for reply in replies.values():
            if not reply.get("ok"):
                ok = False
                self.write(f"arras: not saved: {reply.get('error') or 'unknown error'}")
            elif reply.get("copy"):
                self.write(f"arras: saved project {reply['project']} as {reply['copy']}")
            elif reply.get("project"):
                self.write(f"arras: saved project {reply['project']}")
            else:
                self.write("arras: a page has no project open, so it saved nothing")
        if len(replies) < len(pages):
            self.write(f"arras: {len(pages) - len(replies)} page(s) did not answer")
        return ok

    def quit(self, force:bool=False, save:bool=False) -> bool:
        """Stop the server: return `True` when it must stop"""
        if force and save:
            self.write("arras: quit takes --force or --save, not both")
            return False
        pages = self.commands.pages()
        if save and not self.save():
            self.write("arras: not stopped, since a project was not saved (quit --force stops anyway)")
            return False
        if not force and not save:
            dirty = self.state(pages)
            if dirty and not self.ask(f"{', '.join(dirty)} {'have' if len(dirty) > 1 else 'has'} unsaved changes. "
                    "Quit without saving?"):
                return False
        self.stop_pages(pages)
        return True

    def stop_pages(self, pages:list[str]|None=None, timeout:float=2.0) -> None:
        """Tell the open pages that the server stops"""
        pages = self.commands.pages() if pages is None else pages
        if pages:
            self.commands.wait(self.commands.post("exit", clients=pages), pages, timeout)

def shell_command(command:str|None=None) -> list[str]:
    """The program and arguments that open the user's shell, or run the
    shell command line `command` in it"""
    if os.name == "nt":
        shell = os.environ.get("COMSPEC") or "cmd.exe"
        return [shell] if command is None else [shell, "/c", command]
    shell = os.environ.get("SHELL") or "/bin/sh"
    return [shell] if command is None else [shell, "-c", command]

def stdin_reader():
    """A `read(timeout)` function over the lines of standard input

    On POSIX systems the function reads the standard input only while it is
    called (`select()` and `os.read()` with its own line buffer), so a
    program started between calls can read it (`shared` is true). Elsewhere
    a daemon thread reads the lines (a blocked `input()` cannot be stopped),
    and `shared` is false.
    """
    if os.name != "nt":
        try:
            fd = sys.stdin.fileno()
        except (AttributeError, OSError, ValueError):
            fd = None
        if fd is not None:
            return fd_reader(fd)
    lines = queue.Queue()
    def reader():
        while True:
            line = sys.stdin.readline()
            if not line:
                lines.put(None)
                return
            lines.put(line.rstrip("\r\n"))
    threading.Thread(target=reader, name="arras-console", daemon=True).start()
    def read(timeout):
        return lines.get(timeout=timeout)
    read.shared = False
    return read

def fd_reader(fd:int):
    """A `read(timeout)` function over the lines of file descriptor `fd`
    that reads it only while it is called (POSIX `select()`)"""
    import select # pylint: disable=import-outside-toplevel
    buffer = bytearray()
    ended = False
    def read(timeout):
        nonlocal ended
        deadline = time.monotonic() + timeout
        while True:
            end = buffer.find(b"\n")
            if end >= 0:
                line = bytes(buffer[:end])
                del buffer[:end+1]
                return line.decode(errors="replace").rstrip("\r")
            if ended:
                if buffer:
                    line = bytes(buffer)
                    buffer.clear()
                    return line.decode(errors="replace").rstrip("\r")
                return None
            left = deadline - time.monotonic()
            ready, _, _ = select.select([fd], [], [], max(left, 0))
            if not ready:
                raise queue.Empty
            data = os.read(fd, 4096)
            if data:
                buffer.extend(data)
            else:
                ended = True
    read.shared = True
    return read
