# ============================================================================
# sites
# ============================================================================

# Site styles of sameerasw/my-internet (MIT), embedded in data/ (no network).
# The matching ports v0 browser-glass-sites build:
#   - "x.com" / "+x.com" / "www.x.com": x.com and its subdomains, except the
#     subdomains a more specific style claims ("gist.x.com"); the plain name
#     wins over "+x.com";
#   - "-x.com": x.<any TLD> and www.x.<any TLD> (the last label is dropped:
#     "-google.com.br" covers google.com.<any TLD>);
#   - css-mapping.json: extra hosts (www. implied) for a style, unless a
#     dedicated style already covers them;
#   - every other web page gets the generic style example.com.css ("force
#     styling"), through a negative lookahead of all the domains above;
#   - only features whose name says transparen/glass/translucent are kept;
#   - excluded domains (and subdomains) get nothing. An exclusion is the
#     host as entered: "www.x.com" refuses www.x.com and its subdomains, not
#     x.com (v0 did the same).
# Disabled styles (settings.disabledStyles): the style loses its own block
# but its domains stay "known", so they do not fall back to the generic
# style; a disabled "gist.x.com" leaves gist.x.com without any style (x.com's
# block keeps refusing it). genericStyle=false drops the generic block,
# including for the extra hosts css-mapping.json gives to example.com.css.
# Differences with v0 (see tests/py/test_sites.py): hyphens are not escaped
# (css_rx_escape), keys are normalised and invalid mapping targets dropped
# (sites_load), the alternations are ordered deterministically, the comments
# are in English, disabled or broken styles only lose their own block, and
# the generic style keeps background images (_GENERIC_NO_BACKGROUND).
# data/styles.json is the upstream file minus the keys hitting the
# project's name denylist (tests/py/test_leaks.py); the data updater must
# keep applying it.
SITES_STYLES_FILE = "styles.json"
SITES_MAPPING_FILE = "css-mapping.json"
SITES_GENERIC_KEY = "example.com.css"
SITES_KEEP = re.compile(r"transparen|glass|translucent", re.I)
SITES_HEADER = "/* Site styles: sameerasw/my-internet (MIT); generated, do not edit */"
# browserGlass's own site css: data/sites/<style name>.css, one plain file per
# style, added as the style's last feature (its name matches SITES_KEEP). It
# extends the my-internet style of that name, or is a new style on its own.
SITES_OWN_DIR = "sites"
SITES_OWN_FEATURE = "browserGlass additions"
SITES_GENERIC_COMMENT = "/* Other sites: generic style (example.com.css) */"

# styles: {key "name.css": {feature: css}} in file order, keys normalised;
# mapping: {key "name.css": [host]} from css-mapping.json.
Sites = collections.namedtuple("Sites", "styles mapping")
# What build and list share: the effective dedicated styles.
#   suffix  {domain: key}   plain / "+" / "www." styles
#   dash    {base: key}     "-" styles (base = name without "-" and last label)
#   mapped  [(key, [host])] mapping entries whose style has css, file order
#   css     {key: css}      kept css of every style with some
_SitesIndex = collections.namedtuple("_SitesIndex", "suffix dash mapped css")


# ---------------------------------------------------------------------------
# themes: each site's own dark mode (data/themes.json)
# ---------------------------------------------------------------------------
# Under a dark theme the add-on's theme.js writes, before the page's scripts
# run, the value a site reads to pick its dark theme, and puts the prior
# value back under a light theme (see extension/theme.js and data/themes.md).
# The file holds the generic rule (page localStorage keys that already
# exist, light -> dark) and per-site recipes; the native host relays the
# cleaned result to the add-on with the list ("themes"). A bad entry is
# dropped, never the whole file.

_THEME_KEY = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
# a localStorage key may also hold "/" ("site/feature/darkmode"); a cookie
# name may not (a separator in RFC 6265)
_THEME_LOCAL_KEY = re.compile(r"[A-Za-z0-9_./:-]{1,64}")
_THEME_BAD_VALUE = re.compile(r"[;,\x00-\x1f\x7f]")
# a localStorage value may hold ";" and "," (JSON: '{"theme":"default"}')
_THEME_BAD_LOCAL_VALUE = re.compile(r"[\x00-\x1f\x7f]")
_THEME_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_THEME_STORES = ("local", "cookie")
_THEME_OPS = ("set", "swap")
_THEMES_CACHE = {}


