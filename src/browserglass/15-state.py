# ============================================================================
# state
# ============================================================================

# $XDG_STATE_HOME/dms/browserGlass/
#   state.lock   flock'ed (LOCK_EX) by every mutating command (sync, uninstall)
#   state.json   STATE_VERSION document, written atomically and only when
#                its text changes (sorted keys, no timestamps), so a sync
#                that changes nothing writes nothing:
#     version         STATE_VERSION
#     profiles        {profile_id: record}
#       path, family, variant   where the profile was last seen
#       prefs_original  {pref: {"absent": true} | {"value": JS literal}}
#                       read from prefs.js on first contact
#       owned_prefs     prefs our user.js block sets
#       restore_prefs   prefs that left the block (siteTheme "none") and
#                       still wait for their original value in prefs.js
#                       (written only while the browser is closed, and
#                       done only once user.js is written: a read-only
#                       one still holds them)
#       applied_hash    hash of what the last sync wrote (None if a write failed)
#       instance        "pid:starttime" of the browser running on the profile
#                       ("?" when unknown), None when it is closed
#       glass_loaded_since_start   that browser started with glass CSS
#                       (it holds the niri rule until it restarts)
#       restart_hash    applied_hash without the exclusion list (what only a
#                       restart applies), excl_hash the exclusion list's hash
#                       (both None when applied_hash is; see profile_output)
#       live            None, or {instance, restart_hash, excl_hash, mtime}:
#                       what the running browser `instance` has, the
#                       exclusion list pushed live and acknowledged, valid
#                       while no RESTART_FILES is newer than mtime (see
#                       live_push)
#       companion       None, or {dropped, build, refused, ext_dir, seen, signed}:
#                       dropped the mtime of the add-on we deposited (None when none
#                       is), build the browser's LastVersion then, refused
#                       the LastVersion of a browser that deleted it
#                       (signing_required: no new deposit until it changes,
#                       "" when unknown), ext_dir we created extensions/,
#                       seen a sync found it registered, or found it removed
#                       by the user (gone since: removed_by_user, no new
#                       deposit until liveControl is turned off and on),
#                       signed the xpi deposited (or refused, or removed by
#                       the user) is the signed one (no
#                       xpinstall.signatures.required; Firefox
#                       release/esr/beta get it; an unsigned refusal does
#                       not stop it; its removal holds even without a
#                       signed xpi to deposit)
#     backups         {profile_id: backup record}, also kept as
#                     backup/<profile_id>/meta.json
#       path, chrome_dir (the chrome folder existed before us), ext_dir
#       (we created extensions/, as in the companion record)
#       files {name: {"existed", "mode", "sha256"}}
#       prefs_original  the profile's prefs_original at first contact:
#                       meta.json is only rewritten to add the original of
#                       a pref it lacks (a v1.0 backup: the companion
#                       prefs) or to record ext_dir, so the originals
#                       survive a lost or corrupt state.json; a backup
#                       whose originals an uninstall dropped (null) is
#                       refilled from the record at the next sync
#     niri            {"include_added", "config_eol"}
#     created_dirs    folders made for the state, removed by uninstall once
#                     empty; also kept in state-dirs.json
#     native          {"manifests", "created_dirs"}: the native messaging
#                     manifests we wrote and the folders made for them
#                     (explicit paths, uninstall never globs); the folders
#                     are also kept in native-dirs.json
#     synced          a sync ran since the last uninstall (first_run)
#     signed_xpi      None, or {mtime_ns, size, sha256, sources, problem}: the check
#                     of <plugin>/companion/<COMPANION_XPI> (_sync_xpi), for
#                     the file of that mtime_ns, size and sha256 and the extension
#                     sources of that companion_sources_key(); problem None
#                     when it holds exactly them, signed, else why not
#   native-dirs.json
#                the folders made for the native messaging manifest (a JSON
#                list), next to the host wrapper, so they survive a lost or
#                corrupt state.json; removed with the wrapper
#   state-dirs.json
#                a copy of state.created_dirs (a JSON list), read when
#                state.json is missing or corrupt; removed with the state
#                folder (a pending file carries its own copy)
#   backup/<profile_id>/{userChrome.css,userContent.css,user.js}
#                original files without any v0/v1 addition, taken once
#                before the first write, never overwritten
#   render/<key>.json
#                {"content", "problems"}: a content stylesheet rendered by a
#                sync with --plugin-dir and --data, keyed on everything it
#                depends on (_render_cache_base, _render_content_cached),
#                so a sync that changes nothing skips the gating of the site
#                styles; the RENDER_KEEP last used (written or read) are kept
#   pending/<profile_id>.json
#                written by uninstall for a profile whose prefs.js cleanup
#                waits for the browser to close: {version, path, plan
#                ([[pref, literal or null]], or null for the v0 rule applied
#                at write time), prefs_original, created_dirs}. The detached
#                cleaner removes it (and the emptied folders) once done; a
#                sync taking the profile back (re-enable while the browser
#                runs) reuses its prefs_original instead of reading prefs.js,
#                which still holds our values; a later uninstall or
#                clean-prefs picks it up again if the cleaner died. A state
#                whose only content is pending/ counts as removed.
STATE_VERSION = 1
BACKUP_META = "meta.json"
NATIVE_DIRS = "native-dirs.json"
STATE_DIRS = "state-dirs.json"
PENDING_DIR = "pending"
_PID = re.compile(r"[0-9a-f]{12}")
# Environment knobs (tests use them to stay fast).
ENV_LOCK_TIMEOUT = "BG_LOCK_TIMEOUT"   # seconds to wait for state.lock
ENV_POLL_INTERVAL = "BG_POLL_INTERVAL"  # seconds between clean-prefs probes
ENV_POLL_MAX = "BG_POLL_MAX"            # seconds before clean-prefs gives up
ENV_TERM_GRACE = "BG_TERM_GRACE"        # seconds the cleaner keeps polling after SIGTERM
ENV_SWEEP_GRACE = "BG_SWEEP_GRACE"      # seconds uninstall --if-gone waits
ENV_PLUGIN_RECHECK = "BG_PLUGIN_RECHECK"  # seconds sync --if-plugin waits to trust a missing file
DEFAULT_LOCK_TIMEOUT = 2.0
# uninstall waits longer: it runs once, unattended (plugin disabled or its
# folder deleted), and must not fail because a sync is still running.
UNINSTALL_LOCK_TIMEOUT = 120.0
# A plugin update or reinstall replaces the folder within seconds: the sweep
# waits that long before it trusts a missing plugin.json.
DEFAULT_SWEEP_GRACE = 4.0
# A git checkout deletes and recreates a modified plugin.json: sync
# --if-plugin looks again after this long before it refuses.
DEFAULT_PLUGIN_RECHECK = 0.5
DEFAULT_POLL_INTERVAL = 5.0
DEFAULT_POLL_MAX = 7 * 24 * 3600.0
# At logout or shutdown the cleaner gets SIGTERM with the browser: it then
# polls this often, for this long, to run the cleanup once the lock frees.
# Started by the plugin, it stays in the shell's service, which a restart
# stops with the browser still open and kills after its stop timeout (10 s
# for dms.service): the grace stays well below it, so a shell restart is
# never held up long (the pending file stays for the next sync).
TERM_POLL_INTERVAL = 0.2
DEFAULT_TERM_GRACE = 4.0
LOCK_RETRY_STEP = 0.05
# A stale temporary file is swept only when older than this (seconds): a
# clean-prefs running outside the state lock may own a fresh one.
STALE_TMP_AGE = 600
# Temporary files write_if_changed() leaves behind after a hard stop.
# Only our own prefix, a file name we write and the exact mkstemp alphabet.
_STALE_TMP = re.compile(
    re.escape(TMP_PREFIX)
    + r"(?:userChrome\.css|userContent\.css|user\.js|prefs\.js|dms-glass-chrome\.css|"
    r"dms-glass-content\.css|config\.kdl|dms-browser-glass\.kdl|state\.json|state-dirs\.json|"
    r"native-dirs\.json|meta\.json|"
    r"[0-9a-f]{12}\.json|[0-9a-f]{64}\.json|browserglass@companion\.xpi|browserglass\.json|native-host)"
    r"\.[a-z0-9_]{8}" + re.escape(TMP_SUFFIX))
