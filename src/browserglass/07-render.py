# ============================================================================
# render
# ============================================================================

# Pure functions: settings + inputs -> file contents. Nothing here reads or
# writes a file. When glass is inactive the generated stylesheets are kept
# but neutral (a header comment only), so the @import lines stay valid.

# The tint is written for both DMS modes and picked by the browser's own
# light/dark theme, so it always matches the toolbar text colour and follows
# a theme switch live (a stylesheet is only re-read on restart).
_CHROME_TINT = (
    "{selector} {{\n"
    "  background: rgba({dark}, {a}) !important;\n"
    "}}\n"
    "@media (prefers-color-scheme: light) {{\n"
    "  {selector} {{\n"
    "    background: rgba({light}, {a}) !important;\n"
    "  }}\n"
    "}}\n"
)
_CHROME_GLASS = (
    ":root, #main-window, #browser, #appcontent, #navigator-toolbox,\n"
    "#TabsToolbar, #nav-bar, #PersonalToolbar,\n"
    "#tabbrowser-tabbox, #tabbrowser-tabpanels,\n"
    ".browserContainer, .browserStack, browser {\n"
    "  background: transparent !important;\n"
    "  border: none !important;\n"
    "}\n"
    # Firefox tells the compositor which areas it paints opaque (wl_surface
    # opaque region), and niri skips the blur behind them. The address field
    # turns opaque when focused and its region lags when it goes back to
    # glass: niri then shows the glass over nothing, a black field that
    # flickers. Alpha under 1 keeps these boxes out of the opaque region.
    ".urlbar > .urlbar-background {\n"
    "  background-color: rgb(from var(--urlbar-background-color, Field) r g b / min(alpha, 0.98)) !important;\n"
    "}\n"
    ".urlbar:is([focused], [open]) > .urlbar-background, .urlbarView-background {\n"
    "  background-color: rgb(from var(--urlbar-background-color-focus, Field) r g b / min(alpha, 0.98)) !important;\n"
    "}\n"
    ".urlbarView-row[selected] {\n"
    "  background-color: rgb(from var(--urlbarview-background-color-selected, SelectedItem) r g b"
    " / min(alpha, 0.98)) !important;\n"
    "}\n"
    ".urlbarView-row:is([menu-trigger], [row-selectable]:not([selected]):hover) {\n"
    "  background-color: rgb(from var(--urlbarview-background-color-hover, transparent) r g b"
    " / min(alpha, 0.98)) !important;\n"
    "}\n"
    "#statuspanel-label {\n"
    "  background-color: rgb(from -moz-dialog r g b / 0.98) !important;\n"
    "}\n"
)
# The pages' scheme (-moz-content-prefers-color-scheme, chrome only: the
# colour-scheme override) other than the browser's (siteTheme dark or
# light under the other DMS mode, or the user's own override): the content
# area gets the tint of the pages' scheme, so their text reads on it, the
# toolbars and the sidebar keep the browser's (their text is the theme's).
# The body tint is moved off, not covered: a tint over it would mix both.
_CHROME_SPLIT = (
    "@media (prefers-color-scheme: {chrome}) and (-moz-content-prefers-color-scheme: {content}) {{\n"
    "  {root}body {{\n"
    "    background: transparent !important;\n"
    "  }}\n"
    "  {root}#navigator-toolbox, {root}#browser > :not(#tabbrowser-tabbox) {{\n"
    "    background: rgba({chrome_rgb}, {a}) !important;\n"
    "  }}\n"
    "  {root}#tabbrowser-tabbox {{\n"
    "    background: rgba({content_rgb}, {a}) !important;\n"
    "  }}\n"
    "}}\n"
)
# privateGlass=false: private windows get an opaque tint. "temporary" only:
# "permanent" is the always-private mode, which must stay like normal windows.
_CHROME_PRIVATE_SELECTOR = ':root[privatebrowsingmode="temporary"] body'
# Generic page rule: web pages get transparent html and body. Under a light
# browser theme every page does (the tint is light, like most pages). Under a
# dark one only pages that say they have a dark mode do: a light-only page
# (dark text, no dark mode) would be unreadable on the dark tint, so it keeps
# its own background. A page says so with <meta name="color-scheme"> naming
# "dark", or a dark-mode marker on <html> (_DARK_PAGE_MARKERS), or the
# common ones on <body> (_DARK_BODY_MARKER: Grafana's theme-dark class is
# on <body> only). The meta counts only without a light-mode marker on
# <html>: a page can name both schemes and still pick its light one
# (GitHub's home page, data-color-mode="light").
_LIGHT_PAGE_MARKERS = ('[data-color-mode="light" i]', '[data-theme~="light" i]', '.light')
_DARK_PAGE_MARKERS = (
    ':not(%s):has(> head > meta[name="color-scheme" i][content~="dark" i])' % ", ".join(_LIGHT_PAGE_MARKERS),
    '[data-theme~="dark" i]', '[data-theme-mode="dark" i]', '[data-color-mode="dark" i]',
    '[data-bs-theme="dark" i]', '[data-mode="dark" i]', '[dark]', '.dark', '.dark-mode',
    '.theme-dark',
    ':has(> body > #outerContainer #viewerContainer)',  # pdf.js: light-dark() colours
)
_DARK_BODY_MARKER = ':has(> body:is(.dark, .dark-mode, .theme-dark, [data-theme~="dark" i]))'
# :where(): no added specificity, so the opaque PDF rule still wins.
_DARK_PAGE_WHERE = ":where(%s)" % ", ".join(_DARK_PAGE_MARKERS + (_DARK_BODY_MARKER,))
_DARK_PAGE_ROOT = ":root" + _DARK_PAGE_WHERE
# With liveControl a page the companion add-on measured (ATTR_TONE) counts
# as one with a dark version: the tone tint (_CONTENT_TONE) makes it legible.
# Every page it runs on carries the tone, so the <body> marker adds nothing
# there (and would weigh on every gated rule).
_DARK_PAGE_TONE_WHERE = ":where(%s)" % ", ".join(_DARK_PAGE_MARKERS + ("[%s]" % ATTR_TONE,))
_DARK_PAGE_TONE_ROOT = ":root" + _DARK_PAGE_TONE_WHERE


