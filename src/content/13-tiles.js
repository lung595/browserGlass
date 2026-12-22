// Pictures made for a white page, on a background now dark, are shown on
// a white tile (TILE), as shops show product photos in a dark theme: a
// white background and a white margin TILE_PAD wide drawn by a shadow
// (the layout stays), round corners, no blending, no filter. Two kinds,
// checked as the text is, at most TILE_ELEMENTS pictures near the window
// (far ones not counted: Wikipedia's long lists, 2000 flags and more
// before the footer's badges):
// - a picture blended with multiply (or darken) into its background: a
//   site wipes out the white of a product photo or a logo that way, and on
//   a dark background the picture turns dark or black on black;
// - on a dark page (Dark Reader's, or one whose tone is dark: the glass
//   is), an <img> with see-through parts whose ink (its opaque pixels)
//   reads under INK_RATIO against the background for at least TILE_INK of
//   it: a black logo or line drawing. Its pixels are read on a small
//   canvas (sample), which only a picture of the page's origin (or a data:
//   URL) allows; one from another origin is read from a copy loaded
//   anonymously, which its server may allow (a CDN serving logos to any
//   site), else it stays as it is. Dark ink of one tone, the rest of one
//   tone too (oneTone, its unreadable and its readable part: a black word
//   mark, a navy pictogram, the black lines of an icon beside its red
//   accent; not shaded in L*, see shaded), is inverted instead ("invert": light ink, no tile, the hues
//   turned back, so a coloured part keeps its hue), its readable part
//   no larger than its dark ink (an accent: a mascot's black head round
//   its large pink face is a picture, inverted the face turns maroon);
//   shaded dark ink (a black product cut out of its photo), a picture in
//   many tones (an illustrated badge) or one mostly readable (the
//   mascot) keeps the tile, which keeps its shading (one from
//   another origin stays as it is: a shop's photos; but a logo, LOGO_SIDE
//   px tall at most, whose dark ink is flat grey, under MONO_CHROMA each,
//   gets the tile: a partner's dark grey word beside its coloured dots,
//   Agoda's and OpenTable's in booking.com's footer; for such a logo
//   LOGO_INK of dark ink is enough, its word smaller than its colours:
//   NVIDIA's black word beside its green eye in PyPI's sponsor wall);
//   one whose readable part is mostly near white (WHITE_Y), more of it
//   than of its dark ink, is left alone: drawn for a dark page, its white
//   would be lost on the tile (DuckDuckGo's shield-burst-dark.svg, a grey
//   shield half beside white strokes);
// - on a page Dark Reader darkens, an opaque <img> shot on white: its
//   outer ring of pixels near white (WHITE_Y) for at least TILE_FRAME of
//   it, as a shop's product photos are (a JPEG whose white is baked in),
//   "photo", from another origin too (read from the copy); an editorial
//   photo filling its frame, and a round picture (its own corners rounded
//   a quarter of its side at least: an avatar), are left alone, and so is
//   any opaque picture on a page dark by its own theme (it shows its
//   photos as it means to: Galaxus tiles its own).
// On a page Dark Reader did not darken, only a picture on the glass (no
// background of the site's own behind it up to the root, or a bar) and
// with no filter of its own is looked at: the site drew its own dark
// surfaces with their pictures. Not so on a page whose dark theme our
// marks turned on (native): that theme may darken a box under a picture
// drawn for the light page (Shop's black QR code on its "Scan the QR
// code" box, made dark by its .dark tokens), so its pictures are read
// as on a Dark Reader page. An icon (ICON_SIDE px at most both ways)
// is never tiled nor blended: inverted as above, else left as it is. An
// inline <svg> whose shapes paint dark colours of their own (not its text
// colour, see markIcons), in a control whose label got light INK, or a
// logo in a control on the glass or a bar (see drawn), is inverted the
// same way. A picture nearly as wide as the window (a
// full-bleed photo) is left alone, and so is one shown through a mask
// (mask-image: a logo wall paints each logo in its text colour, which Dark
// Reader lightens, through the logo as a mask, the picture's own pixels
// pushed out of its box). See-through shaded ink laid over a larger
// picture (a line drawing peeking over a product screenshot) is not tiled
// either: that picture is what is behind it, not the dark page, and a
// white tile would hide it.
const TILE_ELEMENTS = 500;
const ICON_SIDE = 32;
const TILE_WIDE = 0.9;
const TILE_INK = 0.4;
const LOGO_INK = 0.3;
const BACK_INK = 0.5;
const TILE_CLEAR = 0.1;
const TILE_FRAME = 0.8;
const WHITE_Y = 0.8;
const ROUND = 0.25;
const DARK_BG = 0.179;
const DARKENING = new Set(["multiply", "darken"]);
const MONO_CHROMA = 0.1;
const MONO_EDGE = 2;
const MONO_FLAT = 1.5;

