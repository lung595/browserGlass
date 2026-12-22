# ---- live gating (liveControl) ----------------------------------------------
#
# With liveControl, every rule of the http(s) blocks (generic rule, bar
# variable, site styles) applies only while <html> does not carry ATTR_OFF:
# the companion add-on sets it on a page excluded after the browser started,
# which turns glass off there without a restart. The blocks of the domains
# excluded at sync time come back in the live section (content_live_section),
# gated on ATTR_LIVE and not ATTR_OFF: the add-on sets ATTR_LIVE on every
# page it handles, so a domain taken off the list since the browser started
# gets its glass back. Without the add-on (a private window included, where
# it does not run) neither attribute is ever set: the normal blocks apply as
# in v1.0 and the live section is inert. With liveControl off nothing is
# gated and there is no live section (the v1.0 stylesheet, byte for byte).
#
# Shadow trees: user rules apply inside them, but for selectors their
# elements are neither :root nor under it (a combinator stops at the shadow
# root), so they cannot see the root's attributes. The normal gate lets
# them through (GATE_SHADOW_TOP in the wrapper, GATE_SHADOW_TREE in
# @scope): shadow content is styled as in v1.0,
# and stays so under ATTR_OFF (a limit). The live gate does not: an
# excluded site's shadow content stays unstyled, as in v1.0, ATTR_LIVE
# included (until a restart). In the wrapper, "& *" tests the branch on
# every ancestor, so it must not climb to the root there: GATE_SHADOW_TREE
# would (a match in depth squared), GATE_SHADOW_TOP only looks at the
# parent. On Firefox 160, restyling 14000 elements with a "*" rule at
# depth 40 / 80 (timer granularity 0.5 ms): 8 / 12.5 ms, against 4 / 5.5
# ungated and 13 / 29 with GATE_SHADOW_TREE in the wrapper; linear in the
# depth, at no size cost.
#
# Gating, "nesting run" (measured on Firefox 160: same cascade as the
# original, specificity unchanged, about +39 % size on the embedded data):
#   - each run of consecutive style rules of a rule list goes inside one
#     ":where(<root condition>){ ... }" (with the shadow branch for the
#     normal gate), and each complex selector of the run gets ":where(&,& *)"
#     on its subject compound, before a pseudo-element: it matches only at
#     or under a root meeting the condition, with zero added specificity;
#   - group rules (_GATE_GROUP_RULES) stay outside the wrapper and are gated
#     recursively; inside @scope, where a wrapper selector would be relative
#     to the scope root (and could never match <html>), each selector gets the
#     plain ":where(C, C *)" instead (the shadow branch added the same way),
#     and each declaration (Firefox applies it to the scope root) goes in
#     ":where(:scope:where(C, C *)){ ... }", the implicit ":where(:scope)"
#     rule made explicit;
#   - every other at-rule (@keyframes, @font-face, @page, @property, the
#     statements) is copied as it is (the live section leaves out those
#     with a block, @keyframes apart: see _Nest), and so is what Firefox
#     drops at rule-list level with its {} block (a prelude starting with
#     "--x:", or holding a ";", like a declaration left outside a rule, or
#     with a complex selector starting with a combinator): inside the
#     wrapper it would be a declaration of the root or a nested rule, so it
#     would apply; a ";" before a rule is skipped by Firefox, and so it
#     stays where it is;
#   - a selector list starting with a "--x" type selector (it never
#     matches) stays outside the wrapper, which would make it "--x:", a
#     declaration eating the next rules: its other selectors get the plain
#     ":where(C, C *)", as in @scope;
#   - a style rule's own body is never touched: its nested rules are relative
#     to it, so already gated.
# Text is only inserted, never removed or reordered (but for the at-rules
# the live section leaves out). The input is a site style that passed
# sites_validate, or one of this file's own rules.
GATE_NORMAL_ROOT = ":root:not([%s])" % ATTR_OFF
GATE_LIVE_ROOT = ":root[%s]:not([%s])" % (ATTR_LIVE, ATTR_OFF)
# Any element of a shadow tree, none of the document tree.
GATE_SHADOW_TREE = ":not(:root,:root *)"
# The top elements of a shadow tree (no parent element), never the root:
# with "& *" it lets every element of a shadow tree through, testing each
# ancestor in constant time (see "Shadow trees" above).
GATE_SHADOW_TOP = ":not(:root,* *)"
# Appended to each selector of the generic style: never on an element the
# add-on kept (ATTR_OWN, a surface its text was drawn for).
_GATE_KEEP = ":where(:not([%s]))" % ATTR_OWN
# The root condition of a site style under a dark theme (_scheme_gated), for
# each gate it is built with (None: liveControl off): the page declares a
# dark version, or with liveControl carries the add-on's measured tone. The
# shadow branch and the at-rules follow the gate's (see _Nest), but a
# shadow tree cannot see the root's markers or tone: the generic style
# leaves it out (as v1.0 did), the dedicated ones keep it (see
# _scheme_gated).
GATE_DARK = {
    None: _DARK_PAGE_ROOT,
    GATE_NORMAL_ROOT: GATE_NORMAL_ROOT + _DARK_PAGE_TONE_WHERE,
    GATE_LIVE_ROOT: GATE_LIVE_ROOT + _DARK_PAGE_TONE_WHERE,
}
_GATE_SHADOW_CONDS = frozenset((GATE_NORMAL_ROOT, GATE_DARK[None], GATE_DARK[GATE_NORMAL_ROOT]))
_GATE_LIVE_CONDS = frozenset((GATE_LIVE_ROOT, GATE_DARK[GATE_LIVE_ROOT]))
_GATE_GROUP_RULES = frozenset(("media", "supports", "layer", "container", "scope",
                               "starting-style", "document", "-moz-document"))
