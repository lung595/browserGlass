# ---- status / report / sites (read-only) ------------------------------------
# None of these writes anything: no state folder is created, no lock taken
# (state.lock is not needed to read a file replaced atomically), and the
# lock probe only opens .parentlock read-only.
#
# status describes what is on disk, as one moment: glass.* is what the last
# full sync (no --profile) decided and recorded in state.json "last_sync",
# applied compares each profile's files with that sync's output, niri.rule
# reads the rule file it wrote. Live DMS inputs (windowrules.kdl, the
# colours, blur) are only read before any full sync, to preview what one
# would do; afterwards the daemon re-syncs on their change and then reads
# status again.
#
# Contract for the daemon on the niri rule (held while a running browser
# has glass loaded): niri.rule true while glass.active is false
# means the opacity rule is still there. While a running profile that loaded
# glass holds it, status emits niri_rule_held for that profile and counts it
# in restart_needed (keep polling). Once no holder is left, status emits
# niri_rule_stale instead (restart_needed false): the daemon then runs sync,
# which drops the rule.

WARN_RULE_HELD = "niri_rule_held"
WARN_RULE_STALE = "niri_rule_stale"
ENV_DMS_SHELL_DIR = "BG_DMS_SHELL_DIR"  # folder holding DMS's VERSION file (report)
DMS_SHELL_DIRS = ("/usr/share/quickshell/dms", "/usr/local/share/quickshell/dms",
                  "/etc/xdg/quickshell/dms")
DATA_DIR_REL = "dms/plugins/" + PLUGIN_ID + "/data"  # under $XDG_CONFIG_HOME
COMPATIBILITY_INI = "compatibility.ini"
# The files whose change a running browser only sees after a restart
# (prefs.js is the browser's own; it rewrites it).
RESTART_FILES = (
    os.path.join(CHROME_DIR, CHROME_CSS_NAME),
    os.path.join(CHROME_DIR, CONTENT_CSS_NAME),
    os.path.join(CHROME_DIR, USERCHROME_CSS),
    os.path.join(CHROME_DIR, USERCONTENT_CSS),
    USER_JS,
)
# Version shapes the report may show; anything else is "unknown", so that a
# VERSION or compatibility.ini file can never carry free text into it.
# DMS: 2.1.2, v1.7.0, 1.7.0-12-gabcdef0 (git describe). Browsers (the part
# of LastVersion before "_"): 128.0.3, 129.0b5, 115.9.0esr, 1.7.6b (Zen),
# 1.0.1-a.19 (old Zen).
_REPORT_VERSION = re.compile(r"v?\d{1,4}(?:\.\d{1,4}){0,3}(?:-\d{1,6}-g[0-9a-f]{7,12})?")
_COMPAT_VERSION = re.compile(
    r"^LastVersion=(\d{1,4}(?:\.\d{1,4}){0,3}(?:(?:a|b|esr)\d{0,3}|-[ab]\.\d{1,3})?)"
    r"(?:_[^\r\n]*)?\r?$", re.M)


def tilde_path(path, env=None):
    """`path` relative to $HOME as the contract's tilde_path ("~/...")."""
    rel = os.path.relpath(os.path.normpath(path), home_dir(env))
    return "~" if rel == "." else "~/" + rel


def process_start(key):
    """Epoch seconds by which the process of a lock_instance() key
    ("pid:starttime") had surely started, or None when it cannot be told.
    /proc gives the start in clock ticks since boot, rounded down: one
    tick is added, so a file written just before the start is never taken
    for one written after it."""
    try:
        tick = 1.0 / os.sysconf("SC_CLK_TCK")
        ticks = int(key.split(":")[1])
        boot = time.time() - time.clock_gettime(time.CLOCK_BOOTTIME)
        return boot + (ticks + 1) * tick
    except (AttributeError, IndexError, ValueError, OSError, ZeroDivisionError):
        return None


def files_changed_since(profile, since):
    """True when one of RESTART_FILES of `profile` changed after `since`."""
    for rel in RESTART_FILES:
        try:
            if os.stat(os.path.join(profile, rel)).st_mtime > since:
                return True
        except OSError:
            continue
    return False


