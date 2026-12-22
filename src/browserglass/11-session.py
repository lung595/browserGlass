# ============================================================================
# session
# ============================================================================

# The site of the browser window niri has focused, for the launcher's
# blist/unblist (`active-site`, read-only). The companion add-on's report
# wins while its host is alive (<runtime>/active-<pid>.json, written by the
# native host); otherwise the browser's own session file is read: Firefox
# rewrites sessionstore-backups/recovery.jsonlz4 every
# browser.sessionstore.interval ms (15 s by default) while it runs. Nothing
# read here is ever logged or written anywhere: only the answer goes to
# stdout.

# niri app-id -> browser family (every APP_IDS entry, see test_session)
APP_FAMILY = {
    "firefox": "firefox",
    "firefox-esr": "firefox",
    "org.mozilla.firefox": "firefox",
    "librewolf": "librewolf",
    "io.gitlab.librewolf-community": "librewolf",
    "zen": "zen",
    "zen-browser": "zen",
    "zen-beta": "zen",
    "app.zen_browser.zen": "zen",
    "floorp": "floorp",
    "one.ablaze.floorp": "floorp",
    "waterfox": "waterfox",
    "net.waterfox.waterfox": "waterfox",
}
# How a private window's title ends ("<page> \u2014 Mozilla Firefox Private
# Browsing"; LibreWolf, Zen, Floorp and Waterfox share the Firefox strings),
# compared case-insensitively. French: "... Navigation priv\u00e9e".
PRIVATE_TITLE_SUFFIXES = (
    "private browsing",
    "navigation priv\u00e9e",
)
# A window title is "<tab title> \u2014 <brand>" (an em dash; a hyphen-minus
# where a build uses one).
TITLE_BRAND_SEPARATORS = (" \u2014 ", " - ")
# Answers of active-site (contract spec active_site)
SITE_ERRORS = ("no_browser", "private", "not_web", "no_session", "ambiguous",
               "unsupported", "outdated")
ACTIVE_FILE = "active-%d.json"   # in the runtime folder, by the native host
HOST_SOCKET = "host-%d.sock"     # idem: the host listens there while alive
ACTIVE_FILE_VERSION = 1
ACTIVE_FILE_LIMIT = 64 * 1024
SOCKET_PROBE_TIMEOUT = 0.3  # seconds

# mozlz4 (Firefox's jsonlz4 files): MOZLZ4_MAGIC, the decoded size as a
# uint32 LE, then one LZ4 block (no frame, no checksum).
MOZLZ4_MAGIC = b"mozLz40\0"
MOZLZ4_MAX = 256 << 20  # decoded size refused above this (corrupt header)
# Newest readable wins: recovery.jsonlz4 while the browser runs (baklz4 is
# the previous copy), sessionstore.jsonlz4 after a clean quit.
SESSION_FILES = (
    os.path.join("sessionstore-backups", "recovery.jsonlz4"),
    os.path.join("sessionstore-backups", "recovery.baklz4"),
    "sessionstore.jsonlz4",
)


class Lz4Error(ValueError):
    pass


def _lz4_length(src, i, value):
    """LZ4's extended length: add bytes from src[i] while they are 255."""
    while True:
        b = src[i]
        i += 1
        value += b
        if b != 255:
            return value, i