_GATE_KEYFRAMES = frozenset(("keyframes", "-webkit-keyframes", "-moz-keyframes"))
# Pseudo-elements also written with one colon (CSS 2).
_GATE_LEGACY_PSEUDO_ELEMENTS = frozenset(("before", "after", "first-line", "first-letter"))
# One token at a time, as far as structure and selectors need: comments,
# strings (a newline ends one, broken), unquoted url(), identifiers (escapes
# included), whitespace, any other single character.
_GATE_TOK = _LazyPattern(
    r"(?P<comment>/\*[\s\S]*?(?:\*/|\Z))"
    r"|(?P<string>\"(?:[^\"\\\n\r\f]|\\[\s\S])*(?:\"|(?=[\n\r\f])|\Z)"
    r"|'(?:[^'\\\n\r\f]|\\[\s\S])*(?:'|(?=[\n\r\f])|\Z))"
    r"|(?P<url>[Uu][Rr][Ll]\((?![ \t\n\r\f]*[\"'])(?:[^)\\]|\\[\s\S])*(?:\)|\Z))"
    r"|(?P<ident>(?:[A-Za-z0-9_\-\x80-\U0010ffff]"
    r"|\\(?:[0-9A-Fa-f]{1,6}[ \t\n\r\f]?|[^\n\r\f]))+)"
    r"|(?P<ws>[ \t\n\r\f]+)"
    r"|(?P<ch>[\s\S])")
# A run of _GATE_TOK tokens that bracket and stop scans skip as a whole:
# identifiers (not a url( token), whitespace, single characters other than
# brackets, quotes, "/", a backslash and ";" (each of those goes through
# _GATE_TOK).
_GATE_SKIP = _LazyPattern(
    r"(?:(?![Uu][Rr][Ll]\((?![ \t\n\r\f]*[\"']))"
    r"(?:(?:[A-Za-z0-9_\-\x80-\U0010ffff]|\\(?:[0-9A-Fa-f]{1,6}[ \t\n\r\f]?|[^\n\r\f]))+"
    r"|[^{}()\[\]\"'/\\;A-Za-z0-9_\-\x80-\U0010ffff]))+")
# The same for css_gate_selector_list: identifiers and single characters
# with no role in a selector's structure (not whitespace, ",", a combinator,
# ":", a bracket, a quote, "/" or a backslash).
_GATE_SEL_PLAIN = _LazyPattern(
    r"(?:(?![Uu][Rr][Ll]\((?![ \t\n\r\f]*[\"']))"
    r"(?:(?:[A-Za-z0-9_\-\x80-\U0010ffff]|\\(?:[0-9A-Fa-f]{1,6}[ \t\n\r\f]?|[^\n\r\f]))+"
    r"|[^ \t\n\r\f,>+~|:()\[\]\"'/\\A-Za-z0-9_\-\x80-\U0010ffff]))+")
