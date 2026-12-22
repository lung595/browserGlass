# ---- pending prefs.js cleanups (deferred while the browser runs) -------------

def pending_folder(sdir):
    return os.path.join(sdir, PENDING_DIR)


def pending_file(sdir, pid):
    return os.path.join(pending_folder(sdir), pid + ".json")


def _norm_plan(value):
    if not isinstance(value, list):
        return None
    plan = []
    for item in value:
        if (isinstance(item, list) and len(item) == 2 and item[0] in PREFS
                and (item[1] is None
                     or isinstance(item[1], str) and _PREF_LITERAL.fullmatch(item[1]))):
            plan.append((item[0], item[1]))
    return plan


def _norm_pending(value):
    if not isinstance(value, dict) or value.get("version") != STATE_VERSION:
        return None
    if not _abs_path(value.get("path")):
        return None
    originals = value.get("prefs_original")
    created = value.get("created_dirs")
    return {
        "path": value["path"],
        "plan": _norm_plan(value.get("plan")),
        "prefs_original": _norm_prefs_original(originals) if isinstance(originals, dict) else None,
        "created_dirs": _abs_paths(created),
    }


def pending_load(sdir):
    """{pid: pending record} of `sdir`/pending/ (unusable files are ignored)."""
    out = {}
    try:
        names = os.listdir(pending_folder(sdir))
    except OSError:
        return out
    for name in sorted(names):
        pid = name[:-len(".json")]
        if not name.endswith(".json") or not _PID.fullmatch(pid):
            continue
        try:
            record = _norm_pending(json.loads(read_text(os.path.join(pending_folder(sdir), name))))
        except (OSError, ValueError, RecursionError):
            record = None
        if record is not None:
            out[pid] = record
    return out


def pending_text(path, plan, originals, created_dirs):
    return state_text({
        "version": STATE_VERSION, "path": path,
        "plan": None if plan is None else [list(item) for item in plan],
        "prefs_original": originals, "created_dirs": sorted(set(created_dirs)),
    })


def pending_drop(sdir, pid, created_dirs=(), tidy=True):
    """Remove pending/<pid>.json; with `tidy` also the folders it leaves
    empty: pending/, the state folder and `created_dirs` (deepest first)."""
    try:
        os.unlink(pending_file(sdir, pid))
    except FileNotFoundError:
        pass
    _rmdir_quiet(pending_folder(sdir))
    if tidy:
        _rmdir_quiet(sdir)
        for folder in sorted(set(created_dirs), key=len, reverse=True):
            _rmdir_quiet(folder)


def _rmdir_quiet(path):
    try:
        os.rmdir(path)
    except (OSError, ValueError):
        pass


# ---- profile files ------------------------------------------------------------

def strip_ours(name, text):
    """`text` of the profile file `name` without any v0 or v1 addition."""
    if name == USER_JS:
        return strip_block(text)
    return strip_import(text, _FILE_IMPORT[name])


def apply_ours(name, text, block):
    """`text` of the profile file `name` with our v1 addition."""
    if name == USER_JS:
        return replace_block(text, block)
    return ensure_import(text, _FILE_IMPORT[name])


def read_optional(path, limit=READ_LIMIT):
    """read_text(path, limit), or None when the file does not exist. Raises OSError."""
    try:
        return read_text(path, limit)
    except FileNotFoundError:
        return None


def css_has_glass(text):
    """True when a generated chrome stylesheet (v0 or v1) carries glass."""
    if not text:
        return False
    return text.startswith(_V0_GLASS_PREFIX) or _V1_GLASS_MARK in text


def _sha256(text):
    return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()


def backup_folder(sdir, pid):
    return os.path.join(sdir, BACKUP_DIR, pid)


def backup_take(sdir, pid, path, texts, prefs_original=None):
    """Back up the profile files (`texts`: {name: current text or None})
    without our additions into backup/<pid>/, once, with the profile's
    `prefs_original` in meta.json. Returns the backup record. Raises
    OSError."""
    folder = backup_folder(sdir, pid)
    meta_path = os.path.join(folder, BACKUP_META)
    if os.path.isdir(folder):
        try:
            record = _norm_backup(json.loads(read_text(meta_path)))
        except FileNotFoundError:
            # A hard stop before meta.json was written: profile files are
            # only written once the backup is complete, so this folder
            # protects nothing yet and is taken again.
            shutil.rmtree(folder)
            record = False
        except (OSError, ValueError, RecursionError):
            record = None
        if record:
            return record  # never overwrite an existing backup
        if record is None:
            raise OSError(errno.EEXIST, "backup folder without a usable %s" % BACKUP_META, folder)
    files = {}
    originals = {}
    for name, rel in PROFILE_FILES:
        text = texts.get(name)
        if text is None:
            files[name] = {"existed": False, "mode": None, "sha256": None}
            continue
        original = strip_ours(name, text)
        if original != text and not original.strip():
            # Only our addition: v0 created the file.
            files[name] = {"existed": False, "mode": None, "sha256": None}
            continue
        mode = stat.S_IMODE(os.stat(os.path.join(path, rel)).st_mode)
        files[name] = {"existed": True, "mode": mode, "sha256": _sha256(original)}
        originals[name] = original
    chrome = os.path.join(path, CHROME_DIR)
    chrome_dir = False
    if os.path.isdir(chrome):
        # The user's folder (even empty) unless only v0 made it.
        ours = {CHROME_CSS_NAME, CONTENT_CSS_NAME}
        entries = os.listdir(chrome)
        chrome_dir = not entries
        for entry in entries:
            if entry in (USERCHROME_CSS, USERCONTENT_CSS):
                if files[entry]["existed"]:
                    chrome_dir = True
            elif entry not in ours:
                chrome_dir = True
    record = {"path": path, "chrome_dir": chrome_dir, "ext_dir": False, "companion_removed": False,
              "files": files, "prefs_original": prefs_original}
    os.makedirs(os.path.join(sdir, BACKUP_DIR), mode=0o700, exist_ok=True)
    os.mkdir(folder, 0o700)
    try:
        for name, original in originals.items():
            write_if_changed(os.path.join(folder, name), original, mode=0o600, make_dirs=False)
        write_if_changed(meta_path, state_text(record), mode=0o600, make_dirs=False)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return record


def backup_read(sdir, pid, name, record):
    """The backed-up original text of `name`, or None when it is unusable."""
    item = record["files"].get(name)
    if not item or not item["existed"]:
        return None
    try:
        text = read_text(os.path.join(backup_folder(sdir, pid), name), limit=None)
    except (OSError, ValueError):
        return None
    if item["sha256"] is not None and _sha256(text) != item["sha256"]:
        return None
    return text


