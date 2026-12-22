// A saturated button keeps its colours: Dark Reader darkens every fill,
// a brand colour too (a yellow turns olive, its petrol label light grey:
// 2.8:1; a violet goes dull). Just before Dark Reader runs (the page's
// colours still its own), a control (BRANDS) at most BRAND_W by BRAND_H
// px, with a label (BRAND_TEXT characters at most), whose opaque fill
// (SOLID; its own, or that of a ::before or ::after covering FACE of it,
// no background image) reads against its label (BRAND_READ) and has
// BRAND_CHROMA of chroma at least, or BRAND_PASTEL under a darker label
// (a pastel teal, which Dark Reader turns olive-black), or a light plain
// one on a band of BRAND_CHROMA (bandColor), gets BRAND naming
// that part, and both colours inline (BRAND_FILL, BRAND_INK; Dark Reader
// leaves the inline style of a marked element alone: DR_FIXES): the glass
// styles paint them back, the label's on the whole control. A dark plain
// fill (luminance under BRAND_DARK) under a lighter label is kept too
// (its own colours, not Dark Reader's). At most BRAND_ELEMENTS are looked
// at. A button drawn once the page is darkened is not seen (Dark Reader
// has its colours by then); the marks go with the darkening.
// A control at most BRAND_W by BRAND_H px painting no fill of its own
// (see-through, no background image) is remembered with its classes and
// states (clears): one that Dark Reader then fills opaque (CLEAR), those
// the same (controlState) and neither hovered nor focused, gets BRAND
// "clear" (markClears, on each pass of the ink): see-through again. Dark
// Reader fills a background-color: var(--x) whose --x the page never sets
// (a text button of a design system) with its own background colour, a
// solid pill.
const BRAND_FILL = "--browserglass-brand-fill";
const BRAND_INK = "--browserglass-brand-ink";
const BRANDS = "button, a[href], [role=button], input[type=submit], input[type=button]";
const BRAND_W = 480;
const BRAND_H = 96;
const BRAND_TEXT = 60;
const BRAND_CHROMA = 0.4;
const BRAND_PASTEL = 0.25;
const BRAND_DARK = 0.05;
const BRAND_LIGHT = 0.5;
const BRAND_READ = 3;
const BRAND_ELEMENTS = 1000;
const UNFILLED = "clear";
const CODE = "code";
const DR_FIXES = {ignoreInlineStyle: ["[" + BRAND + "]", "[" + BRAND + "~=" + CODE + "] *"]};
let clears = new Map();

function markBrands() {
  clears = new Map();
  const controls = document.body ? document.body.querySelectorAll(BRANDS) : [];
  for (let i = 0; i < controls.length && i < BRAND_ELEMENTS; i++) {
    const el = controls[i];
    const r = el.getBoundingClientRect();
    if (!(r.width > 0 && r.height > 0) || r.width > BRAND_W || r.height > BRAND_H)
      continue;
    const style = getComputedStyle(el);
    if (alpha(style.backgroundColor) === 0 && style.backgroundImage === "none")
      clears.set(el, controlState(el));
    const ink = labelColor(el);
    if (!ink)
      continue;
    const band = bandColor(el);
    for (const part of [...PSEUDOS, "self"]) {
      const fill = brandFill(el, r, part);
      const kind = fill && brandKind(fill, ink, band);
      if (kind) {
        el.setAttribute(BRAND, part);
        setStyle(el, BRAND_FILL, fill);
        setStyle(el, BRAND_INK, ink);
        break;
      }
    }
  }
}

// Whether a fill and its label are kept: true for a saturated or a pastel
// fill, a light plain one, BRAND_LIGHT at least, on a band of BRAND_CHROMA
// (a white "Sign up" on an indigo call to action, which Dark Reader turns
// into a dark button), or a dark plain one under a lighter label; null
// otherwise.
function brandKind(fill, ink, band) {
  const y = luminance(fill), fg = luminance(ink);
  if (y === null || fg === null || contrast(y, fg) < BRAND_READ)
    return null;
  const c = chroma(fill);
  if (c >= BRAND_CHROMA || c >= BRAND_PASTEL && fg < y || y >= BRAND_LIGHT && band && chroma(band) >= BRAND_CHROMA)
    return true;
  return y < BRAND_DARK && fg > y || null;
}

