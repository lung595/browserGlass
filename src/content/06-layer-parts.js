// A layer's seams: a border, its own or a parent's up to the first card,
// whose every side drawn is in the layer's colour (Watson's clusters,
// 16px of the page's white down their sides, their wrapper 16px along
// its top). Drawn into the page's colour, it was as unseen as the page
// around it; on the glass it would stand as opaque strips beside the
// see-through layer: SEAM, the border see-through. Judged again after
// each pass that marks layers (markCanvas, markBands), from the layers
// marked then; a seam marked stays one while on a layer's way (its
// border reads see-through since).
const SIDES = ["Top", "Right", "Bottom", "Left"];

function seamed(el, color) {
  if (el.hasAttribute(SEAM))
    return true;
  const style = getComputedStyle(el);
  let drawn = false;
  for (const side of SIDES) {
    if (/^(none|hidden)$/.test(style["border" + side + "Style"]) || !parseFloat(style["border" + side + "Width"]))
      continue;
    if (style["border" + side + "Color"] !== color)
      return false;
    drawn = true;
  }
  return drawn;
}

function markSeams() {
  const seams = new Set();
  for (const el of marked("[" + CANVAS + "]")) {
    const color = layerColors.get(el);
    if (color === undefined)
      continue;
    for (let e = el; e && e !== document.body && e !== document.documentElement; e = e.parentElement) {
      if (e !== el && alpha(rowColor(e, getComputedStyle(e))) >= CLEAR)
        break;
      if (seamed(e, color))
        seams.add(e);
    }
  }
  for (const el of marked("[" + SEAM + "]"))
    if (!seams.has(el))
      el.removeAttribute(SEAM);
  for (const el of seams)
    if (!el.hasAttribute(SEAM))
      el.setAttribute(SEAM, "");
}

// A backdrop drawn in a canvas: one that takes no pointer events (a
// decoration, nothing to play with), at least BACKDROP_SIZE of the window
// wide and high, its pixels stretched BACKDROP_STRETCH times or more
// each way (a wash of colour, a blur, not a picture). YouTube's ambient
// mode is one: a canvas of about 110x75 pixels, scaled over the header,
// the player and the video's details, fading in to an opaque #0f0f0f
// over the glass. The walks of markCanvas never meet it (elementsFromPoint
// skips what takes no pointer events), so the canvases are looked at
// here, on a see-through page only (markCanvas calls this): a backdrop
// gets UNDER, hidden, and loses it once it no longer is one. Each canvas
// is watched once (layerSizes, canvasesWatched: observing again would
// report it again, a pass each frame): one shown later, or grown, is
// judged again.
const BACKDROP_SIZE = 0.5;
const BACKDROP_STRETCH = 4;
let canvasesWatched = new WeakSet();

function canvasBackdrop(canvas) {
  const r = canvas.getBoundingClientRect();
  return canvas.width > 0 && canvas.height > 0
    && r.width >= BACKDROP_SIZE * document.documentElement.clientWidth
    && r.height >= BACKDROP_SIZE * window.innerHeight
    && r.width >= BACKDROP_STRETCH * canvas.width && r.height >= BACKDROP_STRETCH * canvas.height
    && getComputedStyle(canvas).pointerEvents === "none";
}

function hideBackdrops() {
  for (const canvas of everywhere("canvas")) {
    if (!canvasesWatched.has(canvas)) {
      canvasesWatched.add(canvas);
      observeLayer(canvas);
    }
    if (canvasBackdrop(canvas))
      canvas.setAttribute(UNDER, "");
    else if (canvas.hasAttribute(UNDER))
      canvas.removeAttribute(UNDER);
  }
}

// The other pseudo-element of a row painted by one (fillBar), empty and
// see-through, laid under it (a lower z-index) and casting a shadow (SRF's
// sub-navigation, its wrapper's ::after): that shadow showed only past the
// row's paint, a seam across the veil once that paint is see-through. It
// is FILLED too, its shadow taken off with its background.
function shadowUnder(el, pseudo) {
  const other = pseudo === "before" ? "after" : "before";
  const top = getComputedStyle(el, "::" + pseudo), style = getComputedStyle(el, "::" + other);
  const z = (s) => parseInt(s.zIndex, 10) || 0;
  return style.content === "\"\"" && style.display !== "none" && style.boxShadow !== "none"
    && alpha(style.backgroundColor) < CLEAR && z(style) < z(top) ? other : null;
}