def profile_applied(path, record):
    """True when the generated files and the user.js block of the profile
    folder `path` are those of `record`'s last sync (applied_hash, the
    profile's own: see profile_output). An exclusion list applied live
    keeps it true: the files are still those of that sync."""
    if record is None or record["applied_hash"] is None:
        return False
    try:
        # Our own files: the content CSS grows with the exclusion list.
        chrome = read_text(os.path.join(path, CHROME_DIR, CHROME_CSS_NAME), DATA_READ_LIMIT)
        content = read_text(os.path.join(path, CHROME_DIR, CONTENT_CSS_NAME), DATA_READ_LIMIT)
        for name, rel in PROFILE_FILES:
            if name in _FILE_IMPORT:
                text = read_text(os.path.join(path, rel))
                if ensure_import(text, _FILE_IMPORT[name]) != text:
                    return False
        userjs = read_text(os.path.join(path, USER_JS)).replace("\r\n", "\n")
    except (OSError, ValueError):
        return False
    lines = _lines(_split_bom(userjs)[1])
    spans = _block_spans(lines, USERJS_BLOCK_MARKERS)
    if len(spans) != 1:
        return False
    start, end = spans[0]
    block = "".join(lines[start:end])
    if replace_block(userjs, block) != userjs:
        return False
    return applied_hash_of(chrome, content, block) == record["applied_hash"]


def glass_holders(state):
    """[(pid, record, lock state)] of the running profiles that still have
    glass loaded (read-only twin of _h1_rule_needed: LOCK_UNKNOWN counts
    as running, as there)."""
    out = []
    for pid, record in sorted(state["profiles"].items()):
        lstate, key = lock_instance(record["path"])
        if lstate == LOCK_FREE:
            continue
        if key != record["instance"]:
            try:
                loaded = css_has_glass(read_optional(
                    os.path.join(record["path"], CHROME_DIR, CHROME_CSS_NAME)))
            except (OSError, ValueError):
                loaded = True
        else:
            loaded = record["glass_loaded_since_start"]
        if loaded:
            out.append((pid, record, lstate))
    return out


def niri_status(env):
    """{config, include, rule} as the contract's status.niri."""
    folder = niri_dir(env)
    try:
        config = read_optional(os.path.join(folder, NIRI_CONFIG_NAME))
    except (OSError, ValueError):
        config = None
    try:
        rule = read_optional(os.path.join(folder, NIRI_OUT_NAME)) == niri_kdl(True)
    except (OSError, ValueError):
        rule = False
    return {"config": config is not None,
            "include": bool(config is not None and _live_includes(_lines(config))),
            "rule": rule}


def _status_glass(state, env):
    """(status.glass, settings shown): those of the last full sync, else
    (no sync yet, or an unusable record) a preview from the default
    settings and the live DMS inputs."""
    last = state.get("last_sync")
    if last is not None:
        return collections.OrderedDict(last["glass"]), settings_from_json(last["settings"])
    settings = settings_from_json({})
    opacity, source = effective_opacity(settings, dms_opacity(env))
    active, reason = glass_state(settings, opacity)
    mode = "light" if settings["isLight"] else "dark"
    return collections.OrderedDict([
        ("active", active), ("reason", reason), ("opacity", opacity),
        ("opacity_source", source), ("surface", dms_colors(env, mode).surface),
        ("mode", mode)]), settings


