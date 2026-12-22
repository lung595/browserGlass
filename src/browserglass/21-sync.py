# ---- per-profile output -------------------------------------------------------
#
# The stylesheets are the same for every profile; the user.js block is
# rendered per profile (userjs_prefs takes the Profile), and so are its
# prefs and the hashes. profile_output() is the one seam, and today it
# gives the same block to every profile. The companion prefs extend it:
# family and variant come with the Profile; the channel (read from the
# profile's compatibility.ini through its path), the companion state and
# the profile's original values (record["prefs_original"], for the scopes
# derived from them) need the path or the record, which _sync_profile
# passes to the seam. applied_hash_of() is the one formula of applied_hash,
# for the seam and for profile_applied() alike.
#
# Two fingerprints, besides applied_hash, tell a change a running browser
# picks up live from one that needs a restart:
#   restart_hash  every output, the content stylesheet rendered with an
#                 empty exclusion list (what only a restart applies)
#   excl_hash     the normalised exclusion list (what a live push applies)
# The bare stylesheet costs a second site styles build: it is rendered only
# when a profile's output changed. Unchanged output (same applied_hash and
# excl_hash) keeps the record's restart_hash, that of the files on disk.

def _render_content(settings, opacity, sites, off, surfaces, problems=None):
    """content_css() with the site styles of `sites` (sites_load(), None for
    none) built for `settings`; site style problems go to `problems`."""
    sites_css = ""
    if sites is not None:
        sites_css = sites_build_css(sites, settings["excluded"], settings["disabledStyles"],
                                    settings["genericStyle"], problems, live_gate(settings))
    return content_css(settings, opacity, sites_css, off, surfaces, sites)


def _render_cache_base(plugin_dir, data_dir):
    """sha256 (an object) over what the content render depends on besides
    its arguments: the version, the script's own bytes (a code change
    without a version bump), and the site style files sites_load reads.
    None when one of them cannot be read: no cache then."""
    digest = hashlib.sha256(VERSION.encode("ascii") + b"\0")
    try:
        paths = [os.path.join(plugin_dir, PROG + ".py"),
                 os.path.join(data_dir, SITES_STYLES_FILE), os.path.join(data_dir, SITES_MAPPING_FILE)]
        own = os.path.join(data_dir, SITES_OWN_DIR)
        names = sorted(n for n in os.listdir(own) if n.endswith(".css")) if os.path.isdir(own) else []
        paths += [os.path.join(own, name) for name in names]
        for path in paths:
            try:
                text = read_text(path, DATA_READ_LIMIT)
            except FileNotFoundError:
                if not path.endswith(SITES_MAPPING_FILE):  # the only optional one
                    raise
                text = "\0missing"
            digest.update(("%s\0%d\0" % (os.path.basename(path), len(text))).encode("utf-8", "surrogateescape"))
            digest.update(text.encode("utf-8", "surrogateescape"))
    except (OSError, ValueError):
        return None
    return digest


def _rendered_sites(folder, key):
    """(sites_build_css() text, its problems) found in one of the two last
    used renders of `folder` (an exclusion list makes two a sync), when its
    site blocks have the key `key`: they do not depend on the opacity nor
    the colours. ("", []) without one."""
    try:
        entries = sorted((e for e in os.scandir(folder) if e.name.endswith(".json")),
                         key=lambda e: e.stat().st_mtime, reverse=True)
        for entry in entries[:2]:
            doc = json.loads(read_text(entry.path, DATA_READ_LIMIT))
            if doc.get("sites") and doc["sites"][0] == key:
                _, start, end = doc["sites"]
                return doc["content"][start:end], list(doc["problems"])
    except (OSError, ValueError, RecursionError, AttributeError, KeyError, TypeError):
        pass
    return "", []


def _render_content_cached(cache, settings, opacity, sites, off, surfaces, problems=None):
    """_render_content(), read back from RENDER_DIR when the same inputs
    were rendered before (`cache`: None, or (folder, _render_cache_base));
    a miss renders and saves it. `sites` is None or a function that loads
    them (None when it cannot: not saved), called on a miss only. A broken
    cache is a miss, and a failed write is ignored: the cache never fails a
    sync."""
    if cache is None:
        return _render_content(settings, opacity, sites and sites(), off, surfaces, problems)
    folder, base = cache
    digest = base.copy()
    digest.update(json.dumps([settings, opacity, off, surfaces, sites is not None],
                             sort_keys=True).encode("utf-8"))
    path = os.path.join(folder, digest.hexdigest() + ".json")
    try:
        doc = json.loads(read_text(path, DATA_READ_LIMIT))
        content, found = doc["content"], doc["problems"]
        if isinstance(content, str) and isinstance(found, list) and all(isinstance(p, str) for p in found):
            if problems is not None:
                problems.extend(found)
            try:
                os.utime(path)  # a hit is recent use: pruning keeps the last used, not the last written
            except OSError:
                pass
            return content
    except (OSError, ValueError, RecursionError, KeyError, TypeError):
        pass
    loaded = sites and sites()
    digest = base.copy()
    digest.update(json.dumps([settings["excluded"], settings["disabledStyles"], settings["genericStyle"],
                              live_gate(settings)]).encode("utf-8"))
    sites_key = digest.hexdigest()
    sites_css, found = _rendered_sites(folder, sites_key) if loaded else ("", [])
    if loaded and not sites_css:
        sites_css = sites_build_css(loaded, settings["excluded"], settings["disabledStyles"],
                                    settings["genericStyle"], found, live_gate(settings))
    content = content_css(settings, opacity, sites_css, off, surfaces, loaded)
    if problems is not None:
        problems.extend(found)
    if sites is not None and loaded is None:
        return content
    start = content.find(sites_css) if sites_css else -1
    doc = {"content": content, "problems": found,
           "sites": [sites_key, start, start + len(sites_css)] if start >= 0 else None}
    try:
        os.makedirs(folder, mode=0o700, exist_ok=True)
        write_if_changed(path, json.dumps(doc), mode=0o600, make_dirs=False)
        names = sorted((e for e in os.scandir(folder) if e.name.endswith(".json") and e.is_file()),
                       key=lambda e: e.stat().st_mtime, reverse=True)
        for entry in names[RENDER_KEEP:]:
            os.unlink(entry.path)
    except OSError:
        pass
    return content