// A see-through layer painted by an empty ::before or ::after of its own
// covering it (FILL_COVER) in an opaque plain colour (Home Assistant's
// panel, MeteoSuisse's header band): {pseudo, color}, or null. Marked, it
// is a layer of the page's background, its pseudo-element see-through
// (FILLED).
function underPaint(el) {
  const r = el.getBoundingClientRect();
  for (const pseudo of PSEUDOS) {
    const style = getComputedStyle(el, "::" + pseudo);
    if (style.content !== "\"\"" || style.display === "none" || style.backgroundImage !== "none"
        || alpha(style.backgroundColor) < SOLID)
      continue;
    if (clipArea(style) >= FILL_COVER * r.width * r.height)
      return {pseudo, color: style.backgroundColor};
  }
  return null;
}

// Sections laid on a layer of the page's background (`layer`, below
// stack[n], the topmost element first): up from it, an element at least
// SECTION_WIDE as wide as the window, or edge to edge across a narrower
// layer (a page's column; not a panel inset on an app's surface), or a
// page column of its own near the page's colour itself (column: a
// shop's drawer down the page, beside the feed, holding a sticky list;
// not a card of the tone's colour on a hidden layer), in the
// flow (not fixed nor sticky, nor in a fixed or sticky box laid over the
// layer: a bar, a dialog, stuckOver), painting a colour near
// one of the page's (pageColors, BAR_NEAR), or a linear gradient of it
// (fade), is one more layer of that background, below the first screen
// too (markCanvas runs on scroll): CANVAS, its gradient see-through where
// it painted the page's colour (FADE): 1Password's bands in
// rgb(29, 29, 33) on its rgb(18, 20, 22) page, the solid top of its hero.
// Their colours are not added to the page's: a band near a band near the
// page is a card. The way up ends at the first element painting anything
// else (a white island, a blue band, a card) or hiding a picture
// (hidesPicture: Spotify's sections over its hero video, laid on the
// section holding it); a box of a page colour on the way (pageBox: an
// empty ad slot) is glass, CANVAS (FILL), and the walk goes on above it.
const SECTION_WIDE = 0.9;
const SECTION_EDGE = 1;

function sections(stack, n, layer) {
  const box = layer.getBoundingClientRect();
  const w = SECTION_WIDE * document.documentElement.clientWidth;
  const own = layerColors.get(layer);
  const hidden = own !== undefined && !toned(own);
  const ours = (color) => pageColor(color) || (hidden && toned(color));
  for (; n >= 0; n--) {
    const el = stack[n];
    if (el.hasAttribute(KEPT))
      break;
    const style = getComputedStyle(el);
    const color = style.backgroundColor;
    const bare = style.backgroundImage === "none";
    if (alpha(color) < CLEAR && bare)
      continue;
    if (pageBox(el, stack, n)) {
      el.setAttribute(CANVAS, FILL);
      continue;
    }
    const gradient = !bare && (el.hasAttribute(FADE) || fades(style, ours));
    const page = alpha(color) < CLEAR || (alpha(color) >= SOLID && ours(color));
    if (!page || !(bare || gradient) || !(spans(el.getBoundingClientRect(), box, w) || (pageColor(color) && column(el, color)))
        || style.position === "fixed" || style.position === "sticky" || stuckOver(el, layer) || hidesPicture(el, stack))
      break;
    if (gradient)
      fade(el, style, ours);
    if (alpha(color) >= CLEAR)
      mark(el, CANVAS);
  }
}

