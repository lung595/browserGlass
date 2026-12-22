# ============================================================================
# discover
# ============================================================================

# XDG base directories, relative to $HOME when the variable is unset, empty or
# not absolute (the XDG spec says a relative value must be ignored).
XDG_DEFAULTS = {
    "XDG_CONFIG_HOME": ".config",
    "XDG_CACHE_HOME": ".cache",
    "XDG_STATE_HOME": ".local/state",
    "XDG_DATA_HOME": ".local/share",
}

# One discovered profile.
#   id       profile_id: first 12 hex chars of sha256 of the profile's
#            canonical absolute path (os.path.realpath), so the id is the same
#            whichever root (or symlink) the profile was reached through.
#   family   FAMILIES; variant: VARIANTS (from the root it was found under)
#   root     absolute path of that root (as configured, symlinks not resolved)
#   path     absolute, normalised profile path (symlinks not resolved)
#            name and path are str decoded with surrogateescape: a non-UTF-8
#            byte becomes a lone surrogate, so JSON output must keep
#            json.dumps' default ensure_ascii=True (it escapes them).
#   name     Name= from profiles.ini, else the folder name minus its salt
#   default  the profile Firefox starts by default for this root
#   source   "ini" (listed in profiles.ini) or "scan" (found by scan_groups)
Profile = collections.namedtuple("Profile", "id family variant root path name default source")
# One [ProfileN] entry of profiles.ini; path is absolute and normalised.
IniProfile = collections.namedtuple("IniProfile", "name path default")

_INI_PROFILE_SECTION = re.compile(r"Profile[0-9]+")


def home_dir(env=None):
    """$HOME from `env` (default os.environ), else the password database."""
    env = os.environ if env is None else env
    home = env.get("HOME") or ""
    if not os.path.isabs(home):
        try:
            home = pwd.getpwuid(os.getuid()).pw_dir
        except KeyError:
            home = "/"
    return os.path.normpath(home)


def xdg_dir(name, env=None):
    """The XDG base directory `name` (a key of XDG_DEFAULTS) for `env`."""
    env = os.environ if env is None else env
    value = env.get(name) or ""
    if os.path.isabs(value):
        return os.path.normpath(value)
    return os.path.join(home_dir(env), XDG_DEFAULTS[name])


def root_path(root, env=None):
    """Absolute path of a ROOTS entry for `env` (base "home" or "config")."""
    base = xdg_dir("XDG_CONFIG_HOME", env) if root.base == "config" else home_dir(env)
    return os.path.normpath(os.path.join(base, root.rel))


def profile_id(path):
    """profile_id of the contract: sha256 of the canonical absolute path, 12 hex chars."""
    real = os.path.realpath(os.path.abspath(path))
    return hashlib.sha256(os.fsencode(real)).hexdigest()[:12]


def _ini_sections(text):
    """{section name: {key: value}} of an INI text (insertion order), tolerant
    of garbage, following Firefox's nsINIParser where it matters:

    lines are split on "\\r" and "\\n" only (not on U+2028 & co.); blank lines
    and lines starting with ';' or '#' are skipped; a line without '=', or
    outside any section, or after a header without ']', is ignored; keys are
    case-sensitive; a repeated key keeps its LAST value and a repeated
    section header continues the same section. Keys and values are stripped
    (more lenient than Firefox).
    """
    sections = {}
    current = None
    for raw in text.lstrip("\ufeff").replace("\r", "\n").split("\n"):
        line = raw.strip()
        if not line or line[0] in ";#":
            continue
        if line[0] == "[":
            end = line.find("]")
            if end < 0:
                current = None
                continue
            current = sections.setdefault(line[1:end].strip(), {})
            continue
        if current is None or "=" not in line:
            continue
        key, _, value = line.partition("=")
        current[key.strip()] = value.strip()
    return sections


def _ini_path(root, value, relative):
    """Absolute normalised path of a Path=/Default= value, or None."""
    if not value or "\0" in value:
        return None
    if relative and not os.path.isabs(value):
        value = os.path.join(root, value)
    if not os.path.isabs(value):
        return None
    return os.path.normpath(value)


