#!/usr/bin/env python3
"""browserglass - single-file backend of the DMS plugin browserGlass.

Applies the DMS "glass" look (translucent tinted background, opaque text,
images and videos) to Firefox-family browsers (Firefox, LibreWolf, Zen,
Floorp, Waterfox; native, Flatpak and Snap) under niri.

Commands (one JSON line on stdout unless stated otherwise; the frozen output
contract is tests/fixtures/contract/schema.json, an error is {"error": "..."}
with exit status 1, or 2 for a usage error):
  sync (--settings JSON | --settings-file FILE) [--data DIR] [--profile DIR]...
       [--opacity X] [--off] [--if-plugin FILE] [--plugin-dir DIR]
                                (--settings-file: the same JSON read from
                                FILE, which is then deleted; the daemon's
                                way, as an argv is public;
                                --if-plugin: refused with a "plugin_gone:"
                                error, nothing written, when FILE, the
                                daemon's plugin.json, is missing or DMS's
                                plugin_settings.json has the plugin
                                disabled;
                                --plugin-dir: the plugin folder, whose
                                extension/ is the companion add-on, deposited
                                while liveControl is on; without it the
                                add-on is left as it is)
  status --json
  uninstall [--if-gone FILE]    (--if-gone: waits $BG_SWEEP_GRACE seconds, then
                                exits 3, printing nothing, if FILE exists again)
  clean-prefs PROFILE...        (internal: waits for the browser, cleans prefs.js;
                                prints nothing, exit 0)
  report                        (anonymous plain text)
  sites --json [--data DIR]
  native-host [--data DIR] [ARG]...
                                (internal: run by the browser for the companion
                                add-on; native messaging frames on stdin and
                                stdout, never a JSON line, see section native)
  active-site --json --pid PID --app-id ID [--window-id ID | --title T]
              [--data DIR]
                                (the site of a browser window: {"host",
                                "domain", "source", "age"}, or one of the
                                spec's {"error": ...} answers, exit 0 both)

Constraints: Python stdlib only, Python >= 3.9, run as `python3 -I`.
The file never refers to its own location (no module path lookup): the uninstaller
must also work from this text alone, with no file next to it. The text goes
on stdin of `python3 -I -c "<STDIN_BOOTSTRAP>" uninstall` (it is larger than
the 128 KiB Linux allows for one argv string). Data files are passed
explicitly with --data.
"""

# browserglass.py is built from src/browserglass/ by tools/build.py: edit the
# parts there.

import argparse
import collections
import copy
import errno
import fcntl
import functools
import hashlib
import io
import json
import math
import os
import pwd
import re
import shlex
import shutil
import socket
import stat
import struct
import sys
import tempfile
import time
import unicodedata

# ============================================================================
# consts
# ============================================================================

VERSION = "1.10.0"
PLUGIN_ID = "browserGlass"
PROG = "browserglass"
# Runs this file's text read from stdin (`python3 -I -c STDIN_BOOTSTRAP
# uninstall`): the uninstaller then needs no file at all, whatever the size
# of the text (one argv string is capped at 128 KiB, MAX_ARG_STRLEN).
STDIN_BOOTSTRAP = "import sys; exec(compile(sys.stdin.read(), 'browserglass', 'exec'))"

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_KEPT = 3  # uninstall --if-gone: the file is back, nothing was done

# ---- File and directory names ----------------------------------------------
# Profile side (relative to a profile directory).
CHROME_DIR = "chrome"
USERCHROME_CSS = "userChrome.css"
USERCONTENT_CSS = "userContent.css"
USER_JS = "user.js"
PREFS_JS = "prefs.js"
PROFILES_INI = "profiles.ini"
PARENT_LOCK = ".parentlock"
LOCK_LINK = "lock"
ZEN_THEMES_JSON = "zen-themes.json"  # Zen's mod registry, see ZEN_MOD_FILES
# Generated stylesheets (same names in v0 and v1).
CHROME_CSS_NAME = "dms-glass-chrome.css"
CONTENT_CSS_NAME = "dms-glass-content.css"