// Whether an element is in a fixed or sticky box (a bar, a dialog) that
// does not hold the layer: laid over the page, never one of its sections
// (Allbirds' white pill holding its links, absolute in its sticky header:
// glass, its dark links stood on the shoe photos scrolled under it).
function stuckOver(el, layer) {
  for (let e = up(el); e && e !== document.body; e = up(e))
    if (/^(fixed|sticky)$/.test(getComputedStyle(e).position))
      return !holds(e, layer);
  return false;
}

// A box of the page's colour, of any size (Heise's empty ad slots, in the
// page's grey round a label hidden until an ad loads): an element (not a
// link, a control nor a picture: NOT_FILLS; no web component) painting
// exactly one of the page's colours (pageColors) with no picture, no edge
// (a border, a shadow, a rounded corner: a card the site outlines in the
// page's colour), no text of its own (text nodes right in it: a label, a
// heading; its children may hold some), nothing showing a picture
// (BOX_MEDIA: a product tile, an ad loaded), in the flow (not in a fixed
// or sticky element: a bar's), over nothing but its own ancestors (below
// stack[n] and at its middle: overOwn, not a cover hiding the site's
// content), its colour showing (no child filling FILL_COVER of it with
// an opaque colour: the frame of IKEA's grey service card, which is the
// card markBlocks veils). It gets CANVAS (FILL), see-through as the
// page's layer; its children keep their colours.
const BOX_MEDIA = "img, picture, video, canvas, iframe, embed, object";
const CORNERS = ["TopLeft", "TopRight", "BottomRight", "BottomLeft"];

function pageBox(el, stack, n) {
  if (el.hasAttribute(KEPT) || el.hasAttribute(CANVAS) || el.shadowRoot || NOT_FILLS.has(el.localName)
      || el.localName === "a")
    return false;
  const style = getComputedStyle(el);
  if (style.backgroundImage !== "none" || alpha(style.backgroundColor) < SOLID || !pageColors.has(style.backgroundColor)
      || style.boxShadow !== "none" || CORNERS.some((c) => parseFloat(style["border" + c + "Radius"]) > 0)
      || ["Top", "Right", "Bottom", "Left"].some((side) => style["border" + side + "Style"] !== "none"
        && parseFloat(style["border" + side + "Width"]) > 0))
    return false;
  for (const node of el.childNodes)
    if (node.nodeType === Node.TEXT_NODE && node.data.trim())
      return false;
  if (el.querySelector(BOX_MEDIA))
    return false;
  const r = el.getBoundingClientRect();
  for (const kid of el.children) {
    const k = kid.getBoundingClientRect();
    if (alpha(getComputedStyle(kid).backgroundColor) >= SOLID && k.width * k.height >= FILL_COVER * r.width * r.height)
      return false;
  }
  for (let e = el; e && e !== document.body; e = up(e))
    if (/^(fixed|sticky)$/.test(getComputedStyle(e).position))
      return false;
  return stack.slice(n + 1).every((under) => holds(under, el)) && overOwn(el, r);
}

function spans(r, box, w) {
  return r.width >= w || (r.left <= box.left + SECTION_EDGE && r.right >= box.right - SECTION_EDGE);
}

function pageColor(color) {
  return [...pageColors].some((c) => near(c, color));
}

// A linear gradient of the page's colour: a background image of linear
// gradients only, each sized to fill the box (COVERS: not a line drawn
// with one, such as a link's underline in its text colour), one of their
// colours at least near one of the page's (pageColor). It gets FADE, the same gradient with the page's colours
// see-through in FADE_IMAGE (none when nothing else is left), inline: the
// glass styles paint it instead. Taken off with the page's layers.
const LINEAR = /^(repeating-)?linear-gradient\(/;
// A colour in a computed value: rgb(), or a colour space the page computes
// (Discourse's fade to color(srgb 1 1 1), an oklch() design token).
const PAINT = /\b(?:rgba?|color|hsla?|oklch|oklab|lch|lab)\([^)]*\)/g;
const COVERS = /^(auto|cover|100%)( (auto|100%))?$/;

function fades(style, ours = pageColor) {
  const image = style.backgroundImage;
  return split(image).every((part) => LINEAR.test(part)) && split(style.backgroundSize).every((s) => COVERS.test(s))
    && (image.match(PAINT) || []).some(ours);
}