def _firefox_accepts(sections):
    """Names of the [ProfileN] sections Firefox itself loads.

    nsToolkitProfileService reads Profile0, Profile1, ... and stops at the
    first one that is missing or has no IsRelative=; it skips an entry
    without Name= or Path=, and one whose IsRelative is not "1" (absolute)
    with a Path that is not absolute.
    """
    accepted = set()
    index = 0
    while True:
        name = "Profile%d" % index
        keys = sections.get(name)
        if keys is None or "IsRelative" not in keys:
            return accepted
        index += 1
        path = keys.get("Path")
        if path is None or "Name" not in keys:
            continue
        if keys["IsRelative"] != "1" and not os.path.isabs(path):
            continue
        accepted.add(name)


def parse_profiles_ini(root):
    """The profiles listed in `root`/profiles.ini, as IniProfile records.

    The listing is lenient (as v0 was): every [ProfileN] section with a
    usable Path= is returned, in file order. IsRelative=0 means Path= is
    absolute, any other value relative to the root, and when it is missing
    an absolute Path is taken as is.

    The `default` flag follows Firefox and is only ever set on entries
    Firefox itself loads (_firefox_accepts): the Default= of the
    [Install<hash>] sections (one per installation sharing the root) when it
    names such an entry (paths compared canonically); otherwise the LAST
    such entry carrying Default=1. A missing, unreadable or garbled file
    gives what could be understood, possibly []. Paths are not checked for
    existence here.
    """
    try:
        text = read_text(os.path.join(root, PROFILES_INI))
    except (OSError, ValueError):
        return []
    sections = _ini_sections(text)
    accepted = _firefox_accepts(sections)
    entries = []        # (label, path, accepted by Firefox, Default=1)
    install_defaults = []
    for name, keys in sections.items():
        if name.startswith("Install") and len(name) > len("Install"):
            value = keys.get("Default", "")
            path = _ini_path(root, value, not os.path.isabs(value))
            if path:
                install_defaults.append(path)
        elif _INI_PROFILE_SECTION.fullmatch(name):
            value = keys.get("Path", "")
            is_rel = keys.get("IsRelative")
            relative = is_rel != "0" if is_rel is not None else not os.path.isabs(value)
            path = _ini_path(root, value, relative)
            if path is None:
                continue
            label = keys.get("Name") or os.path.basename(path)
            entries.append((label, path, name in accepted, keys.get("Default") == "1"))
    # Compare canonical paths: Default= may name the profile another way.
    loaded = {os.path.realpath(path) for _, path, ok, _ in entries if ok}
    installs = {real for real in map(os.path.realpath, install_defaults) if real in loaded}
    if installs:
        return [IniProfile(n, p, ok and os.path.realpath(p) in installs)
                for n, p, ok, _ in entries]
    flagged = [i for i, (_, _, ok, flag) in enumerate(entries) if ok and flag]
    last = flagged[-1] if flagged else -1
    return [IniProfile(n, p, i == last) for i, (n, p, _, _) in enumerate(entries)]


def _profile_label(folder):
    """Display name of a profile folder: "abcd1234.work" -> "work"."""
    salt, dot, rest = folder.partition(".")
    return rest if dot and salt and rest else folder


def scan_groups(root, known=()):
    """Profiles under `root` that profiles.ini does not list: the new profile
    manager's Profile Groups keep their profiles in the root without an ini
    entry. A profile here is a real (non-symlink) folder directly under the
    root holding a prefs.js. Folders whose realpath is in `known` are left
    out. Returns [(name, absolute path)] sorted by folder name.
    """
    known = set(known)
    found = []
    try:
        with os.scandir(root) as it:
            entries = sorted(it, key=lambda e: e.name)
    except OSError:
        return []
    for entry in entries:
        try:
            if entry.is_symlink() or not entry.is_dir(follow_symlinks=False):
                continue
        except OSError:
            continue
        path = os.path.normpath(os.path.join(root, entry.name))
        if not os.path.isfile(os.path.join(path, PREFS_JS)):
            continue
        real = os.path.realpath(path)
        if real in known:
            continue
        known.add(real)
        found.append((_profile_label(entry.name), path))
    return found


def _overlaps(real, others):
    """True when the canonical path `real` equals, contains or sits inside one
    of the canonical paths `others`."""
    for other in others:
        if real == other:
            return True
        low, high = sorted((real, other), key=len)
        if high.startswith(low.rstrip(os.sep) + os.sep):
            return True
    return False


def _contains_any(real, others):
    """True when the canonical path `real` equals or contains one of `others`."""
    prefix = real.rstrip(os.sep) + os.sep
    return any(other == real or other.startswith(prefix) for other in others)