# One user_pref line of prefs.js / user.js: name and raw value literal.
_PREF_LINE = re.compile(r'\s*user_pref\(\s*"((?:[^"\\\n]|\\.)*)"\s*,\s*(.*?)\s*\)\s*;\s*')
# A pref value literal read back from state.json, a pending file or a
# backup: only these are written to prefs.js, so no line can be injected
# (no line break, even escaped).
_PREF_LITERAL = re.compile(r'true|false|-?[0-9]{1,10}|"(?:[^"\\\r\n]|\\[^\r\n])*"')
# Files of a profile we edit, relative to the profile folder.
PROFILE_FILES = (
    (USERCHROME_CSS, os.path.join(CHROME_DIR, USERCHROME_CSS)),
    (USERCONTENT_CSS, os.path.join(CHROME_DIR, USERCONTENT_CSS)),
    (USER_JS, USER_JS),
)
_FILE_IMPORT = {USERCHROME_CSS: V1_IMPORT_CHROME, USERCONTENT_CSS: V1_IMPORT_CONTENT}
_V0_GLASS_PREFIX = V0_CSS_HEADER_GLASS.split("{opacity}")[0]
_V1_GLASS_MARK = "/* glass active"

WARN_WRITE_FAILED = "write_failed"
WARN_READ_FAILED = "read_failed"
WARN_DATA_UNAVAILABLE = "data_unavailable"
WARN_SITE_STYLE = "site_style_invalid"
WARN_STATE_CORRUPT = "state_corrupt"
WARN_BACKUP_FAILED = "backup_failed"
WARN_BACKUP_KEPT = "backup_kept"
WARN_FORK_FAILED = "fork_failed"
WARN_PROFILE_MISSING = "profile_missing"
WARN_DANGLING_LINK = "dangling_link"
WARN_STATE_UNAVAILABLE = "state_unavailable"
WARN_SIGNED_XPI = "signed_xpi_unusable"