function fade(el, style, ours = pageColor) {
  if (el.hasAttribute(FADE) || !fades(style, ours))
    return;
  setStyle(el, FADE_IMAGE, faded(style.backgroundImage, ours));
  el.setAttribute(FADE, "");
}

// A gradient with the page's colours see-through, none when nothing else
// is left.
function faded(image, ours) {
  const left = image.replace(PAINT, (c) => ours(c) ? "transparent" : c);
  return (left.match(PAINT) || []).some((c) => alpha(c) > 0) ? left : "none";
}

// A fade drawn by an empty ::before or ::after over text (a list fading
// out into the page's white at its foot, under its last item: Le Figaro's
// news flash): a linear gradient of the page's colour (fades), drawn for
// a page now glass, where it paints a band of that colour. The text near
// the window (markInk) is followed up to the page's layer (CANVAS) or a
// bar, each element once per pass (`seen`), and so are the elements in a
// bar (FILL_NODES each), whose fades hold no text (a row of links fading
// out under its scroll button: Tages-Anzeiger's): a pseudo-element that
// fades is named in FADE_PSEUDO, its gradient see-through where it
// painted the page's colour in FADE_IMAGE and its name
// (--browserglass-fade-after), inline: the glass styles paint it instead.
// Taken off with the page's layers (unfade). In a bar, and in a sticky
// row glass in the flow (risers), a fade into the bar's colour (barColors)
// is see-through too, a button fillBar cleared included (the arrow of
// NZZ's row of sections, fading the links out under it into black on its
// grey page), read again in the bar's colours when the text in it was
// read on the way up. One painting an opaque
// colour near the page's (pageColor) straight on the glass (onGlass: no
// background of the site's own under it) is a strip of the page's
// background left over the glass (the gutters a section draws down its
// sides in the page's colour: Tages-Anzeiger's lead story) and gets
// FILLED, see-through, as a fixed element's (markFills); one on a card or
// a band of another colour keeps its colour. So does an empty element
// beside the way up (clearStrips).
function fadePseudos(el, seen) {
  if (!pageColors.size)
    return;
  for (let p = el; p && p !== document.body && p !== document.documentElement && !seen.has(p); p = up(p)) {
    seen.add(p);
    clearPseudos(p);
    clearStrips(p);
    if (p.hasAttribute(CANVAS) || p.hasAttribute(BAR))
      break;
  }
}

function barPseudos() {
  for (const bar of [...marked("[" + BAR + "]"), ...risers]) {
    const colors = [...(barColors.get(bar) || [])];
    const ours = (color) => pageColor(color) || colors.some((c) => near(c, color));
    const kids = inside(bar);
    for (let i = 0; i < kids.length && i < FILL_NODES; i++) {
      const el = kids[i];
      if (!NOT_FILLS.has(el.localName) || el.getAttribute(CANVAS) === FILL)
        clearPseudos(el, ours, faders(el, ours));
    }
  }
}

