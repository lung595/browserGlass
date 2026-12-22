# ---- uninstall ----------------------------------------------------------------

def _remove_file(path):
    """Delete a file we own; True when it was there."""
    try:
        os.unlink(path)
        return True
    except (FileNotFoundError, ValueError):
        return False


def _uninstall_file(ctx, profile_path, pid, family, name, rel, backup):
    """Put one profile file back. Returns (removed, restored, done): `done`
    is False when the file still needs work (skipped as read-only)."""
    warnings = ctx["warnings"]
    path = os.path.join(profile_path, rel)
    current = read_optional(path)
    if current is None:
        return False, False, True
    stripped = strip_ours(name, current)
    removed = stripped != current
    item = backup["files"].get(name) if backup else None
    if item is not None and item["existed"]:
        original = backup_read(ctx["sdir"], pid, name, backup)
        if original is not None and stripped in (original, strip_ours(
                name, apply_ours(name, original, ctx["any_block"]))):
            if current != original and not write_if_changed(path, original, warnings, family, pid,
                                                            make_dirs=False):
                return False, False, False  # read-only: the user's choice, keep its mode
            if item["mode"] is not None:
                target = os.path.realpath(path)
                if stat.S_IMODE(os.stat(target).st_mode) != item["mode"]:
                    os.chmod(target, item["mode"] & 0o777)
            return removed, original != stripped, True
        ctx["keep_backup"].add(pid)
        if removed:
            warnings.append(make_warning(
                WARN_BACKUP_KEPT, "%s was edited since the backup; our lines were removed and the "
                "original kept in the state folder" % name, family, pid))
    if not removed:
        return False, False, True
    if not stripped.strip() and not os.path.islink(path):
        _remove_file(path)
    elif not write_if_changed(path, stripped, warnings, family, pid, make_dirs=False):
        return False, False, False
    return True, False, True


def _uninstall_profile(ctx, pid, path, family):
    """Remove our traces from one profile. Returns (removed, restored, done,
    traces): `done` is False when something was left (a warning says what)."""
    warnings = ctx["warnings"]
    backup = ctx["state"]["backups"].get(pid)
    removed = restored = False
    done = True
    chrome = os.path.join(path, CHROME_DIR)
    record = ctx["state"]["profiles"].get(pid)
    if os.path.islink(chrome) and not os.path.exists(chrome) and (
            (backup is not None and backup["chrome_dir"])
            or (record is not None and record["applied_hash"] is not None)):
        # A chrome/ link that broke after a sync wrote through it: our
        # files may sit at its missing target, out of reach. The profile
        # stays unfinished so its record and backup wait for a retry.
        warnings.append(make_warning(WARN_DANGLING_LINK, "%s is a dangling symlink, its files "
                                     "were left unchanged" % CHROME_DIR, family, pid))
        done = False
    for name in (CHROME_CSS_NAME, CONTENT_CSS_NAME):
        try:
            if _remove_file(os.path.join(chrome, name)):
                removed = True
        except OSError as exc:
            warnings.append(make_warning(WARN_WRITE_FAILED, "%s not removed: %s"
                                         % (name, _oserror_text(exc)), family, pid))
            done = False
    traces = removed or not done
    for name, rel in PROFILE_FILES:
        before = len(warnings)
        try:
            r, s, ok = _uninstall_file(ctx, path, pid, family, name, rel, backup)
        except (OSError, ValueError) as exc:
            warnings.append(make_warning(WARN_WRITE_FAILED, "%s not cleaned: %s"
                                         % (name, _oserror_text(exc)), family, pid))
            r = s = False
            ok = False
        if not ok or any(w["code"] != WARN_BACKUP_KEPT for w in warnings[before:]):
            done = False
            traces = True
        removed = removed or r
        restored = restored or s
        traces = traces or r
    # chrome/ goes only when we made it: the backup says it was not there
    # (or held only v0 files); without a backup, only when we left traces.
    if (backup is not None and not backup["chrome_dir"]) or (backup is None and removed):
        _rmdir_quiet(chrome)
    return removed, restored, done, traces


