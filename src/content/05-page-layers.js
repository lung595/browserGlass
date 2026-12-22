// The parent an element is drawn in: the slot it is assigned to in a
// shadow tree, its parent, or the host at the top of a shadow tree.
function up(el) {
  return el.assignedSlot || el.parentElement || (el.parentNode && el.parentNode.host) || null;
}

// The open shadow trees met by shownText, so that their marks are found
// and taken off again (marked).
const shadows = new Set();

// The elements matching `selector` in the document and in the shadow
// trees met, those of hosts gone from the page forgotten.
function marked(selector) {
  const found = [...document.querySelectorAll(selector)];
  for (const tree of shadows)
    tree.host.isConnected ? found.push(...tree.querySelectorAll(selector)) : shadows.delete(tree);
  return found;
}

// The elements matching `selector` in the body and in the shadow trees
// met (the passes over icons, pictures and glyphs, which keep those near
// the window before counting them against their budgets: a long page's
// thousands of far pictures would use them up, and its footer logos or a
// QR code near the window late in the document were never judged).
function everywhere(selector) {
  const found = [...document.body.querySelectorAll(selector)];
  for (const tree of shadows)
    if (tree.host.isConnected)
      found.push(...tree.querySelectorAll(selector));
  return found;
}

// The elements at a point, the topmost first, as elementsFromPoint lists
// them, with the open shadow trees of the hosts there opened (at most
// SHADOW_HOSTS a point): a web component's header, band or button in its
// place, above its host, rather than the host alone (the document's list
// stops at the host). Its trees are met (shadows). A host listed twice
// (its own box, and a fixed part of its tree on top) is kept at its last
// place, under its tree.
const SHADOW_HOSTS = 8;

// The stacks of one layer pass (stackMemo, cleared when the pass changes
// what a hit test meets: tucked bars): a point probed by two of its
// sub-passes is hit-tested once.
let stackMemo = null;

function stackAt(x, y) {
  if (!stackMemo)
    return stackAtNow(x, y);
  const key = x + "," + y;
  let stack = stackMemo.get(key);
  if (!stack)
    stackMemo.set(key, stack = stackAtNow(x, y));
  return stack.slice();
}

function stackAtNow(x, y) {
  let stack = document.elementsFromPoint(x, y);
  const opened = new Set();
  for (let n = 0; n < stack.length && opened.size < SHADOW_HOSTS; n++) {
    const host = stack[n], tree = host.shadowRoot;
    if (!tree || opened.has(host))
      continue;
    opened.add(host);
    shadows.add(tree);
    // the tree's own elements, laid above the next element of the stack
    // its list shows, or above the host (Firefox lists the tree's alone)
    const merged = [...stack];
    let held = [];
    for (const el of tree.elementsFromPoint(x, y)) {
      if (el.getRootNode() === tree) {
        held.push(el);
        continue;
      }
      const at = merged.indexOf(el);
      if (at >= 0 && held.length) {
        merged.splice(at, 0, ...held);
        held = [];
      }
    }
    merged.splice(merged.indexOf(host), 0, ...held);
    stack = merged.filter((el, i) => merged.lastIndexOf(el) === i);
    n = -1;
  }
  return stack;
}

// Whether `b` is drawn inside `a`, across shadow trees and slots (up).
function holds(a, b) {
  for (let e = b; e; e = up(e))
    if (e === a)
      return true;
  return false;
}

// The nearest element up from `el` (itself not included), across shadow
// trees and slots, that matches `selector`, or null.
function outer(el, selector) {
  for (let e = up(el); e; e = up(e))
    if (e.matches(selector))
      return e;
  return null;
}

// The elements inside `el`, those of its own open shadow tree too (a web
// component painting itself).
function inside(el) {
  const kids = [...el.querySelectorAll("*")];
  if (el.shadowRoot)
    kids.push(...el.shadowRoot.querySelectorAll("*"));
  return kids;
}

// The children `el` is drawn with: its own, and those of its shadow tree.
function layered(el) {
  return el.shadowRoot ? [...el.children, ...el.shadowRoot.children] : [...el.children];
}

// The alpha (0-1) of a computed colour; 1 when unknown.
function alpha(color) {
  return readOnce(alphas, color, readAlpha);
}

function readAlpha(color) {
  if (color === "transparent")
    return 0;
  const m = /\(([^)]*)\)/.exec(color);
  if (!m)
    return 1;
  const args = m[1].trim().split(/[\s,/]+/);
  const last = args[/^color\(/.test(color) ? 4 : 3];
  return last === undefined ? 1 : last.endsWith("%") ? parseFloat(last) / 100 : parseFloat(last);
}