# niri side (relative to $XDG_CONFIG_HOME, default ~/.config).
NIRI_DIR_REL = "niri"
NIRI_CONFIG_NAME = "config.kdl"
NIRI_OUT_NAME = "dms-browser-glass.kdl"
DMS_RULES_REL = "niri/dms/windowrules.kdl"   # read only, never written
DMS_PLUGIN_SETTINGS_REL = "dms/plugin_settings.json"

# DMS colors (relative to $XDG_CACHE_HOME, default ~/.cache).
# Keys: "mode" ("dark" | "light"), "colors" -> {"dark": {...}, "light": {...}},
# the tint is colors[mode]["surface"].
DMS_COLORS_REL = "dms/dms-colors.json"
DEFAULT_SURFACE = "#101418"  # v0 fallback when dms-colors.json is unreadable
# Tint used when the surface colour is unusable, per DMS mode (the dark one
# is v0's fallback).
DEFAULT_SURFACES = {"dark": DEFAULT_SURFACE, "light": "#f7f9ff"}

# v1 state (relative to $XDG_STATE_HOME, default ~/.local/state).
STATE_DIR_REL = "dms/browserGlass"
STATE_FILE = "state.json"
STATE_LOCK = "state.lock"
BACKUP_DIR = "backup"  # backup/<profile-hash>/{userChrome.css,userContent.css,user.js}
RENDER_DIR = "render"  # render/<key>.json: the last content renders (_render_content_cached)
RENDER_KEEP = 6

# Embedded data (relative to the --data folder, <plugin>/data).
PSL_FILE = "public_suffix_list.dat"   # Mozilla Public Suffix List (section psl)
THEMES_FILE = "themes.json"           # site theme recipes (section themes)

