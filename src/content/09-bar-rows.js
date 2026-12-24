// The shape of a bar (markBars): across the window and low, along its
// top or its bottom edge, or a sidebar.
function edgeBar(r, w, h) {
  return (r.width >= 0.6 * w && r.height <= 0.35 * h && (r.top <= EDGE || r.bottom >= h - EDGE)) || sideBar(r, w, h);
}

// Whether a see-through box holds nothing to read: no text, no picture,
// no control. An empty positioner the site leaves fixed for its popovers
// (Galaxus', sidebar-shaped) is no bar, nor stays one once emptied or
// once its popover is closed (display:none, its text and buttons still in
// the DOM): only what is shown counts.
const SHOWN_PARTS = "img, svg, video, canvas, picture, iframe, input, select, textarea, button";

function blank(el) {
  return !(texted(el) && textShown(el))
    && ![...el.querySelectorAll(SHOWN_PARTS)].some((part) => part.checkVisibility(SHOWN))
    && !(el.shadowRoot && el.shadowRoot.querySelector(SHOWN_PARTS));
}

function texted(el) {
  return !!(el.textContent.trim() || (el.shadowRoot && el.shadowRoot.textContent.trim())
    || slotted(el).some((node) => node.textContent.trim()));
}

// The sticky rows markBands made glass before they stuck (risers): one
// stuck and a bar now shows the veil; one stuck where it is no bar (not
// along an edge, nor against a bar) would be a see-through row over what
// scrolls under it, and paints its colour again, until it is in the flow
// again (markBands).
function settleRisers() {
  for (const el of risers) {
    if (!el.isConnected || el.getAttribute(CANVAS) !== FILL || !glassPage) {
      risers.delete(el);
      continue;
    }
    if (el.hasAttribute(BAR))
      continue;
    if (stuck(el)) {
      el.removeAttribute(CANVAS);
      risers.delete(el);
    } else
      fillBar(el);
  }
}

// Whether a sticky element sits at its top offset (stuck there), not
// below it in the flow; one without a top offset counts as stuck.
function stuck(el) {
  const top = parseFloat(getComputedStyle(el).top);
  return !Number.isFinite(top) || el.getBoundingClientRect().top <= top + EDGE;
}

// A sidebar's box `r` in a window `w` by `h`: most of its height, narrow,
// along its left or its right edge, at most SIDE_GUTTER off it.
function sideBar(r, w, h) {
  return r.height >= 0.6 * h && r.width <= 0.4 * w && (r.left <= SIDE_GUTTER || r.right >= w - SIDE_GUTTER);
}

// Whether a pinned element shaped as a sidebar holds the site's menus (a
// nav, role=navigation, on it or in it): chrome, veiled though see-through.
function navSide(el, w, h) {
  return sideBar(el.getBoundingClientRect(), w, h) && (siteChrome(el) || siteMenus(el));
}

// A bar tucked under a higher one (BBC's row of sections, slid up under
// its compact masthead once scrolled): the site hid it behind that bar's
// opaque fill, which the veil made see-through, so its links printed over
// the masthead's logo in a second veil band. The part the higher bar
// covers is clipped away (TUCK, the px cut from its top or its bottom
// inline in TUCK_SIDES), what hangs out of its box below the cut (a menu
// dropping from it) kept. Covered: the higher bar spans the row's width
// and its shown top (or bottom) edge, more than EDGE into it; the higher
// one is the first of the two hit at the middle of their overlap (a row
// clipped there already is not hit). Rows stacked side by side (SRF's,
// MDN's) do not overlap: they stay whole.
const TUCK_SIDES = ["--browserglass-tuck-top", "--browserglass-tuck-bottom"];

