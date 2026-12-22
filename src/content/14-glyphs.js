// Dark Reader inverts an inline <svg> logo (DR_INVERT) whose markup alone
// draws dark ink on nothing: it reads the svg as a picture, with the
// colours of its attributes. But a style sheet of the page may paint its
// shapes (.logo path { fill: var(--text) }), and Dark Reader lightens
// that rule too: the ink is light already, and the invert turns it dark
// again, a dark logo on the dark background. Such an svg, on a dark
// background, whose shapes' paint (their computed fill and stroke, not
// in <defs> and the like) is lighter and reads against it (INK_RATIO) as
// it is for at least UNINVERT_READ of it, gets UNINVERT: no filter. Over a
// picture (behind reads no colour) the logo was drawn for that picture,
// which Dark Reader leaves alone: it gets UNINVERT when every shape paints
// a light colour (over DARK_BG) written in its own fill attribute, a var()
// read there (Stripe's white customer logos on its case-study photos,
// fill="var(--caseStudyLogoColor, #000)" set to #fff): a light paint from
// a style sheet may be one Dark Reader lightened, and stays inverted. One over
// INVERT_LARGE px (a large light picture, which Dark Reader dims on
// purpose) stays as it is. The mark goes with the invert, with the
// darkening (a light theme) and with the page's marks.
const DR_INVERT = "data-darkreader-inline-invert";
const UNINVERT_READ = 0.6;
const INVERT_LARGE = 512 * 512;
const SHAPES = "path, rect, circle, ellipse, line, polyline, polygon, text";
const UNPAINTED = "defs, clipPath, mask, symbol, pattern, marker";

function markUninverted(near) {
  for (const el of marked("[" + UNINVERT + "]"))
    if (!darkened || !el.hasAttribute(DR_INVERT))
      el.removeAttribute(UNINVERT);
  if (!darkened)
    return;
  for (const svg of everywhere("svg[" + DR_INVERT + "]"))
    if (near(svg))
      uninverted(svg) ? svg.setAttribute(UNINVERT, "") : svg.removeAttribute(UNINVERT);
}

function uninverted(svg) {
  const r = svg.getBoundingClientRect();
  if (r.width * r.height > INVERT_LARGE)
    return false;
  const bg = behind(svg.parentElement || document.documentElement);
  if (bg === null) {
    const own = writtenPaints(svg);
    return !!own && own.length > 0 && own.every((y) => y > DARK_BG);
  }
  if (bg > DARK_BG)
    return false;
  const ys = shapePaints(svg).map(luminance).filter((y) => y !== null);
  const read = ys.filter((y) => y > bg && contrast(y, bg) >= INK_RATIO).length;
  return ys.length > 0 && read >= UNINVERT_READ * ys.length;
}

// The luminances an svg's shapes paint as their fill attributes write them
// (fillOwner; var(--name, fallback) read on that element), null when one
// paints anything else: a stroke, a fill from a style sheet, or one Dark
// Reader set (DR_FILL).
const FILL_VAR = /^var\((--[\w-]+)\s*(?:,\s*(.*))?\)$/;

function writtenPaints(svg) {
  const ys = [];
  for (const shape of svg.querySelectorAll(SHAPES)) {
    if (shape.closest(UNPAINTED))
      continue;
    const style = getComputedStyle(shape);
    if (style.stroke !== "none" && alpha(style.stroke) >= CLEAR)
      return null;
    // a gradient or pattern (url()) has no one colour, as in shapePaints
    if (style.fill === "none" || alpha(style.fill) < CLEAR || luminance(style.fill) === null)
      continue;
    const owner = fillOwner(shape, svg, style);
    if (!owner || owner.hasAttribute(DR_FILL))
      return null;
    const value = owner.getAttribute("fill").trim().replace(FILL_VAR,
      (_, name, fallback) => getComputedStyle(owner).getPropertyValue(name).trim() || fallback || "");
    if (written(value) !== style.fill)
      return null;
    ys.push(luminance(style.fill));
  }
  return ys;
}