function markTiles(near) {
  const pictures = [...everywhere("img, svg, canvas"), ...barIcons()].filter(near);
  for (let i = 0; i < pictures.length && i < TILE_ELEMENTS; i++) {
    const el = pictures[i];
    const kind = tile(el);
    if (kind === null)
      el.removeAttribute(TILE);
    else if (el.getAttribute(TILE) !== kind)
      el.setAttribute(TILE, kind);
    setSides(el);
  }
}

// The icons a bar with dark INK paints on an empty element at most
// ICON_SIDE px, as its background picture or as its background colour
// through a mask (SRF's chevrons: a white caret in a span), and the logos
// it paints as the background picture of an element with no text and no
// picture inside, LOGO_SIDE px tall at most (the Arch wiki's white "arch"
// beside its blue "linux", archlogo.svg on a div holding an empty link),
// tiled as its pictures are (lightInk: the filter comes before the mask),
// and the elements of that kind marked before (their mark taken off once
// they no longer are).
const URL_IMAGE = /^url\("?([^"]+)"?\)$/;

function barIcons() {
  const found = marked("[" + TILE + "]").filter((el) => !PICTURES.has(el.localName));
  for (const bar of marked("[" + BAR + "]")) {
    if (!bar.querySelector("[" + INK + "=\"dark\"]"))
      continue;
    for (const el of bar.querySelectorAll("*")) {
      if (PICTURES.has(el.localName) || el.textContent.trim() || found.includes(el))
        continue;
      const r = el.getBoundingClientRect();
      const style = getComputedStyle(el);
      const icon = !el.firstElementChild && r.width <= ICON_SIDE && r.height <= ICON_SIDE
        && (URL_IMAGE.test(style.backgroundImage) || URL_IMAGE.test(style.maskImage));
      const logo = r.height <= LOGO_SIDE && URL_IMAGE.test(style.backgroundImage)
        && !el.querySelector([...PICTURES].join());
      if (r.width && (icon || logo))
        found.push(el);
    }
  }
  return found;
}

// A photo shot on white ("photo") fitted inside a box of another shape
// (object-fit contain or scale-down: a shop's photos in square boxes)
// leaves the box's edges empty, the card's colour, where a site may lay a
// label: its tile is drawn around the photo as shown, not around its box,
// by the space left on each side, inline in TILE_SIDES (none for a photo
// filling its box). A multiplied picture's tile stays its box: the white
// card it was blended into.
const TILE_SIDES = ["top", "right", "bottom", "left"].map((side) => "--browserglass-tile-" + side);
const FITTED = new Set(["contain", "scale-down"]);

function setSides(el) {
  const kind = el.getAttribute(TILE);
  const sides = kind === "photo" ? fitted(el) : null;
  TILE_SIDES.forEach((name, i) => {
    const value = sides ? sides[i] + "px" : "";
    if (el.style.getPropertyValue(name) !== value)
      value ? setStyle(el, name, value) : el.style.removeProperty(name);
  });
}

// The space [top, right, bottom, left] around an <img> fitted in its box,
// in whole px, or null.
function fitted(el) {
  const style = getComputedStyle(el);
  const nw = el.naturalWidth, nh = el.naturalHeight;
  if (el.localName !== "img" || !nw || !nh || !FITTED.has(style.objectFit))
    return null;
  const w = el.clientWidth, h = el.clientHeight;
  let k = Math.min(w / nw, h / nh);
  if (style.objectFit === "scale-down")
    k = Math.min(k, 1);
  const dw = w - nw * k, dh = h - nh * k;
  if (dw < 1 && dh < 1)
    return null;
  // split on the spaces outside calc(): an offset from the right or bottom
  // edge computes to calc(100% - 10px)
  const [x, y] = style.objectPosition.split(/ (?![^(]*\))/).map((v, i) => placed(v, i ? dh : dw));
  return [y, dw - x, dh - y, x].map((v) => Math.max(0, Math.round(v)));
}