_GATE_WS = re.compile(r"[ \t\n\r\f]*")
# A custom-property-looking name and its colon. At rule-list level Firefox
# drops it up to the end of the next {} block (a ";" does not end it), like
# a prelude starting with a combinator; inside @scope it is a declaration,
# which ends at the next top-level ";" or "}".
_GATE_BAD_DECL = _LazyPattern(
    r"--(?:[A-Za-z0-9_\-\x80-\U0010ffff]|\\[\s\S])*[ \t\n\r\f]*:")


def _gate_name(raw):
    """CSS name `raw` unescaped and ASCII-lowercased, as CSS compares it."""
    return (css_unescape(raw) if "\\" in raw else raw).translate(_ASCII_LOWER)


def _gate_block_end(text, pos, end):
    """Position after the bracket matching the one at `pos` (end when it
    is never closed before `end`)."""
    depth = 0
    while pos < end:
        skip = _GATE_SKIP.match(text, pos)
        if skip:
            pos = skip.end()
            continue
        match = _GATE_TOK.match(text, pos)
        pos = match.end()
        char = match.group("ch")
        if char is None:
            continue
        if char in "{([":
            depth += 1
        elif char in "})]":
            depth -= 1
            if depth == 0:
                return pos
    return end


def _gate_prelude_end(text, pos, end, stops):
    """Position of the first top-level character of `stops` from `pos`,
    `end` when there is none before it."""
    depth = 0
    while pos < end:
        skip = _GATE_SKIP.match(text, pos, end)
        if skip:
            pos = skip.end()
            continue
        match = _GATE_TOK.match(text, pos)
        char = match.group("ch")
        if char is not None:
            if depth == 0 and char in stops:
                return match.start()
            if char in "([{":
                depth += 1
            elif char in ")]}":
                depth -= 1
        pos = match.end()
    return end


def css_gate_selector_list(sel, gate, skip_first=False):
    """`sel` (a selector list) with `gate` inserted in each complex selector
    (but the first one with `skip_first`), at the end of its subject
    compound (after the last top-level combinator: whitespace, ">", "+",
    "~", "||") and before its first pseudo-element ("::x", or a legacy
    ":before" not followed by "("). Comments are skipped; strings, url(),
    escapes, () and [] are nesting."""
    inserts, _ = _gate_selector_scan(sel)
    out = []
    pos = 0
    for item, at in inserts:
        if item or not skip_first:
            out += [sel[pos:at], gate]
            pos = at
    out.append(sel[pos:])
    return "".join(out)


def _gate_selector_relative(sel):
    """Whether a complex selector of the selector list `sel` starts with a
    combinator (">", "+", "~"): a relative selector, which Firefox reads in
    a nested rule or @scope only (at rule-list level it drops the rule)."""
    return _gate_selector_scan(sel)[1]


@functools.lru_cache(maxsize=8192)
def _gate_selector_scan(sel):
    """([(item, position)], relative) for css_gate_selector_list: where the
    gate goes in each non-empty complex selector of `sel` (`item` its index
    in the list), and _gate_selector_relative(sel). Memoized: each selector
    is gated for the light and the dark theme."""
    inserts = []
    item = 0
    starting = True  # nothing but whitespace and comments yet in this item
    relative = False
    depth = 0
    pe_at = last_end = None
    gap = False
    pos, end = 0, len(sel)
    while pos < end:
        plain = _GATE_SEL_PLAIN.match(sel, pos)
        if plain:
            # one or more tokens of a compound: no role of their own
            if depth == 0:
                if gap and last_end is not None:
                    pe_at = None  # descendant combinator: a new compound starts
                gap = starting = False
                last_end = plain.end()
            pos = plain.end()
            continue
        match = _GATE_TOK.match(sel, pos)
        pos = match.end()
        kind, char = match.lastgroup, match.group("ch")
        if kind == "comment":
            continue
        if kind == "ws":
            gap = gap or depth == 0
            continue
        if depth == 0:
            if char == ",":
                if last_end is not None:
                    inserts.append((item, pe_at if pe_at is not None else last_end))
                item += 1
                starting = True
                pe_at = last_end = None
                gap = False
                pos = _GATE_WS.match(sel, pos).end()  # whitespace after: no role
                continue
            relative = relative or (starting and char in (">", "+", "~"))
            starting = False
            column = char == "|" and sel.startswith("|", pos)
            if char in (">", "+", "~") or column:
                pe_at, gap = None, False
                # the second "|" of "||", and the whitespace after: no role
                pos = _GATE_WS.match(sel, pos + column).end()
                continue
            if gap and last_end is not None:
                pe_at = None  # descendant combinator: a new compound starts
            gap = False
            if char == ":" and pe_at is None and pos < end:
                nxt = _GATE_TOK.match(sel, pos)
                if nxt.group("ch") == ":":
                    pe_at = match.start()
                elif (nxt.group("ident")
                      and _gate_name(nxt.group("ident")) in _GATE_LEGACY_PSEUDO_ELEMENTS
                      and not sel.startswith("(", nxt.end())):
                    pe_at = match.start()
        if char is not None and char in "([":
            depth += 1
        elif char is not None and char in ")]":
            depth = max(0, depth - 1)
        if depth == 0:
            last_end = match.end()
    if last_end is not None:
        inserts.append((item, pe_at if pe_at is not None else last_end))
    return inserts, relative