class StateBusy(Exception):
    """state.lock is held by another browserGlass command."""


class StateNewer(Exception):
    """state.json was written by a newer browserGlass: never overwrite it."""


def env_seconds(env, name, default):
    """A positive number of seconds from `env`[name], else `default`."""
    try:
        value = float(env.get(name, ""))
    except (TypeError, ValueError):
        return default
    return value if math.isfinite(value) and value >= 0 else default


def state_dir(env=None):
    return os.path.join(xdg_dir("XDG_STATE_HOME", env), STATE_DIR_REL)


def v0_cache_dir(env=None):
    return os.path.join(xdg_dir("XDG_CACHE_HOME", env), V0_CACHE_REL)


def pyc_cache_dir(env=None):
    return os.path.join(xdg_dir("XDG_CACHE_HOME", env), PYC_CACHE_REL)


def niri_dir(env=None):
    return os.path.join(xdg_dir("XDG_CONFIG_HOME", env), NIRI_DIR_REL)


def make_dirs_tracked(path, mode=0o700):
    """os.makedirs(path) returning the folders it created, top first."""
    missing = []
    current = os.path.abspath(path)
    while not os.path.isdir(current):
        missing.append(current)
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    created = []
    for folder in reversed(missing):
        try:
            os.mkdir(folder, mode)
        except FileExistsError:
            continue
        created.append(folder)
    return created


def state_lock(folder, env=None, default_timeout=DEFAULT_LOCK_TIMEOUT):
    """An fd holding flock(LOCK_EX) on `folder`/state.lock.

    Non-blocking attempts every LOCK_RETRY_STEP for $BG_LOCK_TIMEOUT seconds
    (else `default_timeout`), then StateBusy. The lock file is checked to still be the one at the path
    once locked (uninstall removes it while a sync waits). Raises OSError.
    """
    env = os.environ if env is None else env
    path = os.path.join(folder, STATE_LOCK)
    deadline = time.monotonic() + env_seconds(env, ENV_LOCK_TIMEOUT, default_timeout)
    while True:
        try:
            fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
        except FileNotFoundError:
            make_dirs_tracked(folder)
            if not os.path.isdir(folder):
                # A dangling symlink (or a file) in the way: mkdir can never succeed.
                raise FileNotFoundError(errno.ENOENT, "state folder cannot be created", folder)
            continue
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            os.close(fd)
            if exc.errno not in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES):
                raise
            if time.monotonic() >= deadline:
                raise StateBusy()
            time.sleep(LOCK_RETRY_STEP)
            continue
        try:
            same = os.stat(path, follow_symlinks=False).st_ino == os.fstat(fd).st_ino
        except FileNotFoundError:
            same = False
        if same:
            return fd
        os.close(fd)


