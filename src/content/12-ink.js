// A label in the colour of the page layer under it (markInk), in the
// flow of that layer: a box laid over the page (a popup menu) is no label,
// nor one on a band of another colour between it and the layer (a white
// button on an indigo call to action).
const LABEL_H = 48;
const LAID_OVER = new Set(["absolute", "fixed", "sticky"]);

function label(el, style) {
  if (el.hasAttribute(CANVAS) || el.firstElementChild || NOT_FILLS.has(el.localName)
      || LAID_OVER.has(style.position) || alpha(style.backgroundColor) < SOLID || !pageColors.has(style.backgroundColor)
      || el.getBoundingClientRect().height > LABEL_H)
    return false;
  const band = bandColor(el);
  if (band && !pageColors.has(band))
    return false;
  const layer = el.parentElement && el.parentElement.closest("[" + CANVAS + "]");
  return !!layer && layer.getAttribute(CANVAS) !== FILL;
}

// The colour the page gives a text, read before INK changed it (inkFrom).
const inkFrom = new WeakMap();

function ownColor(el) {
  return el.hasAttribute(INK) && inkFrom.has(el) ? inkFrom.get(el) : getComputedStyle(el).color;
}

// A surface the generic style cleared though the text on it was drawn for
// it (a dark section holding white text on a light page, MeteoSuisse's
// forecast): before a text without contrast is inked, its see-through
// ancestors up to the first that paints (not the body) are tried with
// KEPT, which the generic style skips (ownFill). The first showing a
// background colour of its own keeps it, KEPT staying, if every colour of
// the text reads on it opaque; else the text is inked. Not on a darkened
// page: the colours there are Dark Reader's. Nor while the root's
// background fades (the glass tint easing in or out once the scheme
// switched): the text is read on a tint not there yet, and a white
// wrapper of dark text would stay kept as a solid slab. A surface the
// add-on marked (a page layer, a bar, a block) is the add-on's, but for a page layer
// off the tone's side shorter than the page (that dark section filling
// the window, the lowest layer met): a section of the site's own, kept
// the same way, no layer any more. A bar's veil is its one surface
// (chrome), under either tone: a section of the site's own in it (BBC's
// dark cookie section, Le Monde's dark nav in its header, a light nav in a
// dark-veiled header) is not kept, its text is inked on the veil
// (unkeepChrome); nor, under a light tone, is a wide fill on the
// light side (Aftership's near-white hero): the glass is that colour
// already, the text is inked for it.
const MARKS = [CANVAS, BAR, BLOCK, FILLED];

function kept(el, fgs) {
  if (darkened || fading(document.documentElement) || inBar(el))
    return false;
  const reads = (fill) => {
    const y = luminance(fill);
    return alpha(fill) >= SOLID && y !== null && fgs.every((fg) => contrast(fg, y) >= INK_RATIO);
  };
  for (let p = up(el); p && p !== document.body && p !== document.documentElement; p = up(p)) {
    if (ownLayer(p)) {
      if (!reads(layerColors.get(p)))
        return false;
      p.removeAttribute(CANVAS);
      pageColors.delete(layerColors.get(p));
      p.setAttribute(KEPT, "");
      reread();
      return true;
    }
    if (MARKS.some((m) => p.hasAttribute(m)))
      return false;
    const style = getComputedStyle(p);
    if (alpha(style.backgroundColor) >= CLEAR || picture(style) || face(p) !== undefined)
      return false;
    const fill = ownFill(p);
    if (fill === null)
      continue;
    if (!reads(fill) || (tone === "light" && toned(fill) && wide(p)))
      return false;
    p.setAttribute(KEPT, "");
    reread();
    return true;
  }
  return false;
}

function ownLayer(el) {
  const color = layerColors.get(el);
  return color !== undefined && el.getAttribute(CANVAS) === "" && !el.hasAttribute(FILLED) && !toned(color)
    && el.getBoundingClientRect().height < document.documentElement.scrollHeight - SECTION_EDGE;
}

// The surfaces kept are judged again once the tone changes (a page judged
// dark while it loaded: its yellow column kept for the navy text the dark
// glass hid, ch.ch) or the page is darkened (the colours are Dark
// Reader's then).
function unkeep() {
  for (const el of marked("[" + KEPT + "]"))
    el.removeAttribute(KEPT);
}