def collect_status(env):
    """(status document of the contract's status spec, settings shown,
    {profile id: profile folder}, warning codes of the last full sync)."""
    warnings = []
    try:
        state, _ = state_load(state_dir(env), warnings)
    except StateNewer as exc:
        warnings.append(make_warning(WARN_STATE_UNAVAILABLE, _newer_message(exc)))
        state = new_state()
    glass, settings = _status_glass(state, env)
    # The DMS opacity read now: the settings page shows it beside the one the
    # glass uses (an override or a forced value replaces it)
    glass["dms_opacity"] = dms_opacity(env)
    niri = niri_status(env)
    enabled = settings["liveControl"]
    rdir = runtime_dir(env)

    browsers = []
    by_key = {}
    folders = {}
    states = []
    for profile in find_profiles(env):
        folders[profile.id] = profile.path
        lstate, key = lock_instance(profile.path)
        running = lstate == LOCK_RUNNING
        start = process_start(key) if running else None
        record = state["profiles"].get(profile.id)
        applied = profile_applied(profile.path, record)
        # Files written after the start that this browser applied live (the
        # exclusion list, acknowledged by its host, nothing written since)
        # need no restart.
        restart = (start is not None and files_changed_since(profile.path, start)
                   and not (applied and live_applied(profile.path, record, key)))
        group_key = (profile.family, profile.variant, profile.root)
        group = by_key.get(group_key)
        if group is None:
            group = {"family": profile.family, "variant": profile.variant,
                     "root": tilde_path(profile.root, env), "running": False,
                     "restart_needed": False, "profiles": []}
            by_key[group_key] = group
            browsers.append(group)
        group["running"] = group["running"] or running
        group["restart_needed"] = group["restart_needed"] or restart
        comp = record["companion"] if record is not None else None
        cstate = companion_state(profile.path, profile.family, profile.variant, comp, enabled,
                                 comp is not None and comp["dropped"] is not None, env=env,
                                 signed=comp is not None and comp["signed"])
        if cstate in COMPANION_DEPOSITED and running \
                and companion_outdated(rdir, instance_browser_pid(key)):
            cstate = COMPANION_OUTDATED
        states.append(cstate)
        group["profiles"].append({
            "id": profile.id, "name": profile.name, "path": tilde_path(profile.path, env),
            "default": bool(profile.default), "running": running, "restart_needed": restart,
            "applied": applied, "companion": cstate,
        })
        if profile.family == "zen" and zen_transparency(profile.path):
            warnings.append(zen_warning(profile.id))
        if glass["active"] and settings["pagesTransparent"] and resist_fingerprinting(profile.path, profile.family):
            warnings.append(rfp_warning(profile.family, profile.id))

    held = []
    if niri["rule"] and not glass["active"]:
        held = glass_holders(state)
        if not held:
            warnings.append(make_warning(
                WARN_RULE_STALE, "the niri opacity rule is no longer needed; the next sync removes it"))
    for pid, record, lstate in held:
        message = "the niri opacity rule stays until this browser restarts"
        if lstate != LOCK_RUNNING:
            message += " (its lock state is unknown: it may still be running)"
        warnings.append(make_warning(WARN_RULE_HELD, message, record["family"], pid))
    live = companion_host_pids(rdir)
    hosts = len(live)
    if not enabled:
        summary = "off"
    elif any(not companion_outdated(rdir, pid) for pid in live):
        # A host whose add-on speaks another protocol relays nothing: the
        # browser needs one more restart (waiting_restart).
        summary = "connected"
    elif any(st in (COMPANION_PENDING, COMPANION_INSTALLED, COMPANION_OUTDATED) for st in states):
        summary = "waiting_restart"
    elif COMPANION_DISABLED in states:
        summary = "disabled"
    elif COMPANION_REMOVED in states:
        summary = "removed"
    else:
        summary = "unavailable"
    doc = collections.OrderedDict([
        ("version", VERSION),
        ("glass", glass),
        ("niri", niri),
        ("companion", collections.OrderedDict([
            ("enabled", enabled), ("state", summary), ("hosts", hosts),
            ("manifest", _manifest_is_ours(native_manifest_path(env)))])),
        ("restart_needed", bool(held) or any(b["restart_needed"] for b in browsers)),
        ("browsers", browsers),
        ("warnings", warnings),
    ])
    last = state.get("last_sync")
    return doc, settings, folders, list(last["warning_codes"]) if last else []


def companion_host_pids(rdir):
    """The browser pids whose native host has a socket in the runtime
    folder `rdir` and a live process (never connected to: status stays
    read-only)."""
    if rdir is None or not _runtime_dir_ours(rdir):
        return []
    try:
        names = os.listdir(rdir)
    except OSError:
        return []
    return sorted(int(m.group(1)) for m in map(_HOST_SOCKET.fullmatch, names)
                  if m and os.path.isdir("/proc/%s" % m.group(1)))


def companion_outdated(rdir, bpid):
    """True when the host of the running browser process `bpid` says the
    add-on speaks another protocol (active-<pid>.json "outdated")."""
    if rdir is None or bpid is None or not _runtime_dir_ours(rdir) \
            or not os.path.isdir("/proc/%d" % bpid):
        return False
    try:
        doc = json.loads(read_text(runtime_file(rdir, "active", bpid), limit=65536))
    except (OSError, ValueError, RecursionError):
        return False
    return isinstance(doc, dict) and doc.get("outdated") is True