function tuckBars(bars, rows, w, h) {
  const cuts = new Map();
  for (const low of bars.concat(rows)) {
    const r = low.getBoundingClientRect();
    const top = Math.max(r.top, 0), bottom = Math.min(r.bottom, h);
    const cut = [0, 0];
    for (const high of bars) {
      const a = high.getBoundingClientRect();
      if (high === low || a.left > Math.max(r.left, 0) + EDGE || a.right < Math.min(r.right, w) - EDGE)
        continue;
      const fromTop = a.top <= top + EDGE && a.bottom > top + EDGE;
      if (!(fromTop || (a.bottom >= bottom - EDGE && a.top < bottom - EDGE)) || !above(high, low, a, r, w, h))
        continue;
      if (fromTop)
        cut[0] = Math.max(cut[0], Math.ceil(a.bottom - r.top));
      else
        cut[1] = Math.max(cut[1], Math.ceil(r.bottom - a.top));
    }
    if (cut[0] || cut[1])
      cuts.set(low, cut);
  }
  for (const el of marked("[" + TUCK + "]"))
    if (!cuts.has(el))
      el.removeAttribute(TUCK), cutSides(el, [0, 0]);
  for (const [el, cut] of cuts) {
    cutSides(el, cut);
    el.setAttribute(TUCK, "");
  }
}

// The sticky rows that are no bar tucked under one (Ricardo's category
// row, stuck at 74px under a 131px header, see-through): the site hid
// them behind that bar's opaque fill, and their text now prints over the
// bar's search field through the veil. Under OVER_LINES lines across each
// bar, the first element held there (sticky or fixed) under the bar, not
// its own nor one of its ancestors, is cut as a tucked bar is (tuckBars);
// one cut already is kept while held, as clipped it is hit no more.
function tuckedRows(bars, pinned) {
  const rows = new Set(marked("[" + TUCK + "]").filter((el) => !el.hasAttribute(BAR) && pinned(el)));
  for (const bar of bars) {
    const r = bar.getBoundingClientRect();
    for (let j = 0; j < OVER_LINES; j++)
      for (let i = 0; i < GRID; i++) {
        const y = Math.max(r.top + (j + 0.5) * r.height / OVER_LINES, 0);
        let under = false;
        for (const el of stackAt(r.left + (i + 0.5) * r.width / GRID, y)) {
          if (el === document.documentElement || el === document.body || (under && holds(el, bar)))
            break;
          if (holds(bar, el)) {
            under = true;
            continue;
          }
          if (!under)
            continue;
          const row = heldRow(el, bar, pinned);
          if (row && row.getBoundingClientRect().top >= r.top - EDGE)
            rows.add(row);
          break;
        }
      }
  }
  return [...rows];
}

// The element held (sticky or fixed) that `el` is in, short of the
// ancestors of `bar`; none for a bar.
function heldRow(el, bar, pinned) {
  for (let e = el; e && e !== document.body && !holds(e, bar); e = up(e))
    if (pinned(e))
      return e.hasAttribute(BAR) ? null : e;
  return null;
}

// Whether bar `a` (box `ra`) is drawn over bar `b` (box `rb`) where they
// overlap: the first of the two hit there, or `b` not hit at all once cut.
function above(a, b, ra, rb, w, h) {
  const x = (Math.max(ra.left, rb.left, 0) + Math.min(ra.right, rb.right, w)) / 2;
  const y = (Math.max(ra.top, rb.top, 0) + Math.min(ra.bottom, rb.bottom, h)) / 2;
  for (const el of stackAt(x, Math.min(Math.max(y, 0), h - 1))) {
    if (holds(a, el))
      return true;
    if (holds(b, el))
      return false;
  }
  return b.hasAttribute(TUCK);
}

function cutSides(el, cut) {
  TUCK_SIDES.forEach((name, i) => {
    const value = cut[i] ? cut[i] + "px" : "";
    if (el.style.getPropertyValue(name) !== value)
      value ? setStyle(el, name, value) : el.style.removeProperty(name);
  });
}

// The bars at the top of the window or of a pane: fixed or sticky, in the
// upper half, no sidebar. BAR is "top" and the name of the pseudo-element
// the glass styles draw their fading blur on, behind the bar's content
// (browserglass.py, _TOP_RULE); every other bar and the floating layers
// keep BAR "", the plain veil, and so does a bar whose two pseudo-elements
// the site draws something with. Rows stacked at the top (a masthead and
// the row stuck under it) share one fade, each drawing its own slice of it
// (TOP_PARTS, inline), only the lowest reaching below its box: no row's
// blur lies over another row's text.
const TOP = "top";
const TOP_REACH = 1.25;
const TOP_PARTS = ["--browserglass-top-height", "--browserglass-top-size", "--browserglass-top-offset"];

