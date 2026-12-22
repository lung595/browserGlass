# ============================================================================
# settings
# ============================================================================

# A domain as the settings and the generated regexps accept it: lowercase
# ASCII labels of letters, digits and "-", separated by dots.
_DOMAIN_LABEL = re.compile(r"[a-z0-9-]{1,63}")
# my-internet style name (key without ".css") and css-mapping.json target,
# as in schema.json defs.site_name / defs.site_domain (a host).
_SITE_NAME = re.compile(r"[+-]?[a-z0-9][a-z0-9.-]*")
_SITE_HOST = re.compile(r"[a-z0-9][a-z0-9.-]*")
# Full stops that URL parsers treat as ".": ideographic, fullwidth, halfwidth.
_IDEOGRAPHIC_DOTS = ("\u3002", "\uff0e", "\uff61")
_TRUE_WORDS = ("true", "1", "yes", "on")
_FALSE_WORDS = ("false", "0", "no", "off")


def normalize_domain(value):
    """The bare host of a user-entered domain or URL, or None when unusable.

    "https://user@Sub.Example.com:8080/path?q" -> "sub.example.com": the
    scheme, user info, port, path and a leading "*." are dropped, and the
    result is lowercased. Otherwise the host is kept as entered, like v0
    did: "www.x.com" stays "www.x.com" (an exclusion covers that host and its
    subdomains, so "www.com" never turns into "com"). An internationalised
    name gets the ASCII form Firefox shows (close to UTS-46
    nontransitional: NFKC, lowercase, NFC, then "xn--" + Punycode per
    non-ASCII label, so U+00DF is kept: "fa\\u00df.de" -> "xn--fa-hia.de").
    IPv6 literals and anything left with characters outside [a-z0-9.-] or
    an empty label give None.
    """
    if not isinstance(value, str):
        return None
    host = value.strip()
    if "://" in host:
        host = host.split("://", 1)[1]
    host = re.split(r"[/?#]", host, maxsplit=1)[0]
    host = host.rpartition("@")[2]
    if host.startswith("["):
        return None
    host = unicodedata.normalize("NFC", unicodedata.normalize("NFKC", host).lower())
    for dot in _IDEOGRAPHIC_DOTS:
        host = host.replace(dot, ".")
    host = host.split(":", 1)[0].strip(".")
    while host.startswith("*."):
        host = host[2:]
    if not host.isascii():
        try:
            host = ".".join(label if label.isascii()
                            else "xn--" + label.encode("punycode").decode("ascii")
                            for label in host.split("."))
        except UnicodeError:
            return None
    if not host or len(host) > 253:
        return None
    if not all(_DOMAIN_LABEL.fullmatch(label) for label in host.split(".")):
        return None
    return host


def normalize_style_name(value):
    """A my-internet style name ("github.com", "+x.org", "-google.com") from a
    settings value: surrounding whitespace and a ".css" suffix are dropped,
    the result is lowercased. None when it does not fit defs.site_name.
    """
    if not isinstance(value, str):
        return None
    name = value.strip()
    if name.lower().endswith(".css"):
        name = name[:-4]
    name = name.strip().lower()
    return name if _SITE_NAME.fullmatch(name) else None


def _setting_bool(value, default):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        word = value.strip().lower()
        if word in _TRUE_WORDS:
            return True
        if word in _FALSE_WORDS:
            return False
    return default


def _setting_opacity(value, default):
    """A [0, 1] opacity (the contract's range: logic.js divides the DMS
    slider's int percent by 100). As a safety net, a whole number from 2 to
    100 is still read as a percentage (85 -> 0.85); any other value is
    clamped to [0, 1] (1.5 -> 1). Unusable values (not a number, NaN,
    infinite, too large for a float) give `default`."""
    if isinstance(value, bool):
        return default
    if isinstance(value, str):
        value = value.strip()
    if not isinstance(value, (int, float, str)):
        return default
    try:
        number = float(value)
    except (OverflowError, ValueError):
        return default
    if not math.isfinite(number):
        return default
    if number > 1.0 and number <= 100.0 and number == int(number):
        number /= 100.0
    return min(1.0, max(0.0, number))