// The surfaces kept before their box became a bar (a
// cookie banner inserted late, its text met first) are not kept any more:
// the bar's veil is their surface (kept).
function unkeepChrome() {
  for (const el of marked("[" + KEPT + "]"))
    if (inBar(el))
      el.removeAttribute(KEPT);
}

// The background colour an element shows without the generic style, null
// when see-through or a picture (a photo behind white text is not kept),
// read once per element (owns) with KEPT set for the time of a style read
// (unstyled), its transitions held: once KEPT goes, the generic style's
// fade back to see-through is cancelled.
const FADED = /^(background|border|box-shadow)/;
let owns = new WeakMap();

function ownFill(el) {
  if (!owns.has(el))
    owns.set(el, unstyled(el));
  return owns.get(el);
}

function unstyled(el) {
  if (el.hasAttribute(KEPT))
    return fillOf(getComputedStyle(el));
  return readWith(el, () => el.setAttribute(KEPT, ""), () => el.removeAttribute(KEPT), fillOf);
}

// The background colour `el` paints with the mark `attr` off for the read.
function unmarked(el, attr) {
  const value = el.getAttribute(attr);
  return readWith(el, () => el.removeAttribute(attr), () => el.setAttribute(attr, value), (s) => s.backgroundColor);
}

// Reads `el`'s style with `change` made for the time of the read (`read`),
// its transitions held, then cancelled once `undo` puts it back.
function readWith(el, change, undo, read) {
  // the page's own transitions running already (a hover fade) go on
  const before = new Set(el.getAnimations());
  const style = el.getAttribute("style");
  el.style.setProperty("transition", "none", "important");
  change();
  const value = read(getComputedStyle(el));
  undo();
  style === null ? el.removeAttribute("style") : el.setAttribute("style", style);
  getComputedStyle(el).backgroundColor;
  for (const a of el.getAnimations())
    if (a instanceof CSSTransition && FADED.test(a.transitionProperty) && !before.has(a))
      a.cancel();
  return value;
}

// A bar marked or unmarked switches its tint in one frame:
// the page's own fade of its background (a transition) is cancelled, so
// the old tint never shows over the new veil, or the other way round.
function snap(el) {
  getComputedStyle(el).backgroundColor;
  for (const a of el.getAnimations())
    if (a instanceof CSSTransition && FADED.test(a.transitionProperty))
      a.cancel();
}

function fillOf(style) {
  return alpha(style.backgroundColor) < CLEAR || style.backgroundImage !== "none" ? null : style.backgroundColor;
}

// What a scroll alone cannot change is not judged again on its passes: a
// text in the flow judged in this generation (inkGen, raised by every
// change of the page, its colours, its layers or the add-on, dirty) keeps
// its marks; text in a bar or over what moves under it (behindMoved:
// beneath, a field, a picture) is judged on every pass; the end of a
// scroll (scrollend) judges all again. A text whose colour is easing (a transition of
// its colour or background) keeps its marks until the transition ends,
// and so does all the text while the root's own background eases (the
// glass tint after a scheme switch): judged halfway, its mark would blink.
let inkGen = 0, inkJudgedGen = -1, behindMoved = false, easeWait = false;
let judged = new WeakMap(), moving = new WeakSet();

function dirty() {
  inkGen++;
}

// once the transitions end, the text is judged again
function afterEasing(anims) {
  if (easeWait || !anims.length)
    return;
  easeWait = true;
  const done = () => {
    easeWait = false;
    dirty();
    ink();
  };
  Promise.all(anims.map((a) => a.finished)).then(done, done);
}

const EASED = /^(color|background-color|-webkit-text-fill-color)$/;