def _content_generic(dark_root):
    """The rules of the generic page block (_content_block, regexp
    "https?://<exclusion lookahead>.*"), `dark_root` the root condition of
    a page made see-through under a dark theme."""
    return ("  @media not (prefers-color-scheme: dark) {\n"
            "    html, body { background: transparent !important; }\n"
            "  }\n"
            "  @media (prefers-color-scheme: dark) {\n"
            "    " + dark_root + ",\n"
            "    " + dark_root + " > body { background: transparent !important; }\n"
            "  }\n")


_CONTENT_GENERIC = _content_generic(_DARK_PAGE_ROOT)
_CONTENT_GENERIC_TONE = _content_generic(_DARK_PAGE_TONE_ROOT)  # liveControl
# Tone tint (liveControl, a block with the regexp "https?://.*", after the
# site styles): a page whose measured tone is not the theme's gets the
# glass of its own tone on <html>, the DMS surface of that mode at
# SITES_TONE_OPACITY, and the bar variable to match: a light page under a
# dark theme gets a light glass, a dark page under a light theme a dark one.
# "html:root[...]" (0,2,1) beats the "html" and ":root" backgrounds of the
# site styles (html { background: transparent !important }).
# "transition: none" snaps the tint in with the chrome's (their 0.5 s
# background fades flashed the page white on load and theme switch).
# A page that declares a dark version (_DARK_PAGE_MARKERS) never gets the
# light glass, whatever was measured: a single-page app (YouTube) may show
# little text when the add-on first measures it.
SITES_TONE_OPACITY = 0.88
_CONTENT_TONE = (
    "  @media (prefers-color-scheme: dark) {{\n"
    "    html:root[" + ATTR_TONE + "=\"light\"]:not(" + _DARK_PAGE_WHERE + ") {{\n"
    "      background: rgba({light}, {a}) !important;\n"
    "      transition: none !important;\n"
    "      --browserglass-bar: rgba({light}, {bar});\n"
    "    }}\n"
    "  }}\n"
    "  @media not (prefers-color-scheme: dark) {{\n"
    "    html:root[" + ATTR_TONE + "=\"dark\"] {{\n"
    "      background: rgba({dark}, {a}) !important;\n"
    "      transition: none !important;\n"
    "      --browserglass-bar: rgba({dark}, {bar});\n"
    "    }}\n"
    "  }}\n"
)
# Dark pages (darkPages, with liveControl; a block with the regexp
# "https?://.*", after the tone tint): under a dark theme, the root of a page
# without a dark version carries the two colours the companion add-on turns
# it dark with (its Dark Reader engine, extension/vendor/), the DMS dark
# surface and the light one for the text. The add-on reads them: a page
# without them (an excluded one, a light theme, a page with a dark version)
# is left as it is. The large elements that paint the page's background,
# which the add-on marks once the page is dark, become glass (_CONTENT_LAYERS).
# Until it is measured and darkened, such a page would show its own white:
# while the add-on holds it (ATTR_HOLD), its root and body are see-through
# and the root drawn at no opacity, so the window shows the glass alone and
# the page comes in once dark. filter, not opacity: the add-on's reads of
# what is shown (checkVisibility) and its hit tests see the page as it is,
# and on the root it moves no fixed element. The add-on takes HOLD off
# during its passes, which read the root's and the body's colours. An
# animation, not a plain rule: it ends by itself after HOLD_MS, so a page
# the add-on never lets go of still shows.
_CONTENT_DARKEN = (
    "  @media (prefers-color-scheme: dark) {{\n"
    "    html:root:not(" + _DARK_PAGE_WHERE + ") {{\n"
    "      --browserglass-darken-bg: {dark_hex};\n"
    "      --browserglass-darken-fg: {light_hex};\n"
    "    }}\n"
    "    html:root[" + ATTR_HOLD + "]:not(" + _DARK_PAGE_WHERE + ") {{\n"
    "      animation: browserglass-hold " + str(HOLD_MS) + "ms step-end !important;\n"
    "    }}\n"
    "    html:root[" + ATTR_HOLD + "]:not(" + _DARK_PAGE_WHERE + ") > body {{\n"
    "      animation: browserglass-hold-body " + str(HOLD_MS) + "ms step-end !important;\n"
    "    }}\n"
    "  }}\n"
    "  @keyframes browserglass-hold {{\n"
    "    from, to {{ background-color: transparent; background-image: none; filter: opacity(0); }}\n"
    "  }}\n"
    "  @keyframes browserglass-hold-body {{\n"
    "    from, to {{ background-color: transparent; background-image: none; }}\n"
    "  }}\n"
)
# Page layers (with liveControl, a block with the regexp "https?://.*"),
# which the companion add-on marks:
# - the page's own background (ATTR_CANVAS): with the root and the body
#   see-through, the lowest layer that paints an opaque background colour
#   over most of the window (a fixed full-window container, a wrapper), or
#   a plain one on the page's side down a column (a feed in the middle, an
#   app's surface beside its menu) or across the window (a menu row):
#   glass, and so is an empty ::before or ::after of a fixed or sticky
#   element in that colour (ATTR_FILLED names it: a strip under a sticky
#   header's rounded corners), and so is a row of a bar (ATTR_BAR) in the
#   bar's own colour or the page's: the veil shows through it. A layer
#   behind a bar's content that holds text (skip links a header covers)
#   is hidden instead (ATTR_UNDER), until the focus enters it. A section
#   across the window (or the column) in the page's colour laid on such a
#   layer is one too, and a linear gradient of that colour (ATTR_FADE: a
#   scrim under a sticky header, the top of a hero) is painted see-through
#   where it had that colour (FADE_IMAGE), as is one an empty ::before or
#   ::after draws over text (ATTR_FADE_PSEUDO: a list fading out at its
#   foot);
# - a navigation bar (ATTR_BAR): fixed or sticky along an edge of the
#   window (a header, a bottom bar, a sidebar), with a background of its
#   own, whatever its colours. Every site gets the same: the DMS surface at
#   NAV_BAR_OPACITY, nearly opaque and without blur (a blur under text
#   looked smudged), the dark one on a dark (or darkened) page, the light
#   one on a light page, by the theme otherwise. A bar at the top gets
#   a blur fading out below it instead (_TOP_RULE), without its own line and
#   shadow or what the site paints across it (ATTR_SHEER). It is on a
#   pseudo-element: a backdrop-filter on the bar itself would hold its fixed
#   children (a drawer's scrim) in its box. A
#   bar tucked under a higher one (ATTR_TUCK: a row of sections slid up
#   under its masthead, hidden there by the masthead's opaque fill) is
#   clipped to its part outside that bar (TUCK_SIDES), what hangs out of
#   its box kept, so it no longer shows through the higher bar's veil;
# - text without contrast on what is now behind it (ATTR_INK): the dark
#   surface ("dark") or the light one ("light"), its fill too (a gradient
#   clipped to the text is drawn under that fill), without its shadow (a
#   dark one drawn for white text on a band the glass cleared smudges the
#   dark ink: crates.io's hero title), or, for a grey secondary text
#   readable but under 4.5:1 on the glass, "soft": the grey reaching 4.5:1
#   the add-on sets in SOFT_INK, a faded one that no ink reads 4.5:1 at its
#   opacity less faded (ATTR_UNFADE: the opacity the add-on sets in
#   UNFADE_OPACITY); a placeholder under 4.5:1 on its field
#   (ATTR_HOLDER) and a focus ring under 3:1 around it (ATTR_RING) get the
#   colour the add-on shades for them, inline. The add-on reads the
#   colour of the glass from --browserglass-glass (the surface of the theme)
#   to measure it;
# - a picture made for a white page on a background now dark (ATTR_TILE: a
#   product photo whose white the site wipes out with multiply, one shot
#   on white or a black logo on a page Dark Reader darkens): on a white
#   tile, as shops show their photos in a dark theme: a white background,
#   a white margin TILE_PAD wide drawn by a shadow (the layout stays), its
#   outer corners rounded to TILE_RADIUS by a clip-path, no blending, no
#   filter (a photo shot on white fitted in a box of another shape: the
#   clip-path brought in to the photo as shown, by the space the add-on
#   sets on each side, inline in TILE_SIDES, so the box's empty edges stay
#   clear). The picture keeps square corners: rounded ones (the shadow's hole rounded
#   alike) would let the dark background through where the two smoothed
#   edges meet, a grey dot at each corner. Dark ink of one tone (a black
#   word mark, a navy pictogram, an icon's lines; ATTR_TILE "invert") is
#   inverted to light ink instead, TILE_INVERT of the way (a light grey
#   like Dark Reader's text), its hues turned back (a red accent stays
#   red), with no tile: the logo stays whole beside its coloured parts,
#   and with no background of its own (a site's white behind its
#   pictures, which Dark Reader darkens: the filter would turn it into a
#   light box round the light ink; the ink was read against its parent's).
#   On a bar veiled light whose labels got dark ink (a site's dark header
#   under a light theme), or a header in the flow the glass cleared whose
#   labels did, white ink of one tone (a logo painting #fff) is inverted
#   the same way, to dark ink; an icon the site whitened with a filter of
#   its own gets "plain": no filter, its own dark ink shows. There, ink all
#   lost (a pale blue and white word mark) is inverted too, a small icon
#   needing 3:1; a logo whose lost part is grey beside colour parts (a
#   white word mark by a blue and yellow snake) gets "back": the tile in
#   the dark of the theme, its colours untouched. On a dark background, a
#   white logo the site's own filter turns black gets "plain". A light logo
#   of one tone whose fill Dark Reader darkened against its dark page is
#   inverted back to light ink; one Dark Reader lit in part, one tone
#   written (a small path lit, a large one kept dark), gets "refill": all
#   the shapes it filled painted in the light ink;
# - an inline SVG logo Dark Reader inverts, its shapes painted light by a
#   style sheet Dark Reader lightened (ATTR_UNINVERT): no filter, so the
#   light ink is not turned dark again;
# - a glyph drawn with a background (ATTR_GLYPH: the bars of a menu button,
#   which Dark Reader darkens as a background) left without contrast: the
#   parts it names painted in the text colour;
# - a thin rule in a neutral colour Dark Reader left without contrast
#   (ATTR_RULE: a separator): white at RULE_OPACITY, a light neutral rule
#   that reads on any dark background, as dark themes draw fine separators;
# - a block Dark Reader turned into an opaque near-black panel (ATTR_BLOCK:
#   a white card, a panel, in a plain colour close to the page's): "veil",
#   the dark surface at BLOCK_VEIL_OPACITY, lighter than a bar, its border
#   kept, as dense content is slightly veiled on the glass; "glass", a
#   block inside a veiled one, see-through (veils do not stack: sibling
#   blocks overlapping give their veil to their parent); "solid",
#   a block laid over a picture (a caption card over its photo): no rule,
#   Dark Reader's opaque fill stays. "before" or "after" with it names an
#   empty pseudo-element painting the block's colour (a band along a
#   card's top): cleared, or it stays an opaque band on the veil. A row
#   of link cards a site paints itself in an opaque plain colour on a
#   see-through page Dark Reader leaves alone (SRF's teasers, the Docker
#   docs' link cards, in the site's own dark theme or its light one) gets
#   "veil" too: the veil is the surface of the page's tone (BLOCK_VAR, set
#   on the root as the bar's), the light one on a light page. Fields and
#   buttons on a see-through page keep the site's own fill, border and
#   shape: no veil, no ring;
# - a small button in a saturated colour (ATTR_BRAND, the part painting its
#   fill named): that fill and its label's colour as the page had them
#   before Dark Reader ran (a brand yellow it turns olive), the label's on
#   the whole button; "clear", a button that
#   painted no fill before Dark Reader filled it (a var() the page never
#   set): see-through, its colours Dark Reader's; "text" alone, a text on
#   a picture of the page's own: its colour as the page had it. Without the two ids: a
#   site style that gives such a button colours of its own (data/sites/)
#   wins, and so does ATTR_INK.
# A selection in the browser's default colours gets SELECTION_FILL under
# white text, not !important: a page's own ::selection wins.
# Scrollbars follow the page's tone (ATTR_TONE): a thumb of the light
# surface at SCROLL_THUMB_OPACITY on a dark page, of the dark one on a light
# page, over a see-through track. Firefox picks a scrollbar's look from the
# background under it, which the glass made see-through: a sidebar
# scrolling on a dark page got a white track. Not !important and set on
# the root only (inherited): a page's own scrollbar-color wins.
# The add-on also keeps a surface the generic style cleared though its text
# was drawn for it (ATTR_OWN: a dark section holding light text on a light
# page): no rule here, the generic style skips it (_GATE_KEEP).
# Two ids in :not() outweigh the selectors of the generic and site styles
# (user !important rules too, so specificity decides).
NAV_BAR_OPACITY = 0.95
# A bar at the top (a fixed or sticky header: ATTR_BAR "top", which also
# names its pseudo-element the add-on found free) gets no flat veil but a
# blur that fades out below it, the look of the Abyss theme's header in
# Jellyfin (html[data-theme="dark"] header.MuiAppBar-root::after, its
# values): the page blurred TOP_BLUR px under a tint of TOP_TINTS (at the
# top, at TOP_FADE % and at the end), whole down to TOP_FADE %, then masked
# out. The header there is 128px and the blur 160px (10rem): TOP_HEIGHT % of
# the bar. Black on a dark page as there; Abyss has no light version, so a
# light page gets the same in white, under its dark text. The blur is on
# the pseudo-element, not on the bar, which stays no containing block of
# its fixed parts (_CONTENT_LAYERS) nor the Backdrop Root of its menus; at
# z-index -1 in the bar's stacking context, it lies under all it holds.
TOP_BLUR = 15
TOP_TINTS = (0.55, 0.28, 0)
TOP_FADE = 55
TOP_HEIGHT = 125
TOP_TINT_VAR = "--browserglass-top-tint"
# Rows stacked at the top share one fade: the height of the row's slice, that
# of the whole fade, and where it starts above the row, inline (add-on).
TOP_HEIGHT_VAR, TOP_SIZE_VAR, TOP_OFFSET_VAR = (
    "--browserglass-top-height", "--browserglass-top-size", "--browserglass-top-offset")
