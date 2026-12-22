# ============================================================================
# native
# ============================================================================

# The native messaging host (`native-host`): the browser starts it for the
# companion add-on and it lives as long as the browser, blocked in select()
# on stdin and its socket (no timer). Frames on stdin and stdout: a 4-byte
# length in native byte order, then UTF-8 JSON. stdout carries frames only;
# diagnostics go to stderr (the browser console) and never name a site or a
# title.
#
# $XDG_RUNTIME_DIR/<RUNTIME_DIR_NAME>/ (mode 700) holds, per browser process
# (its pid, the host's parent):
#   host-<pid>.sock    the host listens there: a sync (live_push) connects,
#                      sends one line {"excluded": [domain...], "darken":
#                      bool} and reads back {"acked": seq} once the add-on
#                      has applied it
#   active-<pid>.json  {"version": 1, "browser_pid", "host", "title_hash",
#                      "ts"}: the site of the browser's focused
#                      tab (read by active-site); {"version": 1,
#                      "browser_pid", "outdated": true, "ts"} when the add-on
#                      speaks another protocol (it was updated and only a
#                      restart loads the new one)
#   ack-<pid>.json     {"seq", "ts"}: the last list the add-on applied
# A host removes its own files when the browser closes (EOF on stdin), and
# exits quietly when the folder disappears (uninstall).
#
# The add-on gets {"type": "excluded", "seq", "domains", "darken", "themes"}: the
# excluded sites and the darken flag of the last sync (live_darken():
# darkPages, only when the style file holds the darkening colours; false
# before any sync). darken is the one switch of the darkening: the colour
# variables of the style file (--browserglass-darken-*) only give the
# colours, since a page can set them itself. A socket line without a
# boolean darken (an older sync) means false. Adding the key keeps
# NM_PROTO: an add-on that does not know it ignores it, and one that does
# reads its absence as false. "themes" (themes_load(): the generic rule and
# the per-site recipes of data/themes.json, {} without the file) was added
# the same way: an add-on that does not know it ignores it.

NM_PROTO = 1
NM_MAX_MESSAGE = 1024 * 1024   # larger incoming frame: the host exits
LIVE_LINE_MAX = 256 * 1024     # a socket request, {"excluded": [...], "darken": b} + "\n"
LIVE_CLIENT_TIMEOUT = 1.0      # seconds to read a socket request
LIVE_ACK_TIMEOUT = 1.0         # seconds to wait for the add-on's "applied"
LIVE_CONNECT_TIMEOUT = 0.3     # seconds for live_push to reach one host
_RUNTIME_NAMES = {"host": "host-%d.sock", "active": "active-%d.json", "ack": "ack-%d.json"}
_HOST_SOCKET = re.compile(r"host-([0-9]{1,10})\.sock")
_TITLE_HASH = re.compile(r"[0-9a-f]{16}")


class NmError(ValueError):
    """A native messaging frame the host cannot go on after (too large, or
    cut short)."""


class _RuntimeGone(Exception):
    """The runtime folder, or the host's socket in it, is gone."""


def runtime_dir(env=None):
    """$XDG_RUNTIME_DIR/<RUNTIME_DIR_NAME>, else /run/user/<uid>/... when
    that folder exists; None when there is no runtime folder (no live
    control then)."""
    env = os.environ if env is None else env
    base = env.get("XDG_RUNTIME_DIR") or ""
    if not os.path.isabs(base):
        base = "/run/user/%d" % os.getuid()
        if not os.path.isdir(base):
            return None
    return os.path.join(os.path.normpath(base), RUNTIME_DIR_NAME)


def runtime_file(rdir, kind, pid):
    """The runtime file `kind` ("host" socket, "active" or "ack") of the
    browser process `pid` in the runtime folder `rdir`."""
    return os.path.join(rdir, _RUNTIME_NAMES[kind] % pid)


def _runtime_dir_ours(rdir):
    """True when `rdir` is a real folder (no symlink) of this user."""
    try:
        st = os.lstat(rdir)
    except OSError:
        return False
    return stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid()