def _uninstall_plan(ctx, pid, path, record, traces, userjs_text):
    """(plan, originals) of the prefs.js cleanup of one profile. `plan` is
    a list, None for the v0 rule applied when the file is written, or [].
    `userjs_text` is user.js as it was before uninstall stripped it."""
    if record is not None:
        return (prefs_plan_record(record, set(record["owned_prefs"]) | set(record["restore_prefs"])),
                record["prefs_original"])
    pend = ctx["pending"].get(pid)
    if pend is not None:
        return pend["plan"], pend["prefs_original"]
    backup = ctx["state"]["backups"].get(pid)
    if backup is not None and backup["prefs_original"] is not None:
        # state.json lost or corrupt: every pref may have been ours.
        # A pref missing from the originals (a v1.0 backup: the companion
        # prefs) was never recorded, so it is left alone. RFP is recorded on
        # first contact but rarely owned: only when the block still sets it,
        # else a value the user changed since would be reset.
        prefs = set(backup["prefs_original"])
        if RFP_PREF not in block_prefs(userjs_text):
            prefs.discard(RFP_PREF)
        synth = {"prefs_original": backup["prefs_original"]}
        return prefs_plan_record(synth, prefs), backup["prefs_original"]
    ours = block_prefs(userjs_text)
    if ours:
        # Nothing recorded (no backup, or one whose originals an earlier
        # uninstall dropped), but user.js held our block (read before
        # it was stripped): its values in prefs.js are ours, the companion
        # prefs and content-override 2 included (the v0 rule misses them).
        try:
            text = read_optional(os.path.join(path, PREFS_JS), PREFS_READ_LIMIT) or ""
        except (OSError, ValueError):
            text = ""
        plan = prefs_plan_lost(text, ours)
        originals = prefs_originals(text, userjs_text)
        # The guessed scope originals go in the originals too: a sync that
        # takes the profile back keeps the same guess (_first_contact_originals).
        originals.update((p, {"value": v}) for p, v in plan if v is not None)
        return plan, originals
    return (None if traces else []), None


PREF_EXT_UUIDS = "extensions.webextensions.uuids"
PREF_EXT_MIGRATED = "extensions.webextensions.ExtensionStorageIDB.migrated." + COMPANION_ID
_EXT_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
# The companion's storage folders under <profile>/storage/default/.
_EXT_STORAGE = ("moz-extension+++%s^userContextId=4294967295", "moz-extension+++%s")


def companion_residues(text):
    """(`text` (prefs.js) without what the browser recorded for the
    companion add-on, its moz-extension uuid or None). Only our own key
    leaves extensions.webextensions.uuids: the other add-ons' stay."""
    current = parse_prefs(text)
    plan = []
    uuid = None
    if PREF_EXT_MIGRATED in current:
        plan.append((PREF_EXT_MIGRATED, None))
    raw = current.get(PREF_EXT_UUIDS)
    if raw is not None:
        try:
            inner = json.loads(raw)
            doc = json.loads(inner, object_pairs_hook=collections.OrderedDict) \
                if isinstance(inner, str) else None
        except (ValueError, RecursionError):
            doc = None
        if isinstance(doc, dict) and COMPANION_ID in doc:
            value = doc.pop(COMPANION_ID)
            if isinstance(value, str) and _EXT_UUID.fullmatch(value):
                uuid = value
            literal = json.dumps(json.dumps(doc, separators=(",", ":"), ensure_ascii=False),
                                 ensure_ascii=False)
            plan.append((PREF_EXT_UUIDS, literal))
    return (prefs_restore(text, plan) if plan else text), uuid


def companion_residues_in(path):
    """The prefs.js text of the profile `path` when it holds a record of
    the companion add-on (companion_residues), else None (unreadable too)."""
    try:
        text = read_optional(os.path.join(path, PREFS_JS), PREFS_READ_LIMIT)
    except (OSError, ValueError):
        return None
    return text if text is not None and companion_residues(text)[0] != text else None