SCROLL_THUMB_OPACITY = 0.4
BLOCK_VEIL_OPACITY = 0.35
RULE_OPACITY = 0.25
_BAR_SELECTOR = "[" + ATTR_BAR + "]:not(#browserglass-a):not(#browserglass-b)"
_TOP_SELECTOR = "[" + ATTR_BAR + "~=\"top\"]:not(#browserglass-a):not(#browserglass-b)"
_SHEER_SELECTOR = "[" + ATTR_SHEER + "~=\"%s\"]:not(#browserglass-a):not(#browserglass-b)"
_TUCK_SELECTOR = "[" + ATTR_TUCK + "]:not(#browserglass-a):not(#browserglass-b)"
# The bar's colour for the page's tone, set on the root: a custom property
# reaches the bars of shadow trees, where html:root[tone] cannot match.
NAV_BAR_VAR = "--browserglass-nav"
# The same for a block's veil (ATTR_BLOCK "veil").
BLOCK_VAR = "--browserglass-block"
_INK_SELECTOR = "[" + ATTR_INK + "=\"%s\"]:not(#browserglass-a):not(#browserglass-b)"
_TILE_SELECTOR = ("[" + ATTR_TILE + "]:not([" + ATTR_TILE + "=\"invert\"]):not([" + ATTR_TILE + "=\"plain\"])"
                  ":not([" + ATTR_TILE + "=\"back\"]):not([" + ATTR_TILE + "=\"refill\"]):not(#browserglass-a)"
                  ":not(#browserglass-b)")