// The page's own background: when the root and the body are see-through
// (the generic style; the root under the tone tint counts, tinted), the
// lowest layer under a grid of points that paints an opaque background
// colour (not a dialog's dimming) and covers most of
// the window (often a fixed full-window container) gets CANVAS, unless it
// is fixed, or inside a fixed element, over other content of the page (a
// dialog, a cookie banner): the glass styles make that colour transparent;
// the cards and panels drawn over it keep theirs. On a darkened page every
// such large layer does, except fixed ones (dialogs). A layer loses CANVAS
// once smaller, and all do once the root or the body paints a background
// again. The colours of the layers marked are the page's colours
// (pageColors, for markFills).
// Such a layer need not span the window's width: a page column (a feed
// centred in the window, the pane right of an app's menu, a side panel
// down to the bottom) is one too (column), and so is a column built of
// rows of one colour (pile: Watson's clusters), every row marked. Off
// such a layer, a box of a page colour (pageBox: Heise's empty ad slots,
// narrower than the window) is glass too, CANVAS (FILL).
// The grid has a row more along the window's bottom edge, GRID_EDGE px
// in: a band in view only below the grid's last row (a section just under
// the first screen) is found before any scroll. On that row, what a fixed
// or sticky element holds is left to the bars (a cookie banner, a bottom
// bar). None along the top edge of a dark page: a band above the first
// row at the top of the page is the site's header (GitHub's), solid as
// the site drew it. On a light page Dark Reader leaves alone, a row
// along the top edge too: a strip there near the page's white (Zalando's
// service links in rgb(241, 241, 241)) is a band of the page, now glass,
// as Dark Reader's darkened strips are (markBlocks), not an opaque grey
// band over the light glass.
const GRID = 5;
const GRID_EDGE = 2;
const CLEAR = 0.5;
const SOLID = 0.99;
const FILL = "fill";
const pageColors = new Set();
const layerColors = new WeakMap();

// A marked element is watched: its size changes (or its removal, a view
// swapped) look again.
function mark(el, attr) {
  el.setAttribute(attr, "");
  observeLayer(el);
}

// Whether an element covers most of the window: a layer of the page's
// background, not a card or a panel drawn over it.
function large(el) {
  const r = el.getBoundingClientRect();
  return r.width >= 0.9 * document.documentElement.clientWidth && r.height >= 0.6 * window.innerHeight;
}

// Whether an element's background colour is still fading (a transition
// running: the site's own colour coming back once Dark Reader is off): a
// colour in between, no page layer's yet; a later pass decides.
function fading(el) {
  return el.getAnimations().some((a) => a instanceof CSSTransition && a.transitionProperty === "background-color"
    && a.playState === "running");
}

// A page column or an app's surface: as tall as most of the window
// (COLUMN_TALL) and down to its bottom (COLUMN_GAP), though narrower, or
// a band across the window's width, though low (a site's second menu
// row), in
// a plain colour (at most COLUMN_CHROMA of chroma: not a coloured band)
// on the page's side (darker than COLUMN_DARK on a dark page, lighter
// than COLUMN_LIGHT on a light one), with no picture filling it (a
// background image, a player, a map: COLUMN_MEDIA over half its visible
// part). The cards and panels laid on it keep their colours. It keeps
// the mark while it stays that tall or wide (tall, wide), as large()
// layers do.
const COLUMN_TALL = 0.75;
const COLUMN_GAP = 0.05;
const COLUMN_CHROMA = 0.1;
const COLUMN_DARK = 0.05;
const COLUMN_LIGHT = 0.6;
const COLUMN_MEDIA = "video, canvas, iframe, embed, object";

function tall(el) {
  const run = pile(el);
  return run.bottom - run.top >= COLUMN_TALL * window.innerHeight;
}

// A column built of rows: the siblings stacked with `el` in the flow
// (Watson's clusters, each a row of the feed in the page's colour, edge
// to edge down its see-through column), each painting its opaque colour
// with no picture, as wide and at the same place (within SECTION_EDGE),
// starting where the one above ends. The run is judged as one box (tall,
// column): {rows, top, bottom}, one row for an element on its own. Read
// once per pass (piles, emptied once the pass is done). A row already
// made glass counts with the colour it painted (layerColors), so the
// pile it was marked with keeps it marked.
const piles = new Map();