class _Nest:
    """The texts css_gate_rules inserts for the root condition `cond` (with
    the shadow branch for GATE_NORMAL_ROOT and its GATE_DARK conditions
    unless `shadow` is false: see "live gating" above)."""

    def __init__(self, cond, shadow=True, keep=False):
        shadow = shadow and cond in _GATE_SHADOW_CONDS
        top = "," + GATE_SHADOW_TOP if shadow else ""
        tree = "," + GATE_SHADOW_TREE if shadow else ""
        # keep: no subject carrying ATTR_OWN (the generic style), with zero
        # added specificity
        own = _GATE_KEEP if keep else ""
        self.open = ":where(%s%s){" % (cond, top)  # wraps a run of style rules
        self.amp = ":where(&,& *)" + own    # each selector of the run
        self.plain = ":where(%s, %s *%s)%s" % (cond, cond, tree, own)  # each selector in @scope
        self.scope_open = ":where(:scope%s){" % self.plain  # each declaration in @scope
        # the at-rules with a block that cannot be gated are left out of
        # the live section, which applies on excluded domains without
        # ATTR_LIVE too (only @keyframes stay: used by name, by gated rules)
        self.ungated_at_rules = cond not in _GATE_LIVE_CONDS


def css_gate_rules(text, root_cond, shadow=True, keep=False):
    """The rule list `text` gated on the root condition `root_cond`
    (GATE_NORMAL_ROOT, GATE_LIVE_ROOT, a GATE_DARK one), without the shadow
    branch when `shadow` is false, and with `keep` never on an element
    carrying ATTR_OWN: see "live gating" above. Memoized: sync gates the
    same site styles again for its restart render."""
    return _gate_rules_memo(text, root_cond, shadow, keep)


@functools.lru_cache(maxsize=4096)
def _gate_rules_memo(text, root_cond, shadow, keep):
    return _gate_rule_list(text, _Nest(root_cond, shadow, keep), 0, len(text))