_BACK_SELECTOR = "[" + ATTR_TILE + "=\"back\"]:not(#browserglass-a):not(#browserglass-b)"
_INVERT_SELECTOR = "[" + ATTR_TILE + "=\"invert\"]:not(#browserglass-a):not(#browserglass-b)"
_PLAIN_SELECTOR = "[" + ATTR_TILE + "=\"plain\"]:not(#browserglass-a):not(#browserglass-b)"
_REFILL_SELECTOR = "[" + ATTR_TILE + "=\"refill\"]:not(#browserglass-a):not(#browserglass-b) [data-darkreader-inline-fill]"
_RULE_SELECTOR = "[" + ATTR_RULE + "]:not(#browserglass-a):not(#browserglass-b)"
_BLOCK_SELECTOR = "[" + ATTR_BLOCK + "~=\"%s\"]:not(#browserglass-a):not(#browserglass-b)"
_UNINVERT_SELECTOR = "[" + ATTR_UNINVERT + "]:not(#browserglass-a):not(#browserglass-b)"
_BRAND_SELECTOR = "[" + ATTR_BRAND + "~=\"%s\"]"
_BRAND_PARTS = "%s" + _BRAND_SELECTOR % "self" + ", %s" + _BRAND_SELECTOR % "before" + "::before, %s" \
    + _BRAND_SELECTOR % "after" + "::after"