def _theme_value(v, store="cookie"):
    """A storable theme value: a string of at most 64 characters with no
    control character, and for a cookie (`store` other than "local") no
    ";" or ","."""
    bad = _THEME_BAD_LOCAL_VALUE if store == "local" else _THEME_BAD_VALUE
    return isinstance(v, str) and len(v) <= 64 and not bad.search(v)


def _theme_date(v):
    if not isinstance(v, str) or not _THEME_DATE.fullmatch(v):
        return False
    try:
        time.strptime(v, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def _theme_recipe(host, r):
    """The cleaned recipe `r` of `host` (only the keys theme.js reads), or
    None when any field is bad."""
    if not isinstance(r, dict):
        return None
    store, key, op, to = r.get("store"), r.get("key"), r.get("op", "set"), r.get("to")
    frm = r.get("from")
    if (store not in _THEME_STORES or op not in _THEME_OPS
            or not isinstance(key, str)
            or not (_THEME_LOCAL_KEY if store == "local" else _THEME_KEY).fullmatch(key)
            or not _theme_value(to, store) or not to
            or not isinstance(frm, list) or not frm
            or not _theme_date(r.get("verified"))
            or not isinstance(r.get("note"), str) or not r["note"].strip()):
        return None
    if any(not (f is None or _theme_value(f, store)) or f == to for f in frm):
        return None
    if op == "swap" and (len(frm) != 1 or not frm[0]):
        return None
    out = {"store": store, "key": key, "op": op, "from": list(frm), "to": to}
    if store == "cookie":
        # no domain: a host-only cookie, as most sites set theirs
        path, domain = r.get("path", "/"), r.get("domain")
        if not isinstance(path, str) or not path.startswith("/") or not _theme_value(path):
            return None
        out["path"] = path
        if domain is not None:
            bare = domain[1:] if isinstance(domain, str) and domain.startswith(".") else domain
            if (not isinstance(bare, str) or normalize_domain(bare) != bare
                    or not (host == bare or host.endswith("." + bare))):
                return None
            out["domain"] = domain
    elif any(k in r for k in ("path", "domain", "reload")):
        return None  # cookie fields on a localStorage recipe
    for flag in ("reload",):
        if flag in r:
            if not isinstance(r[flag], bool):
                return None
            out[flag] = r[flag]
    if "skipIfCookie" in r:
        if not isinstance(r["skipIfCookie"], str) or not _THEME_KEY.fullmatch(r["skipIfCookie"]):
            return None
        out["skipIfCookie"] = r["skipIfCookie"]
    return out


def themes_clean(doc):
    """The themes `doc` (data/themes.json, parsed) as the add-on gets it:
    {"rev", "generic": {"keys", "map"}, "sites": {host: [recipe]}}, bad
    entries dropped; {} when `doc` is not an object. "rev" is the first 12
    hex digits of the SHA-256 of the rest, as canonical JSON."""
    if not isinstance(doc, dict):
        return {}
    gen = doc.get("generic") if isinstance(doc.get("generic"), dict) else {}
    keys = [k for k in gen.get("keys", []) if isinstance(k, str) and _THEME_KEY.fullmatch(k)]
    raw_map = gen.get("map") if isinstance(gen.get("map"), dict) else {}
    tmap = {a: b for a, b in raw_map.items()
            if _theme_value(a) and _theme_value(b) and a and b and a != b}
    sites = {}
    raw_sites = doc.get("sites") if isinstance(doc.get("sites"), dict) else {}
    for host, recipes in raw_sites.items():
        if (not isinstance(host, str) or normalize_domain(host) != host
                or not isinstance(recipes, list)):
            continue
        clean = [c for c in (_theme_recipe(host, r) for r in recipes) if c]
        if clean:
            sites[host] = clean
    out = {"generic": {"keys": sorted(set(keys)), "map": dict(sorted(tmap.items()))},
           "sites": dict(sorted(sites.items()))}
    canon = json.dumps(out, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    out["rev"] = hashlib.sha256(canon.encode("ascii")).hexdigest()[:12]
    return out


def themes_load(data_dir):
    """themes_clean() of `data_dir`/<THEMES_FILE>, read again only when the
    file changes; {} when it is missing, unreadable or not JSON."""
    path = os.path.abspath(os.path.join(data_dir, THEMES_FILE))
    try:
        st = os.stat(path)
        signature = (st.st_mtime_ns, st.st_size, st.st_ino)
        cached = _THEMES_CACHE.get(path)
        if cached is not None and cached[0] == signature:
            return cached[1]
        doc = json.loads(read_text(path))
    except (OSError, ValueError):
        return {}
    out = themes_clean(doc)
    _THEMES_CACHE[path] = (signature, out)
    return out


def sites_load(data_dir):
    """Sites from `data_dir`/styles.json (required) and css-mapping.json
    (optional: missing or corrupt gives no mapping, as in v0), plus
    browserGlass's own `data_dir`/sites/*.css (_sites_own).

    Keys lose surrounding whitespace (around the name and the ".css",
    upstream has "bestbuy.com .css") and are lowercased; a key that still
    fails defs.site_name is dropped, and when a normalised key collides with
    an untouched one the untouched key wins. Features that are not strings
    are dropped. Mapping targets are stripped and lowercased; targets that
    fail defs.site_domain ("-cifraclub.com.br") are dropped.
    Raises OSError or ValueError when styles.json is unusable.
    """
    doc = json.loads(read_text(os.path.join(data_dir, SITES_STYLES_FILE), DATA_READ_LIMIT))
    website = doc.get("website") if isinstance(doc, dict) else None
    if not isinstance(website, dict):
        raise ValueError("styles.json has no \"website\" object")
    entries = []
    untouched = set()
    for key, features in website.items():
        name = normalize_style_name(key)
        if name is None or not isinstance(features, dict):
            continue
        norm = name + ".css"
        features = collections.OrderedDict(
            (f, css) for f, css in features.items() if isinstance(f, str) and isinstance(css, str))
        entries.append((norm, features, norm == key))
        if norm == key:
            untouched.add(norm)
    styles = collections.OrderedDict()
    for norm, features, is_untouched in entries:
        if is_untouched or (norm not in untouched and norm not in styles):
            styles[norm] = features
    for key, css in _sites_own(data_dir):
        styles.setdefault(key, collections.OrderedDict())[SITES_OWN_FEATURE] = css
    mapping = collections.OrderedDict()
    try:
        raw = json.loads(read_text(os.path.join(data_dir, SITES_MAPPING_FILE), DATA_READ_LIMIT))
    except (OSError, ValueError, RecursionError):
        raw = {}
    for key, targets in (raw.items() if isinstance(raw, dict) else ()):
        name = normalize_style_name(key)
        if name is None or not isinstance(targets, list):
            continue
        hosts = mapping.setdefault(name + ".css", [])
        for target in targets:
            host = target.strip().lower() if isinstance(target, str) else ""
            if _SITE_HOST.fullmatch(host) and host not in hosts:
                hosts.append(host)
    return Sites(styles, mapping)


def _sites_own(data_dir):
    """[(key, css)] of data_dir/sites/*.css, sorted by name; files whose name
    is not a style name, or that cannot be read, are skipped."""
    folder = os.path.join(data_dir, SITES_OWN_DIR)
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    out = []
    for name in names:
        key = normalize_style_name(name) if name.endswith(".css") else None
        if key is None or key + ".css" != name:
            continue
        try:
            css = read_text(os.path.join(folder, name), DATA_READ_LIMIT).strip()
        except OSError:
            continue
        if css:
            out.append((name, css))
    return out


def _sites_feature_css(features):
    return "\n".join(css for name, css in features.items() if SITES_KEEP.search(name))


# The generic style's own "background: none" also wipes the background
# images of the elements it lists (a photo behind a <section> hero): the
# generic style only loses its background colours (its background-color
# rule stays), images keep showing.
_GENERIC_NO_BACKGROUND = re.compile(r"^[ \t]*background:[ \t]*none[ \t]*!important;[ \t]*\n", re.M)


def _sites_index(sites, generic=True):
    """The _SitesIndex of `sites` (the generic style left out when not `generic`)."""
    suffix = {}
    dash = {}
    css = {}
    for key, features in sites.styles.items():
        if key == SITES_GENERIC_KEY and not generic:
            continue
        text = _sites_feature_css(features)
        if key == SITES_GENERIC_KEY:
            text = _GENERIC_NO_BACKGROUND.sub("", text)
        if not text.strip():
            continue
        css[key] = text
        name = key[:-4]
        if name.startswith("-"):
            base = name[1:].rsplit(".", 1)[0]
            if _SITE_HOST.fullmatch(base):
                dash[base] = key
        else:
            domain = name.lstrip("+")
            domain = domain[4:] if domain.startswith("www.") else domain
            if not _SITE_HOST.fullmatch(domain):
                continue
            # The plain name wins over "+" (the extension stops on it).
            if domain not in suffix or not name.startswith("+"):
                suffix[domain] = key
    mapped = []
    for key, targets in sites.mapping.items():
        if key not in css:
            continue
        hosts = [t for t in targets if not _covered(t, suffix)]
        if hosts:
            mapped.append((key, hosts))
    return _SitesIndex(suffix, dash, mapped, css)


def _covered(host, domains):
    """True when `host` is one of `domains` or a subdomain of one."""
    if host in domains:
        return True
    labels = host.split(".")
    return any(".".join(labels[i:]) in domains for i in range(1, len(labels)))


def _deeper_domains(suffix):
    """{domain: [suffix domains that are subdomains of it]}."""
    deeper = collections.defaultdict(list)
    for domain in suffix:
        labels = domain.split(".")
        for i in range(1, len(labels)):
            parent = ".".join(labels[i:])
            if parent in suffix:
                deeper[parent].append(domain)
    return deeper


def sites_build_css(sites, excluded=(), disabled=(), generic=True, problems=None, gate=None):
    """userContent CSS of the site styles: one @-moz-document regexp() block
    (domain() for most dedicated styles, see _sites_block_rows) per
    dedicated style, per mapping entry, then the generic style. "" when
    there is nothing to emit.

    `excluded`: domains (normalize_domain) refused by every block.
    `disabled`: style names (normalize_style_name) whose block is left out;
    their domains still count as known, so the generic style does not take
    over a site whose dedicated style was turned off.
    `generic`: emit the generic style (example.com.css) for the other sites.
    A style whose css fails sites_validate() is treated like a disabled one;
    "<key>: <problem>" strings are appended to `problems` when given.
    `gate`: the root condition the rules of every block are gated on
    (live_gate; None: not gated by liveControl). Every block is also gated
    on the colour scheme (_scheme_gated), with or without `gate`.
    """
    rows = _sites_block_rows(sites, excluded, disabled, generic, problems)
    if not rows:
        return ""
    out = [SITES_HEADER]
    out += [_sites_block_text(comment, cond or 'regexp("https?://%s")' % tail, body, gate)
            for comment, tail, body, _, cond in rows]
    return "\n\n".join(out) + "\n"


def _sites_block_text(comment, cond, body, gate=None):
    """One site style block: `comment` line, then `body` in an
    @-moz-document `cond` block (its regexp() or domain() condition text),
    gated on the colour scheme and
    `gate` (_scheme_gated; the generic style without the shadow branch
    under a dark theme, and, live-gated, never on an element carrying
    ATTR_OWN: the add-on's marks need liveControl)."""
    generic = comment == SITES_GENERIC_COMMENT
    return '%s\n@-moz-document %s {\n%s\n}' % (
        comment, cond, _scheme_gated(body, gate, not generic, generic and gate is not None))


def _sites_blocks(sites, excluded=(), disabled=(), generic=True, problems=None):
    """The blocks of sites_build_css (same arguments) as
    [(comment, rx_tail, body)]: `comment` is the block's comment line, the
    block's regexp is "https?://" + `rx_tail` (CSS string text), `body` its
    rules, not gated."""
    return [row[:3] for row in _sites_block_rows(sites, excluded, disabled, generic, problems)]


# Background-only transitions of the site styles (upstream my-internet):
# they restart on every tone, mark and theme change and the add-on reads
# the page mid-fade (flicker). A list with anything else (all, opacity, a
# cubic-bezier() comma) is part of the style's look and stays.
_TRANSITION_DECL = re.compile(r"(?<![-\w])transition\s*:([^;{}]*)(?:;|(?=\}))", re.I)
_FADE_PROPS = frozenset(("background", "background-color", "border", "border-color", "box-shadow"))


@functools.lru_cache(maxsize=2048)
def _drop_bg_fades(css):
    """`css` without its transition declarations that fade only
    _FADE_PROPS."""
    def repl(m):
        items = re.sub(r"!\s*important", "", m.group(1), flags=re.I).split(",")
        props = [(item.split() or [""])[0].lower() for item in items]
        return "" if all(p in _FADE_PROPS for p in props) else m.group(0)
    return _TRANSITION_DECL.sub(repl, css)


@functools.lru_cache(maxsize=2048)
def _sites_errors(text):
    """sites_validate(text) as a tuple, memoized: the live section and the
    restart render build the same blocks again."""
    return tuple(sites_validate(text))


def _sites_block_rows(sites, excluded=(), disabled=(), generic=True, problems=None):
    """_sites_blocks with a fourth item per block, `may_match(host)`: False
    when the block's regexp cannot match https://host/ (a test cheaper than
    the regexp, for content_live_section), and a fifth, `cond`: the
    domain() condition sites_build_css writes instead of the regexp, or
    None. A dedicated style D with no deeper dedicated style and no
    excluded domain under or above it matches exactly D and its
    subdomains: domain("D"), domain("D.") (the final dot), which Firefox
    tests much faster than a regexp on every document (frames included).
    The scheme is not tested: harmless."""
    index = _sites_index(sites, generic)
    excluded = [d for d in (normalize_domain(x) for x in excluded) if d]
    skip = {name + ".css" for name in (normalize_style_name(x) for x in disabled) if name}
    for key, text in sorted(index.css.items()):
        errors = _sites_errors(text)
        if errors:
            skip.add(key)
            if problems is not None:
                problems.extend("%s: %s" % (key, error) for error in errors)
    neg_excl = exclusion_lookahead(excluded)
    end = "\\\\.?(?:[:/].*)?"
    any_sub = "(?:[^/]*\\\\.)?"
    www = "(?:www\\\\.)?"
    out = []

    def block(comment, tail, text, may_match, cond=None):
        out.append(("/* %s */" % comment, tail, _drop_bg_fades(text), may_match, cond))

    deeper = _deeper_domains(index.suffix)
    for domain, key in sorted(index.suffix.items()):
        if key in skip:
            continue
        neg = ""
        cond = None
        if deeper.get(domain):
            neg = "(?!%s(?:%s)%s)" % (any_sub, css_rx_alt(deeper[domain]), _HOST_END)
        elif not any(_covered(e, [domain]) or _covered(domain, [e]) for e in excluded):
            cond = 'domain("%s"), domain("%s.")' % (domain, domain)
        block(key, "%s%s%s%s%s" % (neg_excl, neg, any_sub, css_rx_escape(domain), end),
              index.css[key], lambda host, d=domain: host == d or host.endswith("." + d), cond)
    for base, key in sorted(index.dash.items()):
        if key in skip:
            continue
        block(key, "%s%s%s\\\\.[^./:]+%s" % (neg_excl, www, css_rx_escape(base), end),
              index.css[key], lambda host, b="." + base + ".": b in "." + host)
    for key, hosts in index.mapped:
        if key in skip:
            continue
        block("%s (mapping)" % key,
              "%s%s(?:%s)%s" % (neg_excl, www, css_rx_alt(hosts), end),
              index.css[key], lambda host, hs=frozenset(hosts):
              host in hs or (host.startswith("www.") and host[4:] in hs))
    if generic and SITES_GENERIC_KEY in index.css and SITES_GENERIC_KEY not in skip:
        known = []
        if index.suffix:
            known.append("%s(?:%s)%s" % (any_sub, css_rx_alt(index.suffix), _HOST_END))
        if index.dash:
            known.append("%s(?:%s)\\\\.[^./:]+%s" % (www, css_rx_alt(index.dash), _HOST_END))
        hosts = [h for _, mapped_hosts in index.mapped for h in mapped_hosts]
        if hosts:
            known.append("%s(?:%s)%s" % (www, css_rx_alt(hosts), _HOST_END))
        lookahead = "(?!%s)" % "|".join(known) if known else ""
        out.append((SITES_GENERIC_COMMENT, "%s%s.*" % (neg_excl, lookahead),
                    _drop_bg_fades(index.css[SITES_GENERIC_KEY]), lambda host: True, None))
    return out


def _live_hosts(index, domains):
    """Probe hosts of content_live_section for the excluded `domains`: each
    domain and each host of `index` (a _SitesIndex: dedicated and mapped
    hosts) it covers, bare, with "www." and with another subdomain; and for
    each dash style base B (it matches (www.)B.L, L one label), B.L with L
    the domain's last label when the domain covers it, bare and with "www."."""
    known = list(index.suffix) + [h for _, hosts in index.mapped for h in hosts]
    hosts = set()
    for domain in domains:
        for host in [domain] + [h for h in known if _covered(h, [domain])]:
            hosts.update((host, "www." + host, "x0." + host))
        last = domain.rsplit(".", 1)[-1]
        for base in index.dash:
            host = base + "." + last
            if _covered(host, [domain]):
                hosts.update((host, "www." + host))
    return sorted(hosts)


def _scheme_gated(css, gate=None, shadow=True, keep=False):
    """The site style `css` gated on `gate` (live_gate, GATE_LIVE_ROOT, None)
    under a light theme; under a dark one on GATE_DARK[gate], so only on
    pages that declare a dark version (as the generic content rule), or
    with liveControl carry the add-on's tone: a light-only page asked for
    dark keeps its light backgrounds behind its dark text instead of showing
    it on the dark tint. One gating per branch (css_gate_rules: rules on
    the root itself match too), never two nested: the scheme and live
    conditions share the envelope. Shadow trees cannot see the root: under
    a dark theme they get the style on every page (the dark branch's
    shadow branch, not under GATE_LIVE_ROOT) when `shadow` is true (a
    dedicated style, as before the scheme gating), none when it is false
    (the generic style, as in v1.0). `keep` (the generic style): the gated
    rules skip an element carrying ATTR_OWN."""
    light = css_gate_rules(css, gate, keep=keep) if gate else css
    dark = css_gate_rules(css, GATE_DARK[gate], shadow, keep)
    return ("@media not (prefers-color-scheme: dark) {\n%s\n}\n"
            "@media (prefers-color-scheme: dark) {\n%s\n}" % (light, dark))


def sites_list(sites):
    """The dedicated styles as the contract's sites.json: [{name, domains}],
    sorted by domain then name. The generic style, styles without kept css
    and styles shadowed by another one (a "+x.com" next to "x.com") are not
    listed: turning them off would change nothing."""
    index = _sites_index(sites, generic=False)
    extra = collections.defaultdict(list)
    for key, hosts in index.mapped:
        extra[key].extend(hosts)
    rows = []
    for domain, key in index.suffix.items():
        rows.append((domain, key, [domain, "*." + domain]))
    for base, key in index.dash.items():
        rows.append((base, key, [base + ".*", "www." + base + ".*"]))
    rows.sort(key=lambda row: (row[0], row[1]))
    return [{"name": key[:-4], "domains": _unique(domains + extra.get(key, []))}
            for _, key, domains in rows]


# CSS scanning for sites_validate. A style is wrapped in its own
# @-moz-document block, so the scan must see the stylesheet's structure
# exactly as Firefox does (CSS Syntax 3, sections 3.3 to 4.3); otherwise a
# style could close its block early and style every page, excluded sites and
# about: pages included. What counts:
#   - preprocessing: CRLF, CR and FF are newlines, NUL is U+FFFD;
#   - comments, and strings (a string also ends, broken, at a newline);
#   - an escape (backslash + any code point but a newline) is a name
#     character, outside strings too: "\{" is part of an identifier;
#   - url( + an unquoted argument is ONE token up to ")": braces, quotes and
#     "/*" inside it are not structure;
#   - identifiers, at-keywords and function names are compared after
#     unescaping ("@\69mport" is @import, "r\65gexp(" is regexp();
#   - {} () [] must nest properly (a "}" inside "( )" does not close a
#     block for Firefox, so a mismatch is refused rather than guessed).
# Plain words are skipped by the regex engine itself, which keeps the scan
# of the ~1 MB embedded data fast.
_CSS_NAME = "[A-Za-z0-9_\\-\x80-\U0010ffff]"
_CSS_ESC = "\\\\(?:[0-9A-Fa-f]{1,6}[ \\t\\n]?|[^\\n])"
_CSS_SCAN = _LazyPattern(
    "(?P<comment>/\\*)"
    "|(?P<quote>[\"'])"
    "|(?P<open>[{(\\[])"
    "|(?P<close>[})\\]])"
    "|(?P<sigil>[@#])(?P<name>(?:%(n)s|%(e)s)+)"
    "|(?<![A-Za-z0-9_\\-\x80-\U0010ffff#@])"
    "(?P<word>%(n)s*%(e)s(?:%(n)s|%(e)s)*|[Uu][Rr][Ll](?=\\()|[Rr][Ee][Gg][Ee][Xx][Pp](?=\\())"
    "(?P<call>\\()?" % {"n": _CSS_NAME, "e": _CSS_ESC})
_CSS_STRING_END = {
    '"': re.compile(r'(?:[^"\\\n]|\\[\s\S]|\\\Z)*("|\n|\Z)'),
    "'": re.compile(r"(?:[^'\\\n]|\\[\s\S]|\\\Z)*('|\n|\Z)"),
}
_CSS_URL_END = re.compile(r"(?:[^)\\]|\\[\s\S]|\\\Z)*(\)|\Z)")
_CSS_SPACES = re.compile(r"[ \t\n]*")
_CSS_PAIRS = {"}": "{", ")": "(", "]": "["}
_CSS_ESCAPE = re.compile(r"\\(?:([0-9a-fA-F]{1,6})(?:\r\n|[ \t\r\n\f])?|(\r\n|[\n\r\f])|([\s\S]))")
_ASCII_LOWER = {c: c + 32 for c in range(65, 91)}
# Regexp tokens for the Unicode-mode check (what Firefox's regexp() uses).
_JS_RX_TOKEN = re.compile(
    r"\\(?:u\{[0-9A-Fa-f]+\}|u[0-9A-Fa-f]{4}|x[0-9A-Fa-f]{2}|c[A-Za-z]|[pP]\{[^}]*\}"
    r"|k<[^>]*>|[0-9]+|[\s\S]?)"
    r"|\((?:\?(?:<[=!]|<[A-Za-z_$][\w$]*>|[:=!])?)?"
    r"|\)|\[|\]|\{(?:[0-9]+(?:,[0-9]*)?\})?|\}|[*+?^$|]")
_JS_RX_ESCAPES = set("^$\\.*+?()[]{}|/fnrtvdDsSwWbB0")
_JS_RX_CLASS_ESCAPES = (_JS_RX_ESCAPES - set("B")) | {"-"}


def css_preprocess(text):
    """`text` after CSS input preprocessing (CRLF, CR, FF -> LF; NUL -> U+FFFD)."""
    return (text.replace("\r\n", "\n").replace("\r", "\n").replace("\f", "\n")
            .replace("\0", "\ufffd"))


def css_unescape(text):
    """The value of CSS string or name content `text` (backslash escapes
    resolved)."""
    def repl(match):
        if match.group(1):
            code = int(match.group(1), 16)
            return chr(code) if 0 < code <= 0x10FFFF and not 0xD800 <= code <= 0xDFFF else "\ufffd"
        if match.group(2):
            return ""
        return match.group(3)
    return _CSS_ESCAPE.sub(repl, text)


def _css_name_is(raw, word):
    """True when the CSS name `raw` (escapes allowed) is `word`, compared
    ASCII case-insensitively as CSS does."""
    value = css_unescape(raw) if "\\" in raw else raw
    return value.translate(_ASCII_LOWER) == word


def js_regexp_problem(pattern):
    """Why `pattern` is not a valid JavaScript regexp in Unicode mode, or None.

    Checked: what Python's re accepts but Unicode mode refuses (identity
    escapes of non-syntax characters such as "\\-" outside a class or "\\a";
    incomplete \\x \\u \\c escapes; lone "{" "}" "]"; "(?" groups other than
    (?: (?= (?! (?<= (?<! (?<name>; possessive or doubled quantifiers; a
    quantifier on an assertion or on nothing; decimal escapes that are not
    a backreference to an existing group), and a few things Python refuses
    anyway. Python's re.compile() covers the rest. Erring on the side of
    refusing is safe: a refused style is only left out.
    """
    tokens = list(_JS_RX_TOKEN.finditer(pattern))
    groups = 0
    in_class = False
    for match in tokens:
        token = match.group()
        if in_class:
            in_class = token != "]"
        elif token == "[":
            in_class = True
        elif token == "(" or (token.startswith("(?<") and token[3] not in "=!"):
            groups += 1
    in_class = False
    stack = []
    # What the previous token was, for the quantifier checks: "atom", "quant"
    # (a quantifier), "lazy" (a quantifier and its "?"), "none" (nothing to
    # repeat: start, "(", "|", an assertion).
    prev = "none"
    prev_end = 0
    for match in tokens:
        token = match.group()
        if match.start() > prev_end:
            prev = "atom"
        prev_end = match.end()
        if in_class:
            if token == "]":
                in_class = False
                prev = "atom"
            elif token.startswith("\\"):
                if len(token) == 1:
                    return "trailing backslash"
                if token[1].isdigit() and token != "\\0":
                    return "invalid class escape %r at %d" % (token, match.start())
                if len(token) == 2 and token[1] not in _JS_RX_CLASS_ESCAPES:
                    return "invalid escape %r at %d" % (token, match.start())
            continue
        if token.startswith("\\"):
            if len(token) == 1:
                return "trailing backslash"
            if token[1].isdigit():
                if token[1] == "0":
                    if len(token) > 2:
                        return "invalid escape %r at %d" % (token, match.start())
                elif int(token[1:]) > groups:
                    return "backreference %r to a missing group at %d" % (token, match.start())
            elif len(token) == 2 and token[1] not in _JS_RX_ESCAPES:
                return "invalid escape %r at %d" % (token, match.start())
            prev = "none" if token in ("\\b", "\\B") else "atom"
        elif token == "[":
            in_class = True
        elif token == "]":
            return "lone ']' at %d" % match.start()
        elif token == "{" or token == "}":
            return "lone %r at %d" % (token, match.start())
        elif token.startswith("("):
            if token == "(?":
                return "unsupported group '(?' at %d" % match.start()
            stack.append(token)
            prev = "none"
        elif token == ")":
            if not stack:
                return "lone ')' at %d" % match.start()
            opener = stack.pop()
            prev = "none" if opener in ("(?=", "(?!", "(?<=", "(?<!") else "atom"
        elif token in ("^", "$", "|"):
            prev = "none"
        elif token == "?" and prev == "quant":
            prev = "lazy"
        else:  # * + ? {n,m}
            if prev != "atom":
                return "nothing to repeat at %d" % match.start()
            prev = "quant"
    if in_class:
        return "unterminated class"
    if stack:
        return "unterminated group"
    return None


def sites_validate(css):
    """Problems found in a stylesheet (a list of strings, [] when fine).

    The stylesheet is scanned as Firefox tokenizes it (see above), and
    refused for: {} () [] that do not nest properly, an unterminated
    comment, string or url(), an @import (it could pull in anything), and
    each regexp() whose argument is not a string, or whose pattern
    (CSS-unescaped) does not compile with Python's re or breaks JavaScript
    Unicode-mode rules (Firefox: an invalid regexp() matches EVERY page).
    Positions are offsets in the preprocessed text (css_preprocess).
    """
    css = css_preprocess(css)
    problems = []
    stack = []
    pos = 0
    n = len(css)
    while pos < n:
        match = _CSS_SCAN.search(css, pos)
        if not match:
            break
        start = match.start()
        pos = match.end()
        kind = match.lastgroup
        if kind == "comment":
            end = css.find("*/", pos)
            if end < 0:
                problems.append("unterminated comment at %d" % start)
                break
            pos = end + 2
        elif kind == "quote":
            pos = _css_string(css, start, problems)
        elif kind == "open":
            stack.append(match.group())
        elif kind == "close":
            if stack and stack[-1] == _CSS_PAIRS[match.group()]:
                stack.pop()
            else:
                problems.append("unbalanced %r at %d" % (match.group(), start))
        elif match.group("sigil"):
            if match.group("sigil") == "@" and _css_name_is(match.group("name"), "import"):
                problems.append("@import at %d" % start)
        elif match.group("call"):
            word = match.group("word")
            gap = _CSS_SPACES.match(css, pos).end()
            quoted = css[gap:gap + 1] in ('"', "'")
            if _css_name_is(word, "url") and not quoted:
                url = _CSS_URL_END.match(css, pos)
                if not url.group(1):
                    problems.append("unterminated url( at %d" % start)
                pos = url.end()
                continue
            stack.append("(")
            if _css_name_is(word, "regexp"):
                if quoted:
                    pos = _css_string(css, gap, problems, _check_regexp)
                else:
                    problems.append("regexp() without a string at %d" % start)
    if stack:
        problems.append("%d unclosed %s" % (len(stack), " ".join(repr(c) for c in stack)))
    return problems


def _css_string(css, start, problems, check=None):
    """Scan the string starting with the quote at `start`; returns the
    position after it. `check(value, problems)` is applied to its value."""
    quote = css[start]
    string = _CSS_STRING_END[quote].match(css, start + 1)
    if string.group(1) != quote:
        problems.append("unterminated string at %d" % start)
        return string.end()
    if check is not None:
        check(css_unescape(css[start + 1:string.start(1)]), problems)
    return string.end()


def _check_regexp(pattern, problems):
    if not pattern:
        problems.append("empty regexp()")
        return
    try:
        re.compile(pattern)
    except (re.error, RecursionError, OverflowError) as exc:
        problems.append("regexp %r...: %s" % (pattern[:40], exc))
        return
    problem = js_regexp_problem(pattern)
    if problem:
        problems.append("regexp %r...: %s" % (pattern[:40], problem))