// Glyphs drawn with a background, not with text or a picture: the bars of
// a menu button (an empty <span> and its ::before and ::after, a few px
// thick, painted in the site's text colour), the strokes of a close
// button's cross. Dark Reader takes them for backgrounds and darkens them
// (a navy bar turns near black), and on the dark glass they vanish. An
// empty element near the window, GLYPH_BOX px at most both ways, inside a
// button or a link (or in a box that small: a menu button made of a <div>),
// whose parts (itself, its ::before, its ::after) paint a plain colour
// THIN px thick at most and GLYPH_BOX long at most, are ink, and so is the
// element itself painting through a url() mask, however thick (Wikipedia's
// 20 px menu, bookmark and page-tools icons, their #202122 turned a dark
// grey on the dark glass), what is behind read from its parent: a part that
// reads under INK_RATIO against what is behind, while the text colour
// would read, is named in GLYPH and painted in the text colour. A thin rule
// of the page (a separator, wider, outside any control) and a coloured
// pill (thicker) are left alone. The marks stay once set (the text colour
// reads in every theme) and go with the page's (an excluded page); at most
// GLYPH_ELEMENTS empty elements near the window are looked at, far ones
// not counted.
const GLYPH_BOX = 48;
const GLYPH_ELEMENTS = 2000;
const CONTROLS = "button, a[href], [role=button], summary, label";

function markGlyphs(empty) {
  for (let i = 0; i < empty.length && i < GLYPH_ELEMENTS; i++) {
    const el = empty[i];
    const r = el.getBoundingClientRect();
    if (r.width > GLYPH_BOX || r.height > GLYPH_BOX || MEDIA.has(el.localName))
      continue;
    const box = el.parentElement && el.parentElement.getBoundingClientRect();
    if (!el.closest(CONTROLS) && !(box && box.width <= GLYPH_BOX && box.height <= GLYPH_BOX))
      continue;
    const had = el.getAttribute(GLYPH) || "";
    const parts = ["self", ...PSEUDOS].filter((part) => !had.includes(part) && glyph(el, r, part));
    if (parts.length)
      el.setAttribute(GLYPH, (had + " " + parts.join(" ")).trim());
  }
}

// Whether a part of `el` ("self", "before", "after") is a glyph without
// contrast. A thin element's ::before and ::after (the other bars) sit
// beside it, on what is behind it.
function glyph(el, r, part) {
  const style = getComputedStyle(el, part === "self" ? null : "::" + part);
  if (part !== "self" && (style.content === "none" || style.display === "none"))
    return false;
  const w = part === "self" ? r.width : parseFloat(style.width);
  const h = part === "self" ? r.height : parseFloat(style.height);
  const masked = part === "self" && URL_IMAGE.test(style.maskImage);
  if (!(w > 0 && h > 0) || Math.min(w, h) > THIN && !masked || Math.max(w, h) > GLYPH_BOX
      || style.backgroundImage !== "none" || alpha(style.backgroundColor) < OWN_BG
      || parseFloat(style.opacity) < CLEAR)
    return false;
  const thin = Math.min(r.width, r.height) <= THIN;
  const bg = behind(thin || masked ? el.parentElement || document.documentElement : el);
  const paint = luminance(style.backgroundColor), text = luminance(style.color);
  return bg !== null && paint !== null && text !== null && alpha(style.color) >= CLEAR
    && contrast(paint, bg) < INK_RATIO && contrast(text, bg) >= INK_RATIO;
}