def companion_storage_remove(path, uuid):
    """Remove the companion's storage folders of the profile `path`."""
    for name in _EXT_STORAGE:
        folder = os.path.join(path, "storage", "default", name % uuid)
        if os.path.isdir(folder) and not os.path.islink(folder):
            shutil.rmtree(folder, ignore_errors=True)


_RUNTIME_ENTRY = re.compile(r"host-[0-9]{1,10}\.sock|(?:active|ack)-[0-9]{1,10}\.json")
RUNTIME_REMOVE_TRIES = 3


def runtime_remove(env):
    """Remove the runtime folder ($XDG_RUNTIME_DIR/<RUNTIME_DIR_NAME>) and
    the files of ours in it. True when it was there and went."""
    rdir = runtime_dir(env)
    if rdir is None or not _runtime_dir_ours(rdir):
        return False
    # A live host may write a file between the listing and the rmdir (it
    # sees its socket gone at its next write and stops): list again.
    for attempt in range(RUNTIME_REMOVE_TRIES):
        try:
            names = os.listdir(rdir)
        except OSError:
            return False
        for name in names:
            if _RUNTIME_ENTRY.fullmatch(name) or (name.startswith(TMP_PREFIX) and name.endswith(TMP_SUFFIX)):
                try:
                    os.unlink(os.path.join(rdir, name))
                except OSError:
                    pass
        try:
            os.rmdir(rdir)
        except OSError as exc:
            if exc.errno != errno.ENOTEMPTY or attempt == RUNTIME_REMOVE_TRIES - 1:
                return False
            continue
        return True
    return False


def _clean_prefs_now(path, plan, warnings=None, family=None, pid=None):
    """Apply `plan` (None: the v0 rule, decided on the current file) to the
    prefs.js of a free profile. Returns (changed, done). Raises OSError."""
    prefs_path = os.path.join(path, PREFS_JS)
    text = read_optional(prefs_path, PREFS_READ_LIMIT)
    if text is None:
        return False, True
    if plan is None:
        plan = prefs_plan_v0(text)
    new, uuid = companion_residues(prefs_restore(text, plan))
    if uuid is not None:
        companion_storage_remove(path, uuid)
    if new == text:
        return False, True
    sink = [] if warnings is None else warnings
    before = len(sink)
    changed = write_if_changed(prefs_path, new, sink, family, pid, make_dirs=False)
    return changed, changed or len(sink) == before


def _cleaner_lock(sdir):
    """flock on `sdir`/state.lock for the detached cleaner, never waiting:
    an fd, or None while another command holds it. Raises OSError (the
    state folder is gone: the job was taken over)."""
    fd = os.open(os.path.join(sdir, STATE_LOCK), os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if os.stat(os.path.join(sdir, STATE_LOCK), follow_symlinks=False).st_ino == os.fstat(fd).st_ino:
            return fd
    except OSError as exc:
        if exc.errno not in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES, errno.ENOENT):
            os.close(fd)
            raise
    os.close(fd)
    return None