// The opaque plain colour a control sits on (that of its first ancestor
// painting one), null over a picture or a gradient, or on the page itself.
function bandColor(el) {
  for (let p = up(el); p && p !== document.body && p !== document.documentElement; p = up(p)) {
    const style = getComputedStyle(p);
    if (style.backgroundImage !== "none")
      return null;
    if (alpha(style.backgroundColor) >= SOLID)
      return style.backgroundColor;
  }
  return null;
}

// The controls painting no fill of their own before Dark Reader ran that
// it fills opaque, near the window: see-through again (BRAND "clear"),
// any block mark taken off (a veil of its own would stay).
function markClears(near) {
  if (!darkened)
    return;
  for (const [el, state] of clears) {
    if (!el.isConnected || el.hasAttribute(BRAND) || !near(el) || controlState(el) !== state
        || el.matches(":hover, :focus-within") || alpha(getComputedStyle(el).backgroundColor) < CLEAR)
      continue;
    el.setAttribute(BRAND, UNFILLED);
    el.removeAttribute(BLOCK);
  }
}

// The fields typed in, whose own text is inked as text is (markInk); a
// select's text is shownSelects'.
const TYPED = "input:not([type=hidden], [type=checkbox], [type=radio], [type=range], [type=color],"
  + " [type=file], [type=image], [type=submit], [type=button], [type=reset]), textarea";

// What a page restyles a control by: its classes and its ARIA states (a
// tab selected, a toggle pressed).
const CONTROL_STATES = ["class", "aria-selected", "aria-pressed", "aria-current", "aria-expanded", "aria-checked"];

function controlState(el) {
  return CONTROL_STATES.map((a) => el.getAttribute(a)).join("\n");
}

// The colour of a control's label (that of its first text), null when it
// has none or a long one (a card, not a button).
function labelColor(el) {
  if (el.localName === "input") {
    const text = el.value.trim();
    return text && text.length <= BRAND_TEXT ? getComputedStyle(el).color : null;
  }
  const text = el.textContent.trim();
  if (!text || text.length > BRAND_TEXT)
    return null;
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode())
    if (node.data.trim() && node.parentElement)
      return getComputedStyle(node.parentElement).color;
  return null;
}

// The opaque fill a part of `el` ("self", "before", "after") paints over
// it, null if none. A pseudo-element's size is the area its background
// paints (clipArea): an inline one, a badge beside a white button's black
// label, reads its width as "auto", whose NaN no size test rejected, and
// paints behind its own line of text only, never the whole control.
function brandFill(el, r, part) {
  const style = getComputedStyle(el, part === "self" ? null : "::" + part);
  if (part !== "self" && (style.content === "none" || style.display === "none"
      || clipArea(style) < FACE * r.width * r.height))
    return null;
  const fill = style.backgroundColor;
  return style.backgroundImage === "none" && alpha(fill) >= SOLID ? fill : null;
}

// The chroma (0-1) of a computed colour, in sRGB (channels), 0 if unknown.
function chroma(color) {
  const c = channels(color);
  return c ? (Math.max(...c) - Math.min(...c)) / 255 : 0;
}

// Text drawn over a picture of the page's own (a dark headline on a light
// photo, a background image or a gradient) keeps the colour the page gave
// it: Dark Reader lightens the text and leaves a large light photo as it
// is (1.07:1). Just before Dark Reader runs, a text shown (shownText, the
// whole page) whose first ancestor up to the body painting anything paints
// a picture, that ancestor no page layer and at most PICTURE_H windows
// tall (not a page-wide texture), or a picture laid under it up to
// PICTURE_DEPTH parents up (pictureIn: Stripe's bento cards, a dark heading
// over a white artwork beside it), or beside an absolute layer holding it
// at any depth, as behind() reads it (layerOverPicture: frame.work's promo
// cards, their headings, copy and "Learn more" buttons up to six parents
// deep in a layer over the card's light photo), gets BRAND "text" and its
// colour inline
// (BRAND_INK): the glass styles paint it back. The picture's background
// image and filter are remembered (pictured): once Dark Reader changes
// them (a large light picture hidden, a small one inverted), the mark goes
// (unpicture, on each pass of the ink) and the text is inked as any. The
// marks go with the darkening.
const PICTURED = "text";
const PICTURE_H = 1.5;
let pictured = new Map();

