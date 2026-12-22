# ============================================================================
# companion
# ============================================================================

# Pure functions: the bytes of the companion add-on, the text of the native
# messaging manifest and of the host wrapper. Writing them is the sync's job.

# Fixed zip metadata, so that the same sources always give the same bytes and
# a sync that changes nothing writes nothing (the xpi is compared byte for
# byte). 1980-01-01 is the earliest date a zip entry can hold.
_XPI_DATE = (1980, 1, 1, 0, 0, 0)
_XPI_MODE = 0o100644  # regular file, rw-r--r--
_XPI_SYSTEM = 3       # "made by" Unix, whatever the platform
_XPI_MAX_BYTES = 4 * 1024 * 1024


def _xpi_sources(ext_dir):
    """Sorted (zip name, path) of the regular files under `ext_dir`.
    Hidden files and folders, symlinks and anything else are left out."""
    def fail(exc):
        raise exc
    out = []
    for top, dirs, files in os.walk(ext_dir, onerror=fail, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".")
                         and not os.path.islink(os.path.join(top, d)))
        for name in files:
            path = os.path.join(top, name)
            if name.startswith(".") or not stat.S_ISREG(os.lstat(path).st_mode):
                continue
            rel = os.path.relpath(path, ext_dir).split(os.sep)
            out.append(("/".join(rel), path))
    out.sort()
    return out


def companion_xpi(ext_dir):
    """The companion add-on as xpi bytes, built from the files of `ext_dir`
    (<plugin>/extension). Deterministic: stored (not deflated) entries in
    sorted name order, with a fixed date, mode and creator system, so two
    builds of the same sources are identical. manifest.json must sit at the
    root of `ext_dir`. Raises OSError when the folder is unreadable and
    ValueError when manifest.json is missing or the add-on is too large."""
    import zipfile  # here: ~9 ms that only a sync building the xpi pays
    sources = _xpi_sources(ext_dir)
    # The messages name the folder only (sync warnings never hold a path).
    label = os.path.basename(os.path.normpath(ext_dir)) + "/"
    if "manifest.json" not in (name for name, _ in sources):
        raise ValueError("%s: no manifest.json" % label)
    buf = io.BytesIO()
    total = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        for name, path in sources:
            with open(path, "rb") as f:
                data = f.read(_XPI_MAX_BYTES + 1)
            total += len(data)
            if total > _XPI_MAX_BYTES:
                raise ValueError("%s: larger than %d bytes" % (label, _XPI_MAX_BYTES))
            info = zipfile.ZipInfo(name, date_time=_XPI_DATE)
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = _XPI_SYSTEM
            info.external_attr = _XPI_MODE << 16
            zf.writestr(info, data)
    return buf.getvalue()


# The signed xpi: the sources (at most _XPI_MAX_BYTES) plus Mozilla's
# META-INF/ signature files.
_SIGNED_XPI_MAX_BYTES = 2 * _XPI_MAX_BYTES
# One of these makes a signature (COSE, or the older PKCS#7 one).
SIGNATURE_FILES = ("META-INF/cose.sig", "META-INF/mozilla.rsa")


def companion_sources_key(ext_dir):
    """A fingerprint of the sources companion_xpi() packs from `ext_dir`:
    the sha256 of their (name, mtime_ns, size). Raises OSError."""
    items = []
    for name, path in _xpi_sources(ext_dir):
        st = os.lstat(path)
        items.append([name, st.st_mtime_ns, st.st_size])
    return hashlib.sha256(json.dumps(items).encode("utf-8")).hexdigest()