def _clean_job(sdir, job):
    """One attempt at a deferred job: "done", "wait" or "drop"."""
    path = job["path"]
    if job["pending"] and not os.path.exists(pending_file(sdir, job["pid"])):
        return "drop"  # taken back by a sync, or done by another cleaner
    if lock_state(path) != LOCK_FREE:
        return "wait"
    # An uninstall job whose pending file could not be written ("unrecorded")
    # has no file for a sync to drop: a sync that took the profile back
    # (plugin enabled again) cancels it through its state.json record.
    unrecorded = job.get("unrecorded", False)
    fd = None
    if job["pending"] or unrecorded:
        try:
            fd = _cleaner_lock(sdir)
        except OSError:
            if job["pending"]:
                return "drop"
            # No state folder to lock (none to sync into): read it unlocked.
        else:
            if fd is None:
                return "wait"
    try:
        if job["pending"]:
            record = pending_load(sdir).get(job["pid"])
            if record is None:
                return "drop"
        elif unrecorded and _state_stamp(sdir) != job.get("state_stamp") \
                and _state_has_profile(sdir, job["pid"]):
            return "drop"
        if lock_state(path) != LOCK_FREE:
            return "wait"  # restarted meanwhile: wait for this run too
        if os.path.isdir(path):
            _, ok = _clean_prefs_now(path, job["plan"])
            if not ok:
                return "drop"  # read-only: the pending file stays for a retry
        if job["pending"]:
            pending_drop(sdir, job["pid"], record["created_dirs"], tidy=False)
            _tidy_state_dir(sdir, record["created_dirs"])
        return "done"
    except (OSError, ValueError):
        return "drop"
    finally:
        if fd is not None:
            os.close(fd)


def _state_stamp(sdir):
    """(inode, mtime, size) of `sdir`/state.json, None when missing. A sync
    replaces the file (os.replace), so a new stamp means it wrote it."""
    try:
        st = os.stat(os.path.join(sdir, STATE_FILE))
    except OSError:
        return None
    return (st.st_ino, st.st_mtime_ns, st.st_size)


def _state_has_profile(sdir, pid):
    """True when a sync recorded `pid` in `sdir`/state.json (a newer state
    counts: a newer version synced it). The records an unfinished
    uninstall keeps are saved with "synced" false and do not count."""
    try:
        state, _ = state_load(sdir, [])
    except StateNewer:
        return True
    return pid in state["profiles"] and state["synced"]


def _tidy_state_dir(sdir, created_dirs):
    """Remove the state folder once only our lock file is left in it, then
    the folders made for it (deepest first)."""
    try:
        if os.listdir(sdir) != [STATE_LOCK]:
            return
        os.unlink(os.path.join(sdir, STATE_LOCK))
    except OSError:
        return
    _rmdir_quiet(sdir)
    for folder in sorted(set(created_dirs), key=len, reverse=True):
        _rmdir_quiet(folder)


def _clean_prefs_wait(sdir, jobs, env, wake=None):
    """Poll each job ({pid, path, plan, pending}) until its browser is
    closed, re-check right before writing, then clean its prefs.js. A job
    with a pending/<pid>.json file runs under the state lock and removes
    that file once done; when the file is gone (a sync took the profile
    back) the job is dropped; an "unrecorded" job is dropped when a sync
    wrote state.json since the uninstall and recorded its profile. Gives
    up after $BG_POLL_MAX seconds, leaving the pending files for a later
    uninstall or clean-prefs. `wake` is the
    read end of the signal wakeup pipe of the detached cleaner: on SIGTERM
    or SIGHUP (logout, shutdown: the browser closes on the same signal) it
    polls every TERM_POLL_INTERVAL for $BG_TERM_GRACE seconds at most, then
    exits. Needs no file of its own (works from `python3 -I -c`)."""
    interval = env_seconds(env, ENV_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)
    deadline = time.monotonic() + env_seconds(env, ENV_POLL_MAX, DEFAULT_POLL_MAX)
    waiting = list(jobs)
    tidy = next((job["tidy"] for job in jobs if "tidy" in job), None)
    while waiting or tidy is not None:
        waiting = [job for job in waiting if _clean_job(sdir, job) == "wait"]
        if not waiting and tidy is not None and _tidy_after_jobs(sdir, tidy):
            tidy = None
        now = time.monotonic()
        if (not waiting and tidy is None) or now >= deadline:
            break
        if wake is None:
            time.sleep(interval)
        elif _wait_signal(wake, min(interval, deadline - now)):
            interval = TERM_POLL_INTERVAL
            grace = env_seconds(env, ENV_TERM_GRACE, DEFAULT_TERM_GRACE)
            deadline = min(deadline, time.monotonic() + grace)


