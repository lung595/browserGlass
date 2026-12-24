// Text without contrast: with the backgrounds of the page gone (the generic
// style, a site style, Dark Reader), some text is left on a colour close to
// its own, dark text on the dark glass (a notice banner) or light text on
// a light button. The text shown in the window (and a window above and
// below) is checked: the colour behind it is that of the first ancestor
// painting a background of its own, else the root's over the glass
// (GLASS, the tint's colour, set by the glass styles), unknown over a
// picture. Text in a see-through fixed or sticky element (a footer fixed
// over a white page column) is read on what is painted under it there
// (beneath), not on its ancestors: the glass under the footer is not
// what shows. Text whose contrast with it is below INK_RATIO gets INK,
// and grey text (below GLASS_CHROMA, a slate grey tinted blue included:
// Docker's breadcrumb) straight on the light glass (onGlass) below
// GLASS_RATIO, a floor for the wallpaper its tint lets through
// (Tailwind's gray-400, drawn for a white page, on the light glass over a
// mid-tone wallpaper; a brand colour, an orange link, and a caption on
// the dark glass keep theirs):
// "dark" or "light": the glass styles give it a readable colour (its own
// kept, inkFrom, for the tone). Its marks are
// taken off before it is checked again, so a page that changes its colours
// (a theme switch) gets them right. At most once per INK_MS. Before that,
// a label of a single line or two (LABEL_H px tall at most, its text
// alone) painting the colour of the page layer it is on (pageColors: a
// white page column made glass, the white behind its tagline) is
// see-through with it (CANVAS, FILL), not a white strip left on the glass.
// Fills in the page's colour inside what stays on screen (a fixed or
// sticky element under the points of markCanvas and markBars): an empty
// element (a scrim that fades the content into the page's colour, often
// with a gradient mask, and that clicks pass through), or the panel that
// covers a bar and paints its background in its place (a sidebar drawn by
// its child), or one as wide as a page layer it lies in (a sticky side
// column made glass, its block of links at the top in its colour: Docker's
// docs). They show the page's colour, now glass: they get CANVAS too
// (FILL), or they stay as dark or light bands over the glass (one kept
// for its text, KEPT, stays the site's: fillBar), never one hiding a
// picture of the site's own (hidesPicture: Spotify's scrim over its fixed
// hero video, in its page's colour). They lose it
// with the page's layers (markCanvas), not when they shrink. The same for
// an empty ::before or ::after of such an element painting the page's
// colour (a strip under a sticky header's rounded corners, hiding the
// posts scrolled past): FILLED, the pseudo-elements by name. A linear
// gradient of the page's colour on such an element or inside it (a scrim
// fading the page's colour out under a sticky header: MDN's sidebar
// filter) is see-through where it painted that colour (fade).
const FILL_NODES = 400;
const FILL_COVER = 0.9;
const NOT_FILLS = new Set(["img", "video", "canvas", "svg", "iframe", "embed", "object", "picture",
  "input", "textarea", "select", "button", "hr"]);
const PSEUDOS = ["before", "after"];

function pageFill(el, pseudo) {
  const style = getComputedStyle(el, "::" + pseudo);
  return style.content === "\"\"" && style.display !== "none" && pageColors.has(style.backgroundColor);
}