def _zip_entries(data, limit):
    """{name: bytes} of the zip `data`, pure directory entries left out.
    ValueError when it is not a zip, holds a duplicate name, an entry that
    cannot be read or more than `limit` bytes of content."""
    import zipfile
    import zlib
    errors = (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError, EOFError,
              ValueError, OverflowError)
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except errors:
        raise ValueError("not a zip file") from None
    out = {}
    total = 0
    with zf:
        for info in zf.infolist():
            name = info.filename
            if name.endswith("/") and not info.file_size:
                continue
            if name in out:
                raise ValueError("duplicate entry")
            total += info.file_size
            if total > limit:
                raise ValueError("contents larger than %d bytes" % limit)
            try:
                with zf.open(info) as f:
                    body = f.read(limit + 1)
            except errors:
                raise ValueError("corrupt entry") from None
            if len(body) != info.file_size:
                raise ValueError("corrupt entry")
            out[name] = body
    return out


def _gecko_id(manifest):
    """The gecko id of the manifest.json bytes `manifest`, None without one."""
    try:
        doc = json.loads(manifest.decode("utf-8"))
    except (ValueError, RecursionError):
        return None
    for key in ("browser_specific_settings", "applications"):
        gecko = doc.get(key) if isinstance(doc, dict) else None
        gecko = gecko.get("gecko") if isinstance(gecko, dict) else None
        if isinstance(gecko, dict) and isinstance(gecko.get("id"), str):
            return gecko["id"]
    return None


def companion_signed_problem(data, unsigned):
    """Why the signed xpi `data` is not the add-on of `unsigned` (the
    companion_xpi() bytes of the sources), None when it is: a zip whose
    entries outside META-INF/ are byte for byte those of `unsigned` (same
    names, none missing or extra), whose manifest.json names COMPANION_ID,
    and that holds a Mozilla signature (SIGNATURE_FILES). The reason holds
    no path."""
    if len(data) > _SIGNED_XPI_MAX_BYTES:
        return "larger than %d bytes" % _SIGNED_XPI_MAX_BYTES
    try:
        got = _zip_entries(data, _SIGNED_XPI_MAX_BYTES)
        want = _zip_entries(unsigned, _SIGNED_XPI_MAX_BYTES)
    except ValueError as exc:
        return str(exc)
    content = {n: b for n, b in got.items() if not n.startswith("META-INF/")}
    if sorted(content) != sorted(want):
        return "its files are not those of %s/" % EXTENSION_DIR
    if any(content[name] != want[name] for name in want):
        return "a file differs from %s/" % EXTENSION_DIR
    if _gecko_id(content.get("manifest.json", b"")) != COMPANION_ID:
        return "manifest.json does not name %s" % COMPANION_ID
    if not any(name in got for name in SIGNATURE_FILES):
        return "no Mozilla signature in META-INF/"
    return None


# Per-profile companion states (contract companion_state). "outdated" is
# told by status only (the running host speaks another protocol).
COMPANION_OFF = "off"
COMPANION_UNSUPPORTED = "unsupported_variant"
COMPANION_NO_PLUGIN = "no_plugin_dir"
COMPANION_ENFORCED = "signing_enforced"
COMPANION_REFUSED = "signing_required"
COMPANION_REMOVED = "removed_by_user"
COMPANION_PENDING = "pending_restart"
COMPANION_INSTALLED = "installed"
COMPANION_DISABLED = "disabled"
COMPANION_OUTDATED = "outdated"
# States that keep the add-on in the profile (a disabled one stays: the
# user enables it again in about:addons).
COMPANION_DEPOSITED = (COMPANION_PENDING, COMPANION_INSTALLED, COMPANION_DISABLED)
# States the browser registered the add-on in (sync marks it "seen").
COMPANION_REGISTERED = (COMPANION_INSTALLED, COMPANION_DISABLED)
# Variants whose browser runs in a sandbox the host cannot run from (D6).
COMPANION_SANDBOXED = ("flatpak", "snap")
# Firefox channels that require signed add-ons (MOZ_REQUIRE_SIGNING:
# release, ESR and Beta): an unsigned xpi would be deleted at startup, so
# only the signed one is deposited there (signing_enforced without it).
SIGNED_CHANNELS = ("release", "esr", "beta")
# Firefox channels built without MOZ_REQUIRE_SIGNING (Nightly, Developer
# Edition, a local build): with our pref they never delete the add-on.
UNSIGNED_CHANNELS = ("nightly", "aurora", "default")
# Families built without MOZ_REQUIRE_SIGNING (checked on LibreWolf 160).
# On these builds and channels only the user removes the add-on.
UNSIGNED_FAMILIES = ("librewolf",)
# Where distributions and Mozilla's tarball install Firefox. A profile that
# never ran has no compatibility.ini to name its build: its channel is that of
# these builds ($BG_FIREFOX_BUILDS, colon-separated, replaces the list).
FIREFOX_BUILDS = ("/usr/lib64/firefox", "/usr/lib/firefox", "/usr/lib64/firefox-esr",
                  "/usr/lib/firefox-esr", "/opt/firefox")