# Companion add-on and native messaging host (section companion).
# The add-on's sources sit in <plugin>/<EXTENSION_DIR>; the sync zips them
# into <profile>/extensions/<COMPANION_XPI> (the file name must be the gecko
# id). The browser starts the host through the manifest
# $HOME/<NATIVE_MANIFEST_REL>/<NATIVE_MANIFEST_NAME> (Firefox and LibreWolf
# both read it; never ~/.config/...), which points at the wrapper
# $XDG_STATE_HOME/<STATE_DIR_REL>/<HOST_WRAPPER>. The host's sockets and
# files live in $XDG_RUNTIME_DIR/<RUNTIME_DIR_NAME>.
EXTENSION_DIR = "extension"
COMPANION_ID = "browserglass@companion"
COMPANION_XPI = COMPANION_ID + ".xpi"
# The add-on as Mozilla signed it, committed at <plugin>/<COMPANION_DIR>/
# <COMPANION_XPI>: deposited instead of the zipped sources when it holds
# exactly them (companion_signed_problem).
COMPANION_DIR = "companion"
EXTENSIONS_DIR = "extensions"  # relative to a profile directory
NATIVE_HOST_NAME = "browserglass"
NATIVE_MANIFEST_REL = ".mozilla/native-messaging-hosts"  # relative to $HOME
NATIVE_MANIFEST_NAME = NATIVE_HOST_NAME + ".json"
HOST_WRAPPER = "native-host"
RUNTIME_DIR_NAME = "browserGlass"
# Attributes the add-on sets on <html> of a web page: OFF while the page's
# site is excluded, LIVE once the add-on knows the list (see extension/),
# TONE the page's measured tone, "light" (dark text) or "dark" (light text).
ATTR_OFF = "data-browserglass-off"
ATTR_LIVE = "data-browserglass-live"
ATTR_TONE = "data-browserglass-tone"
# HOLD from the add-on's first script under a dark theme until the page is
# decided (see _CONTENT_DARKEN): HOLD_MS at most, also in extension/content.js.
ATTR_HOLD = "data-browserglass-hold"
HOLD_MS = 600
# The add-on also sets CANVAS on the large elements that paint the page's
# background once it turned a light page dark (darkPages): they become glass.
ATTR_CANVAS = "data-browserglass-canvas"
# ... and BAR on a navigation bar along an edge of the window (a header, a
# bottom bar, a sidebar; see _CONTENT_LAYERS): the DMS surface at
# NAV_BAR_OPACITY, no blur; "top before" or "top after" on a bar at the top:
# a fading blur on that pseudo-element instead.
ATTR_BAR = "data-browserglass-bar"
# ... and INK, "dark" or "light", on text left without contrast once the
# background behind it went (see _CONTENT_LAYERS): a readable colour.
ATTR_INK = "data-browserglass-ink"
# ... and TILE on a picture made for a white page on a background now dark
# (see _CONTENT_LAYERS): shown on a white tile, or, "invert", flat grey ink
# inverted to light ink.
ATTR_TILE = "data-browserglass-tile"
# ... and UNINVERT on an inline SVG logo Dark Reader inverts though its
# shapes already paint light (see _CONTENT_LAYERS): no filter.
ATTR_UNINVERT = "data-browserglass-uninvert"
# ... and FILLED, "before", "after" or both, on a fixed or sticky element
# whose empty pseudo-element paints the page's background: glass too.
ATTR_FILLED = "data-browserglass-filled"
# ... and GLYPH, "self", "before", "after" or several, on an empty element
# whose parts draw a glyph with a background (a menu button's bars) left
# without contrast (see _CONTENT_LAYERS): painted in the text colour.
ATTR_GLYPH = "data-browserglass-glyph"
# ... and BLOCK, "veil", "glass" or "solid" (and "before", "after"), on a
# block Dark Reader turned into an opaque near-black panel (a white card;
# see _CONTENT_LAYERS), or on a row of link cards a site paints itself on
# a see-through page (its own dark theme or its light one): a light veil,
# see-through inside one, or kept over a picture, its empty pseudo-elements
# in its colour cleared.
ATTR_BLOCK = "data-browserglass-block"
# ... and RULE on a thin rule in a neutral colour (a separator) Dark Reader
# left without contrast (see _CONTENT_LAYERS): a light neutral.
ATTR_RULE = "data-browserglass-rule"
# ... and BRAND, "self", "before" or "after", on a small button in a
# saturated colour, just before Dark Reader dulls it (see _CONTENT_LAYERS),
# with its fill and its label's colour in BRAND_FILL and BRAND_INK, inline:
# both painted back; "clear" alone on one Dark Reader filled though it
# painted none, "text" alone on a text over a picture (its
# colour in BRAND_INK, painted back).
ATTR_BRAND = "data-browserglass-brand"
# ... and UNDER on a layer laid behind a bar's content that holds hidden
# text (skip links): hidden until the focus enters it, not cleared.
ATTR_UNDER = "data-browserglass-under"
# ... and SEAM on a layer, or a see-through parent of one, whose border
# is drawn in the layer's colour (a feed's rows 16px apart in the page's
# white): the border see-through, as the layer is.
ATTR_SEAM = "data-browserglass-seam"
# ... and TUCK on a bar tucked under a higher bar (a row of sections slid
# up under its masthead): the part covered clipped away, by the px cut
# from its top and its bottom in TUCK_SIDES, inline.
ATTR_TUCK = "data-browserglass-tuck"
TUCK_SIDES = ("--browserglass-tuck-top", "--browserglass-tuck-bottom")
# ... and SHEER on what the site paints across a bar at the top (ATTR_BAR
# "top"), which would cut its fade with a hard edge: "fill" (a blur or a
# see-through fill of an element in it), "line" (a line or a shadow along the
# bar's bottom), "before" or "after" (a blur on that pseudo-element).
ATTR_SHEER = "data-browserglass-sheer"
# ... and OWN on a surface the generic style cleared though its text was
# drawn for it (a dark section holding light text on a light page): the
# generic style skips it (_Nest keep), the site's own colour stays.
ATTR_OWN = "data-browserglass-own"
# ... and FADE on an element painting a linear gradient of the page's
# colour (a scrim under a sticky header, the top of a hero), with the same
# gradient, that colour see-through, in FADE_IMAGE, inline: painted instead.
ATTR_FADE = "data-browserglass-fade"
FADE_IMAGE = "--browserglass-fade"
# ... and FADE_PSEUDO, "before", "after" or both, on an element whose empty
# pseudo-element fades text out into the page's colour (a list's foot): the
# gradient, that colour see-through, in FADE_IMAGE + "-before" / "-after".
ATTR_FADE_PSEUDO = "data-browserglass-fade-pseudo"
BRAND_FILL = "--browserglass-brand-fill"
BRAND_INK = "--browserglass-brand-ink"
# A grey text lifted to 4.5:1 on the glass (ATTR_INK "soft") in this colour, inline.
SOFT_INK = "--browserglass-soft-ink"
# A faded text whose ink cannot read 4.5:1 at its opacity: its own opacity
# raised to UNFADE_OPACITY, inline.
ATTR_UNFADE = "data-browserglass-unfade"
UNFADE_OPACITY = "--browserglass-unfade"
# The selection drawn in the browser's default colours (a light blue under
# white text, 2.9:1): this fill, under white text (4.9:1). A page's own
# ::selection wins (the style is the user's, not !important).
SELECTION_FILL = "rgb(28, 113, 216)"
# A field whose placeholder reads under 4.5:1 on it: the placeholder in
# HOLDER_INK, inline.
ATTR_HOLDER = "data-browserglass-holder"
HOLDER_INK = "--browserglass-holder-ink"
# A focused element whose focus ring reads under 3:1 around it: the ring
# in RING_INK, inline.
ATTR_RING = "data-browserglass-ring"
RING_INK = "--browserglass-ring-ink"

