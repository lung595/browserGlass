# ---- live push ----------------------------------------------------------------
#
# A running browser re-reads the stylesheets and user.js only when it
# restarts, except for the exclusion list, which the companion extension
# applies live. The profile record keeps "live" {instance, restart_hash,
# excl_hash, mtime}: what the running instance (its lock_instance() key)
# has, the restart part loaded at its start and the exclusion list loaded
# then or pushed and acknowledged since, and the newest mtime of the
# profile's RESTART_FILES right after the writes of the sync that pushed
# (taken before the push: an edit while the push waits for acks must not
# end up inside it; one that does makes the record unknown). A closed or restarted
# browser drops it (_h1_rule_needed; status also checks the key). While it
# matches the record and none of the RESTART_FILES changed after `mtime`
# (live_applied), files written after the start need no restart; any later
# write, ours or the user's (their own rules in userChrome.css or
# userContent.css, user.js outside our block), asks for one again.

_INSTANCE_KEY = re.compile(r"([0-9]{1,10}):[0-9]+")


def live_push(env, domains, darken=False):
    """Send the exclusion list `domains` and the darkPages flag `darken` to
    the native hosts of the running browsers. Returns (delivered, acked):
    the number of hosts the list was sent to, and the frozenset of browser
    pids whose host acknowledged that the list is applied.

    Acks are per browser pid, not per profile: one host runs per browser
    process (it is a child of the process holding the profile's
    .parentlock), and a profile's lock_instance() key starts with that pid,
    so an ack covers exactly the profile that process runs (_live_update).

    Every host-<pid>.sock of the runtime folder gets the list (each browser
    must know it), all at once: one line {"excluded": [...], "darken": b},
    then up to LIVE_ACK_TIMEOUT seconds in all for the {"acked": seq}
    lines. A socket nobody listens on any more (a host that died) goes,
    with its pid's active-/ack- files; a starting host renames its socket
    into place only once it listens (_NativeHost.listen), so a refusal
    means a dead one."""
    rdir = runtime_dir(env)
    if rdir is None or not _runtime_dir_ours(rdir):
        return 0, frozenset()
    try:
        names = os.listdir(rdir)
    except OSError:
        return 0, frozenset()
    pids = sorted(int(m.group(1)) for m in map(_HOST_SOCKET.fullmatch, names) if m)
    if not pids:
        return 0, frozenset()
    import select
    line = (json.dumps({"excluded": list(domains), "darken": darken is True}) + "\n").encode("ascii")
    waiting = {}
    acked = set()
    try:
        for pid in pids:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_CLOEXEC)
            try:
                sock.settimeout(LIVE_CONNECT_TIMEOUT)
                sock.connect(runtime_file(rdir, "host", pid))
                sock.sendall(line)
            except (ConnectionRefusedError, FileNotFoundError):
                sock.close()
                for kind in ("host", "active", "ack"):
                    try:
                        os.unlink(runtime_file(rdir, kind, pid))
                    except OSError:
                        pass
                continue
            except OSError:  # busy or broken: not delivered
                sock.close()
                continue
            waiting[sock] = (pid, b"")
        delivered = len(waiting)
        deadline = time.monotonic() + LIVE_ACK_TIMEOUT
        while waiting:
            left = deadline - time.monotonic()
            ready = select.select(list(waiting), [], [], left)[0] if left > 0 else []
            if not ready:
                break
            for sock in ready:
                pid, buf = waiting.pop(sock)
                try:
                    chunk = sock.recv(4096)
                except OSError:
                    chunk = b""
                buf += chunk
                if chunk and b"\n" not in buf and len(buf) < 4096:
                    waiting[sock] = (pid, buf)
                    continue
                sock.close()
                try:
                    reply = json.loads(buf.split(b"\n", 1)[0].decode("utf-8"))
                except (UnicodeDecodeError, ValueError, RecursionError):
                    continue
                seq = reply.get("acked") if isinstance(reply, dict) else None
                if isinstance(seq, int) and not isinstance(seq, bool):
                    acked.add(pid)
    finally:
        for sock in waiting:
            sock.close()
    return delivered, frozenset(acked)