ENV_FIREFOX_BUILDS = "BG_FIREFOX_BUILDS"
EXTENSIONS_JSON = "extensions.json"
CHANNEL_PREFS_REL = os.path.join("defaults", "pref", "channel-prefs.js")
_EXTENSIONS_JSON_LIMIT = 64 * 1024 * 1024
_COMPAT_LINE = re.compile(r"^(LastVersion|LastPlatformDir)=([^\r\n]{1,4096}?)\r?$", re.M)
_CHANNEL_PREF = re.compile(
    r'^\s*pref\(\s*"app\.update\.channel"\s*,\s*"([A-Za-z0-9_.-]{1,64})"\s*\)', re.M)
_SCOPE_LITERAL = re.compile(r"-?[0-9]{1,10}")


def companion_prefs(originals, signed=False):
    """[(pref, JS literal)] of the companion prefs for the original prefs.js
    values `originals` ({pref: JS literal or None}): unsigned add-ons
    allowed (not for the `signed` xpi, which every build loads), and of
    the two scope prefs only the profile bit changes (no sideload prompt,
    an existing profile scans its extensions/ folder at the next start); a
    missing or odd value counts as the default."""
    def scope(pref, default):
        value = originals.get(pref)
        if value is not None and _SCOPE_LITERAL.fullmatch(value):
            return int(value)
        return default
    return ([] if signed else [(PREF_SIGNATURES, "false")]) + [
        (PREF_AUTODISABLE, str(scope(PREF_AUTODISABLE, AUTODISABLE_DEFAULT) & ~SCOPE_PROFILE)),
        (PREF_STARTUP_SCAN, str(scope(PREF_STARTUP_SCAN, STARTUP_SCAN_DEFAULT) | SCOPE_PROFILE)),
    ]


def companion_guard(originals, prefs):
    """[(pref, JS literal)] of the guarded prefs `prefs` (GUARDED_PREFS) at
    their value of `originals` (record["prefs_original"]), the browser
    default for one absent or odd: what the block holds for them while their
    restore in prefs.js waits for the browser to close. RFP's "default" is
    true: we only own it while it is on without our block."""
    defaults = {PREF_SIGNATURES: "true", PREF_AUTODISABLE: str(AUTODISABLE_DEFAULT),
                PREF_STARTUP_SCAN: str(STARTUP_SCAN_DEFAULT), RFP_PREF: "true"}
    out = []
    for pref in GUARDED_PREFS:
        if pref in prefs:
            value = originals.get(pref, {}).get("value")
            valid = value in ("true", "false") if pref in (PREF_SIGNATURES, RFP_PREF) \
                else value is not None and _SCOPE_LITERAL.fullmatch(value)
            out.append((pref, value if valid else defaults[pref]))
    return out


def companion_xpi_path(profile_path):
    return os.path.join(profile_path, EXTENSIONS_DIR, COMPANION_XPI)


def compat_values(profile_path):
    """{"LastVersion", "LastPlatformDir"} found in the profile's
    compatibility.ini (missing keys left out; {} without the file)."""
    try:
        text = read_text(os.path.join(profile_path, "compatibility.ini"), limit=65536)
    except (OSError, ValueError):
        return {}
    out = {}
    for key, value in _COMPAT_LINE.findall(text):
        out.setdefault(key, value)
    return out