def lz4_block_decode(src, size):
    """The `size` bytes that the LZ4 block `src` decodes to.

    Raises Lz4Error on any corruption (truncation, an offset before the
    start, a length that disagrees with `size`): never loops, never returns
    a wrong length.
    """
    out = bytearray()
    n = len(src)
    i = 0
    try:
        while True:
            token = src[i]
            i += 1
            lit = token >> 4
            if lit == 15:
                lit, i = _lz4_length(src, i, lit)
            if i + lit > n:
                raise Lz4Error("literals past the end")
            if len(out) + lit > size:
                raise Lz4Error("longer than the header says")
            out += src[i:i + lit]
            i += lit
            if i >= n:  # the last sequence holds literals only
                break
            off = src[i] | (src[i + 1] << 8)
            i += 2
            if off == 0 or off > len(out):
                raise Lz4Error("bad offset")
            mlen = token & 15
            if mlen == 15:
                mlen, i = _lz4_length(src, i, mlen)
            mlen += 4
            # Checked before the copy: a run of 255 bytes would otherwise
            # build ~255 output bytes per input byte first
            if len(out) + mlen > size:
                raise Lz4Error("longer than the header says")
            start = len(out) - off
            if mlen <= off:
                out += out[start:start + mlen]
            else:  # overlapping copy: repeat the last `off` bytes
                chunk = bytes(out[start:])
                reps, rest = divmod(mlen, off)
                out += chunk * reps + chunk[:rest]
    except IndexError:
        raise Lz4Error("truncated block")
    if len(out) != size:
        raise Lz4Error("shorter than the header says")
    return bytes(out)


def mozlz4_read(path):
    """The decoded bytes of the mozlz4 file `path` (OSError, Lz4Error)."""
    fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise OSError(errno.EINVAL, "not a regular file", path)
        head = f.read(12)
        if len(head) < 12 or head[:8] != MOZLZ4_MAGIC:
            raise Lz4Error("not a mozlz4 file")
        size = int.from_bytes(head[8:12], "little")
        if size > MOZLZ4_MAX:
            raise Lz4Error("decoded size too large")
        # An LZ4 block never takes more than size + size/255 + 16 bytes
        data = f.read(size + size // 255 + 17)
    return lz4_block_decode(data, size)


def session_read(profile):
    """The session state (a dict) of the newest readable session file of
    `profile`, or None. Only ever called for a running profile."""
    found = []
    for rel in SESSION_FILES:
        path = os.path.join(profile, rel)
        try:
            found.append((os.stat(path).st_mtime, path))
        except (OSError, ValueError):
            pass
    for _, path in sorted(found, reverse=True):
        try:
            state = json.loads(mozlz4_read(path).decode("utf-8"))
        except (OSError, ValueError, RecursionError):  # Lz4Error, bad JSON, bad UTF-8
            continue
        if isinstance(state, dict):
            return state
    return None


def title_strip_brand(title):
    """The tab title in the niri window title "<tab title> \u2014 <brand>"
    (the whole title when it has no separator)."""
    for sep in TITLE_BRAND_SEPARATORS:
        if sep in title:
            return title.rsplit(sep, 1)[0]
    return title


def title_is_private(title):
    folded = title.strip().lower()
    return any(folded.endswith(s) for s in PRIVATE_TITLE_SUFFIXES)


def title_hash(text):
    """The first 16 hex digits of the SHA-256 of `text` (UTF-8): what the
    add-on reports for a tab title (extension/background.js titleHash)."""
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]


def url_host(url):
    """(host, None) for an http(s) URL, the host as normalize_domain() gives
    it; else (None, "not_web") (about:, view-source:, file:, data:,
    moz-extension:...) or (None, "unsupported") (an IPv6 or unusable host)."""
    if not isinstance(url, str):
        return None, "not_web"
    match = re.match(r"(?i)https?://([^/?#\\]*)", url)
    if not match:
        return None, "not_web"
    netloc = match.group(1).rpartition("@")[2]
    if netloc.startswith("[") or netloc.count(":") > 1:
        return None, "unsupported"
    host = normalize_domain(netloc)
    return (host, None) if host else (None, "unsupported")


def _nth(items, one_based):
    """items[one_based - 1] when that is a dict (session indexes are
    1-based), else None."""
    if (not isinstance(items, list) or isinstance(one_based, bool)
            or not isinstance(one_based, int) or not 1 <= one_based <= len(items)):
        return None
    item = items[one_based - 1]
    return item if isinstance(item, dict) else None