def cmd_status(args, env):
    doc, _, _, _ = collect_status(env)
    _print_json(doc)
    return EXIT_OK


def _yes(value):
    return "yes" if value else "no"


def _bool_word(value):
    return "true" if value else "false"


def dms_version(env):
    """DMS's version from its VERSION file, "unknown" when not found."""
    override = env.get(ENV_DMS_SHELL_DIR) or ""
    if os.path.isabs(override):
        folders = (override,)
    else:
        folders = (os.path.join(xdg_dir("XDG_CONFIG_HOME", env), "quickshell", "dms"),) + DMS_SHELL_DIRS
    for folder in folders:
        try:
            text = read_text(os.path.join(folder, "VERSION"), limit=256).strip()
        except (OSError, ValueError):
            continue
        return text if _REPORT_VERSION.fullmatch(text) else "unknown"
    return "unknown"


def browser_version(profile):
    """The browser version that last ran `profile` (compatibility.ini), or None."""
    try:
        match = _COMPAT_VERSION.search(read_text(os.path.join(profile, COMPATIBILITY_INI), limit=65536))
    except (OSError, ValueError):
        return None
    return match.group(1) if match else None


def report_lines(doc, settings, folders, env, sync_codes=()):
    """The anonymous report (contract report_lines): versions, glass, niri,
    profile counts per browser, settings and warning codes (those of status
    then those the last full sync raised, e.g. write_failed). No path, name,
    profile id or message is ever printed."""
    glass, niri = doc["glass"], doc["niri"]
    counts = collections.OrderedDict()
    versions = collections.OrderedDict()
    for family in FAMILIES:
        for variant in VARIANTS:
            counts[(family, variant)] = [0, 0, 0]
    for browser in doc["browsers"]:
        key = (browser["family"], browser["variant"])
        for profile in browser["profiles"]:
            row = counts[key]
            row[0] += 1
            row[1] += profile["running"]
            row[2] += profile["restart_needed"]
            found = versions.setdefault(key, [])
            version = browser_version(folders[profile["id"]])
            if version is not None and version not in found:
                found.append(version)
    names = []
    for key in counts:
        if key in versions:
            found = versions[key]
            names.append("%s %s %s" % (key + ("+".join(sorted(found)) if found else "unknown",)))
    held = any(w["code"] == WARN_RULE_HELD for w in doc["warnings"])
    codes = _unique([w["code"] for w in doc["warnings"]] + list(sync_codes))
    profiles = [p for b in doc["browsers"] for p in b["profiles"]]
    lines = [
        "browserGlass report",
        "version: " + doc["version"],
        "python: %d.%d.%d" % sys.version_info[:3],
        "dms: " + dms_version(env),
        "browsers: " + (", ".join(names) or "none"),
        "glass: %s (reason %s, opacity %s, source %s, mode %s)" % (
            "active" if glass["active"] else "inactive", glass["reason"],
            format_number(glass["opacity"]), glass["opacity_source"], glass["mode"]),
        "niri: config %s, include %s, rule %s%s" % (
            _yes(niri["config"]), _yes(niri["include"]), _yes(niri["rule"]),
            " (held until a browser restarts)" if held else ""),
        "companion: %s (hosts %d, manifest %s, profiles %s)" % (
            doc["companion"]["state"], doc["companion"]["hosts"], _yes(doc["companion"]["manifest"]),
            ", ".join("%s %d" % (st, n) for st, n in sorted(collections.Counter(
                p["companion"] for p in profiles).items())) or "none"),
        "restart needed: " + _yes(doc["restart_needed"]),
        "applied: %d of %d profiles" % (sum(p["applied"] for p in profiles), len(profiles)),
        "profiles:",
    ]
    for (family, variant), (total, running, restart) in counts.items():
        if total:
            lines.append("  %s %s: %d (%d running, %d restart needed)"
                         % (family, variant, total, running, restart))
    parts = []
    for key, value in settings.items():
        if key in ("blur", "isLight", "opacity"):
            continue
        if isinstance(value, bool):
            parts.append("%s=%s" % (key, _bool_word(value)))
        elif isinstance(value, list):
            parts.append("%s=%d" % (key, len(value)))
        else:
            parts.append("%s=%s" % (key, value))
    lines.append("settings: " + " ".join(parts))
    lines.append("warnings: " + (", ".join(codes) or "none"))
    return lines