function markTops(bars, pinned, w, h) {
  const stacks = [];
  const boxes = bars.map((el) => [el, el.getBoundingClientRect()]).sort((a, b) => a[1].top - b[1].top);
  for (const [el, r] of boxes) {
    const pseudo = r.top < h / 2 && r.bottom < h - EDGE && !sideBar(r, w, h) && pinned(el) ? freePseudo(el) : null;
    const value = pseudo ? TOP + " " + pseudo : "";
    if (el.getAttribute(BAR) !== value) {
      el.setAttribute(BAR, value);
      snap(el);
    }
    if (!pseudo)
      continue;
    clearSheer(el, r);
    const stack = stacks.find((s) => r.top <= s.bottom + EDGE
      && ((s.left <= r.left + EDGE && s.right >= r.right - EDGE) || (r.left <= s.left + EDGE && r.right >= s.right - EDGE)));
    if (stack) {
      stack.rows.push([el, r]);
      stack.bottom = Math.max(stack.bottom, r.bottom);
    } else
      stacks.push({top: r.top, bottom: r.bottom, left: r.left, right: r.right, rows: [[el, r]]});
  }
  for (const el of marked("[" + SHEER + "]")) {
    const bar = outer(el, "[" + BAR + "]");
    if (!(bar || el).matches("[" + BAR + "~=" + TOP + "]"))
      el.removeAttribute(SHEER);
  }
  for (const {top, bottom, rows} of stacks) {
    // a row cutting what hangs out of it (overflow): the fade ends in it
    const cut = rows.some(([el, r]) => r.bottom >= bottom && getComputedStyle(el).overflowY !== "visible");
    const size = (cut ? 1 : TOP_REACH) * (bottom - top);
    for (const [el, r] of rows) {
      const parts = [r.bottom < bottom ? r.height : top + size - r.top, size, top - r.top];
      TOP_PARTS.forEach((name, i) => {
        if (cut || rows.length > 1)
          setStyle(el, name, Math.round(parts[i]) + "px");
        else if (el.style.getPropertyValue(name))
          el.style.removeProperty(name);
      });
    }
  }
}

// The tallest line (px) a site draws along its bar's bottom with a box or a
// pseudo-element instead of a border.
const LINE = 2;

// What the site paints across a top bar (box `box`) with an edge of its own
// (SHEER, the parts named: browserglass.py): a blur (YouTube's 48px layer
// behind its masthead), also in an empty layer reaching below the bar, a
// see-through fill, a line or a shadow at the bar's bottom. Kept while the
// bar is at the top: once cleared, the site's own is no longer read.
function clearSheer(bar, box) {
  const kids = [bar, ...inside(bar)];
  for (let i = 0; i < kids.length && i < FILL_NODES; i++) {
    const el = kids[i];
    if (NOT_FILLS.has(el.localName) || el.matches(FIELD_BOXES) || el.hasAttribute(KEPT))
      continue;
    const r = el.getBoundingClientRect();
    if (r.width < FILL_COVER * box.width || !r.height || r.top < box.top - EDGE || r.top > box.bottom)
      continue;
    const style = getComputedStyle(el), a = alpha(style.backgroundColor);
    const blur = style.backdropFilter !== "none", inBox = within(r, box);
    const parts = new Set((el.getAttribute(SHEER) || "").split(" ").filter(Boolean));
    if (el !== bar) {
      if ((inBox && (blur || (a >= OWN_BG && a < SOLID))) || (blur && !texted(el) && r.height <= 2 * box.height))
        parts.add("fill");
      if (r.height <= LINE && Math.abs(r.bottom - box.bottom) <= EDGE && a >= OWN_BG)
        parts.add("fill");
      if (inBox && Math.abs(r.bottom - box.bottom) <= EDGE
          && (parseFloat(style.borderBottomWidth) > 0 || style.boxShadow !== "none"))
        parts.add("line");
    }
    if (inBox)
      for (const pseudo of PSEUDOS) {
        const s = getComputedStyle(el, "::" + pseudo);
        if (topBlur(el, pseudo) || s.content === "none")
          continue;
        const line = parseFloat(s.height) <= LINE && parseFloat(s.width) >= FILL_COVER * box.width
          && Math.abs(r.bottom - box.bottom) <= EDGE && Math.abs(parseFloat(s.bottom)) <= EDGE;
        if (s.backdropFilter !== "none" || line)
          parts.add(pseudo);
      }
    const value = [...parts].join(" ");
    if (value && el.getAttribute(SHEER) !== value)
      el.setAttribute(SHEER, value);
  }
}

