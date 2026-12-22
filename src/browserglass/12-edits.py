# ============================================================================
# edits
# ============================================================================

# Text edits of the user's files. Pure functions: text in, text out.
_LINE = re.compile(r"[^\n]*\n|[^\n]+")
_CHARSET_AT_START = re.compile(r'@charset "[^"\n]*";')
_USERJS_OWN_PREF = re.compile(
    r'\s*user_pref\(\s*"(?:%s)"\s*,' % "|".join(re.escape(p) for p in PREFS))


def _lines(text):
    """Lines of `text`, each keeping its "\\n" (split on "\\n" only)."""
    return _LINE.findall(text)


def _line_body(line):
    """A line without its "\\n" / "\\r\\n" and trailing blanks."""
    return line.rstrip("\n").rstrip("\r").rstrip()


def _newline_of(text):
    return "\r\n" if "\r\n" in text else "\n"


def _import_matcher(import_line):
    """Regex recognising `import_line` (@import "name.css";) and its usual
    variants: url(...), single quotes, other spacing, any case of @import."""
    name = re.search(r'"([^"]+)"', import_line).group(1)
    return re.compile(
        r"\s*@import\s+(?:url\(\s*)?(?P<q>[\"']?)%s(?P=q)\s*\)?\s*;\s*" % re.escape(name), re.I)


def _split_bom(text):
    """(bom, rest): a leading U+FEFF is kept apart so that the first line is
    recognised like the others and the BOM is put back untouched."""
    if text.startswith("\ufeff"):
        return "\ufeff", text[1:]
    return "", text


# What may come before an effective @import: blanks, comments, @charset,
# other @import and @layer statements (CSS Cascade 5).
_CSS_PRELUDE = re.compile(
    r"(?:\s+|/\*[\s\S]*?\*/|@(?:charset|import|layer)\b[^;{}]*;)*", re.I)


def _import_in_place(text, matcher):
    """True when a line matching `matcher` sits where Firefox honours it:
    in the leading prelude, and not before an @charset rule."""
    prelude = _CSS_PRELUDE.match(text).end()
    offset = 0
    for line in _lines(text):
        stop = offset + len(line)
        if offset >= prelude:
            return False
        if matcher.fullmatch(_line_body(line)) and stop <= prelude:
            return not re.search(r"@charset\b", text[stop:prelude], re.I)
        offset = stop
    return False


def ensure_import(text, import_line):
    """`text` (userChrome.css / userContent.css) with `import_line`.

    Unchanged when an equivalent line is already there in a place Firefox
    honours (v0 and v1 write the same line). Otherwise any misplaced copy is
    removed and the line goes first, or right after a leading @charset rule
    (which must stay the very first thing of the file), with the file's own
    line ending. A leading BOM stays first.

    Known normalisation: a file whose @charset rule has no line ending gets
    one; strip_import() then leaves it (the backup in backup/<pid>/ restores the bytes).
    """
    bom, text = _split_bom(text)
    matcher = _import_matcher(import_line)
    if _import_in_place(text, matcher):
        return bom + text
    text = strip_import(text, import_line)
    nl = _newline_of(text)
    charset = _CHARSET_AT_START.match(text)
    if charset:
        pos = charset.end()
        if text.startswith("\r\n", pos):
            pos += 2
        elif text.startswith("\n", pos):
            pos += 1
        else:
            return bom + text[:pos] + nl + import_line + nl + text[pos:]
        return bom + text[:pos] + import_line + nl + text[pos:]
    return bom + import_line + nl + text


def strip_import(text, import_line):
    """`text` without the lines importing what `import_line` imports (the
    rest, a leading BOM included, is kept byte for byte)."""
    bom, text = _split_bom(text)
    matcher = _import_matcher(import_line)
    return bom + "".join(
        line for line in _lines(text) if not matcher.fullmatch(_line_body(line)))


def _block_spans(lines, markers):
    """[(start, end)] line ranges (end exclusive) of the managed blocks.

    A block runs from a begin marker line to its own end marker line. A begin
    marker without its end marker (before the next begin marker or the end
    of the file) only takes the lines right after it that set one of PREFS:
    the rest of the file is never eaten. A lone end marker is a span of its
    own.
    """
    begins = dict(markers)
    ends = set(begins.values())
    spans = []
    i = 0
    n = len(lines)
    while i < n:
        body = _line_body(lines[i])
        if body in begins:
            end_marker = begins[body]
            j = i + 1
            while j < n and _line_body(lines[j]) != end_marker and _line_body(lines[j]) not in begins:
                j += 1
            if j < n and _line_body(lines[j]) == end_marker:
                spans.append((i, j + 1))
                i = j + 1
                continue
            j = i + 1
            while j < n and _USERJS_OWN_PREF.match(lines[j]):
                j += 1
            spans.append((i, j))
            i = j
            continue
        if body in ends:
            spans.append((i, i + 1))
        i += 1
    return spans


def strip_block(text, markers=USERJS_BLOCK_MARKERS):
    """`text` (user.js) without any managed block, v0 or v1 (see _block_spans).
    A leading BOM is kept."""
    bom, text = _split_bom(text)
    lines = _lines(text)
    drop = set()
    for start, end in _block_spans(lines, markers):
        drop.update(range(start, end))
    return bom + "".join(line for i, line in enumerate(lines) if i not in drop)


def replace_block(text, block, markers=USERJS_BLOCK_MARKERS):
    """`text` (user.js) with `block` (userjs_block()) as its only managed block.

    The block takes the place of the first existing one (v0 or v1), the
    others are removed; without any, it is appended at the end. The block
    uses the file's line ending. A leading BOM is kept.
    """
    bom, text = _split_bom(text)
    nl = _newline_of(text)
    if nl != "\n":
        block = block.replace("\n", nl)
    lines = _lines(text)
    spans = _block_spans(lines, markers)
    if not spans:
        if text and not text.endswith("\n"):
            text += nl
        return bom + text + block
    drop = set()
    for start, end in spans:
        drop.update(range(start, end))
    first = spans[0][0]
    out = []
    for i, line in enumerate(lines):
        if i == first:
            if out and not out[-1].endswith("\n"):
                out[-1] += nl
            out.append(block)
        if i not in drop:
            if i > first and out and not out[-1].endswith("\n"):
                out[-1] += nl
            out.append(line)
    return bom + "".join(out)