_BRAND_INKED = "[" + ATTR_BRAND + "]:not(" + _BRAND_SELECTOR % "clear" + ")"
_BRAND_RULE = (
    "  " + _BRAND_PARTS % ("", "", "") + " {{ background-color: var(" + BRAND_FILL + ") !important; }}\n"
    "  " + _BRAND_INKED + ", " + _BRAND_INKED + " * {{ color: var(" + BRAND_INK + ") !important; }}\n"
    "  " + _BRAND_SELECTOR % "clear" + " {{ background-color: transparent !important; }}\n"
)
_GLYPH_SELECTOR = ("[" + ATTR_GLYPH + "~=\"self\"]:not(#browserglass-a):not(#browserglass-b), "
                   "[" + ATTR_GLYPH + "~=\"before\"]:not(#browserglass-a):not(#browserglass-b)::before, "
                   "[" + ATTR_GLYPH + "~=\"after\"]:not(#browserglass-a):not(#browserglass-b)::after")
TILE_PAD = 6
TILE_SIDES = tuple("--browserglass-tile-" + side for side in ("top", "right", "bottom", "left"))
TILE_RADIUS = 8
TILE_INVERT = 0.9


def _tile_rule(selector, color):
    """A tile in `color` round the pictures `selector` matches."""
    return (
        "  " + selector + " {{\n"
        "    filter: none !important; mix-blend-mode: normal !important;\n"
        "    background-color: " + color + " !important;\n"
        "    border-radius: 0 !important;\n"
        "    box-shadow: 0 0 0 " + str(TILE_PAD) + "px " + color + " !important;\n"
        "    clip-path: inset(" + " ".join("calc(var(" + side + ", 0px) - " + str(TILE_PAD) + "px)" for side in TILE_SIDES)
        + " round " + str(TILE_RADIUS) + "px) !important;\n"
        "  }}\n"
    )