// The pseudo-element of a bar free for its blur (kept once chosen): one
// the site does not use, else an empty one with no picture; null if none.
function freePseudo(el) {
  const had = el.getAttribute(BAR).split(" ")[1];
  if (had)
    return had;
  const styles = PSEUDOS.map((p) => getComputedStyle(el, "::" + p));
  const free = styles.findIndex((s) => s.content === "none");
  return PSEUDOS[free >= 0 ? free : styles.findIndex((s) => /^"\s*"$/.test(s.content)
    && s.backgroundImage === "none" && s.maskImage === "none")] || null;
}

// Whether `pseudo` of `el` is a top bar's blur, no paint of the site's.
function topBlur(el, pseudo) {
  return (el.getAttribute(BAR) || "").split(" ")[1] === pseudo;
}

// The rows of a bar in its own colour: a marked bar shows the veil, not
// its background, but a child painting that colour over BAR_SHARE of it,
// or as tall as it (a cell: ARTE's language menu), or as wide as it (a
// block of links at the top of a side column: Docker's docs), inside it
// (not a menu dropping out of it), stays an opaque band over the veil
// (MDN's row of links above the breadcrumbs, a list of links across the
// middle of ARTE's), and so do the parts of such a row in that colour,
// small as they are (each link of ARTE's list), if shown: a menu hidden
// in the row (MDN's panels, 0 by 0 until opened) keeps its colour, and so
// does a field's box or a control (FIELD_BOXES, or holding one: a search
// field, a toggle's track), its own box kept on the veil. Its colour is
// that of the bar, read before the veil (painted: its own, or that of the
// layer backing it), or the page's (pageColors), within BAR_NEAR on each
// channel (MDN's rows, two dark greys 11 apart): the child gets CANVAS
// (FILL), see-through. A row painted by an empty pseudo-element of its
// own (underPaint: SRF's sub-navigation, its wrapper's ::before at a
// negative z-index) gets FILLED instead, that pseudo-element see-through.
// A layer laid behind the bar's content (a negative z-index) that holds
// text and that a sibling covers (underlay) hid that text by design:
// ARTE's skip links, under a header the glass styles clear. Cleared, it would show them over the bar's links: it gets UNDER
// instead, hidden until the focus enters it (the site brings it forward,
// opaque, to show a skip link). A button as tall as the bar (BAR_BUTTON
// of its height: a slider's arrow at the end of NZZ's row of sections)
// painting that colour is cleared too: its icon and its border keep its
// shape, not an opaque square of the bar's colour on the veil. A low band
// of the page's background (a layer as wide as the window, at most
// BAND_LOW of its height: Heise's header) is filled the same way, in its
// own colour (markBands: a row in it, holding an icon, which the grid of
// markCanvas leaves as a box), and so is a row stuck later (risers). Only
// on a see-through page (glassPage),
// as the fills of markFills. A surface kept for the text on it (KEPT:
// BBC's dark cookie banner, its light text read before the box it covers
// was a bar, a banner inserted late) is the site's own, not the bar's
// paint: neither filled nor read as the bar's colour (painted), or it
// turns see-through and its text is inked over what scrolls under it.
const BAR_SHARE = 0.3;
const BAR_NEAR = 16;
const FIELD_BOXES = "input:not([type=hidden]), button, [role=button], select, textarea";
const BAR_BUTTON = 0.9;
const BAND_LOW = 0.35;
const barColors = new WeakMap();
const risers = new Set();
let glassPage = false;