function markFills() {
  const root = document.documentElement;
  if (!root || off !== false || !document.body)
    return;
  if (asleep())
    return;
  if (!pageColors.size || !marked("[" + CANVAS + "]:not([" + CANVAS + "=\"" + FILL + "\"])").length)
    return;
  const w = root.clientWidth, h = window.innerHeight;
  const points = [];
  for (let i = 0; i < GRID; i++) {
    const x = (i + 0.5) * w / GRID, y = (i + 0.5) * h / GRID;
    points.push([x, EDGE], [x, h - EDGE], [EDGE, y], [w - EDGE, y]);
    for (let j = 0; j < GRID; j++)
      points.push([x, (j + 0.5) * h / GRID]);
  }
  const holders = new Set();
  for (const [x, y] of points)
    for (const el of stackAt(x, y)) {
      if (el === root || el === document.body)
        break;
      const position = getComputedStyle(el).position;
      if (position === "fixed" || position === "sticky")
        holders.add(el);
    }
  for (const holder of holders) {
    const had = holder.getAttribute(FILLED) || "";
    const pseudos = PSEUDOS.filter((p) => !had.includes(p) && pageFill(holder, p));
    if (pseudos.length)
      holder.setAttribute(FILLED, (had + " " + pseudos.join(" ")).trim());
    fade(holder, getComputedStyle(holder));
    const box = holder.getBoundingClientRect();
    const bar = holder.hasAttribute(BAR);
    const layer = holder.getAttribute(CANVAS) === "";
    const kids = inside(holder);
    for (let i = 0; i < kids.length && i < FILL_NODES; i++) {
      const el = kids[i];
      if (NOT_FILLS.has(el.localName))
        continue;
      const style = getComputedStyle(el);
      fade(el, style);
      if (el.hasAttribute(CANVAS) || el.hasAttribute(KEPT) || !pageColors.has(style.backgroundColor)
          || hidesPicture(el))
        continue;
      const r = el.getBoundingClientRect();
      if (!el.firstElementChild && !el.textContent.trim() ? r.width > 0 && r.height > 0
          : (bar && r.width * r.height >= FILL_COVER * box.width * box.height)
            || (layer && r.width >= FILL_COVER * box.width && r.height > 0))
        el.setAttribute(CANVAS, FILL);
    }
  }
}

const INK_RATIO = 2;
const GLASS_RATIO = 3;
const GLASS_CHROMA = 0.2;
const INK_MS = 300;
const INK_NODES = 4000;
const INK_ELEMENTS = 1000;

// The elements holding text shown near the window, in the page's order:
// at most INK_NODES text nodes with text and INK_ELEMENTS elements near
// the window. The blank nodes between tags, and the text hidden (a closed
// menu of a thousand links) or far away, are skipped without counting
// against the elements: a page that holds them before its content (a
// right-hand column, late in the page's order) still gets it read. The
// text of an open shadow tree is read where its host is (shadows). The
// veiled layers are read first: a menu the site appends at the end of a
// long page (Wikipedia's language list, after an article of thousands of
// text nodes) is past INK_NODES in the page's order. Each is read once:
// the other walks skip the bars (roots), whose text would count twice.
// A text slotted straight into a shadow host is read on its slot, which
// gives it the colour of the tree it is drawn in, not on the host
// (MeteoSwiss's "Toutes les autorités fédérales", dark on its mch-link,
// white in the link's tree, lost on the bar's light veil).
function shownText(near) {
  const shown = [], looked = new Set();
  const show = NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT;
  // a stack: the last walker is walked first
  const h = window.innerHeight;
  // shortcut: a fixed descendant inside a far static container is skipped;
  // look inside such containers if a site shows one.
  const roots = new Set(marked("[" + BAR + "]"));
  const far = {acceptNode(n) {
    if (roots.has(n))
      return NodeFilter.FILTER_REJECT;
    if (n.nodeType !== Node.ELEMENT_NODE || n.childElementCount < 4)
      return NodeFilter.FILTER_ACCEPT;
    const r = n.getBoundingClientRect();
    if (!(r.height > 0) || (r.top < 2 * h && r.bottom + Math.max(0, n.scrollHeight - n.clientHeight) > -h))
      return NodeFilter.FILTER_ACCEPT;
    const style = getComputedStyle(n);
    if ((style.position !== "static" && style.position !== "relative") || style.transform !== "none"
        || n.hasAttribute(BAR) || n.querySelector("[" + BAR + "]"))
      return NodeFilter.FILTER_ACCEPT;
    return NodeFilter.FILTER_REJECT;
  }};
  const walkers = [document.body, ...roots]
    .map((root) => document.createTreeWalker(root, show, far));
  for (let i = 0; walkers.length && i < INK_NODES && shown.length < INK_ELEMENTS;) {
    const n = walkers[walkers.length - 1].nextNode();
    if (!n) {
      walkers.pop();
      continue;
    }
    if (n.nodeType === Node.ELEMENT_NODE) {
      if (n.shadowRoot) {
        shadows.add(n.shadowRoot);
        walkers.push(document.createTreeWalker(n.shadowRoot, show, far));
      }
      continue;
    }
    const el = n.assignedSlot || n.parentElement;
    if (!n.data.trim())
      continue;
    i++;
    if (!el || looked.has(el))
      continue;
    looked.add(el);
    // a display: contents element has no box of its own: its text is
    // judged near and shown by the nearest ancestor that has one, its own
    // visibility still read (Ars Technica's consent dialog, whose
    // paragraphs sit in such elements, stayed black on the dark bar)
    let box = el;
    while (box && getComputedStyle(box).display === "contents")
      box = up(box);
    if (box && near(box) && box.checkVisibility({visibilityProperty: true, opacityProperty: true})
        && (box === el || getComputedStyle(el).visibility === "visible"))
      shown.push(el);
  }
  return shown;
}