# a white tile on a dark page; a colour logo whose white part is lost on a
# light veil ("back") on a backing of the dark glass
_TILE_RULE = _tile_rule(_TILE_SELECTOR, "rgb(255, 255, 255)") + _tile_rule(_BACK_SELECTOR, "rgb({dark})")
_TOP_SLICE = "0 var(" + TOP_OFFSET_VAR + ", 0px) / 100% var(" + TOP_SIZE_VAR + ", 100%) no-repeat"
# "all: initial": nothing the site gave that pseudo-element is left. The
# bar's own edge (a line, a shadow) would cut the fade.
_TOP_RULE = (
    "  " + _TOP_SELECTOR + " {{\n"
    "    background: none !important;\n"
    "    border-bottom-color: transparent !important;\n"
    "    box-shadow: none !important;\n"
    "    isolation: isolate !important;\n"
    "  }}\n"
    "  " + ", ".join("[" + ATTR_BAR + "~=\"" + p + "\"]:not(#browserglass-a):not(#browserglass-b)::" + p
                     for p in ("before", "after")) + " {{\n"
    "    all: initial !important;\n"
    "    content: \"\" !important;\n"
    "    position: absolute !important;\n"
    "    inset: 0 0 auto 0 !important;\n"
    "    height: var(" + TOP_HEIGHT_VAR + ", " + str(TOP_HEIGHT) + "%) !important;\n"
    "    z-index: -1 !important;\n"
    "    pointer-events: none !important;\n"
    "    background: linear-gradient(to bottom, rgba(var(" + TOP_TINT_VAR + "), " + str(TOP_TINTS[0]) + ") 0%,"
    " rgba(var(" + TOP_TINT_VAR + "), " + str(TOP_TINTS[1]) + ") " + str(TOP_FADE) + "%,"
    " rgba(var(" + TOP_TINT_VAR + "), " + str(TOP_TINTS[2]) + ") 100%) " + _TOP_SLICE + " !important;\n"
    "    backdrop-filter: blur(" + str(TOP_BLUR) + "px) !important;\n"
    "    mask: linear-gradient(to bottom, black 0%, black " + str(TOP_FADE) + "%, transparent 100%) "
    + _TOP_SLICE + " !important;\n"
    "  }}\n"
    "  " + _SHEER_SELECTOR % "fill" + " {{ background: none !important; backdrop-filter: none !important; }}\n"
    "  " + _SHEER_SELECTOR % "line" + " {{ border-bottom-color: transparent !important; box-shadow: none !important; }}\n"
    "  " + _SHEER_SELECTOR % "before" + "::before, " + _SHEER_SELECTOR % "after" + "::after"
    " {{ background: none !important; backdrop-filter: none !important; }}\n"
    "  :root {{ " + TOP_TINT_VAR + ": 0, 0, 0; }}\n"
    "  @media not (prefers-color-scheme: dark) {{\n"
    "    :root {{ " + TOP_TINT_VAR + ": 255, 255, 255; }}\n"
    "  }}\n"
    "  html:root[" + ATTR_TONE + "=\"dark\"] {{ " + TOP_TINT_VAR + ": 0, 0, 0; }}\n"
    "  html:root[" + ATTR_TONE + "=\"light\"]:not(" + _DARK_PAGE_WHERE + ") {{ " + TOP_TINT_VAR + ": 255, 255, 255; }}\n"
)
_CONTENT_LAYERS = (
    "  :root {{ --browserglass-glass: rgb({dark}); }}\n"
    "  @media not (prefers-color-scheme: dark) {{\n"
    "    :root {{ --browserglass-glass: rgb({light}); }}\n"
    "  }}\n"
    + _BRAND_RULE +
    "  " + _INK_SELECTOR % "dark" + " {{ color: rgb({dark}) !important; -webkit-text-fill-color: currentcolor !important;"
    " text-shadow: none !important; }}\n"
    "  " + _INK_SELECTOR % "light" + " {{ color: rgb({light}) !important; -webkit-text-fill-color: currentcolor !important;"
    " text-shadow: none !important; }}\n"
    "  " + _INK_SELECTOR % "soft" + " {{ color: var(" + SOFT_INK + ") !important; -webkit-text-fill-color: currentcolor !important;"
    " text-shadow: none !important; }}\n"
    "  [" + ATTR_UNFADE + "]:not(#browserglass-a):not(#browserglass-b) {{ opacity: var(" + UNFADE_OPACITY
    + ") !important; }}\n"
    # the list of a drop-down field inked (the option it shows is drawn in
    # its colour): the system's colours, never the ink on the site's own
    # option fill (admin.ch's dark options under a white field)
    "  select[" + ATTR_INK + "] option, select[" + ATTR_INK + "] optgroup"
    " {{ color: CanvasText !important; background-color: Canvas !important; }}\n"
    # a focus ring Dark Reader darkened (a blue ring turned navy on the
    # dark glass): the light ink, while Dark Reader darkens the page
    "  html[data-darkreader-scheme=\"dark\"] :focus-visible {{ outline-color: rgb({light}) !important; }}\n"
    "  [" + ATTR_HOLDER + "]:not(#browserglass-a):not(#browserglass-b)::placeholder {{ color: var(" + HOLDER_INK
    + ") !important; opacity: 1 !important; }}\n"
    "  [" + ATTR_RING + "]:not(#browserglass-a):not(#browserglass-b):focus-visible {{ outline-color: var(" + RING_INK
    + ") !important; }}\n"
    "  [" + ATTR_CANVAS + "] {{ background-color: transparent !important; }}\n"
    "  [" + ATTR_UNDER + "]:not(:focus-within) {{ opacity: 0 !important; }}\n"
    "  [" + ATTR_SEAM + "] {{ border-color: transparent !important; }}\n"
    "  [" + ATTR_FADE + "] {{ background-image: var(" + FADE_IMAGE + ") !important; }}\n"
    + "".join("  [" + ATTR_FADE_PSEUDO + "~=\"" + p + "\"]::" + p + " {{ background-image: var(" + FADE_IMAGE + "-" + p
              + ") !important; }}\n" for p in ("before", "after")) +
    "  [" + ATTR_FILLED + "~=\"before\"]::before, [" + ATTR_FILLED + "~=\"after\"]::after"
    " {{ background-color: transparent !important; box-shadow: none !important; }}\n"
    + _TILE_RULE
    + "  " + _INVERT_SELECTOR + " {{ filter: invert(" + str(TILE_INVERT) + ") hue-rotate(180deg) !important;"
    " mix-blend-mode: normal !important; background-color: transparent !important; }}\n"
    + "  " + _UNINVERT_SELECTOR + " {{ filter: none !important; }}\n"
    + "  " + _PLAIN_SELECTOR + " {{ filter: none !important; }}\n"
    + "  " + _REFILL_SELECTOR + " {{ fill: rgb({light}) !important; }}\n"
    + "  " + _GLYPH_SELECTOR + " {{ background-color: currentcolor !important; }}\n"
    + "  " + _RULE_SELECTOR + " {{ background-color: rgba(255, 255, 255, " + str(RULE_OPACITY) + ") !important; }}\n"
    + "  " + _BLOCK_SELECTOR % "veil" + " {{ background-color: var(" + BLOCK_VAR + ") !important; }}\n"
    + "  " + _BLOCK_SELECTOR % "glass" + " {{ background-color: transparent !important; }}\n"
    + "  " + _BLOCK_SELECTOR % "before" + "::before, " + _BLOCK_SELECTOR % "after" + "::after"
    " {{ background-color: transparent !important; }}\n"
    # no backdrop-filter: it would make the bar the containing block of its
    # fixed parts (a drawer's scrim shrunk to the header)
    + "  " + _BAR_SELECTOR + " {{\n"
    "    background: var(" + NAV_BAR_VAR + ") !important;\n"
    "    backdrop-filter: none !important;\n"
    "  }}\n"
    # the site's own fill on the bar's ::before (at z-index -1 in the bar's
    # stacking context) would cover the veil
    + "  " + _BAR_SELECTOR + "::before {{ background: none !important; }}\n"
    + _TOP_RULE
    + "  " + _TUCK_SELECTOR + " {{ clip-path: inset(var(" + TUCK_SIDES[0] + ", -100vmax) -100vmax var("
    + TUCK_SIDES[1] + ", -100vmax) -100vmax) !important; }}\n"
    "  :root {{ " + NAV_BAR_VAR + ": rgba({dark}, {nav}); }}\n"
    "  @media not (prefers-color-scheme: dark) {{\n"
    "    :root {{ " + NAV_BAR_VAR + ": rgba({light}, {nav}); }}\n"
    "  }}\n"
    "  html:root[" + ATTR_TONE + "=\"dark\"] {{ " + NAV_BAR_VAR + ": rgba({dark}, {nav}); }}\n"
    # the light veils never on a page declaring its dark version: its glass
    # stays dark whatever was measured (_CONTENT_TONE), its bars with it
    "  html:root[" + ATTR_TONE + "=\"light\"]:not(" + _DARK_PAGE_WHERE + ") {{ " + NAV_BAR_VAR + ": rgba({light}, {nav}); }}\n"
    "  :root {{ " + BLOCK_VAR + ": rgba({dark}, " + str(BLOCK_VEIL_OPACITY) + "); }}\n"
    "  @media not (prefers-color-scheme: dark) {{\n"
    "    :root {{ " + BLOCK_VAR + ": rgba({light}, " + str(BLOCK_VEIL_OPACITY) + "); }}\n"
    "  }}\n"
    "  html:root[" + ATTR_TONE + "=\"dark\"] {{ " + BLOCK_VAR + ": rgba({dark}, " + str(BLOCK_VEIL_OPACITY) + "); }}\n"
    "  html:root[" + ATTR_TONE + "=\"light\"]:not(" + _DARK_PAGE_WHERE + ") {{ " + BLOCK_VAR + ": rgba({light}, "
    + str(BLOCK_VEIL_OPACITY) + "); }}\n"
    "  html:root[" + ATTR_TONE + "=\"dark\"] {{ scrollbar-color: rgba({light}, " + str(SCROLL_THUMB_OPACITY)
    + ") transparent; }}\n"
    "  html:root[" + ATTR_TONE + "=\"light\"] {{ scrollbar-color: rgba({dark}, " + str(SCROLL_THUMB_OPACITY)
    + ") transparent; }}\n"
    "  ::selection {{ background-color: " + SELECTION_FILL + "; color: rgb(255, 255, 255); }}\n"
)
# The tint's opacity (the chrome's, over the wallpaper), after
# _CONTENT_LAYERS: the add-on judges text against the glass over the worst
# wallpaper (the light tint over black, the dark one over white), not
# against the bare surface (--browserglass-glass).
TINT_VAR = "--browserglass-tint"
_CONTENT_TINT = "  :root {{ " + TINT_VAR + ": {a}; }}\n"
# --browserglass-bar: the DMS surface (the tint's colour) at SITES_BAR_OPACITY,
# for site parts that float over the page (data/sites/), with the light
# surface while the theme is light, like the chrome tint.
SITES_BAR_OPACITY = 0.8
# Rules of a block with the regexp "https?://.*" (_content_block).
# The bar's veil (NAV_BAR_VAR) too: site styles use it, live control or not
# (_CONTENT_LAYERS sets it again after the add-on's tone).
_CONTENT_BAR_VAR = (
    "  :root {{ --browserglass-bar: rgba({dark}, {a}); " + NAV_BAR_VAR + ": rgba({dark}, {nav}); }}\n"
    "  @media (prefers-color-scheme: light) {{\n"
    "    :root {{ --browserglass-bar: rgba({light}, {a}); " + NAV_BAR_VAR + ": rgba({light}, {nav}); }}\n"
    "  }}\n"
)
# readerOpaque=false: reader view in glass. --main-background is set on body.
_CONTENT_READER_GLASS = (
    "@-moz-document url-prefix(\"about:reader\") {\n"
    "  :root, body { background: transparent !important; }\n"
    "  body { --main-background: transparent !important; }\n"
    "}\n"
)
# newTabGlass=true. about:privatebrowsing paints on <html>, hence ":root, body".
_CONTENT_NEWTAB_GLASS = (
    "@-moz-document url(\"about:newtab\"), url(\"about:home\"), "
    "url(\"about:privatebrowsing\") {\n"
    "  :root { --newtab-background-color: transparent !important; }\n"
    "  :root, body { background: transparent !important; }\n"
    "}\n"
)
# readerOpaque=true: pdf.js back to its own background. A bare rule, last in
# the file (after the generic rule and the site styles).
_CONTENT_PDF_OPAQUE = (
    "body:has(> #outerContainer #viewerContainer) {\n"
    "  background-color: var(--body-bg-color) !important;\n"
    "}\n"
)
_NIRI_RULE = (
    "// Firefox-family browsers paint their own translucency (glass backgrounds,\n"
    "// opaque text, images and videos): niri must not dim the whole window.\n"
    "window-rule {{\n"
    "    match app-id=r#\"^({app_ids})$\"#\n"
    "    opacity 1.0\n"
    "}}\n"
)
_NIRI_NO_RULE = (
    "// No rule: glass is inactive, the browsers follow DMS's global window rule.\n"
)