def new_state(synced=False):
    return {"version": STATE_VERSION, "profiles": {}, "backups": {},
            "niri": {"include_added": False, "config_eol": True}, "created_dirs": [],
            "native": {"manifests": [], "created_dirs": []},
            "synced": synced, "last_sync": None, "signed_xpi": None}


# Settings whose effect last_sync["glass"] already records (blur and isLight
# through reason and mode, opacity through glass.opacity): left out, so a
# change that alters no output (the slider moved while the override is off)
# leaves state.json untouched.
_LAST_SYNC_SKIP = ("blur", "isLight", "opacity")
_WARNING_CODE = re.compile(r"[a-z][a-z0-9_]{0,63}")
OPACITY_SOURCES = ("dms", "override", "forced", "default")


def last_sync_record(settings, glass, warnings, darken=None):
    """state.json "last_sync": what the last FULL sync (no --profile)
    decided, shown by status and report so that they describe what is on
    disk: the settings that change the output (minus _LAST_SYNC_SKIP), the
    status.glass document and the warning codes of that sync. A sync whose
    settings differ but whose output is the same still rewrites state.json
    when one of the recorded settings (excluded, disabledStyles...) changed.
    "darken" is the flag that sync pushed (live_darken(); None: derived
    from `settings` and glass["active"]), read back by a starting host."""
    if darken is None:
        darken = live_darken(settings, glass["active"])
    return {"settings": {k: v for k, v in settings.items() if k not in _LAST_SYNC_SKIP},
            "glass": dict(glass),
            "warning_codes": _unique(w["code"] for w in warnings),
            "darken": darken is True}


def _norm_glass(value):
    if not isinstance(value, dict):
        return None
    active, reason, opacity = value.get("active"), value.get("reason"), value.get("opacity")
    source, surface, mode = value.get("opacity_source"), value.get("surface"), value.get("mode")
    if not isinstance(active, bool) or reason not in REASONS or (reason == "active") != active:
        return None
    if isinstance(opacity, bool) or not isinstance(opacity, (int, float)) \
            or not math.isfinite(opacity) or not 0.0 <= opacity <= 1.0:
        return None
    if source not in OPACITY_SOURCES or mode not in MODES or not isinstance(surface, str) \
            or not re.fullmatch(r"#[0-9a-f]{6}", surface):
        return None
    return collections.OrderedDict([
        ("active", active), ("reason", reason), ("opacity", float(opacity)),
        ("opacity_source", source), ("surface", surface), ("mode", mode)])


def _norm_last_sync(value):
    """last_sync_record() read back from state.json; None when unusable."""
    if not isinstance(value, dict) or not isinstance(value.get("settings"), dict):
        return None
    glass = _norm_glass(value.get("glass"))
    if glass is None:
        return None
    settings = settings_from_json(value["settings"])
    codes = value.get("warning_codes")
    codes = codes if isinstance(codes, list) else []
    darken = value.get("darken")
    if not isinstance(darken, bool):
        # an older state: the same condition, from what it recorded
        darken = live_darken(settings, glass["active"])
    return {"settings": {k: v for k, v in settings.items() if k not in _LAST_SYNC_SKIP},
            "glass": glass,
            "warning_codes": _unique(c for c in codes
                                     if isinstance(c, str) and _WARNING_CODE.fullmatch(c))[:32],
            "darken": darken}


def _norm_prefs_original(value):
    out = {}
    if isinstance(value, dict):
        for pref in PREFS:
            item = value.get(pref)
            if (isinstance(item, dict) and isinstance(item.get("value"), str)
                    and _PREF_LITERAL.fullmatch(item["value"])):
                out[pref] = {"value": item["value"]}
            elif isinstance(item, dict):
                out[pref] = {"absent": True}
    return out


def _norm_pref_list(value):
    if not isinstance(value, list):
        return []
    return [p for p in PREFS if p in value]


def _norm_str(value):
    return value if isinstance(value, str) else None