def sync_base(settings, opacity, off, chrome, content, restart_content=None):
    """The profile-independent part of what sync writes, for profile_output().

    `restart_content` is the content stylesheet rendered with the same
    inputs but an empty exclusion list, or a function without arguments
    that renders it (called at most once, only when a profile needs it);
    None: `content`, which is it when the list is empty. restart_hash is
    computed from it, so a change of the exclusion list alone never
    changes restart_hash, whatever the renderers make of the list."""
    if restart_content is None:
        restart_content = content
    return {
        "settings": settings, "opacity": opacity, "off": off,
        "chrome": chrome, "content": content,
        "hash_prefix": _hash_prefix(chrome, content),
        "restart_content": restart_content, "restart_prefix": None,
        "excl_hash": _sha256("\n".join(sorted(settings["excluded"])))[:16],
    }


def _hash_prefix(chrome, content):
    """sha256 state after "chrome\0content\0": a profile only adds its block."""
    return hashlib.sha256(("%s\0%s\0" % (chrome, content)).encode("utf-8", "surrogateescape"))


def _prefix_hash(prefix, text):
    digest = prefix.copy()
    digest.update(text.encode("utf-8", "surrogateescape"))
    return digest.hexdigest()[:16]


def applied_hash_of(chrome, content, block, prefix=None):
    """applied_hash of the stylesheets `chrome`, `content` and the user.js
    block `block`: sha256 of "chrome\0content\0block", first 16 hex digits.
    `prefix` is _hash_prefix(chrome, content) when already computed."""
    return _prefix_hash(prefix if prefix is not None else _hash_prefix(chrome, content), block)


def _restart_prefix(base):
    """_hash_prefix() of the chrome and the bare content stylesheet,
    rendered on first use."""
    if base["restart_prefix"] is None:
        content = base["restart_content"]
        if callable(content):
            content = content()
        base["restart_prefix"] = _hash_prefix(base["chrome"], content)
    return base["restart_prefix"]


def profile_output(base, profile, record=None, companion=None, guard=(), signed=False,
                   rfp_off=False):
    """What sync writes to `profile` (a Profile) and its fingerprints:
    {chrome, content, block, block_prefs, block_values, hash, restart_hash,
    excl_hash}. hash is applied_hash (applied_hash_of), the one
    profile_applied() finds again on disk. `record` is the profile's state
    record, None for a new one: an output it already describes keeps its
    restart_hash. `companion`, `signed` and `rfp_off` go to userjs_prefs(). `guard`
    (companion_guard) ends the block but is not in block_prefs: those
    prefs are not owned."""
    prefs = userjs_prefs(base["settings"], base["opacity"], base["off"], profile, companion, signed,
                         rfp_off)
    block = userjs_block_text(prefs + list(guard))
    applied = applied_hash_of(base["chrome"], base["content"], block, base["hash_prefix"])
    if (record is not None and record.get("restart_hash") is not None
            and record.get("applied_hash") == applied
            and record.get("excl_hash") == base["excl_hash"]):
        restart = record["restart_hash"]
    else:
        restart = _prefix_hash(_restart_prefix(base), block)
    return {
        "chrome": base["chrome"], "content": base["content"], "block": block,
        "block_prefs": [p for p, _ in prefs], "block_values": parse_prefs(block),
        "hash": applied, "restart_hash": restart, "excl_hash": base["excl_hash"],
    }