// An object-position value along a side with `room` px to spare: px, %,
// or a calc() of both, the sum of its terms.
function placed(value, room) {
  if (value.startsWith("calc("))
    return value.slice(5, -1).replace(/ - /g, " + -").split(" + ").reduce((sum, t) => sum + placed(t, room), 0);
  const n = parseFloat(value);
  if (isNaN(n))
    return room / 2;
  return value.endsWith("%") ? n / 100 * room : n;
}

// How a picture is tiled: "blend" (multiplied), "ink" (dark ink),
// "invert" (dark ink of one tone, an icon; light ink on a bar veiled
// light), "plain" (its filter gone, see lightInk), "back" (a dark backing,
// see backed), "refill" (its shapes in the light ink, see refilled),
// "photo" (shot on white) or null.
// A tile changes the picture's own background and blending: what is behind
// it is read from its parent, and a picture tiled for its blending stays
// so (its blending is the tile's now). Never taken off and set again in
// turn: a site's transition would read the tile's white halfway. Pixels
// are read before what is behind (most pictures are opaque photos).
function tile(el) {
  const r = el.getBoundingClientRect();
  const masked = getComputedStyle(el).maskImage !== "none";
  if (r.width >= TILE_WIDE * window.innerWidth || masked && PICTURES.has(el.localName))
    return null;
  const refill = darkened ? refilled(el) : null;
  if (refill !== null)
    return refill;
  if (inkedBar(el))
    return lightInk(el, true);
  const light = r.height <= LOGO_SIDE && onGlass(el.parentElement || document.documentElement) ? lightInk(el) : null;
  if (light === "back" || light !== null && grey(el))
    return light;
  if (masked)
    return null;
  const icon = r.width <= ICON_SIDE && r.height <= ICON_SIDE;
  const blended = !icon && (el.getAttribute(TILE) === "blend" || DARKENING.has(getComputedStyle(el).mixBlendMode));
  const s = blended ? null : drawn(el);
  const shot = darkened && !icon && s !== null && s.clear < TILE_CLEAR && s.white >= TILE_FRAME
    && !round(el, r);
  if (!blended && !shot && !(s && s.clear >= TILE_CLEAR))
    return null;
  const parent = el.parentElement || document.documentElement;
  const bg = behind(parent);
  if (bg === null || bg > DARK_BG || !blended && !darkened && !native && !onGlass(parent))
    return null;
  if (blended)
    return "blend";
  if (shot)
    return "photo";
  const dark = s.inks.filter((y) => contrast(y, bg) < INK_RATIO);
  const logo = r.height <= LOGO_SIDE && s.tints && !shaded(dark) && s.tints.slice(0, dark.length).every((c) => c < MONO_CHROMA);
  if (dark.length < (logo ? LOGO_INK : TILE_INK) * s.inks.length)
    return null;
  const rest = s.inks.slice(dark.length);
  if (oneTone(dark) && !shaded(dark) && oneTone(rest) && rest.length <= dark.length)
    return "invert";
  if (rest.filter((y) => y >= WHITE_Y).length > dark.length)
    return null;
  return icon || s.far && !logo || laidOver(el, r) ? null : "ink";
}

// Whether a larger picture (BACKDROPS) shares more than a pixel each way
// of a picture's box `r`: the picture it is laid over.
const BACKDROPS = "img, video, canvas";

function laidOver(el, r) {
  return everywhere(BACKDROPS).some((other) => {
    const o = other.getBoundingClientRect();
    return other !== el && o.width * o.height > r.width * r.height && crosses(r, o);
  });
}