def _wait_signal(fd, timeout):
    """Wait up to `timeout` seconds for a byte on the non-blocking signal
    wakeup pipe `fd`; drain it. True when a signal came."""
    import select
    if not select.select([fd], [], [], max(timeout, 0))[0]:
        return False
    try:
        while os.read(fd, 64):
            pass
    except OSError:
        pass  # EAGAIN: drained
    return True


def _tidy_after_jobs(sdir, created_dirs):
    """Under the state lock, remove what an uninstall left for jobs whose
    pending file could not be written: the empty pending/ folder, then the
    state folder and `created_dirs` (_tidy_state_dir). False while another
    command holds the lock."""
    try:
        fd = _cleaner_lock(sdir)
    except OSError:
        return True  # the state folder is gone: nothing left to tidy
    if fd is None:
        return False
    try:
        _rmdir_quiet(pending_folder(sdir))
        _tidy_state_dir(sdir, created_dirs)
    finally:
        os.close(fd)
    return True


def _close_inherited_fds():
    try:
        fds = [int(name) for name in os.listdir("/proc/self/fd")]
    except (OSError, ValueError):
        try:
            limit = os.sysconf("SC_OPEN_MAX")
        except (OSError, ValueError):
            limit = 65536
        os.closerange(3, max(limit, 65536))
        return
    for fd in fds:
        if fd > 2:
            try:
                os.close(fd)
            except OSError:
                pass


def _term_wakeup():
    """Catch SIGTERM and SIGHUP in the detached cleaner: each one writes a
    byte to a non-blocking pipe instead of killing it. Returns the read end
    (for _clean_prefs_wait), or None when the pipe cannot be made."""
    import signal
    try:
        rfd, wfd = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError:
        return None
    signal.set_wakeup_fd(wfd, warn_on_full_buffer=False)
    for signum in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, lambda *_: None)
    return rfd


def _spawn_clean_prefs(sdir, jobs, env):
    """Fork a detached (setsid) child running _clean_prefs_wait(jobs).
    Returns True in the parent once forked; the child never returns."""
    sys.stdout.flush()
    sys.stderr.flush()
    pid = os.fork()
    if pid:
        try:
            os.waitpid(pid, 0)  # the first child exits at once
        except OSError:
            pass
        return True
    code = 0
    try:
        os.setsid()
        os.chdir("/")  # never pin the caller's folder (a deleted plugin dir)
        null = os.open(os.devnull, os.O_RDWR)
        for fd in (0, 1, 2):
            os.dup2(null, fd)
        _close_inherited_fds()
        if os.fork():
            os._exit(0)  # the grandchild is reparented, nothing waits for us
        _clean_prefs_wait(sdir, jobs, env, _term_wakeup())
    except BaseException:
        code = 1
    finally:
        os._exit(code)


def _clear_state_dir(sdir, keep):
    """Remove the entries of `sdir` except the names in `keep`."""
    for name in os.listdir(sdir):
        if name in keep:
            continue
        full = os.path.join(sdir, name)
        if os.path.isdir(full) and not os.path.islink(full):
            shutil.rmtree(full)
        else:
            os.unlink(full)


def sync_settings_remove(env):
    """Remove $XDG_RUNTIME_DIR/<SYNC_SETTINGS_NAME> when it is a regular
    file of this user: the settings of a sync that never ran (the daemon
    went within the debounce). True when it went."""
    base = env.get("XDG_RUNTIME_DIR") or ""
    if not os.path.isabs(base):
        return False
    path = os.path.join(os.path.normpath(base), SYNC_SETTINGS_NAME)
    try:
        st = os.lstat(path)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid():
            return False
        os.unlink(path)
    except OSError:
        return False
    return True


