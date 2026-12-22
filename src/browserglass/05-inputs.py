# ============================================================================
# inputs
# ============================================================================

# The opacity DMS gives every window: that of the first global window-rule
# (no `match` child) of $XDG_CONFIG_HOME/niri/dms/windowrules.kdl that sets
# one, as v0 did. An `exclude` child does not make a rule local: in niri a
# rule without `match` applies to every window but the excluded ones.
# Without the file, without such a rule, or with an unreadable value:
# DEFAULT_OPACITY (fully opaque, so no glass). The value is clamped to [0, 1].
# The file is read only, never written.
# Known limits (all rare, hand-written cases):
#   - a bare `match` (no property) matches every window in niri, but its
#     rule is still taken as local here (v0 did the same);
#   - with several global rules niri applies the LAST opacity, we take the
#     FIRST (validated decision; DMS writes a single global rule);
#   - the reader is best effort: a file niri (KDL v1) rejects outright, e.g.
#     an integer `opacity 1`, `.5` or KDL v2 syntax, still yields a value,
#     which then does not reflect what niri shows (niri keeps its previous
#     config).
DEFAULT_OPACITY = 1.0
MODES = ("dark", "light")
# Nesting deeper than this is skipped, not parsed (no RecursionError).
KDL_MAX_DEPTH = 64

KdlNode = collections.namedtuple("KdlNode", "name args props children")
# args: [(kind, text)] with kind "word" (bare value: number, keyword, identifier)
# or "str"; props: {key: (kind, text)}; children: [KdlNode] or None.
_KDL_TERM = ("term", None)
_KDL_SLASHDASH = ("slashdash", None)
_KDL_NEWLINES = "\n\r\x0b\x0c\x85\u2028\u2029"
_KDL_WORD_STOP = set('{}();="\\\ufeff' + _KDL_NEWLINES)
_KDL_STRING_START = re.compile(r'(r?)(#*)("(?:"")?)')
_KDL_ESCAPES = {"n": "\n", "r": "\r", "t": "\t", "\\": "\\", '"': '"', "/": "/",
                "b": "\b", "f": "\f", "s": " "}
_HEX_COLOR = re.compile(r"#([0-9a-fA-F]{6})(?:[0-9a-fA-F]{2})?|#([0-9a-fA-F]{3})")

Colors = collections.namedtuple("Colors", "mode surface")


def _kdl_skip_block_comment(text, i):
    """Index just past the (nested) /* ... */ comment starting at `i`."""
    depth = 0
    n = len(text)
    while i < n:
        if text.startswith("/*", i):
            depth += 1
            i += 2
        elif text.startswith("*/", i):
            depth -= 1
            i += 2
            if depth == 0:
                return i
        else:
            i += 1
    return n


def _kdl_string(text, match):
    """(token, end index) for the string whose opening is `match`.

    Handles "...", "\"\"\"...\"\"\"" and the raw forms r"...", r#"..."# (KDL 1)
    and #"..."# (KDL 2). An unterminated string runs to the end of the text.
    """
    raw = bool(match.group(1) or match.group(2))
    close = match.group(3) + match.group(2)
    start = match.end()
    n = len(text)
    if raw:
        j = text.find(close, start)
        if j < 0:
            return ("str", text[start:]), n
        return ("str", text[start:j]), j + len(close)
    out = []
    j = start
    while j < n:
        c = text[j]
        if c == "\\" and j + 1 < n:
            out.append(_KDL_ESCAPES.get(text[j + 1], text[j + 1]))
            j += 2
            continue
        if text.startswith(close, j):
            return ("str", "".join(out)), j + len(close)
        out.append(c)
        j += 1
    return ("str", "".join(out)), n