def _norm_live(value):
    """A profile record's "live" field read back; None when unusable."""
    if not isinstance(value, dict):
        return None
    out = {key: value.get(key) for key in ("instance", "restart_hash", "excl_hash")}
    if not all(isinstance(v, str) for v in out.values()):
        return None
    mtime = value.get("mtime")
    if not isinstance(mtime, (int, float)) or isinstance(mtime, bool):
        return None
    try:
        mtime = float(mtime)  # an int too large for a float raises
    except OverflowError:
        return None
    if not math.isfinite(mtime):
        return None
    out["mtime"] = mtime
    return out


def _norm_record(value):
    if not isinstance(value, dict) or not _abs_path(value.get("path")):
        return None
    family = value.get("family")
    variant = value.get("variant")
    instance = value.get("instance")
    applied = value.get("applied_hash")
    return {
        "path": value["path"],
        "family": family if family in FAMILIES else None,
        "variant": variant if variant in VARIANTS else None,
        "prefs_original": _norm_prefs_original(value.get("prefs_original")),
        "owned_prefs": _norm_pref_list(value.get("owned_prefs")),
        "restore_prefs": _norm_pref_list(value.get("restore_prefs")),
        "applied_hash": applied if isinstance(applied, str) else None,
        "instance": instance if isinstance(instance, str) else None,
        "glass_loaded_since_start": value.get("glass_loaded_since_start") is True,
        "restart_hash": _norm_str(value.get("restart_hash")),
        "excl_hash": _norm_str(value.get("excl_hash")),
        "live": _norm_live(value.get("live")),
        "companion": _norm_companion(value.get("companion")),
    }


def _norm_companion(value):
    if not isinstance(value, dict):
        return None
    dropped = value.get("dropped")
    if isinstance(dropped, bool) or not isinstance(dropped, (int, float)):
        dropped = None
    else:
        try:
            dropped = float(dropped)
        except OverflowError:
            dropped = None
        if dropped is not None and not math.isfinite(dropped):
            dropped = None
    return {"dropped": dropped, "build": _norm_str(value.get("build")),
            "refused": _norm_str(value.get("refused")), "ext_dir": value.get("ext_dir") is True,
            "seen": value.get("seen") is True, "signed": value.get("signed") is True}


def _norm_signed_xpi(value):
    if not isinstance(value, dict):
        return None
    out = {}
    for key in ("mtime_ns", "size"):
        item = value.get(key)
        if isinstance(item, bool) or not isinstance(item, int):
            return None
        out[key] = item
    for key in ("sha256", "sources"):
        if not isinstance(value.get(key), str):
            return None
    problem = value.get("problem")
    if problem is not None and not isinstance(problem, str):
        return None
    out["sha256"] = value["sha256"]
    out["sources"] = value["sources"]
    out["problem"] = problem
    return out


def _abs_path(value):
    """True for a usable absolute path string (no NUL, which os calls reject)."""
    return isinstance(value, str) and "\x00" not in value and os.path.isabs(value)


def _abs_paths(value):
    return [d for d in value if _abs_path(d)] if isinstance(value, list) else []


def _norm_backup(value):
    if not isinstance(value, dict) or not isinstance(value.get("files"), dict):
        return None
    files = {}
    for name, _ in PROFILE_FILES:
        item = value["files"].get(name)
        if not isinstance(item, dict):
            continue
        mode = item.get("mode")
        digest = item.get("sha256")
        files[name] = {
            "existed": item.get("existed") is True,
            "mode": (mode if isinstance(mode, int) and not isinstance(mode, bool)
                     and 0 <= mode <= 0o777 else None),
            "sha256": digest if isinstance(digest, str) else None,
        }
    path = value.get("path")
    originals = value.get("prefs_original")
    return {"path": path if _abs_path(path) else None,
            "chrome_dir": value.get("chrome_dir") is True, "ext_dir": value.get("ext_dir") is True,
            "companion_removed": value.get("companion_removed") is True, "files": files,
            "prefs_original": _norm_prefs_original(originals) if isinstance(originals, dict) else None}