def _sync_profile(ctx, profile):
    """Sync one profile. Returns True when one of its files changed."""
    sdir, state, warnings = ctx["sdir"], ctx["state"], ctx["warnings"]
    pid, family, path = profile.id, profile.family, profile.path
    chrome_dir = os.path.join(path, CHROME_DIR)
    chrome_path = os.path.join(chrome_dir, CHROME_CSS_NAME)
    content_path = os.path.join(chrome_dir, CONTENT_CSS_NAME)
    try:
        texts = _read_profile_texts(path)
        ctx["disk_glass"][pid] = css_has_glass(read_optional(chrome_path))
    except (OSError, ValueError) as exc:
        warnings.append(make_warning(WARN_READ_FAILED, "profile skipped, a file could not be read: %s"
                                     % _oserror_text(exc), family, pid))
        return False
    record = state["profiles"].get(pid)
    fresh = record is None
    try:
        prefs_text = read_optional(os.path.join(path, PREFS_JS), PREFS_READ_LIMIT)
    except (OSError, ValueError) as exc:
        # Never record "all absent" for a file we could not read: uninstall
        # would delete the user's own values.
        warnings.append(make_warning(WARN_READ_FAILED, "profile skipped, prefs.js could not be read: %s"
                                     % _oserror_text(exc), family, pid))
        return False
    if fresh:
        record = {
            "path": path, "family": family, "variant": profile.variant,
            "prefs_original": _first_contact_originals(ctx, pid, prefs_text, texts[USER_JS]),
            "owned_prefs": [p for p in PREFS if p in block_prefs(texts[USER_JS])],
            "restore_prefs": [], "applied_hash": None, "instance": None,
            "glass_loaded_since_start": False,
            "restart_hash": None, "excl_hash": None, "live": None, "companion": None,
        }
        backup = state["backups"].get(pid)
        if backup is not None and backup["companion_removed"]:
            # Removed by the user before state.json was lost. Where signing
            # is enforced only the signed add-on could have been removed.
            compat = compat_values(path)
            record["companion"] = {"dropped": None, "build": compat.get("LastVersion"),
                                   "refused": None, "ext_dir": backup["ext_dir"], "seen": True,
                                   "signed": family == "firefox"
                                   and browser_channel(compat) in SIGNED_CHANNELS}
        pend = ctx["pending"].get(pid)
        if pend is not None:
            # The deferred cleanup is dropped below: its prefs become
            # restore_prefs (kept by the block, restored once the browser closes).
            plan = pend["plan"] if pend["plan"] is not None else prefs_plan_v0(prefs_text)
            record["restore_prefs"] = [p for p in PREFS if p in dict(plan)]
    if pid not in state["backups"]:
        try:
            state["backups"][pid] = backup_take(sdir, pid, path, texts, record["prefs_original"])
        except OSError as exc:
            warnings.append(make_warning(WARN_BACKUP_FAILED, "profile skipped, no backup could be taken: %s"
                                         % _oserror_text(exc), family, pid))
            return False
    if pid in ctx["pending"]:
        # Taken back from a deferred uninstall (re-enabled while the
        # browser ran): the record now holds the originals; the pending
        # file goes once state.json is saved, its state folders kept.
        ctx["taken_back"].add(pid)
        for folder in ctx["pending"][pid]["created_dirs"]:
            if folder not in state["created_dirs"]:
                state["created_dirs"].append(folder)
    record["path"] = path
    if family is not None:
        record["family"] = family
    if profile.variant is not None:
        record["variant"] = profile.variant
    state["profiles"][pid] = record

    comp_state, comp_originals, comp_signed = _companion_plan(ctx, profile, record, fresh,
                                                              prefs_text)
    # Sticky once owned: after a browser run prefs.js holds our false, so
    # the check without our block would read off and flip RFP back on.
    rfp_off = pid in ctx["base"]["settings"]["rfpOffProfiles"] and (
        RFP_PREF in record["owned_prefs"] or RFP_PREF in record["restore_prefs"]
        or resist_fingerprinting(path, family, ours=False))
    out = profile_output(ctx["base"], profile, None if fresh else record, comp_originals,
                         signed=comp_signed, rfp_off=rfp_off)
    # What a running browser has loaded, probed before anything is written
    # (the writes would make every file newer than its start). Only an
    # exclusion change can be applied live, and only a live record can
    # carry over: otherwise any write needs a restart, nothing to probe.
    if not fresh and (out["excl_hash"] != record["excl_hash"] or record["live"] is not None):
        lstate, key = lock_instance(path)
        if lstate != LOCK_FREE:
            # (key, loaded, RESTART_FILES mtime right after the writes)
            ctx["instances"][pid] = (key, instance_loaded(path, record, key), None)
    changed = False

    # Prefs that left the block get their original value back in
    # prefs.js, only while the browser is closed (it rewrites the file).
    owned = out["block_prefs"]
    renewed = []
    if not fresh:
        # A pref owned again whose original was already put back gets
        # its current value (the user's latest choice) as the new original.
        current = parse_prefs(prefs_text)
        # A guarded pref never owned (a v1.0 install, RFP before its Fix) has
        # no value of ours in prefs.js: whatever it holds is the user's, even
        # our own value.
        for pref in owned:
            if pref not in record["owned_prefs"] and pref not in record["restore_prefs"]:
                value = current.get(pref)
                if value is None or (out["block_values"].get(pref) == value
                                     and pref not in GUARDED_PREFS):
                    record["prefs_original"][pref] = {"absent": True}
                else:
                    record["prefs_original"][pref] = {"value": value}
                if pref in GUARDED_PREFS:
                    renewed.append(pref)
    # The backup follows a guarded original taken again: RFP is first
    # recorded at install, owned only at its Fix, and a lost state.json
    # must restore the value the user had then.
    _backup_add_originals(sdir, pid, state["backups"].get(pid), record["prefs_original"], warnings,
                          family, replace=renewed)
    restore = set(record["restore_prefs"]) | (set(record["owned_prefs"]) - set(owned))
    restore -= set(owned)
    record["owned_prefs"] = [p for p in PREFS if p in owned]
    leaving = set(restore)
    if restore and lock_state(path) == LOCK_FREE:
        before = len(warnings)
        try:
            if prefs_apply(path, prefs_plan_record(record, restore), warnings, family, pid):
                changed = True
            if len(warnings) == before:
                restore = set()
        except (OSError, ValueError) as exc:
            warnings.append(make_warning(WARN_WRITE_FAILED, "prefs.js not written: %s"
                                         % _oserror_text(exc), family, pid))
    record["restore_prefs"] = [p for p in PREFS if p in restore]
    # Guarded prefs out of the block whose original is not back in
    # prefs.js (the browser runs, or the restore failed): prefs.js still
    # holds our values (unsigned add-ons allowed, RFP off), so the block
    # holds the originals until the restore is done: user.js overrides
    # prefs.js at every start.
    waiting = [p for p in GUARDED_PREFS if p in restore]
    if waiting:
        out = profile_output(ctx["base"], profile, None if fresh else record, comp_originals,
                             companion_guard(record["prefs_original"], waiting), comp_signed,
                             rfp_off)
    writes = [
        (chrome_path, out["chrome"], None),
        (content_path, out["content"], None),
    ]
    for name, rel in PROFILE_FILES:
        writes.append((os.path.join(path, rel), apply_ours(name, texts[name] or "", out["block"]),
                       0o600 if name == USER_JS else None))
    userjs_path = os.path.join(path, dict(PROFILE_FILES)[USER_JS])
    userjs_written = True
    clean = True
    # A dangling chrome/ link would make the writes create its target
    # folders outside the profile.
    chrome_dangling = os.path.islink(chrome_dir) and not os.path.exists(chrome_dir)
    if chrome_dangling:
        warnings.append(make_warning(WARN_DANGLING_LINK, "%s is a dangling symlink, left unchanged"
                                     % CHROME_DIR, family, pid))
        clean = False
    for target, text, mode in writes:
        if chrome_dangling and os.path.dirname(target) == chrome_dir:
            continue
        ctx["folders"].add(os.path.dirname(target))
        ctx["folders"].add(_target_dir(target))
        before = len(warnings)
        if os.path.islink(target) and not os.path.exists(target):
            # Writing would create folders at the link's target, outside the
            # profile, that uninstall could not tell from the user's.
            warnings.append(make_warning(WARN_DANGLING_LINK, "%s is a dangling symlink, left unchanged"
                                         % os.path.basename(target), family, pid))
            clean = False
            userjs_written = userjs_written and target != userjs_path
            continue
        try:
            if write_if_changed(target, text, warnings, family, pid, mode=mode):
                changed = True
        except OSError as exc:
            warnings.append(make_warning(WARN_WRITE_FAILED, "%s not written: %s"
                                         % (os.path.basename(target), _oserror_text(exc)), family, pid))
        if len(warnings) != before:
            clean = False
            userjs_written = userjs_written and target != userjs_path
    if not userjs_written:
        # The block on disk may still hold the prefs that left it (a
        # read-only user.js): the browser copies them into prefs.js again
        # at its next start, so their restore is not done yet.
        record["restore_prefs"] = [p for p in PREFS if p in leaving]
    if _companion_files(ctx, profile, record, comp_state):
        changed = True
    if pid in ctx["instances"]:
        # The live record's baseline, taken now and not after the push.
        ctx["instances"][pid] = ctx["instances"][pid][:2] + (restart_files_mtime(path),)
    record["applied_hash"] = out["hash"] if clean else None
    record["restart_hash"] = out["restart_hash"] if clean else None
    record["excl_hash"] = out["excl_hash"] if clean else None

    ctx["folders"].add(path)
    return changed


