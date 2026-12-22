# ---- niri ---------------------------------------------------------------------

def _is_include_line(line):
    return _line_body(line).strip() in NIRI_INCLUDE_LINES


_NIRI_OFF_INCLUDE = re.compile(r'(?://+|/-)\s*include\b.*"%s"' % re.escape(NIRI_OUT_NAME))


def _kdl_commented_lines(lines):
    """Indexes of `lines` that start inside a (nested) /* */ comment. Strings
    and // comments are skipped so a "/*" inside them opens nothing."""
    inside = set()
    depth = 0
    for index, line in enumerate(lines):
        if depth:
            inside.add(index)
        i, n = 0, len(line)
        while i < n:
            if line.startswith("/*", i):
                depth += 1
                i += 2
            elif depth and line.startswith("*/", i):
                depth -= 1
                i += 2
            elif depth:
                i += 1
            elif line.startswith("//", i):
                break
            elif line[i] == '"':
                i += 1
                while i < n and line[i] != '"':
                    i += 2 if line[i] == "\\" else 1
                i += 1
            else:
                i += 1
    return inside


def _live_includes(lines):
    """Indexes of our include lines that are not inside a block comment."""
    commented = _kdl_commented_lines(lines)
    return [i for i, line in enumerate(lines) if _is_include_line(line) and i not in commented]


def niri_add_include(text):
    """(new text, had_eol) with our include line appended (v0 layout).
    Nothing is added when the user commented an include of our file out."""
    lines = _lines(text)
    if _live_includes(lines):
        return text, True
    commented = _kdl_commented_lines(lines)
    for i, line in enumerate(lines):
        if _NIRI_OFF_INCLUDE.match(_line_body(line).strip()) or (_is_include_line(line) and i in commented):
            return text, True
    eol = not text or text.endswith("\n")
    nl = _newline_of(text)
    return text + ("" if eol else nl) + nl + V1_NIRI_INCLUDE + nl, eol


def niri_strip_include(text, config_eol=True):
    """`text` without our live include line(s) and the blank line before
    each. Without `config_eol` (the file had no final newline before we
    appended), the final newline goes only when our include was last."""
    lines = _lines(text)
    live = set(_live_includes(lines))
    if not live:
        return text
    out = []
    for i, line in enumerate(lines):
        if i in live:
            if out and not _line_body(out[-1]):
                out.pop()
            continue
        out.append(line)
    result = "".join(out)
    if not config_eol and (len(lines) - 1) in live and result.endswith("\n"):
        result = result[:-2] if result.endswith("\r\n") else result[:-1]
    return result