def browser_channel(compat):
    """The update channel of the browser build that last ran the profile
    (`compat`: compat_values()), None when it cannot be read."""
    folder = compat.get("LastPlatformDir")
    if not folder or not os.path.isabs(folder):
        return None
    return _channel_of(folder)


def _channel_of(folder):
    try:
        match = _CHANNEL_PREF.search(read_text(os.path.join(folder, CHANNEL_PREFS_REL), limit=65536))
    except (OSError, ValueError):
        return None
    return match.group(1) if match else None


def installed_firefox_signed(env=None):
    """True when a Firefox build installed in FIREFOX_BUILDS is on a channel
    that requires signed add-ons."""
    env = os.environ if env is None else env
    builds = env.get(ENV_FIREFOX_BUILDS)
    folders = FIREFOX_BUILDS if builds is None else [f for f in builds.split(":") if os.path.isabs(f)]
    return any(_channel_of(f) in SIGNED_CHANNELS for f in folders)


def companion_entry(profile_path):
    """The companion add-on's entry (a dict) in addons[] of the profile's
    extensions.json, the visible one when there are several; None when the
    file is missing, unreadable, larger than _EXTENSIONS_JSON_LIMIT or not
    JSON, or names no such add-on."""
    try:
        doc = json.loads(read_text(os.path.join(profile_path, EXTENSIONS_JSON),
                                   limit=_EXTENSIONS_JSON_LIMIT))
    except (OSError, ValueError, RecursionError):
        return None
    addons = doc.get("addons") if isinstance(doc, dict) else None
    if not isinstance(addons, list):
        return None
    entries = [a for a in addons if isinstance(a, dict) and a.get("id") == COMPANION_ID]
    visible = [a for a in entries if a.get("visible") is not False]
    return (visible or entries or [None])[0]


def companion_registered(profile_path):
    """True when the profile's extensions.json names the companion add-on."""
    return companion_entry(profile_path) is not None


def companion_disabled(entry):
    """True when the extensions.json `entry` of the add-on says it does not
    run: inactive, disabled by the user (about:addons) or by the browser."""
    return entry.get("active") is False or entry.get("userDisabled") is True \
        or entry.get("appDisabled") is True


def _mtime(path):
    try:
        return os.stat(path).st_mtime
    except OSError:
        return None


def companion_refused(profile_path, comp):
    """True when the browser deleted the add-on we deposited: it started
    since (compatibility.ini or extensions.json newer than the deposit),
    the xpi is gone and extensions.json does not name it."""
    if comp is None or comp["dropped"] is None:
        return False
    if os.path.lexists(companion_xpi_path(profile_path)):
        return False
    started = [m for m in (_mtime(os.path.join(profile_path, "compatibility.ini")),
                           _mtime(os.path.join(profile_path, EXTENSIONS_JSON)))
               if m is not None and m > comp["dropped"]]
    return bool(started) and not companion_registered(profile_path)


def companion_can_refuse(family, compat):
    """False when the build that last ran the profile (`compat`:
    compat_values()) never deletes an unsigned add-on: an add-on gone from
    it was removed by the user. True when unknown."""
    if family in UNSIGNED_FAMILIES:
        return False
    return not (family == "firefox" and browser_channel(compat) in UNSIGNED_CHANNELS)