function rowColor(el, style) {
  return el.hasAttribute(CANVAS) && layerColors.has(el) ? layerColors.get(el) : style.backgroundColor;
}

function pile(el) {
  if (piles.has(el))
    return piles.get(el);
  if (!piles.size)
    queueMicrotask(() => piles.clear());
  const style = getComputedStyle(el), r = el.getBoundingClientRect();
  const run = {rows: [el], top: r.top, bottom: r.bottom};
  const color = rowColor(el, style);
  if (alpha(color) >= SOLID && style.backgroundImage === "none" && !LAID_OVER.has(style.position)) {
    const row = (e) => {
      const s = getComputedStyle(e), b = e.getBoundingClientRect();
      if (s.display === "none")
        return null;
      return rowColor(e, s) === color && s.backgroundImage === "none" && !LAID_OVER.has(s.position)
        && Math.abs(b.left - r.left) <= SECTION_EDGE && Math.abs(b.right - r.right) <= SECTION_EDGE ? b : false;
    };
    for (let e = el.previousElementSibling; e; e = e.previousElementSibling) {
      const b = row(e);
      if (b === false || (b && Math.abs(b.bottom - run.top) > SECTION_EDGE))
        break;
      if (b)
        run.rows.unshift(e), run.top = b.top;
    }
    for (let e = el.nextElementSibling; e; e = e.nextElementSibling) {
      const b = row(e);
      if (b === false || (b && Math.abs(b.top - run.bottom) > SECTION_EDGE))
        break;
      if (b)
        run.rows.push(e), run.bottom = b.bottom;
    }
  }
  for (const e of run.rows)
    piles.set(e, run);
  return run;
}

function wide(el) {
  return el.getBoundingClientRect().width >= 0.9 * document.documentElement.clientWidth;
}

// The part of a box inside the window, in px².
function seen(r, w, h) {
  return Math.max(0, Math.min(r.right, w) - Math.max(r.left, 0))
    * Math.max(0, Math.min(r.bottom, h) - Math.max(r.top, 0));
}

function column(el, color) {
  const h = window.innerHeight;
  // a sticky band is a bar once stuck (markBars), solid until then, or
  // glass in a plain colour (markBands: risers); a field's own box is none
  const band = wide(el) && getComputedStyle(el).position !== "sticky" && !fieldBox(el);
  return (band || (tall(el) && pile(el).bottom >= (1 - COLUMN_GAP) * h)) && plain(el, color) && !stuckSide(el);
}

// A text field's own box: a field across FIELD_SHARE of its width at least
// (a chat's composer, as wide as a narrow window makes it), which keeps its
// fill (the field stands out from the glass), never a band of the page.
const FIELD_SHARE = 0.6;
const TEXT_FIELDS = "textarea, input:not([type]), input[type=text], input[type=search], [contenteditable=''],"
  + " [contenteditable=true], [contenteditable=plaintext-only]";

function fieldBox(el) {
  const w = el.getBoundingClientRect().width;
  for (const field of el.querySelectorAll(TEXT_FIELDS))
    if (field.getBoundingClientRect().width >= FIELD_SHARE * w)
      return true;
  return false;
}

// Whether an element is, or is in, a sticky side column along the
// window's left or right edge (sideBar): the window's bar (markBars:
// Docker's docs' navigation under its header), never a layer of the
// page, whichever of the two passes meets it first.
function stuckSide(el) {
  const w = document.documentElement.clientWidth, h = window.innerHeight;
  for (let e = el; e && e !== document.body; e = up(e))
    if (getComputedStyle(e).position === "sticky" && sideBar(e.getBoundingClientRect(), w, h))
      return true;
  return false;
}

// A plain colour on the page's side (COLUMN_CHROMA, COLUMN_DARK,
// COLUMN_LIGHT), no picture filling the element (COLUMN_MEDIA), outside
// anything fixed. A panel on a layer (a block, a card) may be tinted a
// little more, up to `most` of chroma (BLOCK_CHROMA). With `lines`, a
// background image of thin lines only (picture: the gradients a design
// system draws its borders with, the French state's DSFR tiles) is no
// picture.
function plain(el, color, most = COLUMN_CHROMA, lines = false) {
  const w = document.documentElement.clientWidth, h = window.innerHeight;
  const r = el.getBoundingClientRect();
  const style = getComputedStyle(el);
  if (!toned(color, most) || (lines ? picture(style) : style.backgroundImage !== "none"))
    return false;
  // a fixed side panel is the window's bar (markBars), not the page's
  for (let e = el; e && e !== document.body; e = up(e))
    if (getComputedStyle(e).position === "fixed")
      return false;
  const area = seen(r, w, h);
  for (const media of el.querySelectorAll(COLUMN_MEDIA))
    if (seen(media.getBoundingClientRect(), w, h) >= 0.5 * area)
      return false;
  return true;
}

