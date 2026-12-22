# ============================================================================
# psl
# ============================================================================

# Mozilla's Public Suffix List (MPL-2.0, data/PSL-LICENSE), embedded as
# data/<PSL_FILE>: no network, no system file. Both sections are read, ICANN
# (co.uk) and PRIVATE (github.io). Rules are kept in the ASCII form
# normalize_domain() gives (an IDN label as "xn--" Punycode), the form
# Firefox shows a host in. data/<PSL_FILE> is the upstream list minus the
# lines the data updater drops (tools/update_styles.py, through the
# denylist); it must keep applying it.
# rules: {"co.uk"}; wildcards: {"ck"} for "*.ck"; exceptions: {"www.ck"} for
# "!www.ck".
Psl = collections.namedtuple("Psl", "rules wildcards exceptions")
# Fewer rules than this, or no "com" rule: the file is taken as corrupt.
PSL_MIN_RULES = 1000
# Characters a rule never holds (normalize_domain would cut a URL at them).
_PSL_BAD_RULE = re.compile(r"[/?#@:\[\]*!\\]")
_IPV4 = re.compile(r"[0-9]{1,3}(?:\.[0-9]{1,3}){3}")
# {absolute path: ((mtime_ns, size, inode), Psl)}
_PSL_CACHE = {}


class PslError(ValueError):
    """The embedded Public Suffix List is missing, unreadable or corrupt."""


def psl_parse(text):
    """The Psl of the list `text` (the public_suffix_list.dat format).

    One rule per line, its first whitespace-separated word; "//" comments
    and blank lines are skipped, and so is a rule normalize_domain()
    rejects. "*.x" is a wildcard rule, "!x" an exception rule.
    """
    rules, wildcards, exceptions = set(), set(), set()
    for line in text.splitlines():
        words = line.split()
        if not words or words[0].startswith("//"):
            continue
        rule, target = words[0], rules
        if rule.startswith("!"):
            rule, target = rule[1:], exceptions
        elif rule.startswith("*."):
            rule, target = rule[2:], wildcards
        if rule.startswith(".") or _PSL_BAD_RULE.search(rule):
            continue
        name = normalize_domain(rule)
        if name is not None:
            target.add(name)
    return Psl(frozenset(rules), frozenset(wildcards), frozenset(exceptions))


def psl_load(data_dir):
    """The Psl of `data_dir`/<PSL_FILE>, parsed once per path (again only
    when the file changes). Raises PslError, with a message naming the
    file, when it is missing, unreadable, not UTF-8 or corrupt: the caller
    turns that into a warning.
    """
    path = os.path.abspath(os.path.join(data_dir, PSL_FILE))
    try:
        st = os.stat(path)
        signature = (st.st_mtime_ns, st.st_size, st.st_ino)
        cached = _PSL_CACHE.get(path)
        if cached is not None and cached[0] == signature:
            return cached[1]
        text = read_text(path, DATA_READ_LIMIT)
    except OSError as exc:
        raise PslError("%s: %s" % (PSL_FILE, exc.strerror or exc))
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise PslError("%s: not UTF-8" % PSL_FILE)
    psl = psl_parse(text)
    count = len(psl.rules) + len(psl.wildcards) + len(psl.exceptions)
    if count < PSL_MIN_RULES or "com" not in psl.rules:
        raise PslError("%s: corrupt (%d rules)" % (PSL_FILE, count))
    _PSL_CACHE[path] = (signature, psl)
    return psl


def _psl_suffix_size(labels, psl):
    """Number of labels in the public suffix of `labels`: the standard PSL
    algorithm (an exception rule prevails, then the longest normal or
    wildcard rule, else the implicit "*" rule)."""
    n = len(labels)
    for i in range(n):
        if ".".join(labels[i:]) in psl.exceptions:
            return n - i - 1
    for i in range(n):
        if ".".join(labels[i:]) in psl.rules or (
                i + 1 < n and ".".join(labels[i + 1:]) in psl.wildcards):
            return n - i
    return 1


def psl_registrable(name, psl):
    """The registrable domain (public suffix plus one label) of the ASCII
    host `name`, or None when `name` is itself a public suffix (standard
    PSL semantics, as tests/test_psl.txt of the PSL repository checks)."""
    labels = name.split(".")
    size = _psl_suffix_size(labels, psl)
    return ".".join(labels[-size - 1:]) if len(labels) > size else None


def registrable_domain(host, psl):
    """The domain the launcher excludes for the page host `host`.

    The host is normalised like normalize_domain() does (lowercase, port
    and trailing dot dropped, IDN to "xn--" Punycode), then reduced to its
    registrable domain: "account.proton.me" -> "proton.me", "a.b.co.uk" ->
    "b.co.uk", "user.github.io" -> "user.github.io". An IPv4 address and
    "localhost" are returned unchanged, and so is a bare public suffix
    ("co.uk", "github.io"): never all the sites under a public suffix.
    None when the host is unusable, the caller's "unsupported": an IPv6
    literal (bracketed or not), a leading dot, an empty label, characters
    outside [a-z0-9.-] after normalisation (a "*" included), or a
    non-string.
    """
    if not isinstance(host, str):
        return None
    host = host.strip()
    bare = re.split(r"[/?#]", host.split("://", 1)[-1], maxsplit=1)[0].rpartition("@")[2]
    # The checks run on the NFKC form normalize_domain() works on, so that
    # a full-width "\uff0a", "\uff0e" or "\uff1a" cannot get past them. "*"
    # is refused here: normalize_domain() drops a leading "*." of user
    # input, which would turn the page host "*.com" into "com".
    folded = unicodedata.normalize("NFKC", bare)
    for dot in _IDEOGRAPHIC_DOTS:
        folded = folded.replace(dot, ".")
    if folded.startswith((".", "[")) or folded.count(":") > 1 or "*" in folded:
        return None
    name = normalize_domain(bare)
    if name is None:
        return None
    if name == "localhost" or _IPV4.fullmatch(name):
        return name
    return psl_registrable(name, psl) or name