function markInk() {
  const root = document.documentElement;
  if (!root || !document.body)
    return;
  if (off !== false) {
    unmarkInk();
    return;
  }
  if (asleep()) {
    return;
  }
  if (darkened)
    unpicture();
  unkeepChrome();
  const h = window.innerHeight;
  const nearSeen = new WeakMap();
  const near = (el) => {
    let value = nearSeen.get(el);
    if (value === undefined) {
      const r = el.getBoundingClientRect();
      nearSeen.set(el, value = r.width > 0 && r.height > 0 && r.bottom > -h && r.top < 2 * h);
    }
    return value;
  };
  const full = inkGen !== inkJudgedGen;
  inkJudgedGen = inkGen;
  const easing = new Set(), anims = [];
  for (const a of document.getAnimations())
    if (a instanceof CSSTransition && a.playState === "running" && EASED.test(a.transitionProperty)
        && a.effect && a.effect.target) {
      easing.add(a.effect.target);
      anims.push(a);
    }
  afterEasing(anims);
  const rootFading = !darkened && fading(root);
  const fresh = (el) => easing.has(el) || (!full && judged.get(el) === inkGen && !moving.has(el));
  // the blocks first: the text on them is then read on the glass, after
  // the controls made see-through again
  markClears(near);
  // the page's bands before the cards: a card is on a layer, never one
  const texts = shownText(near);
  markBands(texts);
  markCards(near, texts);
  markBlocks(near, texts);
  // a mark taken off would fade the text back to its colour when the page
  // gives it a transition (the colour read halfway, the mark set and taken
  // off in turn): it is taken off with transitions held, its style
  // attribute put back once the marks are set
  const held = [];
  softs = new Map();
  unfades = new Map();
  for (const el of rootFading ? [] : marked("[" + INK + "]"))
    if (near(el) && !fresh(el)) {
      el.style.removeProperty(SOFT_INK);
      el.style.removeProperty(UNFADE_OPACITY);
      el.removeAttribute(UNFADE);
      held.push([el, el.getAttribute("style")]);
      el.style.setProperty("transition", "none", "important");
      el.removeAttribute(INK);
    }
  faces = new Map();
  inkPictures = new Map();
  const fadesSeen = new Set();
  readings = new Map();
  queueMicrotask(() => { readings = null; });  // a pass that throws too
  for (const el of rootFading ? [] : texts) {
    if (fresh(el))
      continue;
    const style = getComputedStyle(el);
    if (label(el, style))
      el.setAttribute(CANVAS, FILL);
    fadePseudos(el, fadesSeen);
    behindMoved = false;
    readings.delete(el);  // its marks: FILL above, its ink below
    inkText(el, style);
    readings.delete(el);
    behindMoved || inBar(el) ? moving.add(el) : moving.delete(el);
    judged.set(el, inkGen);
  }
  readings = null;
  if (rootFading)
    afterEasing(root.getAnimations().filter((a) => a instanceof CSSTransition && a.playState === "running"));
  // a field's own text is no text node: the see-through fields are inked
  // too (on a bar's veil: a mega menu's search field)
  const typed = everywhere(TYPED).filter((el) => near(el)
    && alpha(getComputedStyle(el).backgroundColor) < OWN_BG).slice(0, INK_ELEMENTS);
  for (const el of [...fontGlyphs(near), ...maskGlyphs(near), ...shownSelects(near), ...typed])
    inkText(el, getComputedStyle(el));
  markHolders(near);
  markRing();
  barPseudos();
  markIcons(near);
  const inline = () => {
    for (const [el, color] of softs)
      el.style.setProperty(SOFT_INK, color);
    for (const [el, op] of unfades) {
      el.style.setProperty(UNFADE_OPACITY, String(op));
      el.setAttribute(UNFADE, "");
    }
  };
  // the soft ink in place before the flush: flushed without it, a "soft"
  // text showed its own colour for a frame, then eased back to the ink
  // through the page's transition on every pass (Proton's white "New
  // message" label blinking on its blue button)
  inline();
  if (held.length)
    getComputedStyle(held[0][0]).color;
  for (const [el, style] of held)
    style === null ? el.removeAttribute("style") : el.setAttribute("style", style);
  inline();
  markTiles(near);
  markUninverted(near);
  const empty = everywhere(":empty").filter(near);
  markGlyphs(empty);
  markRules(empty);
}