def _first_contact_originals(ctx, pid, prefs_text, userjs_text):
    """prefs.js originals of a profile without a state record: from a pending
    deferred uninstall (prefs.js may still hold our values), else from the
    backup's meta.json (state.json lost or corrupt), else from prefs.js."""
    pend = ctx["pending"].get(pid)
    backup = ctx["state"]["backups"].get(pid)
    if pend is not None:
        if pend["prefs_original"] is None:
            return prefs_originals_v0(prefs_text)
        out = copy.deepcopy(pend["prefs_original"])
    elif backup is not None and backup["prefs_original"] is not None:
        out = copy.deepcopy(backup["prefs_original"])
    else:
        return prefs_originals(prefs_text, userjs_text)
    # A v1.0 pending file or backup lacks the companion prefs, which v1.0
    # never wrote: prefs.js holds the user's values.
    for pref, item in prefs_originals(prefs_text, userjs_text).items():
        out.setdefault(pref, item)
    return out


def _backup_add_originals(sdir, pid, backup, originals, warnings, family=None, replace=()):
    """Add to the backup record `backup` (and its meta.json) the original
    of each pref of `originals` it lacks: a v1.0 backup has no companion
    prefs, and a lost state.json must still restore them. Never replaces
    an original already there, except for the prefs of `replace` (taken
    again by this sync). A backup whose originals were dropped (kept by an
    uninstall, its prefs restored) takes all of `originals`."""
    if backup is None:
        return
    if backup["prefs_original"] is None:
        backup["prefs_original"] = {}
    missing = {p: v for p, v in originals.items()
               if p not in backup["prefs_original"]
               or (p in replace and backup["prefs_original"][p] != v)}
    if not missing:
        return
    before = len(warnings)
    meta = os.path.join(backup_folder(sdir, pid), BACKUP_META)
    try:
        doc = json.loads(read_text(meta))
        if isinstance(doc, dict) and doc.get("prefs_original") is None:
            doc["prefs_original"] = {}
        if isinstance(doc, dict) and isinstance(doc.get("prefs_original"), dict):
            for pref, item in missing.items():
                if pref in replace:
                    doc["prefs_original"][pref] = item
                else:
                    doc["prefs_original"].setdefault(pref, item)
            write_if_changed(meta, state_text(doc), warnings, mode=0o600, make_dirs=False)
    except (OSError, ValueError, RecursionError) as exc:
        reason = _oserror_text(exc) if isinstance(exc, OSError) else "unreadable"
        warnings.append(make_warning(WARN_BACKUP_FAILED, "%s not updated: %s"
                                     % (BACKUP_META, reason), family, pid))
    # Recorded only once meta.json holds them (no warning): the record alone
    # decides, so a failed write is tried again at the next sync.
    if len(warnings) == before:
        backup["prefs_original"].update(copy.deepcopy(missing))


def _companion_plan(ctx, profile, record, fresh, prefs_text):
    """(state, originals, signed) of the companion add-on in one profile,
    before its files are written. `originals` ({pref: JS literal or None},
    the original prefs.js values the companion prefs are derived from) is
    None when the block holds no companion pref; `signed` tells whether
    the xpi they are for is the signed one (no PREF_SIGNATURES). Without
    --plugin-dir the add-on is left as it is (R15): a deposit of ours
    keeps its prefs."""
    path = profile.path
    comp = record["companion"]
    compat = compat_values(path)
    # Without an xpi to deposit, the kind of the one in the profile decides.
    signed = ctx["xpi_signed"] if ctx["xpi"] is not None else comp is not None and comp["signed"]
    state = companion_state(path, profile.family, profile.variant, comp,
                            ctx["base"]["settings"]["liveControl"], ctx["xpi"] is not None, compat,
                            ctx["env"], signed)
    if state == COMPANION_REFUSED and comp["dropped"] is not None:
        # Deleted by the browser (signing required): no new deposit until
        # its build changes.
        comp["refused"] = compat.get("LastVersion") or ""
        comp["dropped"] = None
    elif state == COMPANION_REMOVED:
        comp["seen"] = True  # the mark outlives the deposit it was read from
    elif state in COMPANION_DEPOSITED and comp is not None:
        comp["refused"] = None
    ctx["companion"][profile.id] = state
    keep = (state == COMPANION_NO_PLUGIN and comp is not None and comp["dropped"] is not None
            and os.path.lexists(companion_xpi_path(path)))
    if state not in COMPANION_DEPOSITED and not keep:
        return state, None, False
    current = parse_prefs(prefs_text)
    originals = {}
    for pref in COMPANION_PREFS:
        if fresh or pref in record["owned_prefs"] or pref in record["restore_prefs"]:
            originals[pref] = record["prefs_original"].get(pref, {"absent": True}).get("value")
        else:
            # the original a pref that leaves the block is restored to
            originals[pref] = current.get(pref)
    return state, originals, signed


def companion_remove(profile_path, comp, keep_seen=False):
    """Remove the companion add-on from the profile folder, and
    extensions/ when we created it and it is now empty. Updates `comp`
    (record["companion"], or None; its "seen" mark is cleared unless
    `keep_seen`). Returns True when the xpi was there. Raises OSError."""
    target = companion_xpi_path(profile_path)
    removed = _remove_file(target)
    if comp is not None:
        comp["dropped"] = None
        comp["seen"] = comp["seen"] and keep_seen
        if comp["ext_dir"]:
            _rmdir_quiet(os.path.dirname(target))
            comp["ext_dir"] = os.path.isdir(os.path.dirname(target))
    return removed