// Thin rules: on a page Dark Reader darkens, a separator painted in a
// light grey (admin.ch's 1 px line between its logo and its title) turns
// a dark grey, lost on the dark glass. An empty element near the window,
// not a glyph, RULE_THIN px thick at most and RULE_LONG px long at least,
// painting a plain neutral colour (under MONO_CHROMA of chroma) that
// reads under RULE_READ against what is behind it (its parent's) on a dark
// background, gets RULE: a light neutral, as fine separators are drawn in
// a dark theme. The marks stay once set (the rule then reads) and go with
// the darkening and the page's marks; at most GLYPH_ELEMENTS are looked at.
const RULE_THIN = 2;
const RULE_LONG = 8;
const RULE_READ = 1.6;

function markRules(all) {
  if (!darkened) {
    for (const el of marked("[" + RULE + "]"))
      el.removeAttribute(RULE);
    return;
  }
  // after markGlyphs: no glyph, and none marked already
  const empty = all.filter((el) => !el.hasAttribute(RULE) && !el.hasAttribute(GLYPH));
  for (let i = 0; i < empty.length && i < GLYPH_ELEMENTS; i++) {
    const el = empty[i];
    if (!MEDIA.has(el.localName) && rule(el))
      el.setAttribute(RULE, "");
  }
}

function rule(el) {
  const r = el.getBoundingClientRect();
  if (Math.min(r.width, r.height) > RULE_THIN || Math.max(r.width, r.height) < RULE_LONG)
    return false;
  const style = getComputedStyle(el);
  const paint = style.backgroundColor;
  if (style.backgroundImage !== "none" || alpha(paint) < OWN_BG || chroma(paint) >= MONO_CHROMA
      || parseFloat(style.opacity) < CLEAR)
    return false;
  const bg = behind(el.parentElement || document.documentElement);
  const y = luminance(paint);
  return bg !== null && y !== null && bg <= DARK_BG && contrast(y, bg) < RULE_READ;
}

// A picture's pixels, read once per source on a canvas SAMPLE_SIDE px on
// its long side (a small icon drawn larger, so that its thin lines
// count), its short side never drawn shorter than shown up to
// SAMPLE_SHORT px (Wikipedia's tagline, 140 by 11 px: its thin letters
// drawn 8 px high fall under CLEAR everywhere): {clear: the share of see-through pixels (alpha under CLEAR),
// inks: the luminance of the others at INK_STEPS quantiles, tints: the
// chroma of the pixel at each of those, white: the
// share of the outer ring that is opaque and near white (WHITE_Y), far:
// read from a copy}. null when they cannot be read (an empty picture); a
// picture still loading is read once loaded (a new pass, see loaded). One
// of another origin taints the canvas: a copy is loaded anonymously
// (CORS), read if its server allows it, then a new pass runs; null
// meanwhile and if refused.
const SAMPLE_SIDE = 96;
const SAMPLE_SHORT = 24;
const INK_STEPS = 20;
const SAMPLES_MAX = 1000;
const samples = new Map();

function sample(img, r = img.getBoundingClientRect()) {
  const src = img.currentSrc;
  if (!src)
    return null;
  if (samples.has(src))
    return samples.get(src);
  if (!img.complete)
    return null;
  if (samples.size >= SAMPLES_MAX)
    samples.delete(samples.keys().next().value);
  // a picture of another origin loaded without CORS taints the canvas:
  // not drawn for nothing (the copy is read instead)
  if (!img.crossOrigin && !/^(data|blob):/.test(src) && new URL(src, location.href).origin !== location.origin) {
    samples.set(src, null);
    borrow(src, r);
    return null;
  }
  try {
    samples.set(src, pixels(img, r));
  } catch (e) {
    samples.set(src, null);  // another origin (SecurityError), or not decodable
    if (!/^(data|blob):/.test(src))
      borrow(src, r);
  }
  return samples.get(src);
}

// The image of a background picture's URL, loaded once (at most
// SAMPLES_MAX kept), a new pass run once it is in: sampled at the size
// of the element painting it. Not backdrop(), the page layer test.
const backImages = new Map();