// The marks markInk sets, all taken off: on an excluded page, and at once
// when Dark Reader stops (darken), as they were judged on its colours. The
// next pass, up to INK_MS later (ink), would leave a light theme's page
// with the dark pass's ink until then: its text drawn only by its shadow
// inked light, white on white.
function unmarkInk() {
  for (const el of marked("[" + INK + "], [" + TILE + "], [" + UNINVERT + "]")) {
    el.removeAttribute(INK), el.removeAttribute(TILE), el.removeAttribute(UNINVERT);
    el.removeAttribute(UNFADE);
    el.style.removeProperty(SOFT_INK);
    el.style.removeProperty(UNFADE_OPACITY);
    setSides(el);
  }
  for (const el of marked("[" + GLYPH + "], [" + RULE + "]"))
    el.removeAttribute(GLYPH), el.removeAttribute(RULE);
  for (const el of marked("[" + HOLDER + "], [" + RING + "]"))
    unmarkPaint(el, HOLDER, HOLDER_INK), unmarkPaint(el, RING, RING_INK);
  for (const el of marked("[" + BLOCK + "], [" + KEPT + "]"))
    el.removeAttribute(BLOCK), el.removeAttribute(KEPT);
  owns = new WeakMap();
  cards = new Map();
}

// INK on a text without contrast (markInk). In a bar, the veil over what
// scrolls under it counts too (veiled), but not for a colour of its own
// (GLASS_CHROMA at least: watson.ch's pink language link, its active
// state) that reads on the veil: only grey labels, drawn for a white
// header, are lost over a light section. A colour of its own on the glass
// is shaded (shadeInk), never inked to the tone. Text the layout lays
// over a picture in a box beside its own (Gymshark's white hero headline
// over its playing video, the video and the text in static sibling boxes
// of the hero): behind, walking up its ancestors, reads the glass, but it
// is read on the picture, as in the tone's vote (onPicture, its tests
// shared by a pass in inkPictures), and keeps its colour; text in a bar is
// read on the bar's veil as ever.
let inkPictures = new Map();

function inkText(el, style) {
  if (!inks(style).some((c) => luminance(c) !== null))
    return;
  // lost is judged on the bare surface (behind without ink): a grey
  // readable there but not over the worst wallpaper (bg) is lifted
  // (soft), not inked to the tone
  const bare = behind(el);
  const bg = bare === null ? null : behind(el, true, false, true);
  const op = shownOpacity(el);
  const shown = (under) => inks(style).map((c) => inkOn(c, under, op)).filter((y) => y !== null);
  const fgs = shown(bg), seen = shown(bare);
  const grey = inks(style).every((c) => chroma(c) < GLASS_CHROMA);
  const worst = bare !== null && grey && inBar(el) ? behind(el, true, true, true) : bare;
  // a grey in a bar is shaded for the worst under its veil too (a dark
  // veil over a white section of the page): the back it reads least on
  const judged = worst === bare || worst === null || bg === null ? bg : leastOn(fgs, bg, worst);
  const low = (fg) => contrast(fg, bare) < INK_RATIO || contrast(fg, worst) < INK_RATIO
    || (grey && bare > DARK_BG && contrast(fg, bare) < GLASS_RATIO && onGlass(el));
  const fill = style.webkitTextFillColor || style.color;
  // a colour of its own (a gradient clipped to the text too) on the
  // glass, even lost there, is shaded, not inked
  const gradient = alpha(fill) < CLEAR && clipped(style);
  const own = !grey && (inks(style).length === 1 && inks(style)[0] === fill || gradient);
  // the gradient clipped to the text is no backing: its parent's is
  const host = clipped(style) ? up(el) || el : el;
  const glass = onGlass(host);
  const lost = bare !== null && seen.every(low) && !kept(el, seen);
  // a colour of its own reads SOFT_RATIO whichever side of the glass it is
  // on (the light end of a gradient); a grey on the far side is inked
  // a grey label on the far side of its button's fill (white on a mid
  // violet "Sign in", 3.2:1) is shaded to the other side of it
  const label = onButton(el);
  const dim = own ? fgs.some((fg) => contrast(fg, judged) < SOFT_RATIO)
    : fgs.every((fg) => muddy(fg, judged) || label && contrast(fg, judged) < SOFT_RATIO);
  // a faded text inked to the tone stays faded: on the glass or a fill of
  // its own it is shaded to read instead
  const backed = glass || onFill(host);
  if ((lost || dim) && glass && !inBar(el) && onPicture(el, inkPictures))
    return;
  if (lost && !(own && glass) && (op === 1 || !backed)) {
    inkFrom.set(el, style.color);
    el.setAttribute(INK, bare > 0.179 ? "dark" : "light");
  } else if (bg !== null && (lost || dim) && backed) {
    const soft = grey && op === 1 && !gradient ? softInk(judged)
      : grey || own ? shadeInk(faintest(style, judged, op), judged, op) : null;
    if (soft === null)
      return;
    inkFrom.set(el, style.color);
    softs.set(el, soft);
    el.setAttribute(INK, "soft");
    const lift = op < 1 ? unfaded(el, soft, judged, op) : null;
    if (lift !== null)
      unfades.set(el, lift);
  }
}