def _companion_files(ctx, profile, record, state):
    """Deposit (or remove) the companion add-on of one profile for its
    `state`. Returns True when a file changed."""
    warnings, pid, family, path = ctx["warnings"], profile.id, profile.family, profile.path
    if state == COMPANION_NO_PLUGIN:
        return False
    target = companion_xpi_path(path)
    folder = os.path.dirname(target)
    ctx["folders"].add(folder)
    backup = ctx["state"]["backups"].get(pid)
    changed = False
    try:
        if record["companion"] is None and (state in COMPANION_DEPOSITED
                                            or _ext_dir_ours(folder, backup)):
            record["companion"] = {"dropped": None, "build": compat_values(path).get("LastVersion"),
                                   "refused": None, "ext_dir": _ext_dir_ours(folder, backup),
                                   "seen": False, "signed": False}
        if state in COMPANION_DEPOSITED:
            comp = record["companion"]
            if make_dirs_tracked(folder):
                comp["ext_dir"] = True
            before = len(warnings)
            changed = write_bytes_if_changed(target, ctx["xpi"], warnings, family, pid,
                                             mode=0o644, make_dirs=False)
            if len(warnings) == before:
                # The profile holds this xpi (a read-only one left
                # unchanged keeps the kind it was).
                comp["signed"] = ctx["xpi_signed"]
            if changed or comp["dropped"] is None:
                comp["dropped"] = os.stat(target).st_mtime
                comp["build"] = compat_values(path).get("LastVersion")
            if state in COMPANION_REGISTERED:
                comp["seen"] = True
        else:
            changed = companion_remove(path, record["companion"],
                                       keep_seen=state == COMPANION_REMOVED)
            if record["companion"] is not None and record["companion"]["refused"] is None \
                    and state != COMPANION_REMOVED:
                # A refusal keeps the kind of xpi refused, a removal the kind
                # of xpi removed (companion_state).
                record["companion"]["signed"] = False
    except OSError as exc:
        warnings.append(make_warning(WARN_WRITE_FAILED, "%s not written: %s"
                                     % (COMPANION_XPI, _oserror_text(exc)), family, pid))
    comp = record["companion"]
    if comp is not None and comp == {"dropped": None, "build": comp["build"], "refused": None,
                                     "ext_dir": False, "seen": False, "signed": False} \
            and state not in COMPANION_DEPOSITED:
        record["companion"] = None
    _backup_mark(ctx["sdir"], pid, backup, "ext_dir", comp is not None and comp["ext_dir"],
                 warnings, family)
    _backup_mark(ctx["sdir"], pid, backup, "companion_removed", state == COMPANION_REMOVED,
                 warnings, family)
    return changed


def _ext_dir_ours(folder, backup):
    """True when we created the profile's extensions/ `folder`, read when no
    companion record says it (state.json lost or corrupt): the profile's
    backup says so, or the folder holds nothing but our add-on."""
    if backup is not None and backup["ext_dir"]:
        return True
    try:
        return os.listdir(folder) == [COMPANION_XPI]
    except OSError:
        return False


def _backup_mark(sdir, pid, backup, key, value, warnings, family=None):
    """Keep the flag `key` ("ext_dir": we created extensions/;
    "companion_removed": the user removed the add-on) in the backup record
    `backup` and its meta.json, where it survives a lost or corrupt
    state.json."""
    if backup is None or backup[key] == value:
        return
    before = len(warnings)
    meta = os.path.join(backup_folder(sdir, pid), BACKUP_META)
    try:
        doc = json.loads(read_text(meta))
        if isinstance(doc, dict):
            doc[key] = value
            write_if_changed(meta, state_text(doc), warnings, mode=0o600, make_dirs=False)
    except (OSError, ValueError, RecursionError) as exc:
        reason = _oserror_text(exc) if isinstance(exc, OSError) else "unreadable"
        warnings.append(make_warning(WARN_BACKUP_FAILED, "%s not updated: %s"
                                     % (BACKUP_META, reason), family, pid))
    # As in _backup_add_originals: a failed write is tried again next sync.
    if len(warnings) == before:
        backup[key] = value


def native_manifest_path(env=None):
    """~/.mozilla/native-messaging-hosts/<NATIVE_MANIFEST_NAME>, read by
    Firefox and LibreWolf alike."""
    return os.path.join(home_dir(env), NATIVE_MANIFEST_REL, NATIVE_MANIFEST_NAME)


def _manifest_is_ours(path):
    """True when `path` is a native messaging manifest of our host."""
    try:
        doc = json.loads(read_text(path, limit=65536))
    except (OSError, ValueError, RecursionError):
        return False
    return (isinstance(doc, dict) and doc.get("name") == NATIVE_HOST_NAME
            and doc.get("allowed_extensions") == [COMPANION_ID])


def native_remove(env, state, sdir, warnings):
    """Remove the native messaging manifests recorded in `state` (and ours
    at the default path), the folders made for them and the host wrapper.
    The wrapper stays while a manifest that names it could not be removed:
    the next sync or uninstall retries both (uninstall still clears the
    state folder that holds it). Returns True when a file went."""
    native = state["native"]
    _native_dirs_load(sdir, native)
    paths = list(native["manifests"])
    default = native_manifest_path(env)
    if default not in paths:
        paths.append(default)
    removed = False
    kept = []
    unrecorded = None
    for path in paths:
        try:
            if _manifest_is_ours(path) and _remove_file(path):
                removed = True
                if path not in native["manifests"]:
                    unrecorded = path
        except OSError as exc:
            kept.append(path)
            warnings.append(make_warning(WARN_WRITE_FAILED, "%s not removed: %s"
                                         % (NATIVE_MANIFEST_NAME, _oserror_text(exc))))
    for folder in sorted(native["created_dirs"], key=len, reverse=True):
        _rmdir_quiet(folder)
    if unrecorded is not None and not native["created_dirs"]:
        # Ours, but no state.json says it (lost or corrupt) nor which
        # folders were made for it: they go once empty
        # (native-messaging-hosts/, then ~/.mozilla/).
        folder = os.path.dirname(unrecorded)
        _rmdir_quiet(folder)
        _rmdir_quiet(os.path.dirname(folder))
    native["manifests"] = kept
    native["created_dirs"] = [d for d in native["created_dirs"] if os.path.isdir(d)]
    _native_dirs_save(sdir, native, warnings)
    if kept:
        return removed
    try:
        if _remove_file(os.path.join(sdir, HOST_WRAPPER)):
            removed = True
    except OSError as exc:
        warnings.append(make_warning(WARN_WRITE_FAILED, "%s not removed: %s"
                                     % (HOST_WRAPPER, _oserror_text(exc))))
    return removed


def _native_dirs_load(sdir, native):
    """Add to native["created_dirs"] the folders kept in NATIVE_DIRS (they
    survive a lost or corrupt state.json)."""
    try:
        doc = json.loads(read_text(os.path.join(sdir, NATIVE_DIRS), limit=65536))
    except (OSError, ValueError, RecursionError):
        return
    for folder in _abs_paths(doc):
        if folder not in native["created_dirs"]:
            native["created_dirs"].append(folder)


def _native_dirs_save(sdir, native, warnings):
    """Keep native["created_dirs"] in NATIVE_DIRS, removed once empty."""
    path = os.path.join(sdir, NATIVE_DIRS)
    try:
        if native["created_dirs"]:
            write_if_changed(path, state_text(sorted(native["created_dirs"])), warnings, mode=0o600,
                             make_dirs=False)
        else:
            _remove_file(path)
    except OSError as exc:
        warnings.append(make_warning(WARN_WRITE_FAILED, "%s not written: %s"
                                     % (NATIVE_DIRS, _oserror_text(exc))))