// A plain colour on the page's side: at most COLUMN_CHROMA of chroma (or
// `most`), darker than COLUMN_DARK on a dark page, lighter than
// COLUMN_LIGHT on a light one. The colour may be in any space the page
// computes (channels: PyPI's color(srgb ...) cards, mixed in CSS).
// Panels on a layer (markBlocks, markCards) may be tinted up to
// BLOCK_CHROMA: PyPI's #f2f8fb cards, rgb(12, 30, 39) once Dark Reader
// darkens them.
const BLOCK_CHROMA = 0.12;

function toned(color, most = COLUMN_CHROMA) {
  const c = channels(color), y = luminance(color);
  if (tone === null || !c || y === null)
    return false;
  return (Math.max(...c) - Math.min(...c)) / 255 <= most
    && (tone === "dark" ? y <= COLUMN_DARK : y >= COLUMN_LIGHT);
}

// The root painted by the tone tint only (the glass of a page whose tone
// is not the theme's: a dark app under a light theme): see-through glass
// of the other mode, not a background of the page's own.
function tinted(root) {
  const measured = root.getAttribute(TONE);
  return measured !== null && (measured === "dark") !== window.matchMedia("(prefers-color-scheme: dark)").matches
    && alpha(getComputedStyle(root).backgroundColor) < SOLID;
}

// Whether `el` hides a large picture of the site's own that it does not
// hold, shown (one of PICTURES, large), at a point of the window: in
// `stack`, else at the middle of its part in the window. Out of the
// window (no hit test), it may once scrolled to when such a picture is
// fixed: judged then.
// A fill there is a cover hiding that picture, never a layer of the
// page's background (Spotify's #121212 sections and black footer over its
// fixed hero video: cleared, the video played behind the whole page, under
// its headings and the footer's small links).
function hidesPicture(el, stack = null) {
  const shown = (b) => PICTURES.has(b.localName) && !holds(b, el) && large(b) && b.checkVisibility(SHOWN);
  if (!stack) {
    const r = el.getBoundingClientRect();
    const top = Math.max(r.top, 0), bottom = Math.min(r.bottom, window.innerHeight);
    const left = Math.max(r.left, 0), right = Math.min(r.right, document.documentElement.clientWidth);
    if (top >= bottom || left >= right)
      return [...document.querySelectorAll(PICTURE_SELECTOR)].some((b) => shown(b) && fixedIn(b));
    stack = stackAt((left + right) / 2, (top + bottom) / 2);
  }
  const n = stack.indexOf(el);
  return n >= 0 && stack.slice(n + 1).some(shown);
}

function fixedIn(el) {
  for (let e = el; e && e !== document.body; e = up(e))
    if (getComputedStyle(e).position === "fixed")
      return true;
  return false;
}