def _tab_entry(tab):
    """The history entry a session tab shows: entries[index - 1]."""
    return _nth(tab.get("entries"), tab.get("index"))


def _is_one(value):
    return value == 1 and not isinstance(value, bool)


def _title_hits(state, want):
    """{url_host(url): url} of the tabs of `state` whose current entry has
    the title `want`."""
    hits = {}
    windows = state.get("windows")
    for win in windows if isinstance(windows, list) else ():
        tabs = win.get("tabs") if isinstance(win, dict) else None
        for tab in tabs if isinstance(tabs, list) else ():
            entry = _tab_entry(tab) if isinstance(tab, dict) else None
            if entry and entry.get("title") == want:
                url = entry.get("url")
                hits.setdefault(url_host(url), url)
    return hits


def session_active_tab(state, title):
    """(url, None) of the tab the user looks at in the session `state`, or
    (None, error) with error "ambiguous" or "no_session".

    Only state["windows"] is read: the open windows, private ones left out
    by the browser. A tab or window switch does not schedule a session
    write, so the selected indexes can be stale; the title niri shows is
    current. 1. Every tab whose current entry has the title `title` minus
    its brand: one host among them -> that tab; several -> "ambiguous".
    2. No match (or no title): the selected tab of the selected window, but
    only when a window has zIndex 1 (the most recent one): when it is
    missing, the most recent window was private and selectedWindow points
    at another one.
    """
    windows = state.get("windows")
    if not isinstance(windows, list) or not any(isinstance(w, dict) for w in windows):
        return None, "no_session"
    hits = _title_hits(state, title_strip_brand(title)) if title else {}
    if len(hits) == 1:
        return next(iter(hits.values())), None
    if hits:
        return None, "ambiguous"
    if not any(isinstance(w, dict) and _is_one(w.get("zIndex")) for w in windows):
        return None, "ambiguous"
    win = _nth(windows, state.get("selectedWindow"))
    tab = _nth(win.get("tabs"), win.get("selected")) if win else None
    entry = _tab_entry(tab) if tab else None
    if entry is None:
        return None, "ambiguous"
    return entry.get("url"), None


def session_age(state, now=None):
    """Seconds since the session `state` was written (session.lastUpdate,
    in ms), or None."""
    session = state.get("session")
    last = session.get("lastUpdate") if isinstance(session, dict) else None
    if isinstance(last, bool) or not isinstance(last, (int, float)):
        return None
    try:
        last = float(last)
    except OverflowError:  # an int beyond the float range
        return None
    if not math.isfinite(last):
        return None
    now = time.time() if now is None else now
    return round(max(0.0, now - last / 1000.0), 1)


def profile_of_pid(pid, env=None):
    """The Profile (of find_profiles) whose .parentlock the process `pid`
    holds open (PROC_DIR/<pid>/fd), or None. The open lock proves the
    profile is the one this browser runs on, whatever its family."""
    fd_dir = os.path.join(PROC_DIR, str(pid), "fd")
    try:
        names = os.listdir(fd_dir)
    except (OSError, ValueError):
        return None
    held = set()
    for name in names:
        try:
            target = os.readlink(os.path.join(fd_dir, name))
        except (OSError, ValueError):
            continue
        if target.endswith("/" + PARENT_LOCK):
            held.add(os.path.realpath(os.path.dirname(target)))
    if not held:
        return None
    for profile in find_profiles(env):
        if os.path.realpath(profile.path) in held:
            return profile
    return None


def _socket_alive(path):
    """True when the Unix socket `path` accepts a connection (closed at once)."""
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.settimeout(SOCKET_PROBE_TIMEOUT)
        sock.connect(path)
        return True
    except (OSError, ValueError):
        return False
    finally:
        sock.close()