def _native_dirs_ours(manifest):
    """The folders holding nothing but our `manifest` (its folder, then
    the one above), made for it by a sync whose record is lost."""
    folder = os.path.dirname(manifest)
    parent = os.path.dirname(folder)
    try:
        if os.listdir(folder) != [os.path.basename(manifest)] or not _manifest_is_ours(manifest):
            return []
        return [parent, folder] if os.listdir(parent) == [os.path.basename(folder)] else [folder]
    except OSError:
        return []


def _sync_native(ctx, plugin_dir):
    """Full syncs: write the native messaging manifest and the host
    wrapper while a native profile has the add-on deposited, else remove
    them. With liveControl on and no --plugin-dir they are left as they
    are (R15); with liveControl off they are removed, --plugin-dir or not."""
    state, warnings, env, sdir = ctx["state"], ctx["warnings"], ctx["env"], ctx["sdir"]
    enabled = ctx["base"]["settings"]["liveControl"]
    if enabled and ctx["xpi"] is None:
        return False
    if not (enabled and any(s in COMPANION_DEPOSITED for s in ctx["companion"].values())):
        return native_remove(env, state, sdir, warnings)
    native = state["native"]
    wrapper = os.path.join(sdir, HOST_WRAPPER)
    manifest = native_manifest_path(env)
    folder = os.path.dirname(manifest)
    changed = False
    try:
        changed = write_if_changed(wrapper, host_wrapper_text(plugin_dir, pyc_cache_dir(env)), warnings,
                                   mode=0o755)
        _native_dirs_load(sdir, native)
        made = make_dirs_tracked(folder)
        if manifest not in native["manifests"] and not native["created_dirs"]:
            # No record of ours (the state folder lost): folders holding
            # nothing but our manifest are ours.
            made += _native_dirs_ours(manifest)
        for folder_made in made:
            if folder_made not in native["created_dirs"]:
                native["created_dirs"].append(folder_made)
        _native_dirs_save(sdir, native, warnings)
        if manifest not in native["manifests"]:
            native["manifests"].append(manifest)
        ctx["folders"].add(folder)
        if write_if_changed(manifest, native_manifest_text(wrapper), warnings, mode=0o644,
                            make_dirs=False):
            changed = True
    except (OSError, ValueError) as exc:
        warnings.append(make_warning(WARN_WRITE_FAILED, "native messaging host not written: %s"
                                     % (getattr(exc, "strerror", None) or exc)))
    return changed


def _sync_xpi(plugin_dir, state, warnings):
    """(xpi bytes, signed) of the companion add-on to deposit: the signed
    xpi <plugin_dir>/companion/<COMPANION_XPI> when it holds exactly the
    sources (companion_signed_problem; signed True), else the one built
    from <plugin_dir>/extension. (None, False) without --plugin-dir or
    when neither can be had (a warning). A signed xpi that is unusable is
    a warning too. The check is kept in state["signed_xpi"], keyed by the
    file's (mtime_ns, size, sha256 of its bytes) and the sources'
    companion_sources_key(): a sync where neither changed does no zip
    work, and a file swapped for another of the same size and mtime is
    checked again."""
    if not plugin_dir:
        return None, False
    ext_dir = os.path.join(plugin_dir, EXTENSION_DIR)

    def unsigned():
        try:
            return companion_xpi(ext_dir)
        except (OSError, ValueError) as exc:
            warnings.append(make_warning(WARN_DATA_UNAVAILABLE, "companion add-on unavailable: %s"
                                         % (getattr(exc, "strerror", None) or exc)))
            return None

    def unusable(reason):
        warnings.append(make_warning(WARN_SIGNED_XPI, "%s/%s not used, %s: the unsigned add-on "
                                     "is used instead" % (COMPANION_DIR, COMPANION_XPI, reason)))

    try:
        found = _signed_xpi_read(os.path.join(plugin_dir, COMPANION_DIR, COMPANION_XPI))
    except (OSError, ValueError) as exc:
        state["signed_xpi"] = None
        unusable(_oserror_text(exc) if isinstance(exc, OSError) else str(exc))
        return unsigned(), False
    if found is None:
        state["signed_xpi"] = None
        return unsigned(), False
    data, mtime_ns, size = found
    try:
        sources = companion_sources_key(ext_dir)
    except OSError:
        return unsigned(), False  # its warning tells why
    key = {"mtime_ns": mtime_ns, "size": size, "sha256": hashlib.sha256(data).hexdigest(),
           "sources": sources}
    cached = state["signed_xpi"]
    plain = None
    if cached is not None and all(cached[k] == v for k, v in key.items()):
        problem = cached["problem"]
    else:
        plain = unsigned()
        if plain is None:
            return None, False
        problem = companion_signed_problem(data, plain)
        state["signed_xpi"] = dict(key, problem=problem)
    if problem is None:
        return data, True
    unusable(problem)
    return (plain if plain is not None else unsigned()), False