function markPictured() {
  pictured = new Map();
  const shown = (el) => el.getBoundingClientRect().width > 0;
  const boxes = new Map();
  for (const el of document.body ? shownText(shown) : []) {
    const owner = pictureOwner(el, boxes);
    if (!owner || el.hasAttribute(BRAND))
      continue;
    // read before the mark: with it and no ink yet, _BRAND_RULE's unset var
    // hands the text its parent's colour (Nike's white headlines, frozen black)
    const ink = getComputedStyle(el).color;
    el.setAttribute(BRAND, PICTURED);
    setStyle(el, BRAND_INK, ink);
    pictured.set(el, [owner, pictureLook(owner)]);
  }
}

// The ancestor painting a picture a text sits on, or the picture laid
// under it, null if it sits on a plain colour first.
function pictureOwner(el, boxes) {
  const start = clipped(getComputedStyle(el)) ? up(el) : el;
  for (let p = start, i = 0; p && p !== document.body && p !== document.documentElement; p = up(p), i++) {
    const style = getComputedStyle(p);
    const owner = picture(style) ? p : (i <= PICTURE_DEPTH ? pictureIn(p, start, boxes) : null)
      || (style.position === "absolute" && p.parentElement ? pictureIn(p.parentElement, start, boxes) : null);
    if (owner)
      return owner.hasAttribute(CANVAS) || owner.getBoundingClientRect().height > PICTURE_H * window.innerHeight
        ? null : owner;
    if (alpha(style.backgroundColor) >= OWN_BG)
      return null;
  }
  return null;
}

// A picture in `box` beside `el` whose box takes in that of `el`, null if
// none: an <img>, <picture>, <video> or <canvas> (CARD_MEDIA; not an
// <svg>, whose colours Dark Reader changes) laid under the text, found by
// its box, not by a hit test, which skips one with pointer-events: none
// (Stripe's bento cards: the heading's layer and the artwork under it).
// `boxes` keeps the pictures' boxes of each `box` for one pass.
function pictureIn(box, el, boxes = new Map()) {
  const r = el.getBoundingClientRect();
  if (!boxes.has(box))
    boxes.set(box, [...box.querySelectorAll(CARD_MEDIA)].map((p) => [p, p.getBoundingClientRect()]));
  const hit = boxes.get(box).find(([p, b]) => b.left <= r.left && b.right >= r.right && b.top <= r.top
    && b.bottom >= r.bottom && !holds(p, el) && !holds(el, p));
  return hit ? hit[0] : null;
}

function pictureLook(el) {
  const style = getComputedStyle(el);
  return style.backgroundImage + "\n" + style.filter;
}

function unpicture() {
  for (const [el, [owner, look]] of pictured) {
    if (el.isConnected && owner.isConnected && pictureLook(owner) === look)
      continue;
    pictured.delete(el);
    if (el.getAttribute(BRAND) !== PICTURED)
      continue;
    el.removeAttribute(BRAND);
    el.style.removeProperty(BRAND_INK);
    if (el.getAttribute("style") === "")
      el.removeAttribute("style");
  }
}

// A QR code drawn with elements (a grid of divs, a table's cells, an
// inline <svg> of rects or of paths) keeps the colours the page gave it:
// Dark Reader darkens its white cells and leaves the black ones black (a
// grid of divs turned near-black on black, 1.1:1, unreadable), and turns
// an <svg> one light on dark (a "Scan to pay" page). Just before Dark
// Reader runs, a square box (within QR_SQUARE) at least QR_SIDE px wide,
// with no text, whose cells (the backgrounds of its elements, the fills
// and strokes of an <svg>'s shapes, a path counting one per subpath)
// paint near-black (BRAND_DARK) or near-white (WHITE_Y) only, QR_CELLS
// dark ones at least, gets BRAND "self code": its fill (its own, else that
// of the band it sits on, else white: a code drawn on the page itself)
// and its colour inline (BRAND_FILL, BRAND_INK), and Dark Reader leaves
// the inline colours of the box and all inside it alone (DR_FIXES). A
// code drawn as a picture (<img>, <canvas>) is a picture (markTiles).
// shortcut: a code drawn once the page is darkened, or coloured from a
// style sheet, is not kept; read the page's own colours then if a site
// needs it.
const CODES = "div, table, svg";
const CODE_SHAPES = "rect, path, circle, polygon, use";
const QR_SIDE = 64;
const QR_SQUARE = 0.25;
const QR_CELLS = 50;