// The colours a bar paints itself: its own, that of a child covering it
// (not one kept for its text), or of an empty pseudo-element covering
// either (paintOf).
function painted(bar) {
  const colors = [];
  const r = bar.getBoundingClientRect();
  for (const el of [bar, ...layered(bar)]) {
    if (el.hasAttribute(KEPT))
      continue;
    const k = el.getBoundingClientRect();
    const paint = paintOf(el);
    if (paint && k.width * k.height >= FILL_COVER * r.width * r.height)
      colors.push(paint.color);
  }
  return colors;
}

// What paints an element: its own opaque colour ({pseudo: null, color}),
// or an empty ::before or ::after of its own covering it (underPaint:
// SRF's sub-navigation, painted by its wrapper's ::before at z-index -1),
// or null.
function paintOf(el) {
  const color = getComputedStyle(el).backgroundColor;
  return alpha(color) >= SOLID ? {pseudo: null, color} : underPaint(el);
}

// The sRGB channels (0-255) of a computed colour, null if unknown. The
// computed value keeps the page's colour space (oklch() design tokens):
// one other than rgb() is read through a canvas, whose fill comes back in
// sRGB (#rrggbb, or rgba() when see-through). The array is shared: read only.
let palette = null;

function channels(color) {
  return readOnce(channelsRead, color, readChannels);
}