// Light ink on a bar veiled light. A site's dark header (rtbf.be, Docker's
// docs) is a bar like any other: under a light theme its veil is light and
// its white labels get dark INK, but the white logos and icons drawn for
// it stayed white on the veil (a word mark painting fill="#fff", not its
// text colour; a black icon the site whitens with a filter of its own).
// In a bar holding a label with dark INK (inkedBar), a picture on a light
// background whose ink, as shown, reads under INK_RATIO against it for
// TILE_INK of it, of one tone and the rest of one tone (oneTone), follows
// the labels: "invert", the filter that turns dark ink light turns light
// ink dark (the hues turned back); one the site's own filter whitened gets
// "plain" instead when its ink reads without it (no filter: a black icon
// shows black), kept from pass to pass (its filter is gone then). A colour
// logo (most of its ink readable, or in many tones) and an opaque picture
// (a photo, an avatar) are left alone. Its ink: the paints of an inline
// <svg> not drawn in its text colour (markIcons inks those), the pixels
// of an <img> with see-through parts or of an icon's background picture
// (sample, barIcons), shown through the site's
// filter as far as its invert() and brightness() go (shownInk). A header
// in the flow (HEADS) the glass cleared is read the same way once its
// labels got dark INK (booking.com's blue header, cleared by its site
// style: its white word mark on the light glass). A picture straight on
// the glass or a veil (onGlass: no fill of the site's under it) is read
// the same way, whatever its labels: what decides is the tone the glass
// ends up with, not the wallpaper under it nor the scroll (GNOME's
// Discourse, its white logo in a header with no label of its own; a white
// svg drawn on a light page). Only a picture LOGO_SIDE px tall at most
// (a logo, an icon: no photo sampled for it) whose ink is grey (under
// MONO_CHROMA each): a yellow or a pale blue logo is a colour logo, left
// alone. Lost ink of many tones is inverted too when all of the ink is
// lost, in a bar with dark labels or grey (MDN's pale blue and white word
// mark, Le Monde's grey and white account icon): its hues turned back,
// nothing readable is lost. A colour logo whose lost part is light grey
// gets a dark backing instead (backed). An icon (ICON_SIDE px at most both
// ways) is lost under GLASS_RATIO, as a graphic needs 3:1. On a dark
// background only a picture the site's own filter darkened is looked at
// (frame.work's white word mark its invert(1) turns black, on a page Dark
// Reader darkens): "plain" when its ink reads without the filter.
const HEADS = "header, [role=banner]";
const DARK_INK = "[" + INK + "=\"dark\"]";
const LOGO_SIDE = 96;

function grey(el) {
  const raw = rawInk(el);
  return raw !== null && raw.tints.every((c) => c < MONO_CHROMA);
}

function inkedBar(el) {
  for (let p = up(el); p; p = up(p))
    if (p.hasAttribute(BAR) || p.matches(HEADS) && p.querySelector(DARK_INK))
      return !!p.querySelector(DARK_INK);
  return false;
}

function lightInk(el, bar = false) {
  const bg = behind(el.parentElement || document.documentElement);
  if (bg === null)
    return null;
  if (el.getAttribute(TILE) === "plain")
    return "plain";
  const filter = el.hasAttribute(TILE) ? "none" : getComputedStyle(el).filter;
  // on a dark background, only the site's own filter is looked at
  if (bg <= DARK_BG && filter === "none")
    return null;
  const raw = rawInk(el);
  if (!raw)
    return null;
  const r = el.getBoundingClientRect();
  const icon = r.width <= ICON_SIDE && r.height <= ICON_SIDE;
  const ratio = icon ? GLASS_RATIO : INK_RATIO;
  const lost = (y) => contrast(y, bg) < ratio;
  const shown = shownInk(raw.inks, filter);
  const light = shown.filter(lost);
  if (light.length < TILE_INK * shown.length)
    return null;
  if (filter === "none" && light.length === shown.length && (bar || raw.tints.every((c) => c < MONO_CHROMA)))
    return "invert";
  if (!oneTone(light) || !oneTone(shown.filter((y) => !lost(y))))
    return null;
  if (filter === "none")
    return oneHue(raw.tints) ? "invert" : icon ? null : backed(el, raw, lost);
  return raw.inks.filter(lost).length < TILE_INK * raw.inks.length ? "plain" : null;
}