function markCodes() {
  for (const el of document.body ? document.body.querySelectorAll(CODES) : []) {
    const r = el.getBoundingClientRect();
    if (r.width < QR_SIDE || Math.abs(r.width - r.height) > QR_SQUARE * r.width
        || el.parentElement.closest("[" + BRAND + "]") || el.localName !== "svg" && el.textContent.trim()
        || darkCells(el) < QR_CELLS)
      continue;
    // read before the mark, as in markPictured (the style is live)
    const {backgroundColor: fill, color} = getComputedStyle(el);
    el.setAttribute(BRAND, "self " + CODE);
    setStyle(el, BRAND_FILL, alpha(fill) >= SOLID ? fill : bandColor(el) || "rgb(255, 255, 255)");
    setStyle(el, BRAND_INK, color);
  }
}

// The near-black cells of a box drawn in near-black and near-white only,
// 0 when it paints any other colour.
function darkCells(el) {
  const svg = el.localName === "svg";
  let dark = 0;
  for (const cell of [el, ...el.querySelectorAll(svg ? CODE_SHAPES : "*")]) {
    const style = getComputedStyle(cell);
    for (const paint of svg && cell !== el ? [style.fill, style.stroke] : [style.backgroundColor]) {
      if (paint === "none" || alpha(paint) === 0)
        continue;
      const y = luminance(paint);
      if (y === null || y > BRAND_DARK && y < WHITE_Y)
        return 0;
      if (y <= BRAND_DARK)
        dark += cell.localName === "path" ? (cell.getAttribute("d") || "").split(/[Mm]/).length - 1 : 1;
    }
  }
  return dark;
}

function unmarkBrands() {
  clears = new Map();
  pictured = new Map();
  for (const el of document.querySelectorAll("[" + BRAND + "]")) {
    el.removeAttribute(BRAND);
    el.style.removeProperty(BRAND_FILL);
    el.style.removeProperty(BRAND_INK);
    if (el.getAttribute("style") === "")
      el.removeAttribute("style");
  }
}

// Dark Reader gives every frame a dark colour scheme; a frame from another
// site is not darkened and its light page then gets an opaque backdrop (a
// white box, a consent dialog's grey veil over the whole page): frames
// keep the scheme they had while the page is darkened, on their own style
// (Dark Reader's rule, in a cascade layer, beats any style sheet of the
// page), looked at on each pass of the layers; taken off after. A frame
// added while the page is darkened gets it at once, before it is drawn
// (newFrames): the next pass may be seconds away for one added deep in
// the page (a sign-in prompt), whose white box shows until then.
const frames = document.getElementsByTagName("iframe");
let schemed = new Map();
let framesWatched = false;

const newFrames = new MutationObserver((records) => {
  carryMarks(records);
  for (const r of records)
    for (const el of r.addedNodes)
      if (el.localName === "iframe" || el.firstElementChild && el.querySelector("iframe"))
        return frameSchemes();
});

function frameSchemes() {
  if (!darkened) {
    for (const [el, [value, priority]] of schemed)
      value ? el.style.setProperty("color-scheme", value, priority) : el.style.removeProperty("color-scheme");
    schemed = new Map();
    newFrames.disconnect();
    framesWatched = false;
    return;
  }
  for (const el of schemed.keys())
    if (!el.isConnected)
      schemed.delete(el);
  if (!framesWatched) {
    framesWatched = true;
    newFrames.observe(document, {childList: true, subtree: true});
  }
  for (const el of frames)
    if (el.style.getPropertyPriority("color-scheme") !== "important" || !schemed.has(el)) {
      const value = el.style.getPropertyValue("color-scheme");
      if (!schemed.has(el))
        schemed.set(el, [value, el.style.getPropertyPriority("color-scheme")]);
      setStyle(el, "color-scheme", value || "normal", "important");
    }
}