# ---- v0 markers (byte-exact copies of what v0 wrote; do not "fix") ---------
# Non-ASCII characters are written as escapes so this file stays pure ASCII
# and survives being fed to `python3 -I -c STDIN_BOOTSTRAP` under any locale.
# Encoded as UTF-8 they are byte-identical to the strings in v0
# browser-glass-sync / browser-glass-sites (checked by tests/py/test_contract.py).

# v0 cache of the my-internet styles (relative to $XDG_CACHE_HOME); removed
# by uninstall. Files inside: styles.json, css-mapping.json, .fetched
V0_CACHE_REL = "dms/browserGlass"
# The bytecode of the native host (host_wrapper_text) and of the daemon's
# commands (components/logic.js PYCACHE_REL), beside the v0 cache, which
# sync deletes
PYC_CACHE_REL = "dms/browserGlass-pyc"

# userChrome.css / userContent.css: v0 prepended this exact line at the top.
V0_IMPORT_CHROME = '@import "dms-glass-chrome.css";'
V0_IMPORT_CONTENT = '@import "dms-glass-content.css";'

# niri config.kdl: v0 appended "\n" + this line + "\n" at the end.
V0_NIRI_INCLUDE = 'include optional=true "dms-browser-glass.kdl"'

# user.js: v0 managed block (whole lines, compared with ==).
V0_USERJS_BEGIN = "// >>> dms-browser-glass (g\u00e9n\u00e9r\u00e9, ne pas \u00e9diter)"
V0_USERJS_END = "// <<< dms-browser-glass"
# The block v0 appended at the end of user.js (after stripping an older one).
# transparent: "true" | "false" ; scheme: "0" (dark) | "1" (light).
V0_USERJS_BLOCK_TEMPLATE = (
    V0_USERJS_BEGIN + "\n"
    'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);\n'
    'user_pref("browser.tabs.allow_transparent_browser", {transparent});\n'
    'user_pref("layout.css.prefers-color-scheme.content-override", {scheme});\n'
    + V0_USERJS_END + "\n"
)