// A colour logo whose light grey part is lost on the light veil
// (python.org's white word mark beside its blue and yellow snake, made
// for a dark header): BACK_INK of its ink at least, light grey (under
// MONO_CHROMA) and lost, gets "back", a dark backing; its colours stay.
// A picture, an <img> or a bar's background picture (the Arch wiki's
// logo, see barIcons), is read by its pixels, and a colour logo whose
// white is a smaller part (PyPI's) stays as it is. An inline svg is read by the
// boxes of its shapes (svgBacked). An icon (ICON_SIDE px at most both
// ways) is never backed: the backing's pad would dwarf it (GNOME's
// Discourse, a 10 px calendar emoji in a category badge, its pale grey
// body lost on the light glass, got a black plate touching the label).
function backed(el, raw, lost) {
  if (el.localName === "svg")
    return svgBacked(el, lost);
  if (getComputedStyle(el).maskImage !== "none")
    return null;
  const grey = raw.inks.filter((y, i) => lost(y) && raw.tints[i] < MONO_CHROMA);
  return grey.length >= BACK_INK * raw.inks.length ? "back" : null;
}

// An inline svg logo in two colours whose light grey shapes are lost
// (Ars Technica's white "TECHNICA" beside its orange disc): "back" when
// those shapes cover TILE_INK of the area of its painted shapes' boxes.
// A lost shape whose box lies within another painted shape's (a toggle's
// white knob on its blue pill, a white tick on a badge) sits on that
// shape, not on the glass: not counted lost.
function svgBacked(svg, lost) {
  const shapes = [];
  for (const shape of svg.querySelectorAll(SHAPES)) {
    if (shape.closest(UNPAINTED))
      continue;
    const style = getComputedStyle(shape);
    const paint = style.fill !== "none" && alpha(style.fill) >= CLEAR ? style.fill : style.stroke;
    const box = shape.getBoundingClientRect();
    if (paint !== "none" && alpha(paint) >= CLEAR && box.width * box.height > 0)
      shapes.push({paint, box});
  }
  const within = (a, b) => a !== b && a.box.left >= b.box.left && a.box.right <= b.box.right
    && a.box.top >= b.box.top && a.box.bottom <= b.box.bottom;
  let all = 0, grey = 0;
  for (const s of shapes) {
    const area = s.box.width * s.box.height;
    all += area;
    const y = luminance(s.paint);
    if (y !== null && lost(y) && chroma(s.paint) < MONO_CHROMA && !shapes.some((o) => within(s, o)))
      grey += area;
  }
  return all > 0 && grey >= TILE_INK * all ? "back" : null;
}

// Whether a picture is of one colour as well as its light ink of one
// tone: the chromas of all its pixels (its readable ink too), MONO_EDGE
// steps in from each end, under MONO_CHROMA apart. PyPI's logo, white and
// yellow on its blue, and The Verge's privacy toggle, a white knob on a
// saturated blue pill, are colour logos, left alone; a white word mark is
// inverted.
function oneHue(tints) {
  const c = [...tints].sort((a, b) => a - b);
  return c.length <= 2 * MONO_EDGE || c[c.length - 1 - MONO_EDGE] - c[MONO_EDGE] < MONO_CHROMA;
}

// Light ink Dark Reader turned dark. It reads the fill attribute of a
// shape larger than a small icon as a background colour and darkens it:
// a white word mark drawn for a brand header (booking.com's, its path
// fill="#fff") goes near-black on the dark glass. An inline <svg> on a
// dark background whose painted shapes all carry Dark Reader's fill
// (DR_FILL), their own fill attribute light (written) and of one tone,
// reading against that background while the fill Dark Reader shows
// (DR_FILL_VAR) does not, gets "invert": its ink light again. When Dark
// Reader shows some of those shapes readable and the others not (one tone
// written, whatever it is), as it does for a word mark of a small and a
// large path (Allbirds' fill="#212121": its dot lit, the rest kept dark on
// the pill it darkened), the svg gets "refill" instead: all its shapes
// in the light ink (_CONTENT_LAYERS), as inverting would turn the lit
// one dark. A shape without a fill attribute of its own paints that of
// the nearest element above it in the svg (fillOwner), when its fill is
// that element's: The Guardian's white word mark sets
// fill="var(--masthead-nav-link-text)" and Dark Reader's fill on the <svg>
// alone, its paths inheriting both, the var() read on that element. Dark
// ink written for a light header Dark Reader darkened is kept dark the
// same way (stripe.com's navy word mark, fill="#061b31", near-black on
// the dark bar): an svg in a link, LOGO_SIDE px tall at most (a logo, not
// a dark drawing), none of its shapes lit, gets "invert" whatever its own
// tone.
const DR_FILL = "data-darkreader-inline-fill";
const DR_FILL_VAR = "--darkreader-inline-fill";