function contrast(a, b) {
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}

// The luminance behind `el`, null when unknown (a picture, a gradient).
// An element's face may be drawn by a layer of its own that covers most
// of it, the element itself see-through: a ::before or ::after, or an
// absolutely positioned child (and that child's covering children), as
// buttons often are. The text over it sits on that face, not on what is
// behind the element. Faces are looked for once per element and pass.
// A child that is all its parent holds (no other element, no text) lies
// over nothing there and is no face: next/image's `fill` markup, an
// absolute <img> filling a position: relative wrapper (Gymshark's black
// word mark on its dark bar), read its parent's face as itself, a
// picture, and the logo on a picture was never inverted.
const FACE = 0.8;
const FACE_KIDS = 16;
const FACE_DEPTH = 2;
const MEDIA = new Set(["img", "picture", "video", "canvas", "iframe", "svg", "embed", "object"]);
let faces = new Map();

// Whether a style's background image is a picture: anything but
// gradients drawn as thin lines (THIN px at most across) that do not
// repeat across them, as links are underlined with a gradient 2px high,
// and icons: an image drawn once, ICON_IMAGE px at most each way and less
// than ICON_SHARE of its box (YouTube's 18px chevron at the end of a
// settings row: the value beside it is on the row's backing, not on a
// picture).
const THIN = 4;
const ICON_IMAGE = 32;
const ICON_SHARE = 0.25;
const GRADIENT = /^(repeating-)?(linear|radial|conic)-gradient\(/;

function split(value) {
  const parts = [];
  let depth = 0, start = 0;
  for (let i = 0; i < value.length; i++) {
    const c = value[i];
    if (c === "(")
      depth++;
    else if (c === ")")
      depth--;
    else if (c === "," && depth === 0) {
      parts.push(value.slice(start, i).trim());
      start = i + 1;
    }
  }
  parts.push(value.slice(start).trim());
  return parts;
}

function picture(style) {
  if (style.backgroundImage === "none")
    return false;
  const sizes = split(style.backgroundSize), repeats = split(style.backgroundRepeat);
  const thin = (v) => v.endsWith("px") && parseFloat(v) <= THIN;
  const box = (parseFloat(style.width) || 0) * (parseFloat(style.height) || 0);
  return split(style.backgroundImage).some((image, i) => {
    // a layer of "none" in a list (DSFR's buttons: "none, none") paints nothing
    if (image === "none")
      return false;
    const [w, h = "auto"] = sizes[i % sizes.length].split(/\s+/);
    const r = repeats[i % repeats.length].split(/\s+/);
    const [rx, ry] = r[0] === "repeat-x" ? ["repeat", "no-repeat"]
      : r[0] === "repeat-y" ? ["no-repeat", "repeat"] : [r[0], r[1] || r[0]];
    if (!GRADIENT.test(image))
      return !icon(w, h, rx, ry, box);
    return !(thin(h) && ry === "no-repeat" || thin(w) && rx === "no-repeat");
  });
}

function icon(w, h, rx, ry, box) {
  const small = (v) => v.endsWith("px") && parseFloat(v) <= ICON_IMAGE;
  return rx === "no-repeat" && ry === "no-repeat" && small(w) && small(h)
    && parseFloat(w) * parseFloat(h) < ICON_SHARE * box;
}

// What a style paints: a luminance, null for a picture, undefined for
// nothing opaque.
function paints(style) {
  if (picture(style))
    return null;
  if (alpha(style.backgroundColor) >= OWN_BG)
    return luminance(style.backgroundColor);
  return undefined;
}

// Whether `el` lies over most of the box `r`: over it, not beside it (a
// search field's suggestion list, open under its wrapper and larger than it).
function covers(r, el) {
  return overlap(r, el.getBoundingClientRect()) >= FACE * r.width * r.height;
}

function layerPaints(el, r, depth) {
  const style = getComputedStyle(el);
  // a closed overlay kept in place, hidden (frame.work's dark scrim over
  // the whole window, round its menu button), paints nothing
  if (parseFloat(style.opacity) < CLEAR || style.visibility !== "visible")
    return undefined;
  if (MEDIA.has(el.localName))
    return null;
  const own = paints(style);
  if (own !== undefined || depth === 0)
    return own;
  for (const kid of el.children)
    if (covers(r, kid)) {
      const value = layerPaints(kid, r, depth - 1);
      if (value !== undefined)
        return value;
    }
  return undefined;
}

// Whether `kid`, laid in a box `r` smaller than the window, is the site's
// scrim: a see-through layer over the whole window (Galaxus' open search,
// its rgba(0, 0, 0, 0.5) dimming layer kept in the field's wrapper, under
// the form). It dims the page round the box, it is no backing of the box:
// the field's black text, read on that black, was inked light on the light
// veil.
function dimsWindow(kid, r) {
  const w = document.documentElement.clientWidth, h = window.innerHeight;
  const k = kid.getBoundingClientRect();
  return (r.width < FLOAT_WINDOW * w || r.height < FLOAT_WINDOW * h)
    && k.width >= FLOAT_WINDOW * w && k.height >= FLOAT_WINDOW * h
    && alpha(getComputedStyle(kid).backgroundColor) < SOLID;
}

function face(p) {
  if (faces.has(p))
    return faces.get(p);
  let value;
  const r = p.getBoundingClientRect();
  if (r.width > 0 && r.height > 0) {
    for (const pseudo of ["::before", "::after"]) {
      if (topBlur(p, pseudo.slice(2)))
        continue;
      const s = getComputedStyle(p, pseudo);
      if (s.content === "none" || s.display === "none" || parseFloat(s.opacity) < CLEAR
          || clipArea(s) < FACE * r.width * r.height)
        continue;
      value = paints(s);
      if (value !== undefined)
        break;
    }
    if (value === undefined && p !== document.body && p.childElementCount <= FACE_KIDS && !onlyKid(p))
      for (const kid of p.children) {
        const position = getComputedStyle(kid).position;
        if ((position === "absolute" || position === "fixed") && covers(r, kid) && !dimsWindow(kid, r)) {
          value = layerPaints(kid, r, FACE_DEPTH);
          if (value !== undefined)
            break;
        }
      }
  }
  faces.set(p, value);
  return value;
}

function onlyKid(p) {
  return p.childElementCount === 1
    && ![...p.childNodes].some((n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim());
}

// The area a pseudo-element's background colour paints, in px²: its box
// cut to its background-clip, the padding box or the content box (a
// ::before covering a section, its colour clipped by a padding to a band
// across the middle, GitLab's: the heading above it is on the section's
// own background, not on that face, and the band paints no layer).
function clipArea(s) {
  const px = (name) => parseFloat(s[name]) || 0;
  const pad = (a, b) => px("padding" + a) + px("padding" + b);
  const border = (a, b) => px("border" + a + "Width") + px("border" + b + "Width");
  const clip = split(s.backgroundClip).pop();
  const side = (size, a, b) => {
    const content = px(size) - (s.boxSizing === "border-box" ? pad(a, b) + border(a, b) : 0);
    return Math.max(0, content + (clip === "content-box" ? 0 : pad(a, b)) + (clip === "border-box" ? border(a, b) : 0));
  };
  return side("width", "Left", "Right") * side("height", "Top", "Bottom");
}

function clipped(style) {
  return split(style.backgroundClip).includes("text");
}

// The colours a text is drawn with: its fill (-webkit-text-fill-color,
// its colour unless set), or, the fill transparent, the colours of a
// gradient clipped to the text (background-clip: text, a headline's
// highlighted words), or those of its text-shadow (a text drawn by its
// shadow alone); none when unknown (a picture clipped to the text).
function inks(style) {
  const fill = style.webkitTextFillColor || style.color;
  const shown = (colors) => (colors || []).filter((c) => alpha(c) >= CLEAR);
  if (alpha(fill) >= CLEAR)
    return [fill];
  if (!clipped(style))
    return shown(style.textShadow.match(PAINT));
  if (style.backgroundImage !== "none" && split(style.backgroundImage).every((image) => GRADIENT.test(image)))
    return shown(style.backgroundImage.match(PAINT));
  return [];
}

// The luminance behind `el`; with `ink` (text), the glass and a bar's veil
// as they show over the worst wallpaper (glassOver, veiled), and each
// see-through backing on the way (a description box in
// rgba(0, 0, 0, 0.05), a card in rgba(255, 255, 255, 0.6)) mixed over
// what is under it (seen); else the bare surface and the veil's own colour.
function behind(el, follow = true, worst = false, ink = false) {
  const root = document.documentElement;
  // a background clipped to the text is the text's colour, not behind it
  if (clipped(getComputedStyle(el)))
    el = up(el) || root;
  const tints = [];
  for (let p = el, kid = null; p && p !== root; kid = p, p = up(p)) {
    if (tableCaption(kid))
      continue;
    const style = readStyle(p);
    // a display: contents element paints no box: its background is never
    // drawn (Notion's white nds-island wrapper inside its dark agents
    // preview card, whose heading and rows were inked dark on the card)
    if (style.display === "contents")
      continue;
    const own = face(p);
    if (own !== undefined)
      return underTints(own, tints);
    // a page gradient made see-through (FADE) is read where the text sits,
    // over what shows through it, not as a picture
    const fill = p.hasAttribute(FADE) ? fadeAt(style, p, el) : null;
    if (fill) {
      const [y, a] = fill;
      if (a >= SOLID)
        return underTints(y, tints);
      if (a > 0) {
        const under = behind(up(p) || root, follow, worst, ink);
        return underTints(under === null ? null : mixed(y, a, under), tints);
      }
    } else if (picture(style))
      return underTints(null, tints);
    const a = alpha(style.backgroundColor);
    if (a >= OWN_BG && !(ink && a < SOLID && !p.hasAttribute(BAR)))
      return underTints(ink && p.hasAttribute(BAR) ? veiled(style.backgroundColor, worst)
        : luminance(style.backgroundColor), tints);
    if (ink && a > 0 && luminance(style.backgroundColor) !== null)
      tints.push([luminance(style.backgroundColor), a]);
    const field = follow && style.position === "absolute" ? fieldUnder(p) : null;
    if (field) {
      behindMoved = true;
      return underTints(behind(field, false, worst, ink), tints);
    }
    if (follow && style.position === "absolute" && layerOverPicture(p, el)) {
      behindMoved = true;
      return underTints(null, tints);
    }
    const under = follow && (style.position === "fixed" || style.position === "sticky") && !large(p)
      ? beneath(p, el) : null;
    if (under) {
      behindMoved = true;
      return underTints(behind(under, false, worst, ink), tints);
    }
  }
  return underTints(glassUnder(ink), tints);
}

// What a gradient made see-through (FADE) paints at the middle of `el`
// ([luminance, alpha], its stops mixed premultiplied as the browser
// does), for a single linear gradient down or up its box: python.org's
// footer strip, dark blue fading to the glass, its light-blue links and
// copyright line read as on a picture and left lost on the light glass.
// Null for any other gradient, still read as a picture.
const DOWN = /^(to bottom|180deg)$/;
const UP = /^(to top|0deg)$/;

function fadeAt(style, p, el) {
  const m = /^linear-gradient\((.*)\)$/.exec(style.backgroundImage);
  if (!m)
    return null;
  const args = split(m[1]);
  const color = (arg) => (arg.match(PAINT) || [/^transparent\b/.test(arg) ? "transparent" : null])[0];
  let down = true;
  if (color(args[0]) === null) {
    down = DOWN.test(args[0]);
    if (!down && !UP.test(args[0]))
      return null;
    args.shift();
  }
  const box = p.getBoundingClientRect(), r = el.getBoundingClientRect();
  const stops = [];
  for (const arg of args) {
    const c = color(arg);
    const rgb = c === "transparent" ? [0, 0, 0] : c && channels(c);
    if (!rgb)
      return null;
    const at = arg.replace(c, "").trim().split(/\s+/).filter(Boolean);
    for (const pos of at.length ? at : [null]) {
      const t = pos === null ? null : pos.endsWith("%") ? parseFloat(pos) / 100
        : pos.endsWith("px") ? parseFloat(pos) / box.height : NaN;
      if (Number.isNaN(t))
        return null;
      stops.push({rgb, a: alpha(c), t});
    }
  }
  if (stops.length < 2)
    return null;
  // stops with no place: the ends at 0 and 1, the others spread between
  // their neighbours; none before the one above it
  stops[0].t ??= 0;
  stops[stops.length - 1].t ??= 1;
  for (let i = 1, last = 0; i < stops.length; i++)
    if (stops[i].t !== null) {
      for (let j = last + 1; j < i; j++)
        stops[j].t = stops[last].t + (stops[i].t - stops[last].t) * (j - last) / (i - last);
      last = i;
    }
  for (let i = 1; i < stops.length; i++)
    stops[i].t = Math.max(stops[i].t, stops[i - 1].t);
  const y = (r.top + r.height / 2 - box.top) / box.height;
  const t = down ? y : 1 - y;
  const i = stops.findIndex((s) => s.t >= t);
  const [s, e] = i < 0 ? [stops[stops.length - 1], stops[stops.length - 1]] : i === 0 ? [stops[0], stops[0]]
    : [stops[i - 1], stops[i]];
  const k = e.t > s.t ? (t - s.t) / (e.t - s.t) : 1;
  const a = s.a + (e.a - s.a) * k;
  if (a <= 0)
    return [0, 0];
  const [cr, cg, cb] = s.rgb.map((v, n) => (v * s.a * (1 - k) + e.rgb[n] * e.a * k) / a / 255);
  return [rgbLuminance(linear(cr), linear(cg), linear(cb)), a];
}

// Whether `kid` is a table's caption (display: table-caption: Wikipedia's
// figure captions, the figure in display: table): the table paints its
// fill on its own box only, the caption lies beside it, on what holds the
// table. A walk up from the caption skips the table.
function tableCaption(kid) {
  return kid !== null && readStyle(kid).display === "table-caption";
}

// The style the walks up from a text read (behind, onGlass, onFill,
// shownOpacity). While markInk judges the texts, what an element without a
// background image gave is kept (readings): the texts share most of their
// ancestors, and each is walked up several times. A mark that changes a
// background on the way drops them (reread).
let readings = null;

function readStyle(el) {
  const known = readings && readings.get(el);
  if (known)
    return known;
  const style = getComputedStyle(el);
  const top = (el.getAttribute(BAR) || "").startsWith(TOP);
  if (!top && (!readings || style.backgroundImage !== "none"))
    return style;
  const {display, position, opacity} = style;
  // a top bar paints no colour, its blur does (markTops): its text is
  // judged on the veil of the other bars, so its labels keep the same inks
  const backgroundColor = top ? getComputedStyle(document.documentElement).getPropertyValue(NAV_COLOR).trim()
    : style.backgroundColor;
  const read = {display, position, opacity, backgroundColor, backgroundImage: "none"};
  if (readings)
    readings.set(el, read);
  return read;
}

function reread() {
  if (readings)
    readings.clear();
}

// The see-through backings `tints` ([luminance, alpha], the nearest the
// text first) over `y`; under a picture (null) the nearest of them
// painting OWN_BG at least, as if opaque, else null.
function underTints(y, tints) {
  if (y === null) {
    const own = tints.find(([, a]) => a >= OWN_BG);
    return own ? own[0] : null;
  }
  return tints.reduceRight((under, [t, a]) => mixed(t, a, under), y);
}

// The luminance of the page under its layers: the root's colour over the
// glass (with `ink`, over the worst wallpaper), null if neither.
function glassUnder(ink) {
  const style = getComputedStyle(document.documentElement);
  const glass = glassOver(null);
  const a = alpha(style.backgroundColor);
  const own = a > 0 ? luminance(style.backgroundColor) : null;
  if (glass === null)
    return a >= OWN_BG ? own : null;
  // the browser mixes the root's colour over the glass in sRGB
  const over = (g) => own === null ? g : linear(a * encoded(own) + (1 - a) * encoded(g));
  const y = over(glass);
  if (!ink)
    return y;
  // over the worst wallpaper: black under a light page, white under a
  // dark one, kept on its side of DARK_BG
  return y > DARK_BG ? Math.max(over(glassOver(0)), Math.min(y, GLASS_LIGHT_MIN))
    : Math.min(over(glassOver(1)), Math.max(y, GLASS_DARK_MAX));
}

// Whether a see-through box laid over the page shows a picture under the
// middle of `el` (in it): an <img>, <video>, <canvas> or <picture> beside
// it in the stack (frame.work's hero, its headline in a layer over the
// photo), or a video player's: a box holding a <video> as large as it
// (YouTube's control bar, laid in the player; the video is moved out of
// the box until it plays, its poster set late). The text was drawn for
// that picture, not for the glass. A layer the hit test skips
// (pointer-events: none: Allbirds' hero headline, its layer over the
// photo missing from the stack) counts as passed from the top; a picture
// beside it the hit test skips too is found by its box (pictureIn:
// Stripe's bento cards, the artwork under the heading's layer).
function layerOverPicture(layer, el) {
  const under = beneath(layer, el, true);
  return under !== null && (PICTURES.has(under.localName) || picture(getComputedStyle(under)))
    || inPlayer(layer) || !!layer.parentElement && pictureIn(layer.parentElement, el) !== null;
}

function inPlayer(layer) {
  const box = layer.parentElement;
  if (!box)
    return false;
  const b = box.getBoundingClientRect();
  return [...box.getElementsByTagName("video")].some((v) => {
    const r = v.getBoundingClientRect();
    return !holds(layer, v) && r.width * r.height >= FACE * b.width * b.height;
  });
}

// The form field a box laid over the page lies on, beside it in its
// parent (a floating label, absolutely positioned over its input: Swiss
// Post's tracking field): the field's box holds its middle, null if
// none. The label is drawn over the field, on that box, not on what
// holds them both (a yellow form Dark Reader turns olive, its input
// near-black: the label was inked dark on that black).
const FIELDS_UNDER = "input:not([type=hidden]):not([type=checkbox]):not([type=radio]), textarea, select";

function fieldUnder(el) {
  const r = el.getBoundingClientRect();
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  for (const f of el.parentElement ? el.parentElement.children : []) {
    if (f === el || !f.matches(FIELDS_UNDER))
      continue;
    const b = f.getBoundingClientRect();
    if (x >= b.left && x <= b.right && y >= b.top && y <= b.bottom)
      return f;
  }
  return null;
}

// `top` (a luminance) at `a` over `under`, mixed in sRGB as the browser does.
function mixed(top, a, under) {
  return linear(a * encoded(top) + (1 - a) * encoded(under));
}

// The luminance of the page glass over a wallpaper of luminance `wall`
// (0 black, 1 white): the theme's surface (GLASS) at the tint's opacity
// (TINT); the bare surface for null, or with no tint. The light tint over
// a dark wallpaper is a mid grey, #6b7280 reading 2.9:1 on it, not 4.6:1.
// A worst case kept on the bare value's side of DARK_BG (a tint so thin
// the glass would turn tone) by GLASS_LIGHT_MIN and GLASS_DARK_MAX: the
// side picks the ink, the value how far a grey must go.
const GLASS_LIGHT_MIN = 0.2;
const GLASS_DARK_MAX = 0.16;

function glassOver(wall) {
  const style = getComputedStyle(document.documentElement);
  const y = luminance(style.getPropertyValue(GLASS).trim());
  const a = parseFloat(style.getPropertyValue(TINT));
  return y === null || wall === null || !(a >= 0 && a < 1) ? y : mixed(y, a, wall);
}

// The luminance of a bar's veil (BAR, the surface at NAV_BAR_OPACITY) over
// what is under it. A light veil shows over black, the worst of what can sit
// under it: a red thumbnail, a site's dark code window, a playing video, a
// site's scrim, the glass over a dark wallpaper. A dark veil shows over the
// page glass over the worst wallpaper (glassOver: white under it), or, with
// `worst`, over white: the worst of what scrolls under it (behind with
// `worst`). A label in a bar reads on the veil and on this too: a site's
// mid-grey links, drawn for its white header over a light section, are lifted
// to 4.5:1 (INK "soft") on the dark veil of a dark page.
function veiled(color, worst) {
  const y = luminance(color), a = alpha(color);
  if (y === null || a >= SOLID)
    return y;
  if (y > DARK_BG)
    return mixed(y, a, 0);
  const glass = glassOver(1);
  return mixed(y, a, worst ? 1 : glass === null ? y : glass);
}

// Whether `el` lies in a bar (BAR), shadow hosts included.
function inBar(el) {
  for (let p = el; p; p = up(p))
    if (p.hasAttribute(BAR))
      return true;
  return false;
}

// What is painted under a see-through fixed or sticky layer at the middle
// of `el` (in it): the topmost element there below the layer, not one of
// its ancestors (their background is the walk's next step), null if none
// or out of the window; with `unhit`, a layer with pointer-events: none
// is passed before the first element (layerOverPicture only).
function beneath(layer, el, unhit = false) {
  const r = el.getBoundingClientRect();
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  if (x < 0 || y < 0 || x >= window.innerWidth || y >= window.innerHeight)
    return null;
  let passed = unhit && getComputedStyle(layer).pointerEvents === "none";
  for (const e of stackAt(x, y)) {
    if (holds(layer, e))
      passed = true;
    else if (passed)
      return holds(e, layer) ? null : e;
  }
  return null;
}

