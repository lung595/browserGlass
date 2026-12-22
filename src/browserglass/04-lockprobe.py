# ============================================================================
# lockprobe
# ============================================================================

# Is a browser running on a profile?
# Firefox holds a POSIX record lock (fcntl F_SETLK, F_WRLCK) on .parentlock
# for as long as it runs. F_GETLK asks the kernel who would block a write
# lock: l_type F_UNLCK means nobody. The lock lives on the inode, so it is
# seen through Flatpak and Snap bind mounts too. We only ever open the file
# read-only, never create it, and never take a lock of our own (no lockf, no
# flock): closing a descriptor drops the caller's own POSIX locks on the file,
# and a lock we took could block the browser. /proc/locks is not used (the
# device numbers do not match on btrfs).
# struct flock on x86_64 / aarch64 glibc: short l_type, short l_whence,
# off_t l_start, off_t l_len, pid_t l_pid (+ padding) = 32 bytes.
FLOCK = struct.Struct("@hhqqi4x")
LOCK_RUNNING = "running"
LOCK_FREE = "free"
LOCK_UNKNOWN = "unknown"  # .parentlock exists but could not be probed
PROC_DIR = "/proc"
_LOCK_LINK_TARGET = re.compile(r"(?P<host>[^:]*):\+?(?P<pid>[0-9]{1,10})")


def _getlk(fd):
    """F_GETLK for a whole-file write lock on `fd`: the unpacked struct flock."""
    request = FLOCK.pack(fcntl.F_WRLCK, os.SEEK_SET, 0, 0, 0)
    return FLOCK.unpack(fcntl.fcntl(fd, fcntl.F_GETLK, request))


def _proc_comm(pid):
    """/proc/PID/comm of `pid` without its newline, or None."""
    try:
        return read_text(os.path.join(PROC_DIR, str(pid), "comm"), limit=64).strip()
    except (OSError, ValueError):
        return None


_BROWSER_COMMS = frozenset(name[:COMM_MAX].lower() for name in BROWSER_COMMS)


def _is_browser_comm(comm):
    return bool(comm) and comm.lower() in _BROWSER_COMMS


def parse_fib_trie(text):
    """Local IPv4 addresses listed in a /proc/net/fib_trie text (the
    "|-- A.B.C.D" line followed by "/32 host LOCAL")."""
    found = set()
    last = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("|-- "):
            last = line[4:].strip()
        elif last and line.startswith("/32 host LOCAL"):
            found.add(last)
    return found


def _local_addresses():
    """This host's local IPv4 addresses, or None when they cannot be read.

    Read from /proc/net/fib_trie: no name resolution, no network.
    """
    try:
        return parse_fib_trie(read_text(os.path.join(PROC_DIR, "net", "fib_trie")))
    except (OSError, ValueError):
        return None


def _host_is_local(host):
    if host.startswith("127."):
        return True
    local = _local_addresses()
    return local is None or host in local


def lock_link_state(profile):
    """Fallback probe on the `lock` symlink (LOCK_RUNNING or LOCK_FREE).

    Firefox points it at "<host IP>:+<pid>" ("+" when it also holds the fcntl
    lock), but the link outlives crashes and reboots (seen: a link to
    "<LAN address>:+36770" with nothing running). It only counts when the pid
    is alive with a browser-like /proc/PID/comm (BROWSER_COMMS) and the host
    is one of ours; anything else (no link, garbage, stale) is free.
    """
    try:
        target = os.readlink(os.path.join(profile, LOCK_LINK))
    except (OSError, ValueError):
        return LOCK_FREE
    match = _LOCK_LINK_TARGET.fullmatch(target)
    if not match:
        return LOCK_FREE
    pid = int(match.group("pid"))
    if pid <= 0 or not _is_browser_comm(_proc_comm(pid)):
        return LOCK_FREE
    if not _host_is_local(match.group("host")):
        return LOCK_FREE
    return LOCK_RUNNING


def lock_state(profile):
    """LOCK_RUNNING, LOCK_FREE or LOCK_UNKNOWN for the profile folder `profile`.

    F_GETLK on .parentlock decides. The `lock` symlink is consulted only when
    .parentlock does not exist or the filesystem has no POSIX locks (ENOLCK).
    Any other failure (a symlinked .parentlock, which O_NOFOLLOW refuses, a
    non-regular file, EACCES...) is LOCK_UNKNOWN.
    """
    path = os.path.join(profile, PARENT_LOCK)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    except FileNotFoundError:
        return lock_link_state(profile)
    except (OSError, ValueError):
        return LOCK_UNKNOWN
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return LOCK_UNKNOWN
        try:
            l_type = _getlk(fd)[0]
        except OSError as exc:
            if exc.errno == errno.ENOLCK:
                return lock_link_state(profile)
            return LOCK_UNKNOWN
    finally:
        os.close(fd)
    return LOCK_FREE if l_type == fcntl.F_UNLCK else LOCK_RUNNING