def _clamp01(value, default=DEFAULT_OPACITY):
    """`value` clamped to [0, 1] and rounded to the 4 decimals the CSS is
    written with (format_number), so the glass state and the written tint
    always agree (0.99999 is 1: opaque)."""
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    if not math.isfinite(number):
        return default
    return round(min(1.0, max(0.0, number)), 4)


def effective_opacity(settings, dms_value, forced=None):
    """(opacity, source) of the glass: `forced` (sync --opacity) when given,
    else the settings override when opacityOverride is on, else DMS's global
    opacity `dms_value`, unless DMS windows are opaque (1, DMS's default):
    then the plugin's own opacity setting (85% unless changed), since there
    would be nothing to see through. source is "forced", "override", "dms"
    or "default"; the glass is off as "opaque" only through the first two."""
    if forced is not None:
        return _clamp01(forced), "forced"
    if settings["opacityOverride"]:
        return _clamp01(settings["opacity"]), "override"
    if _clamp01(dms_value) >= 1.0:
        return _clamp01(settings["opacity"]), "default"
    return _clamp01(dms_value), "dms"


def glass_state(settings, opacity, off=False):
    """(active, reason): reason is one of REASONS, "active" when active.
    Checked in this order: --off, the widget toggle, DMS blur, opacity 1."""
    if off:
        return False, "forced_off"
    if not settings["glassEnabled"]:
        return False, "toggled_off"
    if not settings["blur"]:
        return False, "blur_disabled"
    if _clamp01(opacity) >= 1.0:
        return False, "opaque"
    return True, "active"