def _gate_rule_list(text, nest, pos, end, scoped=False):
    """text[pos:end] (a rule list) gated with the texts of `nest` (a _Nest):
    a nesting run, or inside @scope (`scoped`) the plain selector gate."""
    final = []
    run = []

    def flush():
        if run:
            # the run's trailing whitespace goes after the wrapper (easier
            # to read); its comments stay inside: harmless
            tail = []
            while run[-1].isspace():
                tail.insert(0, run.pop())
            final.append(nest.open + "".join(run) + "}" + "".join(tail))
            del run[:]

    def outside(piece):
        flush()
        final.append(piece)

    while pos < end:
        match = _GATE_TOK.match(text, pos)
        kind = match.lastgroup
        char = match.group("ch")
        if kind in ("ws", "comment") or char == ";":
            # a ";" before a rule (or a declaration) is skipped by Firefox
            (run if run else final).append(match.group())
            pos = match.end()
            continue
        if char == "}":  # stray: copied, the structure stays the same
            outside(char)
            pos = match.end()
            continue
        if char == "@":
            name = _GATE_TOK.match(text, match.end()) if match.end() < end else None
            name = _gate_name(name.group("ident") or "") if name and name.end() <= end else ""
            stop = _gate_prelude_end(text, pos, end, "{;}")
            if stop >= end or text[stop] != "{":
                stop = min(stop + (1 if stop < end and text[stop] == ";" else 0), end)
                outside(text[pos:stop])
                pos = stop
                continue
            close = _gate_block_end(text, stop, end)
            if name in _GATE_GROUP_RULES:
                inner = _gate_rule_list(text, nest, stop + 1, close - 1, scoped or name == "scope")
                outside(text[pos:stop + 1] + inner + "}")
            elif nest.ungated_at_rules or name in _GATE_KEYFRAMES:
                outside(text[pos:close])
            else:
                flush()  # left out (see _Nest)
            pos = close
            continue
        stop = _gate_prelude_end(text, pos, end, "{;}")
        if scoped and (_GATE_BAD_DECL.match(text, pos, end) or stop >= end or text[stop] != "{"):
            # inside @scope: a declaration (of the scope root), up to ";" or "}"
            stop = _gate_prelude_end(text, pos, end, ";}")
            stop = stop + 1 if stop < end and text[stop] == ";" else stop
            final.append(nest.scope_open + text[pos:stop] + "}")
            pos = stop
            continue
        has_semicolon = stop < end and text[stop] == ";"
        if has_semicolon:
            stop = _gate_prelude_end(text, stop, end, "{}")
        if stop >= end or text[stop] != "{":
            outside(text[pos:stop])
            pos = stop
            continue
        close = _gate_block_end(text, stop, end)
        prelude = text[pos:stop]
        if not scoped and (has_semicolon or _GATE_BAD_DECL.match(prelude)
                           or _gate_selector_relative(prelude)):
            outside(prelude + text[stop:close])  # dropped by Firefox, block included: kept so
        elif prelude.startswith("--"):
            # a "--x" type selector first (it never matches): the others
            # gated, outside any wrapper (the gate after it would be "--x:")
            outside(css_gate_selector_list(prelude, nest.plain, skip_first=True)
                    + text[stop:close])
        else:
            piece = css_gate_selector_list(prelude, nest.plain if scoped else nest.amp)
            (final if scoped else run).append(piece + text[stop:close])
        pos = close
    flush()
    return "".join(final)


def live_gate(settings):
    """The root condition the normal http(s) blocks are gated on:
    GATE_NORMAL_ROOT with liveControl, None (not gated) without."""
    return GATE_NORMAL_ROOT if settings["liveControl"] else None


def live_darken(settings, active):
    """The darken flag a sync pushes: darkPages, only when content_css()
    writes the darkening colours (_CONTENT_DARKEN): glass `active`,
    pagesTransparent and liveControl on."""
    return bool(active and settings["pagesTransparent"] and settings["liveControl"]
                and settings["darkPages"])


def _css_head(note):
    return "%s\n/* %s */\n" % (V1_CSS_HEADER, note)


def chrome_css(settings, opacity, surfaces, off=False):
    """Text of chrome/dms-glass-chrome.css (imported by userChrome.css).

    `surfaces` maps "dark" and "light" to the DMS surface of that mode
    (DEFAULT_SURFACES for a missing or unusable one): the dark tint is the
    default, the light one applies while the browser's theme is light; the
    content area takes the pages' scheme when it differs (_CHROME_SPLIT).
    """
    active, reason = glass_state(settings, opacity, off)
    if not active:
        return _css_head("glass inactive (%s): neutral file" % reason)
    opacity = _clamp01(opacity)
    surfaces = surfaces if isinstance(surfaces, dict) else {}
    rgb = {mode: surface_rgb(surfaces.get(mode), mode) for mode in MODES}
    rgb_text = {mode: "%d, %d, %d" % rgb[mode] for mode in MODES}
    text = _css_head("glass active: opacity %s, surface dark #%02x%02x%02x, light #%02x%02x%02x"
                     % ((format_number(opacity),) + rgb["dark"] + rgb["light"]))
    text += _CHROME_TINT.format(selector="body", a=format_number(opacity), **rgb_text)
    text += _CHROME_GLASS
    text += _chrome_split("", format_number(opacity), rgb_text)
    if not settings["privateGlass"]:
        text += _CHROME_TINT.format(selector=_CHROME_PRIVATE_SELECTOR, a="1", **rgb_text)
        text += _chrome_split(_CHROME_PRIVATE_SELECTOR[:-len("body")], "1", rgb_text)
    return text