def state_load(folder, warnings):
    """(state, existed) from `folder`/state.json. A missing file gives a new
    state (existed False); an unreadable or corrupt one a new state plus a
    "state_corrupt" warning (existed True; the profile records are then
    rebuilt from backup/*/meta.json, created_dirs from STATE_DIRS). Unknown
    fields are dropped. A file of a newer STATE_VERSION raises StateNewer:
    it is never overwritten."""
    path = os.path.join(folder, STATE_FILE)
    try:
        doc = json.loads(read_text(path))
    except FileNotFoundError:
        return _state_dirs_load(folder, new_state()), False
    except (OSError, ValueError, RecursionError) as exc:
        warnings.append(make_warning(WARN_STATE_CORRUPT, "state.json unusable, starting afresh (%s)"
                                     % (getattr(exc, "strerror", None) or exc.__class__.__name__)))
        return _state_dirs_load(folder, new_state(synced=True)), True
    state = new_state(synced=True)
    version = doc.get("version") if isinstance(doc, dict) else None
    if isinstance(version, int) and not isinstance(version, bool) and version > STATE_VERSION:
        raise StateNewer(version)
    if version != STATE_VERSION:
        warnings.append(make_warning(WARN_STATE_CORRUPT, "state.json has an unknown layout, starting afresh"))
        return _state_dirs_load(folder, state), True
    state["synced"] = doc.get("synced") is not False
    for key, norm in (("profiles", _norm_record), ("backups", _norm_backup)):
        items = doc.get(key)
        for pid, value in (items.items() if isinstance(items, dict) else ()):
            value = norm(value)
            if value is not None and _PID.fullmatch(pid):
                state[key][pid] = value
    niri = doc.get("niri")
    if isinstance(niri, dict):
        state["niri"]["include_added"] = niri.get("include_added") is True
        state["niri"]["config_eol"] = niri.get("config_eol") is not False
    created = doc.get("created_dirs")
    if isinstance(created, list):
        state["created_dirs"] = _abs_paths(created)
    native = doc.get("native")
    if isinstance(native, dict):
        state["native"] = {"manifests": _abs_paths(native.get("manifests")),
                           "created_dirs": _abs_paths(native.get("created_dirs"))}
    state["last_sync"] = _norm_last_sync(doc.get("last_sync"))
    state["signed_xpi"] = _norm_signed_xpi(doc.get("signed_xpi"))
    return state, True


def state_text(state):
    return json.dumps(state, sort_keys=True, indent=1) + "\n"


def state_save(folder, state, warnings):
    """Write state.json when its text changed; a failure is a warning.
    Returns True when state.json holds `state` afterwards."""
    path = os.path.join(folder, STATE_FILE)
    text = state_text(state)
    before = len(warnings)
    try:
        write_if_changed(path, text, warnings, mode=0o600)
    except OSError as exc:
        warnings.append(make_warning(WARN_WRITE_FAILED, "state.json not written: %s"
                                     % (exc.strerror or exc)))
    saved = len(warnings) == before
    if saved:
        _state_dirs_save(folder, state["created_dirs"], warnings)
    return saved


def _state_dirs_load(folder, state):
    """`state` with the folders kept in STATE_DIRS added to its
    created_dirs (state.json missing or corrupt)."""
    try:
        doc = json.loads(read_text(os.path.join(folder, STATE_DIRS), limit=65536))
    except (OSError, ValueError, RecursionError):
        return state
    for path in _abs_paths(doc):
        if path not in state["created_dirs"]:
            state["created_dirs"].append(path)
    return state


def _state_dirs_save(folder, created_dirs, warnings):
    """Keep `created_dirs` in STATE_DIRS, removed when there are none."""
    path = os.path.join(folder, STATE_DIRS)
    created_dirs = sorted(set(_abs_paths(list(created_dirs))))
    try:
        if created_dirs:
            write_if_changed(path, state_text(created_dirs), warnings, mode=0o600, make_dirs=False)
        else:
            _remove_file(path)
    except OSError as exc:
        warnings.append(make_warning(WARN_WRITE_FAILED, "%s not written: %s"
                                     % (STATE_DIRS, _oserror_text(exc))))


def backup_records(sdir, state):
    """Add to state["backups"] the backup/<pid>/meta.json records it lacks
    (state.json lost, corrupt or from before the backup)."""
    try:
        names = os.listdir(os.path.join(sdir, BACKUP_DIR))
    except OSError:
        return
    for pid in sorted(names):
        if not _PID.fullmatch(pid) or pid in state["backups"]:
            continue
        try:
            record = _norm_backup(json.loads(read_text(os.path.join(backup_folder(sdir, pid), BACKUP_META))))
        except (OSError, ValueError, RecursionError):
            record = None
        if record is not None:
            state["backups"][pid] = record