# First line of the generated v0 CSS files. {opacity} is the raw text of the
# opacity value read from windowrules.kdl (e.g. "0.85").
V0_CSS_HEADER_GLASS = "/* G\u00e9n\u00e9r\u00e9 par browser-glass-sync \u2014 opacit\u00e9 DMS {opacity} */"
V0_CSS_HEADER_PAGES_OFF = (
    "/* G\u00e9n\u00e9r\u00e9 par browser-glass-sync \u2014 transparence des pages "
    "d\u00e9sactiv\u00e9e */"
)
V0_CSS_HEADER_GLASS_OFF = (
    "/* G\u00e9n\u00e9r\u00e9 par browser-glass-sync \u2014 verre d\u00e9sactiv\u00e9 "
    "(blur DMS off ou opacit\u00e9 1) */"
)
# Second line of the v0 content CSS when pages were transparent.
V0_CONTENT_CSS_NOTE = (
    "/* Fond des pages transparent (la teinte DMS est derri\u00e8re) ; images, "
    "vid\u00e9os et texte restent opaques. */"
)
# Comments written by v0 browser-glass-sites build (appended to the content CSS).
V0_SITES_HEADER = (
    "/* Styles par site : sameerasw/my-internet (MIT) \u2014 g\u00e9n\u00e9r\u00e9, "
    "ne pas \u00e9diter */"
)
V0_SITES_GENERIC_COMMENT = "/* Autres sites : style g\u00e9n\u00e9rique (example.com.css) */"
V0_SITES_MAPPING_COMMENT_TEMPLATE = "/* {src} (mapping) */"

# Whole content of the v0 niri file ($XDG_CONFIG_HOME/niri/dms-browser-glass.kdl).
V0_NIRI_KDL = (
    "// G\u00e9n\u00e9r\u00e9 par le plugin DMS browserGlass \u2014 ne pas \u00e9diter.\n"
    "// Les navigateurs Firefox-like dessinent leur propre transparence (fonds en verre,\n"
    "// vid\u00e9os et texte opaques) : niri ne doit pas att\u00e9nuer toute la fen\u00eatre.\n"
    "window-rule {\n"
    '    match app-id=r#"^(firefox|firefox-esr|librewolf|zen|zen-browser|zen-beta|floorp|'
    "waterfox|org\\.mozilla\\.firefox|io\\.gitlab\\.librewolf-community|"
    'app\\.zen_browser\\.zen)$"#\n'
    "    opacity 1.0\n"
    "}\n"
)

# v0 plugin settings keys (pluginData) that v1 migrates.
V0_SETTING_PAGES = "pagesTransparent"   # bool, kept as is (master switch)
V0_SETTING_EXCLUDED = "excludedSites"   # [{"domain": "example.org"}], kept as is

# v0 profile roots, in v0 order. base "config" = $XDG_CONFIG_HOME, "home" = $HOME.
V0_ROOTS = (
    ("config", "mozilla/firefox"),
    ("home", ".mozilla/firefox"),
    ("config", "librewolf/librewolf"),
    ("home", ".librewolf"),
    ("config", "zen"),
    ("home", ".zen"),
    ("home", ".floorp"),
    ("home", ".waterfox"),
    ("home", ".var/app/org.mozilla.firefox/.mozilla/firefox"),
    ("home", ".var/app/org.mozilla.firefox/config/mozilla/firefox"),
    ("home", ".var/app/io.gitlab.librewolf-community/.librewolf"),
    ("home", ".var/app/app.zen_browser.zen/.zen"),
)

# ---- v1 markers (new, ASCII, distinct from every v0 marker) ----------------
V1_USERJS_BEGIN = "// >>> browserGlass v1 managed block (generated, do not edit)"
V1_USERJS_END = "// <<< browserGlass v1"
V1_CSS_HEADER = "/* browserGlass v1: generated file, do not edit */"
V1_NIRI_HEADER = "// browserGlass v1: generated by the DMS plugin browserGlass, do not edit."
# Import and include lines are deliberately identical to v0: they name only
# our own file, are already ASCII, and keeping them lets a v1 sync on a v0
# install leave userChrome.css, userContent.css and config.kdl untouched.
V1_IMPORT_CHROME = V0_IMPORT_CHROME
V1_IMPORT_CONTENT = V0_IMPORT_CONTENT
V1_NIRI_INCLUDE = V0_NIRI_INCLUDE

# All markers recognised by uninstall (v0 and v1).
USERJS_BLOCK_MARKERS = (
    (V0_USERJS_BEGIN, V0_USERJS_END),
    (V1_USERJS_BEGIN, V1_USERJS_END),
)
NIRI_INCLUDE_LINES = (V1_NIRI_INCLUDE,)