def kdl_tokens(text):
    """Tokens of a KDL (v1 or v2) text: ("word", s), ("str", s), ("{", None),
    ("}", None), ("=", None), _KDL_TERM (newline or ';'), _KDL_SLASHDASH.

    Drops // and nested /* */ comments, (type) annotations and escaped line
    continuations. Never fails: garbage becomes words.
    """
    tokens = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c in _KDL_NEWLINES or c == ";":
            tokens.append(_KDL_TERM)
            i += 1
        elif c.isspace() or c == "\ufeff":
            i += 1
        elif text.startswith("//", i):
            while i < n and text[i] not in _KDL_NEWLINES:
                i += 1
        elif text.startswith("/*", i):
            i = _kdl_skip_block_comment(text, i)
        elif text.startswith("/-", i):
            tokens.append(_KDL_SLASHDASH)
            i += 2
        elif c == "\\":
            # Line continuation: "\", blanks, an optional // comment, a newline.
            i += 1
            while i < n and text[i] not in _KDL_NEWLINES and text[i].isspace():
                i += 1
            if text.startswith("//", i):
                while i < n and text[i] not in _KDL_NEWLINES:
                    i += 1
            if text.startswith("\r\n", i):
                i += 2
            elif i < n and text[i] in _KDL_NEWLINES:
                i += 1
        elif c in "{}=":
            tokens.append((c, None))
            i += 1
        elif c == "(":
            end = text.find(")", i)
            i = n if end < 0 else end + 1
        elif c == ")":
            i += 1
        else:
            match = _KDL_STRING_START.match(text, i)
            if match:
                token, i = _kdl_string(text, match)
                tokens.append(token)
                continue
            j = i + 1
            while j < n:
                d = text[j]
                if d in _KDL_WORD_STOP or d.isspace():
                    break
                if d == "/" and text[j + 1:j + 2] in ("/", "*", "-"):
                    break
                j += 1
            tokens.append(("word", text[i:j]))
            i = j
    return tokens


def kdl_parse(text):
    """The top-level KdlNode list of a KDL text, best effort.

    A /- (slashdash) drops the next node, argument, property or children
    block. A stray "}" at the top level is ignored; an unclosed block ends at
    the end of the text. Blocks nested deeper than KDL_MAX_DEPTH are skipped.
    """
    tokens = kdl_tokens(text)
    n = len(tokens)
    pos = 0

    def skip_block():
        # tokens[pos - 1] was "{": skip to its matching "}".
        nonlocal pos
        depth = 1
        while pos < n and depth:
            kind = tokens[pos][0]
            depth += 1 if kind == "{" else -1 if kind == "}" else 0
            pos += 1

    def value():
        # Consume one value token (or nothing) and return it.
        nonlocal pos
        if pos < n and tokens[pos][0] in ("word", "str"):
            pos += 1
            return tokens[pos - 1]
        return None

    def nodes(depth):
        nonlocal pos
        result = []
        while pos < n:
            kind = tokens[pos][0]
            if kind in ("term", "="):
                pos += 1
            elif kind == "}":
                pos += 1
                if depth:
                    return result
            elif kind == "slashdash":
                pos += 1
                while pos < n and tokens[pos][0] == "term":
                    pos += 1
                if pos < n and tokens[pos][0] != "}":
                    node(depth)
            else:
                result.append(node(depth))
        return result

    def children(depth):
        nonlocal pos
        pos += 1  # the "{"
        if depth >= KDL_MAX_DEPTH:
            skip_block()
            return []
        return nodes(depth + 1)

    def node(depth):
        nonlocal pos
        name = None
        if tokens[pos][0] in ("word", "str"):
            name = tokens[pos][1]
            pos += 1
        elif tokens[pos][0] == "=":
            pos += 1
        args = []
        props = {}
        kids = None
        while pos < n:
            kind = tokens[pos][0]
            if kind == "term":
                pos += 1
                break
            if kind == "}":
                break
            if kind == "{":
                block = children(depth)
                if kids is None:
                    kids = block
                break
            if kind == "slashdash":
                pos += 1
                if pos < n and tokens[pos][0] == "{":
                    children(depth)
                    continue
                value()
                if pos < n and tokens[pos][0] == "=":
                    pos += 1
                    value()
                continue
            if kind == "=":
                pos += 1
                continue
            item = value()
            if pos < n and tokens[pos][0] == "=":
                pos += 1
                prop = value()
                if prop is not None:
                    props[item[1]] = prop
            else:
                args.append(item)
        return KdlNode(name, args, props, kids)

    return nodes(0)