function refilled(el) {
  if (el.localName !== "svg" || el.hasAttribute(DR_INVERT) || el.parentElement && el.parentElement.closest("svg"))
    return null;
  const bg = behind(el.parentElement || document.documentElement);
  if (bg === null || bg > DARK_BG)
    return null;
  const own = [];
  let lit = 0;
  for (const shape of el.querySelectorAll(SHAPES)) {
    if (shape.closest(UNPAINTED))
      continue;
    const style = getComputedStyle(shape);
    if (style.stroke !== "none" && alpha(style.stroke) >= CLEAR)
      return null;
    if (style.fill === "none" || alpha(style.fill) < CLEAR)
      continue;
    // Dark Reader's fill, not the one "refill" paints over it
    const owner = fillOwner(shape, el, style);
    const y = luminance(written(owner && owner.getAttribute("fill").replace(/^var\((--[\w-]+)\)$/,
      (_, name) => getComputedStyle(owner).getPropertyValue(name).trim())));
    const shown = luminance(written(style.getPropertyValue(DR_FILL_VAR).trim()));
    if (!owner || !owner.hasAttribute(DR_FILL) || y === null || shown === null)
      return null;
    own.push(y);
    if (contrast(shown, bg) >= INK_RATIO)
      lit++;
  }
  if (own.length === 0 || !oneTone(own.sort((a, b) => a - b)))
    return null;
  if (lit > 0)
    return lit < own.length ? "refill" : null;
  return own[0] >= bg && contrast(own[0], bg) >= INK_RATIO
    || el.closest("a[href]") && el.getBoundingClientRect().height <= LOGO_SIDE ? "invert" : null;
}

// The element in an svg `el` whose fill attribute a shape paints: the
// shape, or the nearest one above it with the same computed fill; null.
function fillOwner(shape, el, style) {
  const owner = shape.closest("[fill]");
  return owner && el.contains(owner) && (owner === shape || getComputedStyle(owner).fill === style.fill) ? owner : null;
}

// An opaque colour as a page writes it ("#fff", "white"), as rgb(), null
// for anything else.
function written(value) {
  palette = palette || document.createElement("canvas").getContext("2d");
  palette.fillStyle = "rgba(0, 0, 0, 0)";
  palette.fillStyle = value || "";
  const m = /^#(..)(..)(..)$/.exec(palette.fillStyle);
  return m ? "rgb(" + m.slice(1).map((h) => parseInt(h, 16)).join(", ") + ")" : null;
}

// The ink of a picture as drawn, before any filter: the sample of an
// <img> with see-through parts, or of the background picture of an
// element (barIcons, loaded apart: backImage), the colour of a masked one,
// the paints of a top inline <svg> not in its text colour, sorted:
// {inks, tints}, the luminances and the chromas beside them; null for
// anything else.
function rawInk(el) {
  const style = getComputedStyle(el);
  if (!PICTURES.has(el.localName) && style.maskImage !== "none") {
    const y = luminance(style.backgroundColor);
    return style.backgroundImage === "none" && y !== null && alpha(style.backgroundColor) >= CLEAR
      ? {inks: [y], tints: [chroma(style.backgroundColor)]} : null;
  }
  const url = el.localName === "img" ? null : style.backgroundImage.match(URL_IMAGE);
  if (el.localName === "img" || url) {
    const s = url ? sample(backImage(url[1]), el.getBoundingClientRect()) : sample(el);
    return s && s.clear >= TILE_CLEAR ? {inks: s.inks, tints: s.tints} : null;
  }
  if (el.localName !== "svg" || el.parentElement && el.parentElement.closest("svg") || inColor(el))
    return null;
  const paints = shapePaints(el).map((p) => [luminance(p), chroma(p)]).filter(([y]) => y !== null);
  if (!paints.length)
    return null;
  const steps = quantiles(paints.sort((a, b) => a[0] - b[0]));
  return {inks: steps.map(([y]) => y), tints: steps.map(([, c]) => c)};
}

// Luminances through a computed filter, sorted: its invert() and
// brightness() steps, in turn, on the sRGB values (the others, a sepia or
// a hue-rotate, hardly move a grey).
const FILTER_STEPS = /(invert|brightness)\(([\d.]+)(%?)\)/g;