// Whether a text is the label of a control (BRANDS) painting an opaque
// fill of its own.
function onButton(el) {
  const control = el.closest(BRANDS);
  return control !== null && alpha(getComputedStyle(control).backgroundColor) >= SOLID;
}

// Of the backs `a` and `b`, the one the inks `fgs` read least on.
function leastOn(fgs, a, b) {
  const least = (back) => Math.min(...fgs.map((fg) => contrast(fg, back)));
  return least(b) < least(a) ? b : a;
}

// A faded text whose ink, even shaded to the end (white on the dark glass
// over a light wallpaper, at opacity 0.6: 4.48:1), does not read
// SOFT_RATIO and SOFT_MARGIN on `bg` at the opacity `op` it shows with:
// the opacity its own box needs for it, raised by UNFADE_STEP, 1 at most;
// null if it reads, or if its own opacity cannot help (an ancestor's).
// It gets UNFADE and that opacity in UNFADE_OPACITY inline.
const UNFADE_OPACITY = "--browserglass-unfade";
const UNFADE_STEP = 0.02;
let unfades = new Map();

function unfaded(el, ink, bg, op) {
  const y = luminance(ink), ratio = SOFT_RATIO + SOFT_MARGIN;
  let shown = op;
  while (shown < 1 && contrast(mixed(y, shown, bg), bg) < ratio)
    shown = Math.min(1, shown + UNFADE_STEP);
  const own = parseFloat(getComputedStyle(el).opacity);
  const lifted = Math.min(1, own * shown / op);
  return shown > op && lifted > own ? Math.round(lifted * 100) / 100 : null;
}

// The luminance of a text colour as it shows on `bg`: a see-through one
// (rgba(0, 0, 0, 0.57), a site's muted black) or one under an opacity
// (`op`, shownOpacity) mixed over it.
function inkOn(color, bg, op = 1) {
  const y = luminance(color), a = alpha(color) * op;
  return y === null || bg === null || a >= SOLID ? y : mixed(y, a, bg);
}

// The opacity a text shows with over what backs it: the product of its
// own and its ancestors' below the first painting a background of its own
// (OWN_BG) or a bar, which fade with the text. Under OPACITY_FLOOR (a text
// fading in, a hidden one) it counts as 1: that text is not judged faded.
const OPACITY_FLOOR = 0.4;

function shownOpacity(el) {
  let op = 1;
  for (let p = el; p && p !== document.documentElement; p = up(p)) {
    const style = readStyle(p);
    if (p !== el && (alpha(style.backgroundColor) >= OWN_BG || p.hasAttribute(BAR)))
      break;
    op *= parseFloat(style.opacity);
  }
  return op < OPACITY_FLOOR ? 1 : op;
}

// The ink of a text reading least against `bg` (the lighter end of a
// gradient on a light glass), as it shows.
function faintest(style, bg, op) {
  const all = inks(style).filter((c) => luminance(c) !== null);
  const reads = (c) => contrast(inkOn(c, bg, op), bg);
  return all.reduce((a, c) => reads(c) < reads(a) ? c : a);
}

// Whether a text sits on a plain colour of its own (a grey count on a
// white card, a late box, a card in rgba(255, 255, 255, 0.6) over the
// glass, read with the glass under it: behind): no picture, its first
// ancestor painting a background paints it OWN_BG at least, not a page
// layer the glass cleared.
function onFill(el) {
  for (let p = el, kid = null; p && p !== document.documentElement; kid = p, p = up(p)) {
    if (tableCaption(kid))
      continue;
    const style = readStyle(p);
    if (picture(style) || p.hasAttribute(CANVAS))
      return false;
    if (alpha(style.backgroundColor) >= OWN_BG)
      return true;
  }
  return false;
}

