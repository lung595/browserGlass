# ============================================================================
# cmd_* / main
# ============================================================================


class UsageError(Exception):
    """A command-line problem: error line, exit EXIT_USAGE."""


def _opacity_arg(raw):
    """argparse type of --opacity: a finite number in [0, 1]."""
    try:
        value = float(raw)
    except ValueError:
        value = float("nan")
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise argparse.ArgumentTypeError("expected a number between 0 and 1, got %r" % raw)
    return value


class _Parser(argparse.ArgumentParser):
    """argparse printing the contract's error line instead of its usage text."""

    def error(self, message):
        raise UsageError(message)


def build_parser():
    parser = _Parser(
        prog=PROG, description="browserGlass backend for the DMS plugin " + PLUGIN_ID)
    parser.add_argument("--version", action="version", version=PROG + " " + VERSION)
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    p = sub.add_parser("sync", help="apply the glass state to every profile")
    given = p.add_mutually_exclusive_group(required=True)
    given.add_argument("--settings", metavar="JSON",
                       help="plugin settings as one JSON object")
    given.add_argument("--settings-file", metavar="FILE",
                       help="read the settings JSON from FILE, then delete it (the daemon's"
                       " way: an argv is public)")
    p.add_argument("--data", metavar="DIR", help="directory holding styles.json and css-mapping.json")
    p.add_argument("--profile", action="append", default=[], metavar="DIR",
                   help="only sync this profile directory (repeatable)")
    p.add_argument("--opacity", type=_opacity_arg, metavar="X", help="force the opacity (0..1)")
    p.add_argument("--off", action="store_true", help="force glass inactive")
    p.add_argument("--if-plugin", metavar="FILE",
                   help="refuse (nothing written) when FILE, the plugin's plugin.json, is missing "
                        "or DMS has the plugin disabled")
    p.add_argument("--plugin-dir", type=os.path.abspath, metavar="DIR",
                   help="plugin folder: install its companion add-on (liveControl)")

    p = sub.add_parser("status", help="read-only state of browsers, profiles and glass")
    p.add_argument("--json", action="store_true", required=True, help="JSON output")

    p = sub.add_parser("uninstall", help="remove everything browserGlass wrote (v0 and v1)")
    p.add_argument("--if-gone", metavar="FILE",
                   help="wait $BG_SWEEP_GRACE seconds, then do nothing (exit 3) if FILE exists")

    p = sub.add_parser("clean-prefs", help="internal: wait for the browser, then clean prefs.js")
    p.add_argument("profiles", nargs="+", metavar="PROFILE")

    sub.add_parser("report", help="anonymous plain-text report")

    p = sub.add_parser("sites", help="list the dedicated site styles")
    p.add_argument("--json", action="store_true", required=True, help="JSON output")
    p.add_argument("--data", metavar="DIR", help="directory holding styles.json and css-mapping.json")

    p = sub.add_parser("native-host", help="internal: the companion add-on's native messaging host")
    p.add_argument("--data", metavar="DIR", help="directory holding public_suffix_list.dat")
    # What the browser passes: the manifest's path and the add-on's id.
    p.add_argument("extra", nargs="*", metavar="ARG", help=argparse.SUPPRESS)

    p = sub.add_parser("active-site", help="the site shown in a browser window (read-only)")
    p.add_argument("--json", action="store_true", required=True, help="JSON output")
    p.add_argument("--pid", type=int, required=True, metavar="PID",
                   help="process id of the niri window (the browser's main process)")
    p.add_argument("--app-id", required=True, metavar="ID", help="app-id of the niri window")
    which = p.add_mutually_exclusive_group()
    which.add_argument("--title", metavar="T", help="title of the niri window")
    # What the daemon passes instead of the title: an argv is readable by
    # every local user (/proc/PID/cmdline), so the title is asked of niri.
    which.add_argument("--window-id", type=int, metavar="ID",
                   help="id of the niri window: its title is read from niri ($NIRI_SOCKET)")
    p.add_argument("--data", metavar="DIR", help="directory holding " + PSL_FILE)
    return parser


def _print_json(doc):
    sys.stdout.write(json.dumps(doc) + "\n")
    sys.stdout.flush()


def _fail(message, code=EXIT_ERROR):
    _print_json({"error": message})
    return code


def _oserror_text(exc):
    return exc.strerror or str(exc) or exc.__class__.__name__


def _busy_message():
    return "another browserGlass command holds the state lock; try again"


def _newer_message(exc):
    return ("state.json was written by a newer browserGlass (state version %s); "
            "left untouched" % exc.args[0])


def _select_profiles(args, env, state, warnings):
    """The profiles a sync works on: every discovered one, or the --profile
    folders (which need not be discovered: a minimal record is used)."""
    found = find_profiles(env)
    if not args.profile:
        return found
    by_real = {os.path.realpath(p.path): p for p in found}
    out = []
    seen = set()
    for raw in args.profile:
        path = os.path.normpath(os.path.abspath(raw))
        real = os.path.realpath(path)
        if real in seen:
            continue
        if not os.path.isdir(path):
            warnings.append(make_warning(WARN_PROFILE_MISSING, "profile folder not found: %s"
                                         % os.path.basename(path)))
            continue
        seen.add(real)
        known = by_real.get(real)
        if known is None:
            pid = profile_id(path)
            rec = state["profiles"].get(pid) or {}
            known = Profile(pid, rec.get("family"), rec.get("variant"), os.path.dirname(path),
                            path, os.path.basename(path), False, "arg")
        out.append(known)
    return out


def _read_profile_texts(path):
    """{name: text or None} of the profile files. Raises OSError."""
    return {name: read_optional(os.path.join(path, rel)) for name, rel in PROFILE_FILES}