def cmd_report(args, env):
    doc, settings, folders, sync_codes = collect_status(env)
    sys.stdout.write("\n".join(report_lines(doc, settings, folders, env, sync_codes)) + "\n")
    sys.stdout.flush()
    return EXIT_OK


def cmd_sites(args, env):
    folder = args.data or os.path.join(xdg_dir("XDG_CONFIG_HOME", env), DATA_DIR_REL)
    try:
        sites = sites_load(folder)
    except (OSError, ValueError, RecursionError) as exc:
        return _fail("site styles unavailable: %s" % (getattr(exc, "strerror", None) or exc))
    _print_json(sites_list(sites))
    return EXIT_OK


def cmd_native_host(args, env):
    """Run by the browser (through the wrapper): native messaging frames on
    stdin and stdout, never a JSON line (see section native). The browser
    process is the parent: the wrapper exec()s python3."""
    return native_host(env, args.data, sys.stdin.buffer.raw, sys.stdout.buffer, os.getppid())


NIRI_IPC_TIMEOUT = 1.0          # seconds for niri to list its windows
NIRI_REPLY_MAX = 16 * 1024 * 1024


def niri_window(window_id, env):
    """The niri window `window_id` (a dict: title, app_id, pid...) as niri's
    IPC socket ($NIRI_SOCKET) lists it, or None when niri has no such
    window. Raises OSError or ValueError when niri cannot be asked."""
    path = env.get("NIRI_SOCKET")
    if not path:
        raise OSError(errno.ENOENT, "NIRI_SOCKET is not set")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(NIRI_IPC_TIMEOUT)
        sock.connect(path)
        sock.sendall(b'"Windows"\n')
        line = _socket_line(sock, NIRI_REPLY_MAX, NIRI_IPC_TIMEOUT)
    if line is None:
        raise ValueError("no answer from niri")
    reply = json.loads(line.decode("utf-8"))
    ok = reply.get("Ok") if isinstance(reply, dict) else None
    windows = ok.get("Windows") if isinstance(ok, dict) else None
    if not isinstance(windows, list):
        raise ValueError("unexpected answer from niri")
    for w in windows:
        if isinstance(w, dict) and w.get("id") == window_id and not isinstance(w.get("id"), bool):
            return w
    return None


def cmd_active_site(args, env):
    """The answers of the active_site spec, errors included, exit 0; exit 1
    only when the public suffix list cannot be read, or niri cannot be asked
    for the title of --window-id."""
    folder = args.data or os.path.join(xdg_dir("XDG_CONFIG_HOME", env), DATA_DIR_REL)
    title = args.title
    if args.window_id is not None:
        try:
            window = niri_window(args.window_id, env)
        except (OSError, ValueError) as exc:  # UnicodeDecodeError, JSONDecodeError included
            return _fail("niri window list unavailable: %s" % (
                _oserror_text(exc) if isinstance(exc, OSError) else exc))
        if window is None:  # closed meanwhile
            _print_json({"error": "no_browser"})
            return EXIT_OK
        title = window.get("title") if isinstance(window.get("title"), str) else None
    try:
        doc = active_site(args.pid, args.app_id, title, env, lambda: psl_load(folder))
    except PslError as exc:
        return _fail("public suffix list unavailable: %s" % exc)
    _print_json(doc)
    return EXIT_OK


COMMANDS = {
    "sync": cmd_sync,
    "status": cmd_status,
    "uninstall": cmd_uninstall,
    "clean-prefs": cmd_clean_prefs,
    "report": cmd_report,
    "sites": cmd_sites,
    "native-host": cmd_native_host,
    "active-site": cmd_active_site,
}


def main(argv=None, env=None):
    env = os.environ if env is None else env
    try:
        args = build_parser().parse_args(argv)
        return COMMANDS[args.command](args, env)
    except UsageError as exc:
        return _fail(str(exc), EXIT_USAGE)
    except KeyboardInterrupt:
        return _fail("interrupted")
    except (OSError, ValueError) as exc:
        return _fail("%s: %s" % (exc.__class__.__name__, getattr(exc, "strerror", None) or exc))


if __name__ == "__main__":
    sys.exit(main())