// Secondary text in a grey (GLASS_CHROMA at most: a shop's #7a7a7a meta
// line, a dark theme's slate caption) readable on the glass, on the tone's
// side of it, but under SOFT_RATIO (WCAG's 4.5:1) against it gets INK
// "soft": the grey just dark (or light) enough to reach SOFT_RATIO, in
// SOFT_INK inline, still greyer than the text inked to the tone. A
// colour of its own (a link, a price, a red timer) keeps its hue, shaded
// just enough (shadeInk).
const SOFT_RATIO = 4.5;
const SOFT_MARGIN = 0.1;
const SOFT_INK = "--browserglass-soft-ink";
let softs = new Map();

function muddy(fg, bg) {
  return (bg > 0.179 ? fg < bg : fg > bg) && contrast(fg, bg) < SOFT_RATIO;
}

// The grey reading SOFT_RATIO (and SOFT_MARGIN) against `bg`, rounded away
// from it.
function softInk(bg) {
  const ratio = SOFT_RATIO + SOFT_MARGIN;
  const dark = bg > 0.179;
  const y = dark ? (bg + 0.05) / ratio - 0.05 : ratio * (bg + 0.05) - 0.05;
  const v = encoded(Math.min(1, Math.max(0, y))) * 255;
  const c = dark ? Math.floor(v) : Math.ceil(v);
  return "rgb(" + c + ", " + c + ", " + c + ")";
}

// A colour of its own (a site's blue link, a red label) under SOFT_RATIO on
// the glass keeps its hue: mixed towards black on a light glass (towards
// white on a dark one), SHADE_STEPS steps at most, until it reads `ratio`
// (SOFT_RATIO and SOFT_MARGIN) against `bg` as it shows at the opacity
// `op`; null if it never does, black (white) under an opacity that keeps
// any colour from reaching it (the closest there is).
const SHADE_STEPS = 50;

function shadeInk(color, bg, op = 1, ratio = SOFT_RATIO + SOFT_MARGIN) {
  const c = channels(color);
  if (!c)
    return null;
  const light = bg > DARK_BG;
  let rgb = c;
  for (let i = 1; i <= SHADE_STEPS; i++) {
    const t = i / SHADE_STEPS;
    rgb = c.map((v) => Math.round(light ? v * (1 - t) : v + (255 - v) * t));
    const y = rgbLuminance(...rgb.map((v) => linear(v / 255)));
    if (contrast(op < 1 ? mixed(y, op, bg) : y, bg) >= ratio)
      return "rgb(" + rgb.join(", ") + ")";
  }
  return op < 1 ? "rgb(" + rgb.join(", ") + ")" : null;
}

// A placeholder (::placeholder, which the walk of text nodes never meets)
// reading under SOFT_RATIO against its field, as it shows (its colour at
// its opacity over the field's own fill, or over the glass), gets HOLDER
// and, in HOLDER_INK inline, its colour shaded to read SOFT_RATIO
// (shadeInk); the glass styles paint it, opaque. Fields near the window,
// at most INK_ELEMENTS.
const HOLDER = "data-browserglass-holder";
const HOLDER_INK = "--browserglass-holder-ink";
const HOLDERS = "input[placeholder], textarea[placeholder]";

function markHolders(near) {
  const fields = marked(HOLDERS).filter(near).slice(0, INK_ELEMENTS);
  for (const el of marked("[" + HOLDER + "]"))
    unmarkPaint(el, HOLDER, HOLDER_INK);
  for (const el of fields) {
    const ph = getComputedStyle(el, "::placeholder");
    const op = parseFloat(ph.opacity);
    // the back it reads least on
    const backs = fieldBacks(el).filter((b) => b !== null);
    const reads = (b) => contrast(inkOn(ph.color, b, op), b);
    const bg = backs.reduce((a, b) => a === null || reads(b) < reads(a) ? b : a, null);
    const y = inkOn(ph.color, bg, op);
    // soft on its back, or of the wrong tone, lost on every back (a white
    // placeholder on a light veil)
    const lost = bg !== null && y !== null && (muddy(y, bg) || backs.every((b) => reads(b) < SOFT_RATIO));
    const ink = lost ? shadeInk(ph.color, bg) : null;
    if (ink) {
      el.setAttribute(HOLDER, "");
      setStyle(el, HOLDER_INK, ink);
    }
  }
}