// The colours a fade in a bar goes see-through in: the page's and the
// bar's (ours), and a plain colour on the page's side (toned) though
// neither is known (DuckDuckGo's row of tabs fading out at its edge into
// its header's grey, which a site style cleared before the bar was read):
// drawn for a surface the veil replaced, it shows as a dark strip on it.
// Not in an element holding a picture (a scrim over a photo keeps its
// shade), looked for once a fade asks; fades only (clearPseudos): a solid
// pseudo-element in such a colour may be a rule.
function faders(el, ours) {
  let pictured = null;
  return (color) => ours(color) || (toned(color)
    && !(pictured ??= !!el.querySelector(CARD_MEDIA) || /url\(/.test(getComputedStyle(el).backgroundImage)));
}

function clearPseudos(p, ours = pageColor, fadeOurs = ours) {
  const fading = p.getAttribute(FADE_PSEUDO) || "", filling = p.getAttribute(FILLED) || "";
  for (const pseudo of PSEUDOS) {
    if ((fading.includes(pseudo) && filling.includes(pseudo)) || topBlur(p, pseudo))
      continue;
    const style = getComputedStyle(p, "::" + pseudo);
    if (style.content === "none" || style.display === "none")
      continue;
    if (!fading.includes(pseudo) && fades(style, fadeOurs)) {
      setStyle(p, FADE_IMAGE + "-" + pseudo, faded(style.backgroundImage, fadeOurs));
      p.setAttribute(FADE_PSEUDO, ((p.getAttribute(FADE_PSEUDO) || "") + " " + pseudo).trim());
    }
    const color = style.backgroundColor;
    if (!filling.includes(pseudo) && alpha(color) >= SOLID && ours(color) && onGlass(p))
      p.setAttribute(FILLED, ((p.getAttribute(FILLED) || "") + " " + pseudo).trim());
  }
}

// An empty element (no element in it, no text) among the first
// FILL_NODES children of `p`, painting an opaque colour near the page's
// (pageColor) with nothing else, straight on the glass (onGlass: no
// background of the site's own under `p`) and over nothing but its own
// ancestors and the page's layers at its middle (overOwn: not a cover
// hiding the site's content) is a strip of the page's background left
// over the glass (the band a section draws over its top in the page's
// colour: Tages-Anzeiger's whitecover above each story). It gets CANVAS (FILL), see-through as a
// label on the page's layer is (label), and loses it with the page's
// layers. So does a flat icon button there (iconButton: the arrow of
// Heise's news ticker, over the headlines scrolling under it, an opaque
// square of the page's colour on the glass), its icon kept, over the
// site's content too: a control, not a cover.
function clearStrips(p) {
  const kids = layered(p);
  let glass = null;
  for (let i = 0; i < kids.length && i < FILL_NODES; i++) {
    const el = kids[i];
    if (el.shadowRoot || el.textContent.trim() || el.hasAttribute(CANVAS))
      continue;
    const style = getComputedStyle(el);
    const icon = iconButton(el, style);
    if (!icon && (el.firstElementChild || NOT_FILLS.has(el.localName)))
      continue;
    if (style.backgroundImage !== "none" || alpha(style.backgroundColor) < SOLID || !pageColor(style.backgroundColor))
      continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0)
      continue;
    if (glass === null)
      glass = onGlass(p);
    if (glass && (icon || overOwn(el, r))) {
      el.setAttribute(CANVAS, FILL);
      reread();
    }
  }
}

// A flat icon button: a button with no text (an icon, or nothing), no
// shadow and no rounded corner (a round or shadowed one floats over the
// content on purpose: a carousel's arrow over its photos).
const ICON_BUTTONS = "button, [role=button]";

function iconButton(el, style) {
  return el.matches(ICON_BUTTONS) && !el.textContent.trim() && style.boxShadow === "none"
    && CORNERS.every((c) => !(parseFloat(style["border" + c + "Radius"]) > 0));
}

// Whether `el` lies over nothing but its own ancestors and layers of the
// page's background (CANVAS: a backdrop sibling in the page's colour,
// Spiegel's band under its headlines) at the middle of its box `r`; false
// when that is out of the window (read once there).
function overOwn(el, r) {
  const x = (r.left + r.right) / 2, y = (r.top + r.bottom) / 2;
  if (x < 0 || y < 0 || x >= window.innerWidth || y >= window.innerHeight)
    return false;
  const stack = stackAt(x, y), n = stack.indexOf(el);
  if (n < 0)
    return false;
  const ancestors = new Set();
  for (let a = up(el); a; a = up(a))
    ancestors.add(a);
  return stack.slice(n + 1).every((under) => ancestors.has(under) || under.hasAttribute(CANVAS));
}

function unfade() {
  for (const el of marked("[" + FADE + "]")) {
    el.removeAttribute(FADE);
    el.style.removeProperty(FADE_IMAGE);
  }
  for (const el of marked("[" + FADE_PSEUDO + "]")) {
    el.removeAttribute(FADE_PSEUDO);
    for (const pseudo of PSEUDOS)
      el.style.removeProperty(FADE_IMAGE + "-" + pseudo);
  }
}