def _chrome_split(root, a, rgb_text):
    """_CHROME_SPLIT for both mismatches (dark browser and light pages, and
    the reverse), its selectors under `root` ("" or the private window's)."""
    return "".join(_CHROME_SPLIT.format(root=root, a=a, chrome=chrome, content=content,
                                        chrome_rgb=rgb_text[chrome], content_rgb=rgb_text[content])
                   for chrome, content in (("dark", "light"), ("light", "dark")))


def _content_block(rx, rules, gate=None, keep=False):
    """@-moz-document regexp("`rx`") block holding `rules` ("\\n" ends),
    gated on the root condition `gate` when given (css_gate_rules, with
    `keep`)."""
    if gate:
        rules = css_gate_rules(rules, gate, keep=keep)
    return '@-moz-document regexp("%s") {\n%s}\n' % (rx, rules)


def content_css(settings, opacity, sites_css="", off=False, surfaces=None, sites=None):
    """Text of chrome/dms-glass-content.css (imported by userContent.css).

    `sites_css` is the output of sites_build_css() (already validated, and
    gated on live_gate(settings)), put after the generic and special-page
    rules and before the PDF rule, behind the --browserglass-bar variable
    (`surfaces` as in chrome_css). With liveControl the http(s) rules are
    gated, a page the add-on measured counts as one with a dark version and
    gets the tone tint (_CONTENT_TONE) after the site styles, and the live
    section (content_live_section, with the site styles of `sites`, a Sites
    or None) comes before the PDF rule.
    """
    active, reason = glass_state(settings, opacity, off)
    if not active:
        return _css_head("glass inactive (%s): neutral file" % reason)
    if not settings["pagesTransparent"]:
        return _css_head("page transparency disabled: neutral file")
    gate = live_gate(settings)
    parts = [_css_head("page backgrounds are transparent (the DMS tint is behind them); "
                       "images, videos and text stay opaque")]
    # keep: the add-on reads the body's own colour through ATTR_OWN (the
    # page's tone when no text on its background decides)
    parts.append(_content_block("https?://%s.*" % exclusion_lookahead(settings["excluded"]),
                                _CONTENT_GENERIC_TONE if gate else _CONTENT_GENERIC, gate, keep=True))
    if not settings["readerOpaque"]:
        parts.append(_CONTENT_READER_GLASS)
    if settings["newTabGlass"]:
        parts.append(_CONTENT_NEWTAB_GLASS)
    surfaces = surfaces if isinstance(surfaces, dict) else {}
    rgb = {mode: "%d, %d, %d" % surface_rgb(surfaces.get(mode), mode) for mode in MODES}
    bar = format_number(SITES_BAR_OPACITY)
    nav = format_number(NAV_BAR_OPACITY)
    if sites_css and sites_css.strip():
        parts.append(_content_block("https?://.*", _CONTENT_BAR_VAR.format(a=bar, nav=nav, **rgb), gate))
        parts.append(sites_css if sites_css.endswith("\n") else sites_css + "\n")
    if gate:
        # one block for every page: ATTR_TONE comes with the add-on, which
        # also sets ATTR_OFF on an excluded page (see "live gating")
        parts.append(_content_block("https?://.*", _CONTENT_TONE.format(
            a=format_number(SITES_TONE_OPACITY), bar=bar, **rgb), gate))
        parts.append(_content_block("https?://.*", _CONTENT_LAYERS.format(
            nav=nav, **rgb)
                                    + _CONTENT_TINT.format(a=format_number(_clamp01(opacity))), gate))
        if settings["darkPages"]:
            hexes = {mode + "_hex": "#%02x%02x%02x" % surface_rgb(surfaces.get(mode), mode)
                     for mode in MODES}
            parts.append(_content_block("https?://.*", _CONTENT_DARKEN.format(**hexes), gate))
        live = content_live_section(settings, sites)
        if live:
            parts.append(live)
    if settings["readerOpaque"]:
        parts.append(_CONTENT_PDF_OPAQUE)
    return "\n".join(parts)


# Comment line of the live section.
_CONTENT_LIVE_COMMENT = ("/* Live: the domains excluded at sync, back while the companion "
                         "add-on says they are not */")