def find_profiles(env=None):
    """Every profile of every ROOTS entry for `env`, as Profile records.

    Roots are walked in ROOTS order; a root reached a second time through a
    symlink (e.g. ~/.mozilla/firefox -> ~/.config/mozilla/firefox) is skipped,
    and a profile reachable twice is kept once, at its first sighting: the
    first root in ROOTS order gives it its family and variant, even when the
    folder lives under another browser's root (e.g. a LibreWolf profile
    listed in Firefox's profiles.ini). Entries of profiles.ini come first,
    then scan_groups. Listed paths that are not folders are dropped, and so
    is a folder we must never write into as a profile: one that equals or
    contains $HOME, an XDG base directory or any profile root (Path=., ..,
    ~/.librewolf...), or that equals, contains or sits inside a profile
    already found (Path=a.one/chrome). A folder whose path below $HOME holds
    a newline is skipped too: status could not show it as a one-line
    "~/..." path (schema defs.tilde_path).
    """
    home = home_dir(env)
    guarded = {os.path.realpath(home)}
    guarded.update(os.path.realpath(xdg_dir(name, env)) for name in XDG_DEFAULTS)
    guarded.update(os.path.realpath(root_path(root, env)) for root in ROOTS)
    seen_roots = set()
    seen = set()
    result = []
    for root in ROOTS:
        top = root_path(root, env)
        try:
            if not os.path.isdir(top):
                continue
        except (OSError, ValueError):
            continue
        real_top = os.path.realpath(top)
        if real_top in seen_roots:
            continue
        seen_roots.add(real_top)
        candidates = [(p.name, p.path, p.default, "ini") for p in parse_profiles_ini(top)]
        candidates += [(name, path, False, "scan") for name, path in scan_groups(top, seen)]
        for name, path, default, source in candidates:
            try:
                if not os.path.isdir(path):
                    continue
            except (OSError, ValueError):
                continue
            if "\n" in os.path.relpath(os.path.normpath(path), home):
                continue
            real = os.path.realpath(path)
            if _contains_any(real, guarded) or _overlaps(real, seen):
                continue
            seen.add(real)
            result.append(Profile(profile_id(path), root.family, root.variant, top, path,
                                  name, default, source))
    return result


# ---- Zen transparency mods ---------------------------------------------------
# Zen's mod manager keeps the registry of installed mods at the profile root,
# <profile>/zen-themes.json (its modsDataFile is profileDir/zen-themes.json;
# chrome/ only holds the generated chrome/zen-themes.css and the mod folders
# chrome/zen-themes/<uuid>/). <profile>/chrome/zen-themes.json, the path first
# guessed by the plan, is read as a fallback. The registry is an object
# {uuid: {id, name, description, tags, enabled, ...}} (a list is accepted
# too). An enabled mod whose name or tags speak of transparency (a word that
# starts with transparen, translucen, glass, blur, acrylic or the word mica;
# the free-text description is not read), or a zen.* pref of the same kind
# that is on once user.js has overridden prefs.js, would stack its own
# see-through background with ours: status and sync warn, nothing is
# changed. Not checked against a Zen install (none here); a file that is
# missing, unreadable or corrupt simply detects nothing.
WARN_ZEN_MOD = "zen_transparency_mod"
ZEN_MOD_FILES = (ZEN_THEMES_JSON, os.path.join(CHROME_DIR, ZEN_THEMES_JSON))
_ZEN_MOD_WORDS = re.compile(r"\b(?:transparen|translucen|glass|blur|acrylic|mica\b)", re.I)
_ZEN_PREF = re.compile(r"zen\.[A-Za-z0-9._-]*(?:transparen|translucen|acrylic|blur|mica)[A-Za-z0-9._-]*",
                       re.I)
_OFF_WORDS = ("", "false", "0", "no", "off", "none", "null")


def _word_on(text):
    """False for a text that reads as off: empty, false, no, off, none,
    null or a number equal to 0; True otherwise."""
    text = text.strip().lower()
    if text in _OFF_WORDS:
        return False
    try:
        return float(text) != 0.0
    except ValueError:
        return True


def _zen_pref_on(value):
    """A user_pref value literal that turns a feature on: true, a non-zero
    number or a string that does not read as off ("false", "0", "")."""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    return _word_on(value)