function readChannels(color) {
  let m = /^rgba?\(([^)]*)\)/.exec(color);
  if (m)
    return m[1].split(/[\s,/]+/).slice(0, 3).map(parseFloat);
  if (!/^[a-z-]+\(/.test(color))
    return null;
  palette = palette || document.createElement("canvas").getContext("2d");
  palette.fillStyle = "rgba(0, 0, 0, 0)";
  palette.fillStyle = color;
  const fill = palette.fillStyle;
  if ((m = /^#(..)(..)(..)$/.exec(fill)))
    return m.slice(1).map((h) => parseInt(h, 16));
  return fill === "rgba(0, 0, 0, 0)" ? null : channels(fill);
}

function near(a, b) {
  const x = channels(a), y = channels(b);
  return !!x && !!y && x.every((c, i) => Math.abs(c - y[i]) <= BAR_NEAR);
}

function barRow(r, box) {
  return r.width * r.height >= BAR_SHARE * box.width * box.height;
}

function within(r, box) {
  return r.top >= box.top - EDGE && r.bottom <= box.bottom + EDGE
    && r.left >= box.left - EDGE && r.right <= box.right + EDGE;
}

// Whether a row of a see-through bar (BAR_SHARE of it, inside it, shown)
// paints the page's colour, or did before it was filled.
function pageRow(bar) {
  const box = bar.getBoundingClientRect();
  const kids = inside(bar);
  for (let i = 0; i < kids.length && i < FILL_NODES; i++) {
    const el = kids[i];
    const r = el.getBoundingClientRect();
    if (NOT_FILLS.has(el.localName) || !barRow(r, box) || !within(r, box))
      continue;
    const color = getComputedStyle(el).backgroundColor;
    if ((el.getAttribute(CANVAS) === FILL || (alpha(color) >= SOLID && pageColor(color)))
        && el.checkVisibility({visibilityProperty: true, opacityProperty: true}))
      return true;
  }
  return false;
}

function underlay(el) {
  const style = getComputedStyle(el);
  if (style.position === "static" || !(parseInt(style.zIndex, 10) < 0) || !el.textContent.trim())
    return false;
  const r = el.getBoundingClientRect();
  for (const sib of (el.parentElement || el.parentNode).children) {
    const s = sib.getBoundingClientRect();
    if (sib !== el && s.width * s.height >= FILL_COVER * r.width * r.height)
      return true;
  }
  return false;
}

function fillBar(bar, colors = [...pageColors, ...(barColors.get(bar) || [])]) {
  const box = bar.getBoundingClientRect();
  const kids = drawnIn(bar);
  for (let i = 0; i < kids.length && i < FILL_NODES; i++) {
    const el = kids[i];
    if (el.hasAttribute(KEPT) || el.closest("[" + UNDER + "]"))
      continue;
    const r = el.getBoundingClientRect();
    const band = barRow(r, box) || r.height >= FILL_COVER * box.height || r.width >= FILL_COVER * box.width;
    if (el.hasAttribute(CANVAS)) {
      // a row see-through already: what its gradient left goes too
      if (band && within(r, box) && fades(getComputedStyle(el), () => true))
        clearGradient(el);
      continue;
    }
    if (NOT_FILLS.has(el.localName) && !(el.localName === "button" && r.height >= BAR_BUTTON * box.height))
      continue;
    // a row painted by a pseudo-element of its own: that one see-through
    const style = getComputedStyle(el), color = style.backgroundColor;
    const paint = alpha(color) >= SOLID ? {pseudo: null, color} : band ? underPaint(el) : null;
    // a row across it painted by a linear gradient alone (its colour
    // cleared by a style), as rowColors takes an opaque one: see-through
    if (!paint && r.width >= FILL_COVER * box.width && within(r, box) && !el.matches(BRANDS)
        && fades(style, () => true))
      clearGradient(el);
    if (!paint || !colors.some((c) => near(c, paint.color)))
      continue;
    // a part of a filled row, unless a field's box or a control
    const row = band
      || (holds(bar, outer(el, "[" + CANVAS + "]")) && !el.matches(FIELD_BOXES) && !el.querySelector(FIELD_BOXES));
    if (!row || !r.width || !r.height || !within(r, box)
        || !el.checkVisibility({visibilityProperty: true, opacityProperty: true}))
      continue;
    const had = el.getAttribute(FILLED) || "";
    if (paint.pseudo) {
      const names = [paint.pseudo, shadowUnder(el, paint.pseudo)].filter((p) => p && !had.includes(p));
      if (names.length)
        el.setAttribute(FILLED, (had + " " + names.join(" ")).trim());
    } else if (underlay(el))
      el.setAttribute(UNDER, "");
    else
      el.setAttribute(CANVAS, FILL);
  }
}

// The elements drawn inside `el` (inside), those the slots of its shadow
// tree show from the page too (a popup's list, slotted into its card).
function drawnIn(el) {
  const kids = inside(el);
  for (const node of [el, ...kids].flatMap(slotted))
    if (node.nodeType === Node.ELEMENT_NODE)
      kids.push(node, ...inside(node));
  return kids;
}

// A floating layer's or a side drawer's sections in a colour of their own
// (NZZ's navy sections in its white drawer): across it (FILL_COVER of its
// width), SECTION_MIN tall at least, in an opaque colour, no picture, not
// a control nor a link, their top in its box (the rest may scroll on
// below it). They are see-through (CANVAS FILL): one veil, not the
// site's slab on it. Under a light tone, a dark row of text across it, of
// any height (MDN's navy title row in its light mega menu), is one too.
const SECTION_MIN = 96;

function fillSections(layer) {
  const box = layer.getBoundingClientRect();
  const kids = drawnIn(layer);
  for (let i = 0; i < kids.length && i < FILL_NODES; i++) {
    const el = kids[i];
    if (el.hasAttribute(CANVAS) || el.hasAttribute(KEPT) || NOT_FILLS.has(el.localName)
        || el.matches(FIELD_BOXES + ", a"))
      continue;
    const r = el.getBoundingClientRect();
    if (r.width < FILL_COVER * box.width || !r.height || r.left < box.left - EDGE
        || r.right > box.right + EDGE || r.top < box.top - EDGE || r.top > box.bottom)
      continue;
    const style = getComputedStyle(el);
    if (style.backgroundImage === "none" && alpha(style.backgroundColor) >= SOLID
        && (r.height >= SECTION_MIN || darkRow(el, style)) && el.checkVisibility(SHOWN))
      el.setAttribute(CANVAS, FILL);
  }
}

// A row painting a dark colour of its own, holding text, under a light tone.
function darkRow(el, style) {
  return tone === "light" && isLight(style.backgroundColor) === false && !!el.textContent.trim();
}

// A row of a bar made see-through: its linear gradient over its colour
// goes too (Python's menu row, a lighter blue fading into its header's),
// one veil. Taken off with the page's layers (unfade).
function clearGradient(el) {
  setStyle(el, FADE_IMAGE, "none");
  el.setAttribute(FADE, "");
}