// The luminances a field may show behind its text: the first fill met
// from it up, when see-through (a field the glass styles veil, GitHub's
// wrapper of its input) mixed over what is behind that box, that too and
// the glass (a veil drawn thinner than its colour says); behind() else.
function fieldBacks(el) {
  for (let p = el; p && p !== document.documentElement && !p.hasAttribute(BAR); p = up(p)) {
    const style = getComputedStyle(p);
    const a = alpha(style.backgroundColor), y = luminance(style.backgroundColor);
    if (picture(style) || face(p) !== undefined)
      break;
    if (a >= OWN_BG && a < SOLID && y !== null) {
      const under = behind(up(p) || document.documentElement, true, false, true);
      // the glass under it all too, the worst wallpaper's (a veiled
      // panel holding the field shows lighter than its colour says)
      const glass = under === null ? null : glassOver(under > DARK_BG ? 0 : 1);
      return under === null ? [y] : [mixed(y, a, under), under, glass];
    }
    if (a >= OWN_BG)
      break;
  }
  return [behind(el, false, false, true)];
}

// The focus ring of the focused element (:focus-visible, an outline of
// its own) reading under RING_RATIO (WCAG's 3:1 for what is not text)
// against what is around it (behind its parent, over the worst
// wallpaper) gets RING and, in RING_INK inline, its colour shaded to read
// RING_RATIO and SOFT_MARGIN (shadeInk); the glass styles paint it while
// it is focused. Read on each pass of the ink (focusin starts one).
const RING = "data-browserglass-ring";
const RING_INK = "--browserglass-ring-ink";
const RING_RATIO = 3;

function markRing() {
  for (const el of marked("[" + RING + "]"))
    unmarkPaint(el, RING, RING_INK);
  let el = document.activeElement;
  while (el && el.shadowRoot && el.shadowRoot.activeElement)
    el = el.shadowRoot.activeElement;
  if (!el || el === document.body || !el.matches(":focus-visible"))
    return;
  const style = getComputedStyle(el);
  const around = up(el);
  const bg = around ? behind(around, true, false, true) : null;
  const y = luminance(style.outlineColor);
  if (style.outlineStyle === "none" || !(parseFloat(style.outlineWidth) > 0) || bg === null || y === null
      || contrast(y, bg) >= RING_RATIO)
    return;
  const ink = shadeInk(style.outlineColor, bg, 1, RING_RATIO + SOFT_MARGIN);
  if (ink) {
    el.setAttribute(RING, "");
    setStyle(el, RING_INK, ink);
  }
}

// Takes off a mark painting a colour set inline (`prop`), and the style
// attribute it leaves empty.
function unmarkPaint(el, mark, prop) {
  if (!el.hasAttribute(mark))
    return;
  el.removeAttribute(mark);
  el.style.removeProperty(prop);
  if (el.getAttribute("style") === "")
    el.removeAttribute("style");
}

// Icon-font glyphs: an empty <i> or <span> near the window whose ::before
// or ::after draws a string in the element's colour (Font Awesome's
// i.fa-language in PyPI's header: content "\f1ab" in its font) is text the
// walk of text nodes never meets. It is inked as text is, the glyph
// following its colour. At most INK_ELEMENTS.
const GLYPH_TAGS = "i, span";
const DRAWN_STRING = /^"(.+)"$/;

function fontGlyphs(near) {
  const found = [];
  const els = everywhere(GLYPH_TAGS);
  for (let i = 0; i < els.length && found.length < INK_ELEMENTS; i++) {
    const el = els[i];
    if (el.firstElementChild || el.textContent.trim() || !near(el)
        || !el.checkVisibility({visibilityProperty: true, opacityProperty: true}))
      continue;
    const color = getComputedStyle(el).color;
    if (PSEUDOS.some((p) => {
      const s = getComputedStyle(el, "::" + p);
      return s.display !== "none" && DRAWN_STRING.test(s.content) && s.color === color;
    }))
      found.push(el);
  }
  return found;
}