def _setting_items(value, field):
    """The items of a list setting: a JSON array, or the comma separated
    string v0 used. An item may be an object (ListSettingWithInput stores
    {"domain": ...}): its `field` value is taken."""
    if isinstance(value, str):
        value = re.split(r"[,\s]+", value)
    if not isinstance(value, (list, tuple)):
        return []
    items = []
    for item in value:
        if isinstance(item, dict):
            item = item.get(field)
        if isinstance(item, str):
            items.append(item)
    return items


def _unique(items):
    seen = set()
    out = []
    for item in items:
        if item is not None and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def read_settings_file(path):
    """The --settings JSON text of `sync --settings-file PATH`, then PATH is
    deleted (read or not). The daemon writes it in $XDG_RUNTIME_DIR (mode
    700) just before the sync: the excluded sites never go in an argv,
    which every local user can read in /proc/PID/cmdline. It must be a
    regular file of this user (no symlink) of at most SETTINGS_FILE_MAX
    bytes. Raises ValueError otherwise, or when it cannot be read.
    """
    try:
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
        except OSError as exc:
            raise ValueError(_oserror_text(exc))
        with os.fdopen(fd, "rb") as handle:
            st = os.fstat(handle.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid():
                raise ValueError("not a regular file of this user")
            data = handle.read(SETTINGS_FILE_MAX + 1)
        if len(data) > SETTINGS_FILE_MAX:
            raise ValueError("larger than %d bytes" % SETTINGS_FILE_MAX)
        return data.decode("utf-8", "surrogateescape")
    except OSError as exc:
        raise ValueError(_oserror_text(exc))
    finally:
        try:
            if stat.S_ISREG(os.lstat(path).st_mode):
                os.unlink(path)
        except OSError:
            pass


def settings_from_json(value):
    """The complete, normalised settings dict from the --settings value.

    `value` is the JSON text (or an already parsed object). Every key of
    SETTINGS_DEFAULTS is present in the result, in that order; unknown keys
    are ignored and a missing or unusable value takes its default:
      - booleans also accept 0/1 and "true"/"false" (and yes/no, on/off);
      - opacity is clamped to [0, 1] (see _setting_opacity: a whole
        number from 2 to 100 is a percentage);
      - siteTheme must be one of SITE_THEMES;
      - excluded: normalize_domain() of each entry (strings or {"domain"}
        objects), invalid ones dropped, duplicates removed;
      - disabledStyles: normalize_style_name() of each entry (strings or
        {"name"} objects);
      - rfpOffProfiles: the profile ids (12 hex digits, strings or {"id"}
        objects), others dropped, duplicates removed, sorted.
    v0 migration: the v0 key excludedSites ([{"domain": ...}]) is merged
    into excluded (after it); pagesTransparent keeps its meaning (master
    switch of page transparency).
    Raises ValueError for text that is not JSON or not a JSON object.
    """
    if isinstance(value, bytes):
        value = value.decode("utf-8", "surrogateescape")
    if isinstance(value, str):
        try:
            doc = json.loads(value) if value.strip() else {}
        except RecursionError:
            raise ValueError("--settings is nested too deeply")
    else:
        doc = value
    if doc is None:
        doc = {}
    if not isinstance(doc, dict):
        raise ValueError("--settings must be a JSON object")
    out = collections.OrderedDict()
    for key, default in SETTINGS_DEFAULTS.items():
        raw = doc.get(key)
        if key == "opacity":
            out[key] = _setting_opacity(raw, default)
        elif key == "siteTheme":
            theme = raw.strip().lower() if isinstance(raw, str) else None
            out[key] = theme if theme in SITE_THEMES else default
        elif key == "excluded":
            items = _setting_items(raw, "domain") + _setting_items(
                doc.get(V0_SETTING_EXCLUDED), "domain")
            out[key] = _unique(normalize_domain(item) for item in items)
        elif key == "disabledStyles":
            out[key] = _unique(normalize_style_name(item) for item in _setting_items(raw, "name"))
        elif key == "rfpOffProfiles":
            out[key] = sorted(_unique(item for item in _setting_items(raw, "id") if _PID.fullmatch(item)))
        else:
            out[key] = _setting_bool(raw, default)
    return out


