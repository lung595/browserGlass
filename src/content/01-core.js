// Browser Glass companion, in every web page. The glass styles skip a page
// whose <html> carries data-browserglass-off, and apply the styles of a
// domain excluded when the browser started (and since put back) only while
// <html> carries data-browserglass-live: this script sets both, together,
// as soon as the exclusion list is known and whenever it changes. It also
// sets data-browserglass-tone to the tone of the page ("light": dark text,
// "dark": light text), measured here and never sent anywhere: the glass
// styles then treat the page as one with a dark version, and tint a light
// page under a dark theme (and a dark one under a light theme). Under a
// dark theme, the glass styles give the root of a page without a dark
// version two colours (--browserglass-darken-*). When the helper says so
// (darken: true with the exclusion list, the darkPages setting; never the
// variables alone, which a page can set itself), a light page first gets
// the usual dark-theme marks on <html> (a "dark"
// class, data-theme="dark"...), kept if its own dark theme then shows,
// and is otherwise turned dark with those colours by Dark Reader (vendor/,
// loaded before this script), and the large elements that paint its background
// get data-browserglass-canvas, which makes them glass, as does the lowest
// layer that paints the background of any page whose root and body are
// see-through (an empty ::before or ::after of a fixed or sticky element
// painting that background gets data-browserglass-filled, naming it). A
// navigation bar fixed or stuck along an edge of the window
// (a header, a bottom bar, a sidebar) with a background of its own gets
// data-browserglass-bar: the same near-opaque surface, no blur, on every
// site, or, for a bar at the top ("top before" or "top after", naming the
// pseudo-element that draws it), a blur fading out below it, what the site
// paints across it going see-through (data-browserglass-sheer) (its rows
// in its own colour or the page's get data-browserglass-canvas too, a layer behind its content holding skip
// links data-browserglass-under, hidden, as is a backdrop drawn in a
// canvas stretched over the page: YouTube's ambient mode); so does a
// layer floating over the page (a menu, a drawer, a dialog, a cookie
// banner: markFloats): the DMS surface, nearly opaque, no blur. Text left
// without contrast once its background went (dark text on
// the dark glass) gets data-browserglass-ink, a readable colour without
// the site's text-shadow (an inline SVG icon drawn in its text colour and
// an icon-font glyph too), and a picture made for a white
// page on a background now dark (a product photo whose white a site wipes
// out with mix-blend-mode, one shot on white on a page Dark Reader
// darkens, a black logo on such a page or on a bar the glass cleared)
// gets data-browserglass-tile: a white tile,
// or light ink for dark ink of one tone and for an icon. On a bar veiled
// light whose labels got dark ink (a site's dark header under a light
// theme), or on a header in the flow the glass cleared, white ink of one
// tone (a logo painting #fff) gets dark ink the same way, and an icon the
// site whitens with a filter loses the filter. A light logo of one tone
// Dark Reader darkens on its dark page gets its light ink back (inverted).
// An inline SVG logo Dark Reader inverts though its shapes already paint
// light gets data-browserglass-uninvert: no filter. A glyph drawn with a
// background (the bars of a menu button) left without contrast gets
// data-browserglass-glyph, naming its parts: they are painted in the text
// colour. A thin rule in a neutral colour (a separator) Dark Reader left
// without contrast gets data-browserglass-rule: a light neutral.
// A block Dark Reader turns into an opaque near-black panel (a white
// card, a strip) gets data-browserglass-block: a light veil, or glass. So
// does a row of link cards a site paints itself on a see-through page
// (its own dark theme or its light one: SRF's teasers), in the tone's
// surface.
// A small button in a saturated colour gets data-browserglass-brand,
// before Dark Reader dulls it: it keeps its fill and its label's colour.
// A surface the generic style cleared though the text on it was drawn for
// it (a dark section holding white text on a light page) gets
// data-browserglass-own, which the generic style skips: its colour stays.
// A section across the window painted in the page's colour over a layer
// of its background is one more such layer (canvas), and a linear
// gradient in that colour (a scrim under a sticky header, the solid top
// of a hero) gets data-browserglass-fade: the same gradient, see-through
// where it painted that colour; an empty ::before or ::after fading text
// out into that colour (a list's foot, a bar's row of links) gets it
// through data-browserglass-fade-pseudo, naming it, and one painting that
// colour straight on the glass (the gutters down a section's sides)
// data-browserglass-filled.
// The text of open shadow trees is read as the page's.
// Before all that, theme.js (loaded before this script) sets the site's
// own stored theme to dark at document_start: this script runs it again
// once the list is known (a restore under a light theme, a late write),
// and gives the values back when the page stayed light (themeFailed).
// extension/content.js is built from src/content/ by tools/build.py, its
// parts joined as they are: edit them there.
"use strict";