function markCanvas() {
  const root = document.documentElement;
  if (off !== false || !root || !document.body)
    return;
  if (asleep())
    return;
  const w = root.clientWidth, h = window.innerHeight;
  const clear = (el) => alpha(getComputedStyle(el).backgroundColor) < CLEAR;
  // the position of each ancestor, read once a pass
  const positions = new Map();
  const position = (e) => {
    let value = positions.get(e);
    if (value === undefined)
      positions.set(e, value = getComputedStyle(e).position);
    return value;
  };
  const pinned = (el) => {
    for (let e = el; e && e !== root; e = up(e))
      if (position(e) === "fixed")
        return true;
    return false;
  };
  const held = (el) => {
    for (let e = el; e && e !== root; e = up(e))
      if (/^(fixed|sticky)$/.test(position(e)))
        return true;
    return false;
  };
  // a root or body still fading (the generic style's transition once the
  // scheme switched: the glass tint easing out) keeps the last judgement,
  // or the marks far from the window go with it; its transitionend decides
  const glass = fading(root) || fading(document.body) ? glassPage
    : (clear(root) || tinted(root)) && clear(document.body);
  glassPage = glass;
  for (const el of marked("[" + CANVAS + "]"))
    if (!glass || (!wide(el) && !tall(el) && el.getAttribute(CANVAS) !== FILL)) {
      el.removeAttribute(CANVAS);
      // its pseudo-element painted it (underPaint); markFills' are on bars
      if (!/^(fixed|sticky)$/.test(getComputedStyle(el).position))
        el.removeAttribute(FILLED);
    }
  if (!glass) {
    for (const el of marked("[" + FILLED + "], [" + UNDER + "], [" + SEAM + "]"))
      el.removeAttribute(FILLED), el.removeAttribute(UNDER), el.removeAttribute(SEAM);
    unfade();
    pageColors.clear();
    return;
  }
  hideBackdrops();
  const layer = (el, color) => {
    pageColors.add(color);
    layerColors.set(el, color);
    mark(el, CANVAS);
    // a faint gradient over its colour (Python's content wrapper): glass too
    fade(el, getComputedStyle(el));
  };
  // a see-through element painted by a pseudo-element of its own
  // (underPaint): a layer, that pseudo-element see-through (FILLED)
  const painter = (el) => {
    if (!(wide(el) || tall(el)) || pinned(el))
      return false;
    const paint = underPaint(el);
    if (!paint || !(large(el) || column(el, paint.color)))
      return false;
    layer(el, paint.color);
    const had = el.getAttribute(FILLED) || "";
    if (!had.includes(paint.pseudo))
      el.setAttribute(FILLED, (had + " " + paint.pseudo).trim());
    return true;
  };
  // the see-through ancestors of a layer painted that way: over the layer
  // in the stack, never reached by the walk the layer ends (Home
  // Assistant's view background at a negative z-index, under its panel
  // painting the page by a fixed ::before)
  const under = (el) => {
    for (let p = up(el); p && p !== root && p !== document.body && clear(p); p = up(p))
      if (!p.hasAttribute(CANVAS))
        painter(p);
  };
  const found = (stack, n, el) => {
    under(el);
    sections(stack, n - 1, el);
  };
  const seen = new Set([root, document.body]);
  const rows = Array.from({length: GRID}, (_, j) => (j + 0.5) * h / GRID).concat(h - GRID_EDGE);
  if (tone === "light" && !darkened)
    rows.push(GRID_EDGE);
  for (let i = 0; i < GRID; i++) {
    for (let j = 0; j < rows.length; j++) {
      const at = stackAt((i + 0.5) * w / GRID, rows[j]);
      const stack = j < GRID ? at : at.filter((el) => !held(el));
      const below = [];
      for (let n = stack.length - 1; n >= 0; n--) {
        const el = stack[n];
        if (el === root || el === document.body)
          continue;
        // a surface of the site's own the text on it was drawn for (kept)
        if (el.hasAttribute(KEPT))
          break;
        if (el.hasAttribute(CANVAS)) {
          if (layerColors.has(el))
            pageColors.add(layerColors.get(el));
          found(stack, n, el);
          break;
        }
        if (clear(el)) {
          if (painter(el)) {
            found(stack, n, el);
            break;
          }
          below.push(el);
          continue;
        }
        // a fixed layer over the page's own content: a dialog, a cookie
        // banner, never the page's background; so is a box in a sticky
        // header (Allbirds' white pill holding its links, absolute in its
        // sticky header: glass, its dark links stood on the shoe photos
        // and the footer scrolled under it)
        if (below.some((b) => !holds(b, el)) && held(el))
          break;
        // a cover over a picture of the site's own (hidesPicture), a fixed one
        // the stack along the bottom edge leaves out included
        if (hidesPicture(el, at))
          break;
        const color = getComputedStyle(el).backgroundColor;
        if (alpha(color) >= SOLID && (large(el) || column(el, color)) && !fading(el)) {
          // the other rows of its column too (pile), in view or not, but
          // one hiding a picture (hidesPicture: Spotify's sections over
          // its hero video, rows of the section holding it)
          for (const row of pile(el).rows)
            if (row === el || (plain(row, color) && !hidesPicture(row)))
              layer(row, color);
          found(stack, n, el);
        } else if (pageBox(el, stack, n)) {
          el.setAttribute(CANVAS, FILL);
          sections(stack, n - 1, el);
        }
        break;
      }
      if (!darkened)
        continue;
      for (const el of stack) {
        if (seen.has(el))
          continue;
        seen.add(el);
        if (el.hasAttribute(CANVAS) || !large(el))
          continue;
        if (getComputedStyle(el).position !== "fixed" && !clear(el))
          mark(el, CANVAS);
      }
    }
  }
  markSeams();
}