def _read_upto(stream, size):
    """Up to `size` bytes of the binary `stream`, fewer only at its end."""
    chunks = []
    while size > 0:
        chunk = stream.read(size)
        if not chunk:
            break
        chunks.append(chunk)
        size -= len(chunk)
    return b"".join(chunks)


def nm_read(stream):
    """The next native messaging message of the binary `stream`: None at
    the end of the stream, {} for a frame that is not UTF-8 JSON (ignored by
    the host), else the decoded value. Raises NmError for a frame larger
    than NM_MAX_MESSAGE or cut short."""
    head = _read_upto(stream, 4)
    if not head:
        return None
    if len(head) < 4:
        raise NmError("truncated frame header")
    size = struct.unpack("=I", head)[0]
    if size > NM_MAX_MESSAGE:
        raise NmError("message of %d bytes refused" % size)
    body = _read_upto(stream, size)
    if len(body) < size:
        raise NmError("truncated frame")
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return {}


def nm_write(stream, doc):
    """Write `doc` to the binary `stream` as one native messaging frame."""
    data = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    stream.write(struct.pack("=I", len(data)) + data)
    stream.flush()


def live_domains(value):
    """The plain host names of the list `value` the add-on may receive:
    normalize_domain() of each entry (no scheme, port, path or IPv6), the
    unusable ones and duplicates dropped, in order. [] for a non-list."""
    if not isinstance(value, list):
        return []
    return _unique(normalize_domain(item) for item in value)


def _host_log(message):
    """A diagnostic of the native host, on stderr (the browser console)."""
    try:
        sys.stderr.write("%s native-host: %s\n" % (PROG, message))
        sys.stderr.flush()
    except (OSError, ValueError):
        pass


def _socket_line(conn, limit, timeout):
    """The first line (without "\\n") the socket `conn` sends within
    `timeout` seconds, or what it sent before closing; None when it sends
    more than `limit` bytes without one, too slowly, or fails."""
    deadline = time.monotonic() + timeout
    buf = b""
    while b"\n" not in buf:
        left = deadline - time.monotonic()
        if left <= 0:
            return None
        try:
            conn.settimeout(left)
            chunk = conn.recv(65536)
        except OSError:  # socket.timeout included
            return None
        if not chunk:
            break
        buf += chunk
        if len(buf.split(b"\n", 1)[0]) > limit:
            return None
    return buf.split(b"\n", 1)[0]