# ---- Prefs -------------------------------------------------------------------
PREF_STYLESHEETS = "toolkit.legacyUserProfileCustomizations.stylesheets"
PREF_TRANSPARENT = "browser.tabs.allow_transparent_browser"
PREF_COLOR_SCHEME = "layout.css.prefers-color-scheme.content-override"
# Companion add-on prefs (liveControl): load an unsigned add-on, and load the
# ones placed in the profile folder without a prompt (bit 1 = profile scope).
PREF_SIGNATURES = "xpinstall.signatures.required"
PREF_AUTODISABLE = "extensions.autoDisableScopes"
PREF_STARTUP_SCAN = "extensions.startupScanScopes"
# Set to false only in the profiles the user listed (rfpOffProfiles, the
# checklist's Fix) while it is on there: see resist_fingerprinting.
RFP_PREF = "privacy.resistFingerprinting"
# Prefs whose original prefs.js value is recorded in the state on first
# contact and restored on uninstall (instead of deleting the line).
PREFS = (PREF_STYLESHEETS, PREF_TRANSPARENT, PREF_COLOR_SCHEME,
         PREF_SIGNATURES, PREF_AUTODISABLE, PREF_STARTUP_SCAN, RFP_PREF)
# The companion prefs (written only while the add-on is deposited in the profile).
COMPANION_PREFS = (PREF_SIGNATURES, PREF_AUTODISABLE, PREF_STARTUP_SCAN)
# Prefs whose prefs.js value is the user's even when it equals ours (never
# written before we own them), and that the block keeps at their original
# while their restore waits for the browser to close (companion_guard).
GUARDED_PREFS = COMPANION_PREFS + (RFP_PREF,)
# Browser defaults of the two scope prefs (prefs.js has no line at the default).
AUTODISABLE_DEFAULT = 15
STARTUP_SCAN_DEFAULT = 0
SCOPE_PROFILE = 1  # the profile scope bit of both scope prefs
# Values v0 could have written (JS literal text). Without a v1 state, uninstall
# only removes prefs.js lines carrying one of these values. v0 never wrote
# the companion prefs nor privacy.resistFingerprinting.
V0_PREF_VALUES = {
    PREF_STYLESHEETS: ("true",),
    PREF_TRANSPARENT: ("true", "false"),
    PREF_COLOR_SCHEME: ("0", "1"),
    PREF_SIGNATURES: (),
    PREF_AUTODISABLE: (),
    PREF_STARTUP_SCAN: (),
    RFP_PREF: (),
}
# layout.css.prefers-color-scheme.content-override values.
COLOR_SCHEME_DARK = 0
COLOR_SCHEME_LIGHT = 1
COLOR_SCHEME_BROWSER = 2  # "automatic": follow the browser's light/dark theme

# ---- Browser families, profile roots and niri app-ids ----------------------
FAMILIES = ("firefox", "librewolf", "zen", "floorp", "waterfox")
VARIANTS = ("native", "flatpak", "snap")