// Mask icons: a control's ::before or ::after, ICON_SIDE px at most,
// painting the control's colour through a mask (MDN's chevrons and menu
// icons, white for its dark hero, beside labels inked dark), is drawn in
// its text colour. The control is inked as text is, and the part is named
// in GLYPH, so that it paints the ink (currentcolor) whatever colour the
// site wrote for it. At most INK_ELEMENTS.
function maskGlyphs(near) {
  const found = [];
  const els = everywhere(CONTROLS);
  for (let i = 0; i < els.length && found.length < INK_ELEMENTS; i++) {
    const el = els[i];
    if (!near(el) || !el.checkVisibility({visibilityProperty: true, opacityProperty: true}))
      continue;
    // its label may be inked already, this pass: the colour it had
    const color = ownColor(el);
    const parts = PSEUDOS.filter((p) => {
      const s = getComputedStyle(el, "::" + p);
      return s.content !== "none" && s.display !== "none" && URL_IMAGE.test(s.maskImage)
        && s.backgroundColor === color && parseFloat(s.width) <= ICON_SIDE && parseFloat(s.height) <= ICON_SIDE;
    });
    if (!parts.length)
      continue;
    const had = (el.getAttribute(GLYPH) || "").split(" ");
    const all = [...new Set([...had, ...parts])].filter(Boolean).join(" ");
    if (all !== had.join(" "))
      el.setAttribute(GLYPH, all);
    found.push(el);
  }
  return found;
}

// Drop-down fields (<select>): the option they show is drawn in the
// field's colour, its text in an <option> the walk of text nodes passes
// by (no box of its own). A field near the window is inked as text is
// (admin.ch's white "FR" on its top bar, the bar's dark band cleared under
// a light theme); its list's options keep the system's colours
// (browserglass.py). At most INK_ELEMENTS.
function shownSelects(near) {
  return everywhere("select").filter((el) => near(el)
    && el.checkVisibility({visibilityProperty: true, opacityProperty: true})).slice(0, INK_ELEMENTS);
}

// Inline SVG icons drawn in the text colour (their shapes paint
// currentColor: a menu's chevron, a search button's magnifier) are read as
// text is: an <svg> near the window whose painted shapes (not in <defs>
// and the like) all paint its colour, under INK_RATIO against what is
// behind it, gets INK, and its shapes follow the readable colour like the
// labels beside it. A <use> of a sprite counts as a shape painting its
// computed fill (MeteoSwiss's white sprite icons beside its top bar's
// labels, an svg holding a <use> only). One larger than an icon both ways
// (ICON_SIDE) is a shape, not a glyph: DuckDuckGo's pull tab, a 188x56
// hump in the colour of the band it joins, its arrow drawn over it. One
// Dark Reader inverts is left to markUninverted; at most TILE_ELEMENTS
// near the window are looked at, far ones not counted.
function markIcons(near) {
  const svgs = everywhere("svg:not([" + DR_INVERT + "])").filter(near);
  for (let i = 0; i < svgs.length && i < TILE_ELEMENTS; i++) {
    const svg = svgs[i];
    const r = svg.getBoundingClientRect();
    if (svg.parentElement && svg.parentElement.closest("svg") || r.width > ICON_SIDE && r.height > ICON_SIDE
        || !inColor(svg))
      continue;
    const fg = luminance(getComputedStyle(svg).color);
    const bg = behind(up(svg) || document.documentElement);
    if (fg !== null && bg !== null && contrast(fg, bg) < INK_RATIO)
      svg.setAttribute(INK, bg > 0.179 ? "dark" : "light");
  }
}

// The paints of an svg's shapes: their computed fill and stroke, shown
// (not none, not see-through), outside <defs> and the like.
function shapePaints(svg, shapes = SHAPES) {
  const all = [];
  for (const shape of svg.querySelectorAll(shapes)) {
    if (shape.closest(UNPAINTED))
      continue;
    const style = getComputedStyle(shape);
    for (const paint of [style.fill, style.stroke])
      if (paint !== "none" && alpha(paint) >= CLEAR)
        all.push(paint);
  }
  return all;
}

// Whether an svg is an icon in its text colour: ICON_SHAPES shapes at
// most (not a chart), all painted with it.
const ICON_SHAPES = 40;

function inColor(svg) {
  if (svg.querySelectorAll(SHAPES).length > ICON_SHAPES)
    return false;
  const color = getComputedStyle(svg).color;
  const all = shapePaints(svg, SHAPES + ", use");
  return all.length > 0 && all.every((paint) => paint === color);
}