def _zen_mod_enabled(value):
    """A mod's "enabled" value: missing (None) counts as enabled; false, 0
    and the strings "false" / "0" do not."""
    if value is None or value is True:
        return True
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return _word_on(value)
    return bool(value)


def _zen_mod_hits(mod):
    if not isinstance(mod, dict) or not _zen_mod_enabled(mod.get("enabled")):
        return False
    words = [mod.get("name")]
    tags = mod.get("tags")
    if isinstance(tags, list):
        words.extend(tags)
    return any(isinstance(w, str) and _ZEN_MOD_WORDS.search(w) for w in words)


def zen_transparency(profile):
    """True when the Zen profile folder `profile` has a transparency mod
    or pref enabled. Never raises."""
    for rel in ZEN_MOD_FILES:
        try:
            doc = json.loads(read_text(os.path.join(profile, rel)).lstrip("\ufeff"))
        except (OSError, ValueError, RecursionError):
            continue
        mods = doc.values() if isinstance(doc, dict) else doc if isinstance(doc, list) else ()
        if any(_zen_mod_hits(mod) for mod in mods):
            return True
    prefs = {}
    for name in (PREFS_JS, USER_JS):  # user.js is applied last, at startup
        try:
            prefs.update(parse_prefs(read_text(os.path.join(profile, name), limit=PREFS_READ_LIMIT)))
        except (OSError, ValueError):
            continue
    return any(_ZEN_PREF.fullmatch(pref) and _zen_pref_on(value) for pref, value in prefs.items())


def zen_warning(pid):
    return make_warning(WARN_ZEN_MOD, "Zen transparency mod detected; it may stack with browserGlass.",
                        "zen", pid)


# privacy.resistFingerprinting (on by default in LibreWolf) answers every page
# that the colour scheme is light: the darkening colours (_CONTENT_DARKEN,
# under prefers-color-scheme: dark) never apply and the sites' own dark
# versions never show, so a light page with dark text sits on the dark glass.
# browserGlass warns ("resist_fingerprinting") and sets it to false only in
# the profiles the user listed (settings rfpOffProfiles, the checklist's Fix).
WARN_RFP = "resist_fingerprinting"
LIBREWOLF_OVERRIDES = "librewolf.overrides.cfg"
# the file is JavaScript: comments and other strings are matched first, no group set
_RFP_CFG = re.compile(r"//[^\n]*|/\*.*?(?:\*/|\Z)"
                      r"|\b(lockPref|defaultPref|pref)\s*\(\s*[\"']privacy\.resistFingerprinting[\"']"
                      r"\s*,\s*(true|false)\s*\)"
                      r"|\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'", re.S)


def resist_fingerprinting(profile, family, ours=True):
    """True when the profile folder `profile` runs with
    privacy.resistFingerprinting on: its user_pref (prefs.js, then user.js),
    else the default (true in LibreWolf, which a librewolf.overrides.cfg
    beside the profiles may change; a lockPref there wins). Without `ours`,
    our user.js block is left out (the value without our fix). Never raises."""
    default, locked = family == "librewolf", None
    root = os.path.dirname(profile)
    # ~/.librewolf/ (and the Flatpak's) holds the profiles and the overrides;
    # ~/.config/librewolf/ holds the profiles folder librewolf/ and the overrides
    for folder in (root, os.path.dirname(root)) if family == "librewolf" else ():
        try:
            text = read_text(os.path.join(folder, LIBREWOLF_OVERRIDES), limit=PREFS_READ_LIMIT)
        except (OSError, ValueError):
            continue
        for kind, value in _RFP_CFG.findall(text):
            if kind == "lockPref":
                locked = value == "true"
            elif kind:
                default = value == "true"
    if locked is not None:
        return locked
    prefs = {}
    for name in (PREFS_JS, USER_JS):  # user.js is applied last, at startup
        try:
            text = read_text(os.path.join(profile, name), limit=PREFS_READ_LIMIT)
        except (OSError, ValueError):
            continue
        prefs.update(parse_prefs(text if ours or name != USER_JS else strip_ours(USER_JS, text)))
    value = prefs.get(RFP_PREF)
    return default if value not in ("true", "false") else value == "true"


def rfp_warning(family, pid):
    return make_warning(WARN_RFP, "privacy.resistFingerprinting is on: pages always get the light "
                        "colour scheme, so they stay light on the glass. Turn it off in "
                        "about:config, or use the Checklist on the Status page, for dark pages.", family, pid)