def kdl_number(token):
    """The finite float of a bare KDL number token, or None."""
    if not token or token[0] != "word":
        return None
    try:
        number = float(token[1].replace("_", ""))
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def global_opacity(text):
    """Opacity of the first global window-rule of a niri KDL text that sets
    one (see DEFAULT_OPACITY), clamped to [0, 1]."""
    for rule in kdl_parse(text):
        if rule.name != "window-rule" or rule.children is None:
            continue
        if any(child.name == "match" for child in rule.children):
            continue
        for child in rule.children:
            if child.name == "opacity" and child.args:
                number = kdl_number(child.args[0])
                if number is not None:
                    return min(1.0, max(0.0, number))
    return DEFAULT_OPACITY


def dms_opacity(env=None):
    """DMS's global window opacity from $XDG_CONFIG_HOME/niri/dms/windowrules.kdl
    (DEFAULT_OPACITY when the file is missing or has no usable rule)."""
    path = os.path.join(xdg_dir("XDG_CONFIG_HOME", env), DMS_RULES_REL)
    try:
        text = read_text(path)
    except (OSError, ValueError):
        return DEFAULT_OPACITY
    return global_opacity(text)


def plugin_disabled(env=None):
    """True when $XDG_CONFIG_HOME/dms/plugin_settings.json says DMS has
    browserGlass disabled: its entry has "enabled": false, which DMS's
    disablePlugin writes and which makes the daemon's onDestruction run the
    uninstall (BrowserGlassDaemon.qml onDestruction, enabled === false). False when the
    file is missing, unreadable, not a JSON object or has no such value: no
    uninstall ran then."""
    path = os.path.join(xdg_dir("XDG_CONFIG_HOME", env), DMS_PLUGIN_SETTINGS_REL)
    try:
        doc = json.loads(read_text(path).lstrip("\ufeff"))
    except (OSError, ValueError, RecursionError):
        return False
    if not isinstance(doc, dict):
        return False
    entry = doc.get(PLUGIN_ID)
    return isinstance(entry, dict) and entry.get("enabled") is False


def dms_colors(env=None, mode=None):
    """Colors(mode, surface) from $XDG_CACHE_HOME/dms/dms-colors.json.

    `mode` ("dark" | "light") forces the palette; by default it is the file's
    "mode" key, "dark" when unusable. surface is colors[mode]["surface"] as
    lowercase #rrggbb (an #rrggbbaa value loses its alpha, #rgb is expanded);
    DEFAULT_SURFACES[mode] when the file is missing, corrupt or lacks a valid
    colour (the dark one is v0's DEFAULT_SURFACE).
    A leading UTF-8 BOM is accepted.
    """
    path = os.path.join(xdg_dir("XDG_CACHE_HOME", env), DMS_COLORS_REL)
    try:
        doc = json.loads(read_text(path).lstrip("\ufeff"))
    except (OSError, ValueError, RecursionError):
        doc = None
    if not isinstance(doc, dict):
        doc = {}
    if mode not in MODES:
        mode = doc.get("mode") if doc.get("mode") in MODES else "dark"
    surface = DEFAULT_SURFACES[mode]
    colors = doc.get("colors")
    palette = colors.get(mode) if isinstance(colors, dict) else None
    value = palette.get("surface") if isinstance(palette, dict) else None
    if isinstance(value, str):
        match = _HEX_COLOR.fullmatch(value.strip())
        if match:
            digits = match.group(1) or "".join(c * 2 for c in match.group(2))
            surface = "#" + digits.lower()
    return Colors(mode, surface)


def dms_surfaces(env=None):
    """{mode: surface} of both DMS modes (see dms_colors)."""
    return {mode: dms_colors(env, mode).surface for mode in MODES}