# base: "home" ($HOME) or "config" ($XDG_CONFIG_HOME, default $HOME/.config;
# Firefox >= 147 and v0 both honour XDG_CONFIG_HOME). rel is relative to base.
# Convention for the XDG layouts: every app gets its legacy dot-dir AND
# an XDG directory. Where the native XDG layout is known (mozilla/firefox,
# librewolf/librewolf, zen) the Flatpak sandbox gets the same path under
# config/; elsewhere, and in addition for LibreWolf, the plain
# config/<family> is listed. The XDG layouts of Floorp, Waterfox and Snap
# could not be verified offline; a root that does not exist costs nothing,
# and a root reached twice (symlink) is walked once.
Root = collections.namedtuple("Root", "base rel family variant")
ROOTS = (
    # native
    Root("config", "mozilla/firefox", "firefox", "native"),
    Root("home", ".mozilla/firefox", "firefox", "native"),
    Root("config", "librewolf/librewolf", "librewolf", "native"),
    Root("home", ".librewolf", "librewolf", "native"),
    Root("home", ".zen", "zen", "native"),
    Root("config", "zen", "zen", "native"),
    Root("home", ".floorp", "floorp", "native"),
    Root("config", "floorp", "floorp", "native"),
    Root("home", ".waterfox", "waterfox", "native"),
    Root("config", "waterfox", "waterfox", "native"),
    # snap (the snap's HOME is snap/firefox/common)
    Root("home", "snap/firefox/common/.mozilla/firefox", "firefox", "snap"),
    Root("home", "snap/firefox/common/.config/mozilla/firefox", "firefox", "snap"),
    # flatpak: legacy dot-dir layout, then the sandbox XDG layout config/<...>
    Root("home", ".var/app/org.mozilla.firefox/.mozilla/firefox", "firefox", "flatpak"),
    Root("home", ".var/app/org.mozilla.firefox/config/mozilla/firefox", "firefox", "flatpak"),
    Root("home", ".var/app/io.gitlab.librewolf-community/.librewolf", "librewolf", "flatpak"),
    Root("home", ".var/app/io.gitlab.librewolf-community/config/librewolf/librewolf",
         "librewolf", "flatpak"),
    Root("home", ".var/app/io.gitlab.librewolf-community/config/librewolf",
         "librewolf", "flatpak"),
    Root("home", ".var/app/app.zen_browser.zen/.zen", "zen", "flatpak"),
    Root("home", ".var/app/app.zen_browser.zen/config/zen", "zen", "flatpak"),
    Root("home", ".var/app/one.ablaze.floorp/.floorp", "floorp", "flatpak"),
    Root("home", ".var/app/one.ablaze.floorp/config/floorp", "floorp", "flatpak"),
    Root("home", ".var/app/net.waterfox.waterfox/.waterfox", "waterfox", "flatpak"),
    Root("home", ".var/app/net.waterfox.waterfox/config/waterfox", "waterfox", "flatpak"),
)

# niri app-ids matched by the generated rule (exact match, anchored regex).
# Snap "firefox_firefox" is NOT included: it could not be verified (no snap
# on the dev machine); add it only once confirmed.
APP_IDS = (
    "firefox",
    "firefox-esr",
    "librewolf",
    "zen",
    "zen-browser",
    "zen-beta",
    "floorp",
    "waterfox",
    "org.mozilla.firefox",
    "io.gitlab.librewolf-community",
    "app.zen_browser.zen",
    "one.ablaze.floorp",
    "net.waterfox.waterfox",
)

# /proc/PID/comm values accepted by the `lock` symlink fallback: exact
# names, compared case-insensitively on the kernel's 15-char comm (no prefix
# match: "zenity" or "floorplan" must not pass for a browser).
BROWSER_COMMS = (
    "firefox", "firefox-bin", "firefox-esr",
    "librewolf", "librewolf-bin",
    "zen", "zen-bin",
    "floorp", "floorp-bin",
    "waterfox", "waterfox-bin",
    "GeckoMain",
)
COMM_MAX = 15  # TASK_COMM_LEN - 1

# ---- Settings (--settings JSON) --------------------------------------------
SITE_THEMES = ("follow", "dark", "light", "none")
# Defaults for every --settings key; mirrored by tests/fixtures/contract/
# settings-default.json and schema.json (checked by test_contract.py).
# opacity is the override value in [0, 1] (the QML slider stores a percentage;
# components/logic.js converts it).
SETTINGS_DEFAULTS = collections.OrderedDict([
    ("blur", True),
    ("isLight", False),
    ("glassEnabled", True),
    ("opacityOverride", False),
    ("opacity", 0.85),
    ("siteTheme", "follow"),
    ("pagesTransparent", True),
    ("genericStyle", True),
    ("excluded", []),
    ("disabledStyles", []),
    ("newTabGlass", True),
    ("readerOpaque", True),
    ("privateGlass", True),
    ("liveControl", True),
    ("darkPages", True),
    ("rfpOffProfiles", []),
])
# The largest `sync --settings-file` the script reads (bytes)
SETTINGS_FILE_MAX = 4 * 1024 * 1024
# The file in $XDG_RUNTIME_DIR the daemon passes to `sync --settings-file`
# (logic.js SETTINGS_FILE_NAME); uninstall removes one a sync never read
SYNC_SETTINGS_NAME = "browserGlass-sync-settings.json"

# Why glass is inactive (status / sync "reason"); "active" when it is on.
REASONS = ("active", "blur_disabled", "opaque", "toggled_off", "forced_off")

