# ---- prefs.js -----------------------------------------------------------------

def parse_prefs(text):
    """{pref: raw value literal} of the user_pref lines of `text` (last wins)."""
    out = {}
    for line in _lines(text or ""):
        match = _PREF_LINE.fullmatch(_line_body(line))
        if match:
            out[match.group(1)] = match.group(2)
    return out


def block_prefs(text):
    """{pref: value} set inside the managed user.js blocks (v0 or v1) of `text`."""
    lines = _lines(_split_bom(text or "")[1])
    out = {}
    for start, end in _block_spans(lines, USERJS_BLOCK_MARKERS):
        out.update(parse_prefs("".join(lines[start:end])))
    return {p: v for p, v in out.items() if p in PREFS}


def has_v0_block(text):
    """True when `text` (user.js) holds a v0 managed block (or a stray v0 marker)."""
    lines = _lines(_split_bom(text or "")[1])
    return bool(_block_spans(lines, ((V0_USERJS_BEGIN, V0_USERJS_END),)))


def prefs_originals(prefs_text, userjs_text):
    """The original value of each of PREFS from prefs.js. A value equal
    to the one an existing managed block sets came from us (a lost v1
    state): it is recorded as absent. With a v0 block in user.js, any value
    v0 could have written is ours (V0_PREF_VALUES, as prefs_originals_v0):
    v0 rewrote all of PREFS on every sync, and prefs.js may still hold an
    older v0 value (content-override 1 written in light mode while the
    block now says 0, when the browser saved its prefs after a switch)."""
    if has_v0_block(userjs_text):
        return prefs_originals_v0(prefs_text)
    current = parse_prefs(prefs_text)
    ours = block_prefs(userjs_text)
    out = {}
    for pref in PREFS:
        value = current.get(pref)
        if value is None or ours.get(pref) == value:
            out[pref] = {"absent": True}
        else:
            out[pref] = {"value": value}
    return out


def prefs_originals_v0(prefs_text):
    """prefs_originals() without a v1 record: a value v0 could have written
    is ours."""
    current = parse_prefs(prefs_text)
    out = {}
    for pref in PREFS:
        value = current.get(pref)
        if value is None or value in V0_PREF_VALUES[pref]:
            out[pref] = {"absent": True}
        else:
            out[pref] = {"value": value}
    return out


def prefs_restore(text, plan):
    """`text` (prefs.js) after `plan`: [(pref, value literal or None)].
    None deletes the pref's lines, a value replaces the first one (or is
    appended) and deletes the others."""
    lines = _lines(text)
    nl = _newline_of(text)
    for pref, value in plan:
        hits = []
        for i, line in enumerate(lines):
            match = _PREF_LINE.fullmatch(_line_body(line))
            if match and match.group(1) == pref:
                hits.append(i)
        new_line = None if value is None else 'user_pref("%s", %s);' % (pref, value)
        if new_line is not None and not hits:
            if lines and not lines[-1].endswith("\n"):
                lines[-1] += nl
            lines.append(new_line + nl)
            continue
        out = []
        for i, line in enumerate(lines):
            if i not in hits:
                out.append(line)
            elif new_line is not None and i == hits[0]:
                ending = line[len(line.rstrip("\r\n")):]
                out.append(new_line + ending)
        lines = out
    return "".join(lines)


def prefs_plan_v0(text):
    """Without a v1 state: delete only the lines carrying a value v0 wrote."""
    current = parse_prefs(text)
    return [(p, None) for p in PREFS if current.get(p) in V0_PREF_VALUES[p]]


def prefs_plan_lost(text, ours):
    """Without any record (state.json, pending file and backup all lost),
    with `ours` ({pref: value} of the managed block taken out of user.js):
    delete the lines carrying a value v0 wrote or the one the block set
    (prefs_originals' rule). A pref of the block missing from prefs.js is
    deleted too: a running browser writes the block's value at exit. The
    two scope prefs get back a value the block's came from instead
    (_scope_original), deleted only when the default gives the block's."""
    current = parse_prefs(text)
    plan = []
    for p in PREFS:
        if current.get(p) in V0_PREF_VALUES[p]:
            plan.append((p, None))
        elif p in ours and current.get(p) in (None, ours[p]):
            plan.append((p, _scope_original(p, ours[p])))
    return plan


def _scope_original(pref, literal):
    """An original value of a scope pref the block set to `literal`
    (companion_prefs only flips SCOPE_PROFILE), None (delete the line) when
    `literal` is the one the default gives, or for any other pref. A guess
    (lost state only): it takes the browser's own default to be
    AUTODISABLE_DEFAULT / STARTUP_SCAN_DEFAULT, so a browser whose default
    differs gets a user value where it had none."""
    if pref not in (PREF_AUTODISABLE, PREF_STARTUP_SCAN) \
            or not isinstance(literal, str) or not _SCOPE_LITERAL.fullmatch(literal):
        return None
    value = int(literal)
    if pref == PREF_AUTODISABLE:
        return None if value == AUTODISABLE_DEFAULT & ~SCOPE_PROFILE else str(value | SCOPE_PROFILE)
    return None if value == STARTUP_SCAN_DEFAULT | SCOPE_PROFILE else str(value & ~SCOPE_PROFILE)


def prefs_plan_record(record, prefs):
    """Restore `prefs` to their original values of `record`."""
    plan = []
    for pref in PREFS:
        if pref in prefs:
            item = record["prefs_original"].get(pref, {"absent": True})
            plan.append((pref, item.get("value")))
    return plan


def prefs_apply(profile, plan, warnings=None, family=None, pid=None):
    """Apply `plan` to `profile`/prefs.js (never created, never deleted).
    Returns True when the file changed. Raises OSError."""
    path = os.path.join(profile, PREFS_JS)
    text = read_optional(path, PREFS_READ_LIMIT)
    if text is None or not plan:
        return False
    new = prefs_restore(text, plan)
    if new == text:
        return False
    return write_if_changed(path, new, warnings, family, pid, make_dirs=False)


def lock_instance(profile):
    """(lock_state, instance key): the key ("pid:starttime" of the process
    holding .parentlock, "?" when it cannot be told) changes when the browser
    restarts; None while the profile is free."""
    state = lock_state(profile)
    if state == LOCK_FREE:
        return state, None
    key = "?"
    try:
        fd = os.open(os.path.join(profile, PARENT_LOCK),
                     os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    except (OSError, ValueError):
        fd = None
    if fd is not None:
        try:
            info = _getlk(fd)
            if info[0] != fcntl.F_UNLCK and info[4] > 0:
                pid = info[4]
                stat_text = read_text(os.path.join(PROC_DIR, str(pid), "stat"), limit=4096)
                fields = stat_text[stat_text.rindex(")") + 2:].split()
                key = "%d:%s" % (pid, fields[19])
        except (OSError, ValueError, IndexError):
            pass
        finally:
            os.close(fd)
    return state, key


def sweep_stale_tmp(folders, now=None):
    """Remove the stale *.tmp files write_if_changed() may have left behind."""
    now = time.time() if now is None else now
    for folder in sorted(set(folders)):
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for name in names:
            if not _STALE_TMP.fullmatch(name):
                continue
            full = os.path.join(folder, name)
            try:
                st = os.lstat(full)
                if stat.S_ISREG(st.st_mode) and now - st.st_mtime >= STALE_TMP_AGE:
                    os.unlink(full)
            except OSError:
                pass


def _target_dir(path):
    return os.path.dirname(os.path.realpath(path))