function backImage(src) {
  if (!backImages.has(src)) {
    if (backImages.size >= SAMPLES_MAX)
      backImages.delete(backImages.keys().next().value);
    const img = new Image();
    img.onload = () => ink();
    img.src = src;
    backImages.set(src, img);
  }
  return backImages.get(src);
}

// The copy of a picture of another origin, loaded with CORS, without
// credentials: a credentialed request is refused by the
// "Access-Control-Allow-Origin: *" most image servers send. Decoded off
// the main thread. Not for a JPEG on a page not darkened: an opaque
// photo never changes a verdict there.
function borrow(src, r) {
  // a photo is fetched once the page darkens: no null kept until then
  if (!darkened && /\.jpe?g$/i.test(new URL(src, location.href).pathname))
    return void samples.delete(src);
  const copy = new Image();
  copy.crossOrigin = "anonymous";
  copy.src = src;
  copy.decode().then(() => {
    try {
      const s = pixels(copy, r);
      samples.set(src, s && {...s, far: true});
    } catch (e) {
      return;
    }
    ink();
  }, () => {});
}

// One canvas for every sample (its size set again clears it), and the
// linear value of each channel level computed once. A tainted canvas
// stays unreadable whatever its size: one that refuses a read is dropped,
// the next sample gets a new one.
let scratch = null;
const LEVELS = new Float64Array(256);
for (let v = 0; v < 256; v++)
  LEVELS[v] = linear(v / 255);

function pixels(img, r) {
  const k = Math.max(SAMPLE_SIDE / Math.max(r.width, r.height, 1),
    Math.min(1, SAMPLE_SHORT / Math.max(Math.min(r.width, r.height), 1)));
  const w = Math.max(1, Math.round(r.width * k)), h = Math.max(1, Math.round(r.height * k));
  if (!scratch) {
    const canvas = document.createElement("canvas");
    scratch = canvas.getContext("2d", {willReadFrequently: true});
  }
  scratch.canvas.width = w;
  scratch.canvas.height = h;
  scratch.drawImage(img, 0, 0, w, h);
  let data;
  try {
    data = scratch.getImageData(0, 0, w, h).data;
  } catch (e) {
    scratch = null;
    throw e;
  }
  const white = whiteRing(data, w, h);
  // the luminance and chroma of each opaque pixel, sorted by luminance
  // (stable: the order of the pixels kept for equal values)
  const ys = new Float64Array(w * h), cs = new Float64Array(w * h);
  let n = 0;
  for (let i = 0; i < data.length; i += 4)
    if (data[i + 3] >= CLEAR * 255) {
      const red = data[i], green = data[i + 1], blue = data[i + 2];
      ys[n] = rgbLuminance(LEVELS[red], LEVELS[green], LEVELS[blue]);
      cs[n++] = (Math.max(red, green, blue) - Math.min(red, green, blue)) / 255;
    }
  if (!n)
    return null;
  const order = Array.from({length: n}, (_, i) => i).sort((a, b) => ys[a] - ys[b]);
  const steps = quantiles(order);
  return {clear: 1 - n / (w * h), inks: steps.map((i) => ys[i]), tints: steps.map((i) => cs[i]), white,
    far: false};
}

// The share of a sample's outer ring of pixels that is opaque and near
// white.
function whiteRing(data, w, h) {
  let ring = 0, white = 0;
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x += y === 0 || y === h - 1 ? 1 : Math.max(1, w - 1)) {
      const i = (y * w + x) * 4;
      ring++;
      if (data[i + 3] >= CLEAR * 255
          && rgbLuminance(linear(data[i] / 255), linear(data[i + 1] / 255), linear(data[i + 2] / 255)) >= WHITE_Y)
        white++;
    }
  return white / ring;
}

// INK_STEPS quantiles of sorted values.
function quantiles(ys) {
  const inks = [];
  for (let q = 0; q < INK_STEPS; q++)
    inks.push(ys[Math.floor((q + 0.5) * ys.length / INK_STEPS)]);
  return inks;
}