def content_live_section(settings, sites):
    """The live section of the content stylesheet (see "live gating"): the
    generic page rule and the site style blocks of the domains of
    settings["excluded"], restricted to them (inclusion_lookahead) and gated
    on GATE_LIVE_ROOT. `sites` is a Sites (None: the generic rule only).
    "" when no domain is excluded.

    A site block is kept when its regexp matches a probe URL https://H/,
    for each probe host H: each excluded domain D, www.D and x0.D, the same
    for each dedicated or mapped host of the site styles that D covers, and
    the hosts of the dash styles D covers (_live_hosts). Only the blocks
    that may match one (_sites_block_rows) have their regexp compiled.
    """
    domains = [d for d in settings["excluded"] if d]
    if not domains:
        return ""
    look = inclusion_lookahead(domains)
    out = [_CONTENT_LIVE_COMMENT + "\n"
           + _content_block("https?://%s.*" % look, _CONTENT_GENERIC_TONE, GATE_LIVE_ROOT, keep=True)]
    if sites is not None:
        generic = settings["genericStyle"]
        hosts = _live_hosts(_sites_index(sites, generic), domains)
        rows = _sites_block_rows(sites, (), settings["disabledStyles"], generic)
        for comment, tail, body, may_match, _ in rows:
            if not any(may_match(host) for host in hosts):
                continue
            rx = re.compile(css_unescape("https?://" + tail))
            if any(rx.fullmatch("https://%s/" % host) for host in hosts):
                out.append(_sites_block_text(comment, 'regexp("https?://%s%s")' % (look, tail), body,
                                             GATE_LIVE_ROOT) + "\n")
    return "\n".join(out)


def userjs_prefs(settings, opacity, off=False, profile=None, companion=None, signed=False,
                 rfp_off=False):
    """[(pref, JS literal)] of the user.js block, in PREFS order.

    The stylesheet pref is always on (the imported files must load);
    transparent browser only while glass is active with transparent pages;
    the colour-scheme override follows siteTheme: "follow" -> 2 (sites follow
    the browser's theme, live, like the chrome tint), "dark" -> 0, "light"
    -> 1, "none" -> not written (its original value is restored from the
    state by sync).
    `profile` (a Profile, None for any) is the profile the block is for.
    `companion`, None when the companion add-on is not deposited in the
    profile, holds the original prefs.js values ({pref: JS literal or None})
    the companion prefs are derived from (companion_prefs), `signed` whether
    the deposited add-on is the signed xpi. `rfp_off` adds
    privacy.resistFingerprinting false (decided by _sync_profile).
    """
    active, _ = glass_state(settings, opacity, off)
    prefs = [
        (PREF_STYLESHEETS, "true"),
        (PREF_TRANSPARENT, "true" if active and settings["pagesTransparent"] else "false"),
    ]
    theme = settings["siteTheme"]
    if theme == "follow":
        prefs.append((PREF_COLOR_SCHEME, str(COLOR_SCHEME_BROWSER)))
    elif theme == "dark":
        prefs.append((PREF_COLOR_SCHEME, str(COLOR_SCHEME_DARK)))
    elif theme == "light":
        prefs.append((PREF_COLOR_SCHEME, str(COLOR_SCHEME_LIGHT)))
    if companion is not None:
        prefs += companion_prefs(companion, signed)
    if rfp_off:
        prefs.append((RFP_PREF, "false"))
    return prefs


def userjs_block_text(prefs):
    """The v1 managed block of user.js holding `prefs` ([(pref, JS literal)],
    marker lines included, "\\n" ends)."""
    lines = [V1_USERJS_BEGIN]
    lines += ['user_pref("%s", %s);' % pref for pref in prefs]
    lines.append(V1_USERJS_END)
    return "\n".join(lines) + "\n"


def userjs_block(settings, opacity, off=False, profile=None):
    """The v1 managed block of user.js (marker lines included, "\\n" ends)."""
    return userjs_block_text(userjs_prefs(settings, opacity, off, profile))


def niri_kdl(rule_needed):
    """Text of $XDG_CONFIG_HOME/niri/dms-browser-glass.kdl.

    With `rule_needed` (decided by sync: true while a running browser has
    glass loaded, or glass is active) it holds a window-rule giving the
    APP_IDS (anchored regexp) opacity 1.0; without, only comments.
    """
    head = V1_NIRI_HEADER + "\n"
    if not rule_needed:
        return head + _NIRI_NO_RULE
    app_ids = "|".join(app_id.replace(".", "\\.") for app_id in APP_IDS)
    return head + _NIRI_RULE.format(app_ids=app_ids)