def companion_active(pid, title, env):
    """What the companion reported for the browser `pid`: (host, None) with
    host "" for a non-web page, (None, "ambiguous" | "outdated"), or None
    when there is no live report (no file, a dead host, no title to check
    it against).

    The report counts only when the browser process is alive, its host's
    socket accepts a connection and the reported title hash equals the hash
    of the niri title minus its brand: a private tab (never reported) or a
    stale focus gives another hash, hence "ambiguous".
    """
    # A report planted by another user is never read (_runtime_dir_ours).
    folder = runtime_dir(env)
    if folder is None or not title or not _runtime_dir_ours(folder):
        return None
    try:
        doc = json.loads(read_text(os.path.join(folder, ACTIVE_FILE % pid), ACTIVE_FILE_LIMIT))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(doc, dict) or doc.get("browser_pid") != pid or isinstance(
            doc.get("browser_pid"), bool):
        return None
    if not os.path.isdir(os.path.join(PROC_DIR, str(pid))):
        return None
    if not _socket_alive(os.path.join(folder, HOST_SOCKET % pid)):
        return None
    if doc.get("outdated") is True or doc.get("version") != ACTIVE_FILE_VERSION:
        return None, "outdated"
    host = doc.get("host")
    if not isinstance(host, str):
        return None, "ambiguous"
    # The stripped title, or the whole one for a build whose window title
    # has no brand (a page title holding " - " is then cut wrongly)
    if doc.get("title_hash") in (title_hash(title_strip_brand(title)), title_hash(title)):
        return host, None
    if not any(sep in title for sep in TITLE_BRAND_SEPARATORS):
        # The brand alone ("Mozilla Firefox"): a page with no title, such
        # as about:newtab, whose tab title the add-on hashed. Not a web
        # page when the add-on says so, else the session file decides.
        return ("", None) if host == "" else None
    return None, "ambiguous"


def _session_of(pid, family, title, env):
    """(state, None) of the session file of the browser `pid`, or (None,
    error). The profile is the one `pid` holds the lock of; failing that,
    the running profiles of `family`, and among several the only one with
    a tab titled like the window. A profile no browser runs on is never
    read."""
    profile = profile_of_pid(pid, env)
    if profile is not None:
        state = session_read(profile.path)
        return (state, None) if state is not None else (None, "no_session")
    states = []
    for p in find_profiles(env):
        if p.family == family and lock_state(p.path) == LOCK_RUNNING:
            state = session_read(p.path)
            if state is not None:
                states.append(state)
    if len(states) > 1 and title:
        want = title_strip_brand(title)
        states = [s for s in states if _title_hits(s, want)] or states
    if not states:
        return None, "no_session"
    return (states[0], None) if len(states) == 1 else (None, "ambiguous")


def active_site(pid, app_id, title, env, psl_of):
    """The active-site answer (contract spec active_site) for the niri
    window of process `pid`, app-id `app_id` and title `title` (or None).
    `psl_of()` gives the Psl, loaded only once a host is known."""
    family = APP_FAMILY.get(app_id)
    if family is None or pid <= 0:
        return {"error": "no_browser"}
    if title and title_is_private(title):
        return {"error": "private"}
    report = companion_active(pid, title, env)
    if report is not None:
        host, error = report
        if error:
            return {"error": error}
        source, age = "companion", None
        host, error = url_host("http://" + host) if host else (None, "not_web")
    else:
        state, error = _session_of(pid, family, title, env)
        if error:
            return {"error": error}
        url, error = session_active_tab(state, title)
        if error:
            return {"error": error}
        source, age = "session", session_age(state)
        host, error = url_host(url)
    if error:
        return {"error": error}
    psl = psl_of()
    domain = registrable_domain(host, psl)
    # A host that is itself a public suffix (github.io, a PRIVATE-section
    # entry): excluding it would exclude every site under it
    if domain is None or (domain != "localhost" and not _IPV4.fullmatch(domain)
                          and psl_registrable(domain, psl) is None):
        return {"error": "unsupported"}
    return {"host": host, "domain": domain, "source": source, "age": age}