def companion_state(profile_path, family, variant, comp, enabled, available, compat=None, env=None,
                    signed=False):
    """The companion state of one profile (COMPANION_*, never "outdated").
    `comp` is the profile's record["companion"], `enabled` liveControl,
    `available` whether the add-on can be deposited (sync: --plugin-dir and
    a built xpi; status: we deposited it), `signed` whether that add-on is
    the signed xpi (sync: the one chosen; status: the one deposited)."""
    if not enabled:
        return COMPANION_OFF
    if variant in COMPANION_SANDBOXED:
        return COMPANION_UNSUPPORTED
    compat = compat_values(profile_path) if compat is None else compat
    removed = (comp is not None and not os.path.lexists(companion_xpi_path(profile_path))
               and (comp["seen"] or (not companion_can_refuse(family, compat)
                                     and companion_refused(profile_path, comp))))
    if removed and comp["signed"]:
        # The signed add-on removed in about:addons: the removal holds
        # even where the unsigned one would be signing_enforced (no signed
        # xpi this sync, or an unusable one).
        return COMPANION_REMOVED
    if not signed and family == "firefox" and browser_channel(compat) in SIGNED_CHANNELS:
        return COMPANION_ENFORCED
    if not signed and family == "firefox" and not compat and installed_firefox_signed(env):
        # Never ran: the Firefox installed here is the one that will.
        return COMPANION_ENFORCED
    if removed:
        # Seen registered then gone, or gone from a build that never deletes
        # it: removed in about:addons. Left out until liveControl is turned
        # off and on (or an uninstall).
        return COMPANION_REMOVED
    if comp is not None and comp["refused"] is not None \
            and comp["refused"] == (compat.get("LastVersion") or "") \
            and (comp["signed"] or not signed):
        # The signed xpi gets its chance where the unsigned one was refused.
        return COMPANION_REFUSED
    if companion_refused(profile_path, comp):
        return COMPANION_REFUSED
    if not available:
        return COMPANION_NO_PLUGIN
    entry = companion_entry(profile_path) if os.path.isfile(companion_xpi_path(profile_path)) \
        else None
    if entry is None:
        return COMPANION_PENDING
    return COMPANION_DISABLED if companion_disabled(entry) else COMPANION_INSTALLED


def native_manifest_text(wrapper_path):
    """The native messaging manifest (<NATIVE_MANIFEST_NAME>) that lets the
    companion add-on, and only it, start the host at `wrapper_path`, an
    absolute path (ValueError otherwise)."""
    if not isinstance(wrapper_path, str) or not os.path.isabs(wrapper_path):
        raise ValueError("the native host path must be absolute: %r" % (wrapper_path,))
    doc = collections.OrderedDict([
        ("name", NATIVE_HOST_NAME),
        ("description", "Browser Glass helper"),
        ("path", wrapper_path),
        ("type", "stdio"),
        ("allowed_extensions", [COMPANION_ID]),
    ])
    return json.dumps(doc, indent=2) + "\n"


# The wrapper imports the script rather than running it, so Python reuses
# its compiled bytecode (from pycache_prefix, outside the plugin folder)
# instead of compiling the whole file at every browser start. Appended to
# sys.path, never first: under -I nothing in the plugin folder shadows the
# standard library.
_HOST_BOOTSTRAP = ("import sys; sys.path.append(sys.argv.pop(1)); import " + PROG
                   + "; sys.exit(" + PROG + ".main())")


def host_wrapper_text(plugin_dir, pyc_dir):
    """The /bin/sh wrapper the browser runs as the native host: it imports
    this file from the absolute `plugin_dir`, its bytecode cached under the
    absolute `pyc_dir` (pyc_cache_dir; ValueError when either is not
    absolute), and runs main() with the browser's own arguments (manifest
    path, add-on id) after `native-host --data <plugin_dir>/data`. Paths are
    shell-quoted."""
    for path in (plugin_dir, pyc_dir):
        if not isinstance(path, str) or not os.path.isabs(path):
            raise ValueError("the plugin and bytecode folders must be absolute: %r" % (path,))
    plugin_dir = os.path.normpath(plugin_dir)
    data = os.path.join(plugin_dir, "data")
    return ("#!/bin/sh\n"
            "# browserGlass: native messaging host of the companion add-on"
            " (generated, do not edit).\n"
            "exec python3 -I -X pycache_prefix=%s -c %s %s native-host --data %s \"$@\"\n"
            % (shlex.quote(os.path.normpath(pyc_dir)), shlex.quote(_HOST_BOOTSTRAP),
               shlex.quote(plugin_dir), shlex.quote(data)))