def cmd_uninstall(args, env):
    if args.if_gone:
        # The plugin's sweep: its folder looked deleted at unload. An update
        # or a reinstall brings plugin.json back within the grace period.
        time.sleep(env_seconds(env, ENV_SWEEP_GRACE, DEFAULT_SWEEP_GRACE))
        if os.path.lexists(args.if_gone):
            return EXIT_KEPT
    warnings = []
    sdir = state_dir(env)
    state_existed = os.path.isdir(sdir)
    lock_fd = None
    if state_existed:
        try:
            lock_fd = state_lock(sdir, env, UNINSTALL_LOCK_TIMEOUT)
        except StateBusy:
            return _fail(_busy_message())
        except OSError as exc:
            # Best effort without the lock: the profiles matter more.
            warnings.append(make_warning(WARN_STATE_UNAVAILABLE, "state lock unusable, going on "
                                         "without it: %s" % _oserror_text(exc)))
    try:
        if state_existed:
            try:
                state, _ = state_load(sdir, warnings)
            except StateNewer as exc:
                return _fail(_newer_message(exc))
            backup_records(sdir, state)
        else:
            state = new_state()
        ctx = {"env": env, "sdir": sdir, "state": state, "warnings": warnings,
               "keep_backup": set(), "pending": pending_load(sdir) if state_existed else {},
               "any_block": "%s\n%s\n" % (V1_USERJS_BEGIN, V1_USERJS_END)}
        targets = collections.OrderedDict()
        for profile in find_profiles(env):
            targets[profile.id] = (profile.path, profile.family)
        known = [(pid, r["path"], r["family"]) for pid, r in sorted(state["profiles"].items())]
        known += [(pid, r["path"], None) for pid, r in sorted(ctx["pending"].items())]
        known += [(pid, b["path"], None) for pid, b in sorted(state["backups"].items())]
        for pid, path, family in known:
            if pid not in targets and path and os.path.isdir(path):
                targets[pid] = (path, family)

        removed, restored, pending, jobs, xpi_removed = [], [], [], [], []
        unfinished = set()
        deferred = {}
        for pid, (path, family) in targets.items():
            record = state["profiles"].get(pid)
            before = len(warnings)
            try:
                try:
                    userjs_text = read_optional(os.path.join(path, USER_JS))
                except (OSError, ValueError):
                    userjs_text = None
                r, s, done, traces = _uninstall_profile(ctx, pid, path, family)
                try:
                    comp = record["companion"] if record is not None else None
                    backup = state["backups"].get(pid)
                    if companion_remove(path, comp):
                        xpi_removed.append(pid)
                        if comp is None:
                            # No record says who made extensions/: ours
                            # was in it, so it goes once empty.
                            _rmdir_quiet(os.path.dirname(companion_xpi_path(path)))
                    if comp is None and backup is not None and backup["ext_dir"]:
                        _rmdir_quiet(os.path.dirname(companion_xpi_path(path)))
                except OSError as exc:
                    warnings.append(make_warning(WARN_WRITE_FAILED, "%s not removed: %s"
                                                 % (COMPANION_XPI, _oserror_text(exc)), family, pid))
                    done = False
                if record is not None and record["companion"] is not None \
                        and not record["companion"]["ext_dir"]:
                    record["companion"] = None
                plan, originals = _uninstall_plan(ctx, pid, path, record, traces, userjs_text)
                if plan == []:
                    # Only the companion's residues, if any: now, or once
                    # the browser closes (it rewrites prefs.js).
                    residues = None
                    if lock_state(path) == LOCK_FREE:
                        changed, ok = _clean_prefs_now(path, [], warnings, family, pid)
                        s = s or changed
                        done = done and ok
                    else:
                        residues = companion_residues_in(path)
                    if residues is not None:
                        # No pref of ours (no record, no trace): what
                        # prefs.js holds is the user's, should a sync take
                        # the profile back meanwhile.
                        if originals is None:
                            originals = prefs_originals(residues, None)
                        deferred[pid] = (path, [], originals)
                        pending.append(pid)
                        if not r:
                            s = True
                else:
                    if lock_state(path) == LOCK_FREE:
                        changed, ok = _clean_prefs_now(path, plan, warnings, family, pid)
                        s = s or changed
                        done = done and ok
                    else:
                        deferred[pid] = (path, plan, originals)
                        pending.append(pid)
                        if not r:
                            s = True
            except (OSError, ValueError) as exc:
                warnings.append(make_warning(WARN_WRITE_FAILED, "profile not cleaned: %s"
                                             % _oserror_text(exc), family, pid))
                r = s = False
                done = False
            if not done or any(w["code"] != WARN_BACKUP_KEPT for w in warnings[before:]):
                unfinished.add(pid)
            if r:
                removed.append(pid)
            if s:
                restored.append(pid)

        niri_changed = False
        folder = niri_dir(env)
        try:
            niri_changed = _remove_file(os.path.join(folder, NIRI_OUT_NAME))
            config_path = os.path.join(folder, NIRI_CONFIG_NAME)
            text = read_optional(config_path)
            if text is not None:
                eol = state["niri"]["config_eol"] or not state["niri"]["include_added"]
                new = niri_strip_include(text, eol)
                if new != text:
                    if write_if_changed(config_path, new, warnings, make_dirs=False):
                        niri_changed = True
        except (OSError, ValueError) as exc:
            warnings.append(make_warning(WARN_WRITE_FAILED, "niri config not cleaned: %s"
                                         % _oserror_text(exc)))
        v0_cache_removed = _remove_v0_cache(env, warnings)
        pyc = pyc_cache_dir(env)
        if os.path.isdir(pyc) and not os.path.islink(pyc):
            shutil.rmtree(pyc, ignore_errors=True)
        # The native host goes now, whatever the branch: no manifest is left
        # to start the wrapper (state.json lists every one we wrote).
        native_host_removed = native_remove(env, state, sdir, warnings)
        runtime_removed = runtime_remove(env)
        sync_settings_remove(env)

        # Deferred prefs.js cleanups are recorded in pending/<pid>.json
        # so their originals outlive the state and a killed cleaner.
        created = []
        if deferred and not state_existed:
            try:
                created = make_dirs_tracked(sdir)
            except OSError:
                created = []
        # Every record of the state folders: the state's (or STATE_DIRS'),
        # the earlier pending files' (a second uninstall, a cleaner that
        # gave up) and the folders made just now; a state.json saved below
        # keeps them all.
        created_dirs = set(state["created_dirs"]) | set(created)
        for record in ctx["pending"].values():
            created_dirs.update(record["created_dirs"])
        created_dirs = sorted(created_dirs)
        state["created_dirs"] = list(created_dirs)
        for pid, (path, plan, originals) in deferred.items():
            has_file = False
            try:
                make_dirs_tracked(pending_folder(sdir))
                has_file = write_if_changed(pending_file(sdir, pid),
                                            pending_text(path, plan, originals, created_dirs),
                                            warnings, mode=0o600) or os.path.isfile(pending_file(sdir, pid))
            except OSError as exc:
                warnings.append(make_warning(WARN_WRITE_FAILED, "pending prefs.js cleanup not recorded: %s"
                                             % _oserror_text(exc), None, pid))
            job = {"pid": pid, "path": path, "plan": plan, "pending": has_file}
            if not has_file:
                # No record to drop at the end: the cleaner tidies what it
                # can once its jobs are over, and drops the job if a sync
                # records the profile again first. The profile stays
                # unfinished, so state.json keeps its record and backup (a
                # later uninstall removes them): a sync that takes it back
                # finds the user's originals there.
                job["tidy"] = created_dirs
                job["unrecorded"] = True
                unfinished.add(pid)
            jobs.append(job)
        for pid in ctx["pending"]:
            if pid not in deferred and pid not in unfinished:
                pending_drop(sdir, pid, tidy=False)

        state_removed = False
        if os.path.isdir(sdir):
            keep_names = {STATE_LOCK, PENDING_DIR} if deferred else set()
            if unfinished or ctx["keep_backup"]:
                # Keep what a retry needs: the records and backups of the
                # unfinished profiles, the backups of edited files.
                for pid in list(state["backups"]):
                    if pid in unfinished:
                        continue
                    if pid in ctx["keep_backup"]:
                        # Its prefs were restored: meta's originals are stale.
                        state["backups"][pid]["prefs_original"] = None
                        state["backups"][pid]["companion_removed"] = False
                        _drop_meta_originals(sdir, pid, warnings)
                        continue
                    shutil.rmtree(backup_folder(sdir, pid), ignore_errors=True)
                    del state["backups"][pid]
                state["profiles"] = {p: r for p, r in state["profiles"].items() if p in unfinished}
                state["niri"] = {"include_added": False, "config_eol": True}
                state["synced"] = False
                state["signed_xpi"] = None
                state_save(sdir, state, warnings)
                shutil.rmtree(os.path.join(sdir, RENDER_DIR), ignore_errors=True)
            else:
                try:
                    _clear_state_dir(sdir, keep_names)
                    if not keep_names:
                        os.rmdir(sdir)
                    state_removed = state_existed
                except OSError as exc:
                    warnings.append(make_warning(WARN_WRITE_FAILED, "state folder not removed: %s"
                                                 % _oserror_text(exc)))
                if not keep_names:
                    for folder in sorted(set(created_dirs), key=len, reverse=True):
                        if folder != sdir:
                            _rmdir_quiet(folder)
        if jobs:
            # What the uninstall left in state.json (a stale record when the
            # state folder could not be written): only a later write by a
            # sync cancels an unrecorded job.
            stamp = _state_stamp(sdir)
            for job in jobs:
                if job.get("unrecorded"):
                    job["state_stamp"] = stamp
            try:
                _spawn_clean_prefs(sdir, jobs, env)
            except OSError as exc:
                warnings.append(make_warning(WARN_FORK_FAILED, "prefs.js cleanup after the browser "
                                             "closes could not start: %s" % _oserror_text(exc)))
    finally:
        if lock_fd is not None:
            os.close(lock_fd)
    _print_json({
        "removed": removed,
        "restored": restored,
        "pending": pending,
        "niri_changed": niri_changed,
        "state_removed": state_removed,
        "v0_cache_removed": v0_cache_removed,
        "xpi_removed": xpi_removed,
        "native_host_removed": native_host_removed,
        "runtime_removed": runtime_removed,
        "warnings": warnings,
    })
    return EXIT_OK