class _NativeHost:
    """One run of the native messaging host for the browser `bpid`."""

    def __init__(self, env, data_dir, stdin, stdout, bpid):
        self.env = env
        self.data_dir = data_dir
        self.stdin = stdin
        self.stdout = stdout
        self.bpid = bpid
        self.rdir = runtime_dir(env)
        self.listener = None
        self.sock_path = None
        self.sock_ino = None
        self.written = set()
        self.seq = 0
        self.applied = 0
        self.current = []
        self.darken = False
        self.outdated = False
        self.done = False

    # -- runtime folder ---------------------------------------------------

    def listen(self):
        """Bind host-<bpid>.sock in the runtime folder (made, mode 700,
        when missing; a stale socket of the same name is replaced). The
        socket is bound under a temporary name, made mode 600 and listening
        before it is renamed: live_push never finds it refusing (it would
        take it for a dead host's). One retry when the folder vanished in
        between (the last host of another browser removing it)."""
        rdir = self.rdir
        path = runtime_file(rdir, "host", self.bpid)
        for attempt in (0, 1):
            try:
                os.mkdir(rdir, 0o700)
            except FileExistsError:
                pass
            if not _runtime_dir_ours(rdir):
                raise OSError(errno.EPERM, "not a folder of this user", rdir)
            if stat.S_IMODE(os.lstat(rdir).st_mode) != 0o700:
                os.chmod(rdir, 0o700)
            tmp = os.path.join(rdir, "%s%d.%s%s" % (TMP_PREFIX, self.bpid, os.urandom(4).hex(),
                                                     TMP_SUFFIX))
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_CLOEXEC)
            try:
                sock.bind(tmp)
                try:
                    os.chmod(tmp, 0o600)
                    sock.listen(8)
                    ino = os.stat(tmp).st_ino
                    os.rename(tmp, path)
                except BaseException:
                    try:
                        os.unlink(tmp)
                    except OSError:
                        pass
                    raise
            except FileNotFoundError:
                sock.close()
                if attempt:
                    raise
                continue
            except BaseException:
                sock.close()
                raise
            break
        self.sock_ino = ino
        self.listener = sock
        self.sock_path = path

    def check_runtime(self):
        """Raise _RuntimeGone when our socket left the runtime folder."""
        if self.listener is None:
            return
        try:
            same = os.stat(self.sock_path).st_ino == self.sock_ino
        except OSError:
            same = False
        if not same:
            raise _RuntimeGone()

    def write_runtime(self, kind, doc):
        """Write the runtime file `kind` of this browser (atomic, mode 600,
        a symlink at its name replaced, not followed); nothing without a
        socket. The folder is never made again here."""
        if self.listener is None:
            return
        self.check_runtime()  # replaced: these names are the new host's
        path = runtime_file(self.rdir, kind, self.bpid)
        try:
            # A symlink planted at the name is replaced, never followed.
            write_if_changed(path, json.dumps(doc) + "\n", mode=0o600, make_dirs=False,
                             follow_links=False)
        except FileNotFoundError:
            raise _RuntimeGone()
        except OSError as exc:
            _host_log("%s file not written: %s" % (kind, _oserror_text(exc)))
            return
        self.written.add(path)

    def cleanup(self):
        """At the end: our socket and files go, then the folder if empty."""
        if self.listener is None:
            return
        self.listener.close()
        try:
            self.check_runtime()
            paths = [self.sock_path] + sorted(self.written)
        except _RuntimeGone:
            # Replaced by another host of the same browser: the socket and
            # the active-/ack- names are its files now. With no socket
            # left (uninstall emptied the folder), a file this host wrote
            # after that goes, so the folder does too.
            paths = [] if os.path.lexists(self.sock_path) else sorted(self.written)
        for path in paths:
            try:
                os.unlink(path)
            except OSError:
                pass
        try:
            os.rmdir(self.rdir)
        except OSError:
            pass

    # -- messages ---------------------------------------------------------

    def send(self, doc):
        nm_write(self.stdout, doc)

    def send_list(self, domains, darken):
        """Send the exclusion list `domains` and the darkPages flag `darken`
        (True only for True), with the site theme recipes (themes_load(),
        read again when data/themes.json changes); returns its seq."""
        self.current = domains
        self.darken = darken is True
        self.seq += 1
        self.send({"type": "excluded", "seq": self.seq, "domains": domains, "darken": self.darken,
                   "themes": themes_load(self.data_dir) if self.data_dir else {}})
        return self.seq

    def startup_list(self):
        """(exclusion list, darken flag) of the last full sync (state.json,
        read without the lock: sync saves it before it pushes); ([], False)
        before any sync."""
        try:
            state, _ = state_load(state_dir(self.env), [])
        except Exception:  # unreadable or newer: no list yet
            return [], False
        last = state.get("last_sync")
        if not last:
            return [], False
        return live_domains(last["settings"].get("excluded")), last.get("darken") is True


    def on_message(self, msg):
        if not isinstance(msg, dict):
            return
        kind = msg.get("type")
        if kind == "hello":
            proto = msg.get("proto")
            if self.outdated or isinstance(proto, bool) or proto != NM_PROTO:
                self.outdated = True
                self.write_runtime("active", {"version": 1, "browser_pid": self.bpid,
                                              "outdated": True, "ts": time.time()})
            else:
                self.send_list(self.current, self.darken)
        elif self.outdated:
            return  # another protocol: nothing else is understood
        elif kind == "active":
            host = msg.get("host")
            host = host.lower() if isinstance(host, str) and len(host) <= 253 else ""
            title_hash = msg.get("title_hash")
            if not isinstance(title_hash, str) or not _TITLE_HASH.fullmatch(title_hash):
                title_hash = ""
            self.write_runtime("active", {
                "version": 1, "browser_pid": self.bpid, "host": host,
                "title_hash": title_hash, "ts": time.time()})
        elif kind == "applied":
            seq = msg.get("seq")
            if isinstance(seq, int) and not isinstance(seq, bool) and self.applied < seq <= self.seq:
                self.applied = seq

    def read_stdin(self):
        """Handle the next message on stdin; at its end, done."""
        msg = nm_read(self.stdin)
        if msg is None:
            self.done = True
            return
        self.on_message(msg)
        self.check_runtime()

    def wait_applied(self, seq):
        """True once the add-on applied the list `seq`, within
        LIVE_ACK_TIMEOUT (other messages are handled meanwhile)."""
        import select
        deadline = time.monotonic() + LIVE_ACK_TIMEOUT
        while self.applied < seq and not self.done:
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([self.stdin], [], [], left)[0]:
                return False
            self.read_stdin()
        return self.applied >= seq

    def serve_client(self):
        """One sync's push: relay its list, then answer {"acked": seq} once
        the add-on applied it (nothing when it does not in time)."""
        try:
            conn, _ = self.listener.accept()
        except OSError:
            return
        with conn:
            line = _socket_line(conn, LIVE_LINE_MAX, LIVE_CLIENT_TIMEOUT)
            if line is None or self.outdated:
                return
            try:
                doc = json.loads(line.decode("utf-8"))
            except (UnicodeDecodeError, ValueError, RecursionError):
                return
            if not isinstance(doc, dict) or not isinstance(doc.get("excluded"), list):
                return
            # darken: a boolean only, anything else (or none, an older
            # sync) is false
            seq = self.send_list(live_domains(doc["excluded"]), doc.get("darken") is True)
            if not self.wait_applied(seq):
                return
            self.write_runtime("ack", {"seq": seq, "ts": time.time()})
            try:
                conn.settimeout(LIVE_CLIENT_TIMEOUT)
                conn.sendall((json.dumps({"acked": seq}) + "\n").encode("ascii"))
            except OSError:
                pass
        self.check_runtime()

    def run(self):
        """Serve until the browser closes stdin."""
        import select
        if self.rdir is not None:
            try:
                self.listen()
            except OSError as exc:
                _host_log("no live control: %s" % _oserror_text(exc))
        # Read after the socket is bound: a sync that pushes before the bind
        # saved its list to state.json first, one that pushes after it
        # reaches the socket.
        self.current, self.darken = self.startup_list()
        self.send({"type": "hello", "proto": NM_PROTO})
        while not self.done:
            fds = [self.stdin] + ([self.listener] if self.listener is not None else [])
            ready = select.select(fds, [], [])[0]
            if self.stdin in ready:
                self.read_stdin()
            elif ready:
                self.serve_client()


def native_host(env, data_dir, stdin, stdout, bpid):
    """Run the native host for the browser process `bpid` on the binary
    streams `stdin` / `stdout`. Returns the exit status: 0 at the end of
    stdin or when the runtime folder disappears, 1 after a bad frame or an
    error (reported on stderr only)."""
    import signal

    def stop(signum, frame):
        raise SystemExit(EXIT_OK)

    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(signum, stop)
    host = _NativeHost(env, data_dir, stdin, stdout, bpid)
    code = EXIT_OK
    try:
        host.run()
    except _RuntimeGone:
        pass  # uninstalled or replaced: cleanup() leaves the new host's files
    except BrokenPipeError:
        pass  # the browser went away
    except NmError as exc:
        _host_log(str(exc))
        code = EXIT_ERROR
    except Exception as exc:
        _host_log("%s: %s" % (exc.__class__.__name__, getattr(exc, "strerror", None) or exc))
        code = EXIT_ERROR
    finally:  # SIGTERM (SystemExit) included
        host.cleanup()
    return code