def format_number(value):
    """Short decimal text of a number in [0, 1]: 0.85 -> "0.85", 1.0 -> "1"."""
    return ("%.4f" % value).rstrip("0").rstrip(".")


def surface_rgb(surface, mode="dark"):
    """(r, g, b) of a "#rrggbb" (or "#rgb", "#rrggbbaa": alpha ignored)
    surface; that of DEFAULT_SURFACES[mode] when unusable."""
    match = _HEX_COLOR.fullmatch(surface.strip()) if isinstance(surface, str) else None
    if not match:
        match = _HEX_COLOR.fullmatch(DEFAULT_SURFACES.get(mode, DEFAULT_SURFACE))
    digits = match.group(1) or "".join(c * 2 for c in match.group(2))
    return tuple(int(digits[i:i + 2], 16) for i in (0, 2, 4))


def css_rx_escape(domain):
    """`domain` (validated: [a-z0-9.-]) as regexp text inside a CSS string:
    a dot becomes \\\\. (CSS unescapes it to \\.). A hyphen is NOT escaped:
    Firefox compiles @-moz-document regexp() in Unicode mode, where "\\-" is
    a syntax error, and an invalid regexp() matches EVERY page (measured on
    Firefox 160; v0 used re.escape and had that bug)."""
    return domain.replace(".", "\\\\.")


def css_rx_alt(domains):
    """Alternation of escaped domains, longest first (then by name, so the
    output is deterministic)."""
    return "|".join(css_rx_escape(d) for d in sorted(set(domains), key=lambda d: (-len(d), d)))


# End of a host in the URL regexps (CSS string text): an optional final dot
# ("example.org." is the same site), then a port, a path or the end.
_HOST_END = "\\\\.?(?:[:/]|$)"


def _host_lookahead(domains, op):
    domains = [d for d in domains if d]
    if not domains:
        return ""
    return "(?%s(?:[^/]*\\\\.)?(?:%s)%s)" % (op, css_rx_alt(domains), _HOST_END)


def exclusion_lookahead(excluded):
    """Negative lookahead (CSS string text) refusing `excluded` domains and
    their subdomains right after "https?://"; "" when there are none."""
    return _host_lookahead(excluded, "!")


def inclusion_lookahead(domains):
    """Positive lookahead (CSS string text) accepting only `domains` and
    their subdomains right after "https?://" (the live section's blocks);
    "" when there are none."""
    return _host_lookahead(domains, "=")