def _drop_meta_originals(sdir, pid, warnings):
    """Drop the prefs originals and the companion removal mark of a backup
    an uninstall keeps."""
    meta = os.path.join(backup_folder(sdir, pid), BACKUP_META)
    try:
        doc = json.loads(read_text(meta))
        if isinstance(doc, dict) and (doc.get("prefs_original") is not None
                                      or "companion_removed" in doc):
            doc["prefs_original"] = None
            doc.pop("companion_removed", None)
            write_if_changed(meta, state_text(doc), warnings, mode=0o600, make_dirs=False)
    except (OSError, ValueError, RecursionError):
        pass


def cmd_clean_prefs(args, env):
    """Wait until each profile is free, then clean its prefs.js. Prints nothing."""
    warnings = []
    sdir = state_dir(env)
    try:
        state, _ = state_load(sdir, warnings)
    except (OSError, StateNewer):
        state = new_state()
    pendings = pending_load(sdir)
    jobs = []
    for raw in args.profiles:
        path = os.path.normpath(os.path.abspath(raw))
        if not os.path.isdir(path):
            continue
        pid = profile_id(path)
        record = state["profiles"].get(pid)
        if record is not None:
            plan = prefs_plan_record(record, set(record["owned_prefs"]) | set(record["restore_prefs"]))
        elif pid in pendings:
            plan = pendings[pid]["plan"]
        else:
            plan = None
        if plan != [] or pid in pendings:  # [] still clears the companion's residues
            jobs.append({"pid": pid, "path": path, "plan": plan, "pending": pid in pendings})
    _clean_prefs_wait(sdir, jobs, env)
    return EXIT_OK