function shownInk(ys, filter) {
  let values = ys.map(encoded);
  for (const [, step, n, percent] of filter.matchAll(FILTER_STEPS)) {
    const k = parseFloat(n) / (percent ? 100 : 1);
    values = values.map((v) => step === "invert" ? k * (1 - v) + (1 - k) * v : Math.min(1, k * v));
  }
  return values.map(linear).sort((a, b) => a - b);
}

// Whether a picture's own corners are rounded ROUND of its side at least
// (an avatar's circle).
function round(el, r) {
  const radius = getComputedStyle(el).borderTopLeftRadius;
  const side = Math.min(r.width, r.height);
  const px = radius.endsWith("%") ? parseFloat(radius) / 100 * side : parseFloat(radius);
  return px >= ROUND * side;
}

// Whether sorted luminances are of one tone: MONO_EDGE steps in from each
// end (pixels where two colours meet), under MONO_FLAT apart.
function oneTone(ys) {
  return ys.length <= 2 * MONO_EDGE || contrast(ys[ys.length - 1 - MONO_EDGE], ys[MONO_EDGE]) < MONO_FLAT;
}

// Whether sorted dark luminances are shaded: their lightness (CIE L*),
// MONO_EDGE steps in from each end, MONO_SHADE apart at least. Contrast
// hardly tells near-blacks apart (L* 3 and 27 read under 1.5:1), so a
// photo cut out in dark tones (a vinyl, a black box, an avatar's dark
// shirt) passed for one tone and was inverted; flat ink, its edges
// smoothed through its alpha, stays within an L* or so.
const MONO_SHADE = 4;

function shaded(ys) {
  const lightness = (y) => y > 216 / 24389 ? 116 * Math.cbrt(y) - 16 : y * 24389 / 27;
  return ys.length > 2 * MONO_EDGE && lightness(ys[ys.length - 1 - MONO_EDGE]) - lightness(ys[MONO_EDGE]) >= MONO_SHADE;
}

// The ink of a picture to tile: the sample of an <img>, the paints of an
// inline <svg> in a control whose label got light INK, or of a logo in a
// control, LOGO_SIDE px tall at most, straight on the glass or a bar
// (onGlass: MeteoSwiss's black federal word mark, its paths painting the
// default fill, in the header link Dark Reader darkened), as see-through
// all through, null for anything else or off a dark page. A picture with
// a filter of its own (not ours) is the site's to show.
function drawn(el) {
  if (tone !== "dark" || filtered(el))
    return null;
  if (el.localName === "img")
    return sample(el);
  if (el.localName !== "svg" || el.hasAttribute(DR_INVERT) || el.hasAttribute(INK)
      || el.parentElement && el.parentElement.closest("svg"))
    return null;
  const control = el.closest(CONTROLS);
  const logo = el.getBoundingClientRect().height <= LOGO_SIDE && onGlass(el.parentElement || document.documentElement);
  if (!control || !logo && !control.querySelector("[" + INK + "=\"light\"]") || inColor(el))
    return null;
  const ys = shapePaints(el).map(luminance).filter((y) => y !== null);
  return ys.length ? {clear: 1, inks: quantiles(ys.sort((a, b) => a - b)), far: true} : null;
}

// Whether the site filters a picture: a filter of its own (not ours), or
// one on an element up to FILTER_DEPTH above it (Wikipedia's night theme
// inverts its logo's container: inverted again, the word mark is black).
const FILTER_DEPTH = 8;

function filtered(el) {
  if (!el.hasAttribute(TILE) && getComputedStyle(el).filter !== "none")
    return true;
  let p = el.parentElement;
  for (let i = 0; p && i < FILTER_DEPTH; i++, p = p.parentElement)
    if (getComputedStyle(p).filter !== "none")
      return true;
  return false;
}

// Whether what is behind `el` is the glass's: no background of the site's
// own up to the root (a layer the glass cleared paints none), or a bar
// (the glass styles paint it).
function onGlass(el) {
  for (let p = el, kid = null; p && p !== document.documentElement; kid = p, p = p.parentElement) {
    if (tableCaption(kid))
      continue;
    if (p.hasAttribute(BAR))
      return true;
    const style = readStyle(p);
    if (face(p) !== undefined || picture(style) || alpha(style.backgroundColor) >= OWN_BG)
      return false;
  }
  return true;
}