def _signed_xpi_read(path):
    """(bytes, mtime_ns, size) of the signed xpi at `path`, None when there
    is none. ValueError when it is a symlink, not a regular file or larger
    than _SIGNED_XPI_MAX_BYTES; OSError when it cannot be read."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(st.st_mode):
        raise ValueError("it is a symlink")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode):
            raise ValueError("not a regular file")
        if st.st_size > _SIGNED_XPI_MAX_BYTES:
            raise ValueError("larger than %d bytes" % _SIGNED_XPI_MAX_BYTES)
        data = f.read(_SIGNED_XPI_MAX_BYTES + 1)
    if len(data) != st.st_size:
        raise ValueError("it changed while being read")
    return data, st.st_mtime_ns, st.st_size


def _h1_rule_needed(ctx, active):
    """Probe every known profile and decide whether the niri rule stays.

    A browser started while glass CSS was on disk keeps it until it
    restarts; while one runs (LOCK_UNKNOWN counts as running) the opacity
    1.0 rule stays, or it would be darkened twice. Returns (rule_needed,
    {pid: lock state})."""
    states = {}
    needed = active
    for pid, record in sorted(ctx["state"]["profiles"].items()):
        lstate, key = lock_instance(record["path"])
        states[pid] = lstate
        if lstate == LOCK_FREE:
            record["instance"] = None
            record["glass_loaded_since_start"] = False
            record["live"] = None
            continue
        if record["live"] is not None and record["live"]["instance"] != key:
            record["live"] = None  # restarted: it loaded the files anew
        if key != record["instance"]:
            disk = ctx["disk_glass"].get(pid)
            if disk is None:
                try:
                    disk = css_has_glass(read_optional(
                        os.path.join(record["path"], CHROME_DIR, CHROME_CSS_NAME)))
                except (OSError, ValueError):
                    disk = True
            record["instance"] = key
            record["glass_loaded_since_start"] = bool(disk)
        if record["glass_loaded_since_start"]:
            needed = True
    return needed, states


def _sync_niri(ctx, rule_needed):
    """Write the niri file and our include line. Returns True on a change."""
    warnings, state = ctx["warnings"], ctx["state"]
    folder = niri_dir(ctx["env"])
    if not os.path.isdir(folder):
        return False
    changed = False
    out_path = os.path.join(folder, NIRI_OUT_NAME)
    config_path = os.path.join(folder, NIRI_CONFIG_NAME)
    ctx["folders"].update((folder, _target_dir(out_path), _target_dir(config_path)))
    try:
        changed = write_if_changed(out_path, niri_kdl(rule_needed), warnings) or changed
    except OSError as exc:
        warnings.append(make_warning(WARN_WRITE_FAILED, "%s not written: %s"
                                     % (NIRI_OUT_NAME, _oserror_text(exc))))
    try:
        text = read_optional(config_path)
        if text is not None:
            new, eol = niri_add_include(text)
            if new != text and write_if_changed(config_path, new, warnings, make_dirs=False):
                state["niri"]["include_added"] = True
                state["niri"]["config_eol"] = eol
                changed = True
    except (OSError, ValueError) as exc:
        warnings.append(make_warning(WARN_WRITE_FAILED, "%s not updated: %s"
                                     % (NIRI_CONFIG_NAME, _oserror_text(exc))))
    return changed


def _remove_v0_cache(env, warnings):
    """Delete the v0 site-styles cache. Returns True when it was there."""
    path = v0_cache_dir(env)
    try:
        if os.path.islink(path) or os.path.isfile(path):
            os.unlink(path)
            return True
        if os.path.isdir(path):
            shutil.rmtree(path)
            return True
    except OSError as exc:
        warnings.append(make_warning(WARN_WRITE_FAILED, "v0 cache not removed: %s" % _oserror_text(exc)))
    return False


def plugin_gone(manifest, env=None):
    """True when `manifest` (sync --if-plugin, the daemon's plugin.json) is
    missing: the plugin folder was deleted or is being deleted. When its
    folder is still there, the manifest is looked for again after
    $BG_PLUGIN_RECHECK seconds: an update that deletes and recreates
    plugin.json (a git checkout) is not a removal."""
    if os.path.lexists(manifest):
        return False
    if os.path.isdir(os.path.dirname(os.path.abspath(manifest))):
        env = os.environ if env is None else env
        time.sleep(env_seconds(env, ENV_PLUGIN_RECHECK, DEFAULT_PLUGIN_RECHECK))
        return not os.path.lexists(manifest)
    return True


def _plugin_gone_message():
    return ("plugin_gone: the plugin folder (--if-plugin) is gone or being removed, "
            "or DMS has the plugin disabled; nothing was written")


def _dir_ids(paths):
    """{path: (st_dev, st_ino)} of the folders among `paths` that exist."""
    ids = {}
    for path in paths:
        try:
            st = os.stat(path, follow_symlinks=False)
        except OSError:
            continue
        if stat.S_ISDIR(st.st_mode):
            ids[path] = (st.st_dev, st.st_ino)
    return ids


def _ancestors(path):
    """`path` and its parents, deepest first, up to (not including) "/"."""
    out = []
    current = os.path.abspath(path)
    while os.path.dirname(current) != current:
        out.append(current)
        current = os.path.dirname(current)
    return out


def _undo_state_folder(sdir, before, lock_fd):
    """Take back what a refused sync made for its lock, then release it:
    state.lock and the folders that are not the ones `before` (_dir_ids)
    saw, when empty. The sweep's uninstall may have removed the state
    folder while the sync waited for the lock, and state_lock() then made
    it again. state.lock is unlinked while still locked: a command that
    locks the orphaned file afterwards sees it is no longer at the path
    (state_lock() checks) and tries again."""
    now = _dir_ids(_ancestors(sdir))
    try:
        if now.get(sdir) is not None and now.get(sdir) != before.get(sdir):
            try:
                os.unlink(os.path.join(sdir, STATE_LOCK))
            except OSError:
                pass
    finally:
        os.close(lock_fd)
    for folder in _ancestors(sdir):
        if folder in now and now[folder] != before.get(folder):
            _rmdir_quiet(folder)


def cmd_sync(args, env):
    if args.settings_file is not None:
        try:
            text = read_settings_file(args.settings_file)
        except ValueError as exc:
            raise UsageError("invalid --settings-file: %s" % exc)
    else:
        text = args.settings
    try:
        settings = settings_from_json(text)
    except ValueError as exc:
        raise UsageError("invalid --settings: %s" % exc)
    # The plugin's uninstall sweep may run while a sync the daemon launched
    # just before the folder was deleted is starting or waiting for the
    # lock: that sync must not write everything back. Checked again under
    # the lock, which the sweep's uninstall holds while it cleans.
    if args.if_plugin and (plugin_gone(args.if_plugin, env) or plugin_disabled(env)):
        return _fail(_plugin_gone_message())
    warnings = []
    sdir = state_dir(env)
    before = _dir_ids(_ancestors(sdir))
    try:
        created = make_dirs_tracked(sdir)
        lock_fd = state_lock(sdir, env)
    except StateBusy:
        return _fail(_busy_message())
    except OSError as exc:
        return _fail("state folder unusable: %s" % _oserror_text(exc))
    # Disabling the plugin does not kill a sync the daemon already started
    # (Proc.release only drops its callback), and the uninstall run from
    # onDestruction may take the lock first: under the lock, the DMS
    # settings say whether that uninstall happened. DMS writes
    # "enabled": false (synchronous atomic write, SettingsData
    # pluginSettingsFile blockWrites) before it unloads the plugin, so before
    # onDestruction starts the uninstall: no marker of our own is needed,
    # and none is left behind.
    if args.if_plugin and (plugin_gone(args.if_plugin, env) or plugin_disabled(env)):
        _undo_state_folder(sdir, before, lock_fd)
        return _fail(_plugin_gone_message())
    try:
        try:
            state, _ = state_load(sdir, warnings)
        except StateNewer as exc:
            return _fail(_newer_message(exc))
        backup_records(sdir, state)
        first_run = not state["synced"]
        state["synced"] = True
        for folder in created:
            if folder not in state["created_dirs"]:
                state["created_dirs"].append(folder)
        opacity, source = effective_opacity(settings, dms_opacity(env), args.opacity)
        active, reason = glass_state(settings, opacity, args.off)
        mode = "light" if settings["isLight"] else "dark"
        colors = dms_colors(env, mode)
        sites = None
        if args.data and active and settings["pagesTransparent"]:
            @functools.lru_cache(maxsize=None)
            def sites():  # a render read back does not need them
                try:
                    return sites_load(args.data)
                except (OSError, ValueError, RecursionError) as exc:
                    warnings.append(make_warning(WARN_DATA_UNAVAILABLE, "site styles unavailable: %s"
                                                 % (getattr(exc, "strerror", None) or exc)))
                    return None
        surfaces = dms_surfaces(env)
        chrome = chrome_css(settings, opacity, surfaces, args.off)
        cache = None
        if args.plugin_dir and args.data:
            base = _render_cache_base(args.plugin_dir, args.data)
            cache = (os.path.join(sdir, RENDER_DIR), base) if base is not None else None
        problems = []
        content = _render_content_cached(cache, settings, opacity, sites, args.off, surfaces, problems)
        for problem in problems:
            warnings.append(make_warning(WARN_SITE_STYLE, "site style skipped: %s" % problem))
        # restart_hash: the content rendered for real with no exclusion
        # (everything the exclusion list adds left out, whatever its form).
        # Rendered only when a profile's output changed (_restart_prefix).
        restart_content = None
        if settings["excluded"]:
            bare = copy.copy(settings)
            bare["excluded"] = []

            def restart_content():
                return _render_content_cached(cache, bare, opacity, sites, args.off, surfaces)

        ctx = {
            "env": env, "sdir": sdir, "state": state, "warnings": warnings,
            "base": sync_base(settings, opacity, args.off, chrome, content, restart_content),
            "disk_glass": {}, "folders": {sdir}, "instances": {},
            "pending": pending_load(sdir), "taken_back": set(),
            "xpi": None, "xpi_signed": False,
            "companion": {},
        }
        if settings["liveControl"]:
            ctx["xpi"], ctx["xpi_signed"] = _sync_xpi(args.plugin_dir, state, warnings)
        changed = []
        for profile in _select_profiles(args, env, state, warnings):
            if _sync_profile(ctx, profile) and profile.id not in changed:
                changed.append(profile.id)
            if profile.family == "zen" and zen_transparency(profile.path):
                warnings.append(zen_warning(profile.id))
            if active and settings["pagesTransparent"] and resist_fingerprinting(profile.path, profile.family):
                warnings.append(rfp_warning(profile.family, profile.id))
        if not args.profile:
            _sync_native(ctx, args.plugin_dir)
        rule_needed, lock_states = _h1_rule_needed(ctx, active)
        niri_changed = _sync_niri(ctx, rule_needed)
        _remove_v0_cache(env, warnings)
        # Our own subfolders too: render/, pending/ and backup/<pid>/ hold
        # files write_if_changed() writes, a render entry ~1.8 MB.
        try:
            pids = [name for name in os.listdir(os.path.join(sdir, BACKUP_DIR)) if _PID.fullmatch(name)]
        except OSError:
            pids = []
        ctx["folders"].update([os.path.join(sdir, RENDER_DIR), pending_folder(sdir)]
                              + [backup_folder(sdir, pid) for pid in pids])
        sweep_stale_tmp(ctx["folders"])
        # The push follows the writes (a browser that restarts meanwhile
        # loads the new files) and comes before state.json is saved, under
        # the lock: its acknowledgements decide what the running browsers
        # have applied live. A --profile sync (captures, tests) does not
        # push: its settings are not those of the running browsers. Nor
        # does a sync with liveControl off (the add-on is not installed).
        # Every other sync pushes, whatever changed: the line also carries
        # the darken flag (live_darken: darkPages, only when the style file
        # holds the darkening colours), which a 1.3 add-on obeys at once.
        # darkPages is part of the style file (restart_hash) too: an
        # acknowledgement covers the exclusion list (excl_hash) only, a
        # darkPages change still needs a restart (_live_update: a 1.2.0
        # add-on acknowledges and ignores darken).
        darken = live_darken(settings, active)
        if not args.profile:
            # A --profile sync (captures, tests) leaves the global record
            # alone: status keeps describing the real profiles.
            state["last_sync"] = last_sync_record(settings, collections.OrderedDict([
                ("active", active), ("reason", reason), ("opacity", opacity),
                ("opacity_source", source), ("surface", colors.surface), ("mode", mode)]),
                warnings, darken)
        delivered, acked = 0, frozenset()
        if not args.profile and settings["liveControl"]:
            # Saved before the push too: a host starting meanwhile reads its
            # first list from state.json once its socket is bound, so it
            # gets this list either way (a failure is reported below).
            state_save(sdir, state, [])
            delivered, acked = _live_push_safe(env, settings["excluded"], darken)
        _live_update(ctx, acked)
        saved = state_save(sdir, state, warnings)
        if saved:
            for pid in sorted(ctx["taken_back"]):
                try:
                    pending_drop(sdir, pid, tidy=False)
                except OSError:
                    pass
    finally:
        os.close(lock_fd)
    _print_json({
        "glass": active,
        "opacity": opacity,
        "reason": reason,
        "first_run": first_run,
        "changed": changed,
        # LOCK_UNKNOWN counts as running, as in _h1_rule_needed and the deferred prefs.
        # A running profile whose change it has applied live (the exclusion
        # list, acknowledged by its host) needs no restart, as long as the
        # state recording it was saved: status reads it back from there.
        "running_changed": [pid for pid in changed if lock_states.get(pid, LOCK_FREE) != LOCK_FREE
                            and not (saved and _live_applied_now(state["profiles"][pid]))],
        "niri_changed": bool(niri_changed),
        # The push: browsers whose host got the list, and of those, the
        # ones whose add-on acknowledged it.
        "live": {"hosts": delivered, "acked": len(acked)},
        # The companion add-on of each synced profile, with --plugin-dir.
        **({"companion": [{"profile": pid, "state": st} for pid, st in sorted(ctx["companion"].items())]}
           if args.plugin_dir else {}),
        "warnings": warnings,
    })
    return EXIT_OK