def _live_push_safe(env, domains, darken=False):
    """live_push() as (delivered, acked pids), where any failure or unusable
    result counts as nothing delivered: the push is best effort, and sync
    must still save its state after it."""
    try:
        delivered, acked = live_push(env, list(domains), darken is True)
        acked = frozenset(pid for pid in acked if isinstance(pid, int) and not isinstance(pid, bool))
        if not isinstance(delivered, int) or isinstance(delivered, bool):
            delivered = 0
    except Exception:  # a broken push is no acknowledgement
        return 0, frozenset()
    return max(delivered, len(acked)), acked


def instance_browser_pid(key):
    """The browser pid of a lock_instance() key, None for "?" or None."""
    match = _INSTANCE_KEY.fullmatch(key) if isinstance(key, str) else None
    return int(match.group(1)) if match else None


def restart_files_mtime(path):
    """Newest st_mtime of the RESTART_FILES of the profile folder `path`,
    0.0 when none of them exists."""
    newest = 0.0
    for rel in RESTART_FILES:
        try:
            newest = max(newest, os.stat(os.path.join(path, rel)).st_mtime)
        except OSError:
            continue
    return newest


def _live_current(path, live, key):
    """True when the live record `live` is that of the running instance
    `key` and no RESTART_FILES of `path` changed after it was taken."""
    return bool(live is not None and key is not None and live["instance"] == key
                and not files_changed_since(path, live["mtime"]))


def instance_loaded(path, record, key):
    """(restart_hash, excl_hash) that the running instance `key` of the
    profile folder `path` has, None when it cannot be told: its live record
    while no file changed after it, else `record`'s last sync when no
    RESTART_FILES changed since the instance started and the files are
    still that sync's."""
    live = record.get("live")
    if _live_current(path, live, key):
        return live["restart_hash"], live["excl_hash"]
    if record.get("restart_hash") is None or record.get("excl_hash") is None:
        return None
    start = process_start(key) if instance_browser_pid(key) is not None else None
    if start is None or files_changed_since(path, start) or not profile_applied(path, record):
        return None
    return record["restart_hash"], record["excl_hash"]


def live_applied(path, record, key):
    """True when the running instance `key` of the profile folder `path`
    has what `record`'s last sync wrote (the restart part since its start,
    the exclusion list live) and nothing was written after that."""
    live = record.get("live") if record is not None else None
    return bool(_live_current(path, live, key)
                and record.get("applied_hash") is not None
                and live["restart_hash"] == record.get("restart_hash")
                and live["excl_hash"] == record.get("excl_hash"))


def _live_applied_now(record):
    """live_applied() for the instance a sync just recorded."""
    return live_applied(record["path"], record, record["instance"])


def _live_update(ctx, acked):
    """Record, after the writes and the push, what each probed running
    instance (ctx["instances"], probed before the writes) now has.

    An acknowledged push gives it the exclusion list of this sync on top of
    what it had loaded. Without an acknowledgement its live record stays
    only while it records the list this sync wrote: the outcome of a push
    of another list is unknown (delivered, the ack lost or late), so the
    record goes. An instance whose loaded files cannot be told gets none
    (a restart is needed, as in v1.0), and so does one whose RESTART_FILES
    changed between this sync's writes and the end of the push: that
    change, not this sync's, may be what it has not loaded.

    A darkPages change keeps needing a restart, whichever way it goes and
    even when acknowledged: the add-on that acknowledges may be one that
    ignores darken (1.2.0), so the live record keeps the restart_hash the
    instance loaded."""
    for pid, (key, loaded, written) in sorted(ctx["instances"].items()):
        record = ctx["state"]["profiles"][pid]
        bpid = instance_browser_pid(key)
        if bpid is None or key != record["instance"]:
            continue  # unknown, or restarted since the probe
        live = record["live"]
        if loaded is None or record["excl_hash"] is None:
            record["live"] = None
        elif bpid in acked:
            if written is None or restart_files_mtime(record["path"]) != written:
                record["live"] = None
            else:
                record["live"] = {"instance": key, "restart_hash": loaded[0],
                                  "excl_hash": record["excl_hash"], "mtime": written}
        elif live is not None and live["excl_hash"] != record["excl_hash"]:
            record["live"] = None