const LIVE = "data-browserglass-live";
const OFF = "data-browserglass-off";
const TONE = "data-browserglass-tone";
const OWN = "data-browserglass-";
const CANVAS = "data-browserglass-canvas";
const BAR = "data-browserglass-bar";
const INK = "data-browserglass-ink";
const UNFADE = "data-browserglass-unfade";
const TILE = "data-browserglass-tile";
const UNINVERT = "data-browserglass-uninvert";
const FILLED = "data-browserglass-filled";
const GLYPH = "data-browserglass-glyph";
const BLOCK = "data-browserglass-block";
const RULE = "data-browserglass-rule";
const BRAND = "data-browserglass-brand";
const UNDER = "data-browserglass-under";
const SEAM = "data-browserglass-seam";
const TUCK = "data-browserglass-tuck";
const SHEER = "data-browserglass-sheer";
const KEPT = "data-browserglass-own";
const FADE = "data-browserglass-fade";
const FADE_IMAGE = "--browserglass-fade";
const FADE_PSEUDO = "data-browserglass-fade-pseudo";
const GLASS = "--browserglass-glass";
const TINT = "--browserglass-tint";
const NAV_COLOR = "--browserglass-nav";
const DARKEN_BG = "--browserglass-darken-bg";
const DARKEN_FG = "--browserglass-darken-fg";
// Under a dark theme a light page shows its own white until it is measured
// and darkened: the glass styles hide it while <html> carries HOLD
// (browserglass.py, _CONTENT_DARKEN), HOLD_MS at most (their animation
// ends then, and HOLD comes off), and unhold() shows it once decided.
// They clear the root's and the body's colours, which the passes read:
// HOLD is off while a pass runs (unheld), back before anything is drawn.
const HOLD = "data-browserglass-hold";
const HOLD_MS = 600;
let held = false;

function hostExcluded(host, domains) {
  return domains.some((d) => host === d || host.endsWith("." + d));
}

// null until the list is known: the document_start script the background
// registers for excluded domains may run before or after this one, and its
// OFF must not be undone in the meantime. LIVE waits too: set alone, it
// would turn on the live styles of a domain still excluded before OFF
// arrives (a flash of glass).
let off = null;
let fromMessage = false;
// Whether the helper darkens light pages (darken, sent and stored with the
// list): false until it says true, and anything but true is false.
let helperDark = false;
// null until measured (once the document is parsed).
let tone = null;
// true while Dark Reader darkens the page: sticky until the glass styles
// take the colours back (an excluded page, a light theme, a page that
// switched to its own dark version), whatever the tone it then shows.
let darkened = false;
// The page's own dark theme: tried once per dark theme (nativeTried), on
// while it shows (native: {classes, attrs}, what was added, to take back).
let nativeTried = false;
// A page darkened in a background tab: Dark Reader shows its fallback
// (everything dark) until the tab is shown, so the passes judging the
// layers wait for it (asleep: hiddenSkipped); a scheme flip while hidden
// waits too (pendingScheme). Both run once the tab is shown.
let hiddenSkipped = false, pendingScheme = false;
// This site's darkening verdict from an earlier visit ({native, at}), or
// null: darkened at once, its own dark theme not tried when it failed.
const VERDICT_MS = 7 * 24 * 3600 * 1000;
const VERDICT_RENEW_MS = 24 * 3600 * 1000;
let verdict = null, nativeSkipped = false;
let native = null;
// The marks of the page's own dark theme (ownDark) when Dark Reader
// started, or when it was last taken off for them.
let darkMarks = "";
// What theme.js gets here: the list, the helper's darken and the themes.
let themeCfg = null;
// A page whose own dark value theme.js set before its scripts ran is
// judged THEME_JUDGE_MS after its load event (an app may apply its theme
// late; a failure is remembered for the site), Dark Reader waiting.
const THEME_JUDGE_MS = 1400;
let loadedAt = 0;

// sRGB channel (0-1) to linear light.
function linear(c) {
  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
}

function rgbLuminance(r, g, b) {
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

// What `read` makes of a colour string, kept: a page paints a few dozen
// colours and a pass reads them thousands of times. COLORS_MAX at most (a
// colour animated by a script is new at each frame), then all are dropped.
const COLORS_MAX = 500;
const luminances = new Map(), alphas = new Map(), channelsRead = new Map();

function readOnce(values, color, read) {
  let value = values.get(color);
  if (value === undefined) {
    if (values.size >= COLORS_MAX)
      values.clear();
    values.set(color, value = read(color));
  }
  return value;
}

// The relative luminance (0-1) of a computed colour, null if unknown. The
// computed value keeps the page's colour space: rgb(), or oklch(),
// oklab(), lab(), lch() (from their lightness) and color() (wide-gamut
// channels taken as sRGB: close enough for a tone).
function luminance(color) {
  return readOnce(luminances, color, readLuminance);
}

function readLuminance(color) {
  const m = /^([a-z0-9-]+)\(([^)]*)\)/.exec(color);
  if (!m)
    return null;
  const args = m[2].trim().split(/[\s,/]+/);
  const space = m[1] === "color" ? args.shift() : m[1];
  const [a, b, c] = args.map((v) => parseFloat(v) || 0);  // "none" is 0
  switch (space) {
    case "rgb": case "rgba":
      return rgbLuminance(linear(a / 255), linear(b / 255), linear(c / 255));
    case "srgb": case "display-p3": case "a98-rgb": case "prophoto-rgb": case "rec2020":
      return rgbLuminance(linear(a), linear(b), linear(c));
    case "srgb-linear":
      return rgbLuminance(a, b, c);
    case "xyz": case "xyz-d50": case "xyz-d65":
      return b;
    case "oklab": case "oklch":
      return a ** 3;
    case "lab": case "lch":
      return a > 8 ? ((a + 16) / 116) ** 3 : a / 903.3;
  }
  return null;
}

// A text lighter than 0.179 in relative luminance (as far from white as
// from black in contrast) is on a dark page.
function isLight(color) {
  const y = luminance(color);
  return y === null ? null : y > 0.179;
}

// The sRGB value (0-1) of a linear one: the inverse of linear().
function encoded(y) {
  return y <= 0.0031308 ? y * 12.92 : 1.055 * y ** (1 / 2.4) - 0.055;
}

