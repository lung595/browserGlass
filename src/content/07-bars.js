// Navigation bars: fixed or stuck along an edge of the window, a header or
// a bottom bar (most of its width, short, touching the top or the bottom)
// or a sidebar (most of its height, narrow, touching the left or the
// right), that paints a background of its own, or a see-through one with
// content of the page under it (a header over the posters it was scrolled
// past: its text on theirs). Under points along the four edges, the
// first such element gets BAR: one look on every site. A row stuck right
// under a header already marked (or right above a bottom bar), as wide and
// as short, joins the stack: points along that bar's other edge find it,
// and it gets BAR too (SRF's sub-navigation under its masthead, one veil
// down both rows rather than an opaque band). A bar laid in the
// flow of a page that does not scroll is left alone: in a web app (a chat,
// a mail client) that is as often the message box or a footer line, whose
// shape the site draws itself, as a navigation bar. A strip thinner than
// BAR_MIN on its short side (the marks of a find in the page down the
// scrollbar, a progress line) holds no navigation: no bar. A header
// across a page column (a layer of the page's background, CANVAS)
// rather than the window, the feed's own sticky title row, is one too;
// a bar's background may be painted by a child that covers it
// (FILL_COVER: the layout box inside a sticky header, or an empty layer
// behind its content, absolute, inset 0, at a negative z-index), one
// shown (not a drawer's scrim at opacity 0), even once that child is
// filled (FILL, markFills: the page's colour, now glass, as it was
// marked before the header stuck), or by a row of it in the page's
// colour (pageRow: a shop's header stuck at the top from load, its first
// row painted, the nav row below see-through; not a notice of a colour of
// its own). A sidebar holding the site's menus (siteChrome, siteMenus:
// YouTube's guide, a docs site's navigation) is a bar see-through too, over
// nothing: the chrome's one veil, never bare glass beside the content.
const EDGE = 2;
// how far off the window's edge a sidebar may stand (the margin of a docs
// site's page: Python's sticky navigation 16px in)
const SIDE_GUTTER = 24;
const BAR_MIN = 24;
const OWN_BG = 0.5;

// Whether page content lies under a see-through bar: along OVER_LINES
// lines across its height (a tall header whose top row is a notice of its
// own, its links in the row below, over the content), an element below it
// that is neither its own (a row of it glass too, CANVAS: a band across
// the window before it stuck), one of its ancestors, a layer of the
// page's background (CANVAS) nor a wrapper the size of the window. Runs
// on scroll (layers) only while such a bar is still unmarked: at most
// GRID * OVER_LINES hit tests per bar.
const OVER_LINES = 3;

function over(bar, w, h) {
  const r = bar.getBoundingClientRect();
  for (let j = 0; j < OVER_LINES; j++) {
    const y = Math.min(Math.max(r.top + (j + 0.5) * r.height / OVER_LINES, 0), h - 1);
    for (let i = 0; i < GRID; i++) {
      for (const el of stackAt(r.left + (i + 0.5) * r.width / GRID, y)) {
        if (el === document.documentElement || el === document.body)
          break;
        if (holds(bar, el))
          continue;
        if (el.hasAttribute(CANVAS))
          break;
        if (holds(el, bar))
          continue;
        const e = el.getBoundingClientRect();
        if (e.width >= 0.9 * w && e.height >= 0.6 * h)
          continue;
        return true;
      }
    }
  }
  return false;
}

function markBars() {
  const root = document.documentElement;
  if (!root || off !== false || !document.body)
    return;
  if (asleep())
    return;
  for (const el of heads)
    if (!el.isConnected)
      heads.delete(el);
  const w = root.clientWidth, h = window.innerHeight;
  // The inner scroller the content scrolls in under `el`, or null: a chat
  // column's title bar (a chat's), held over the column's own scroller,
  // the column narrower than the window. Looked for under its bottom edge:
  // the first element there not of `el`, then up to a box that scrolls
  // vertically, spans `el` and starts at or above its bottom.
  const panes = new Map();
  const pane = (el) => {
    if (panes.has(el))
      return panes.get(el);
    let found = null;
    const r = el.getBoundingClientRect();
    const e = stackAt((r.left + r.right) / 2, Math.min(r.bottom + EDGE, h - 1)).find((e) => !holds(el, e));
    for (let p = e; p && p !== document.body && p !== root; p = up(p)) {
      const overflow = getComputedStyle(p).overflowY;
      if ((overflow === "auto" || overflow === "scroll") && p.scrollHeight > p.clientHeight + EDGE) {
        const b = p.getBoundingClientRect();
        if (b.left <= r.left + EDGE && b.right >= r.right - EDGE && b.top <= r.bottom)
          found = p;
        break;
      }
    }
    panes.set(el, found);
    return found;
  };
  // as wide as the window, or as the page column it stays in, or as the
  // scroller it is held over
  const across = (el, r) => {
    if (r.width >= 0.6 * w)
      return true;
    const page = outer(el, "[" + CANVAS + "]");
    if (page && r.width >= 0.9 * page.getBoundingClientRect().width)
      return true;
    const position = getComputedStyle(el).position;
    const p = (position === "sticky" || position === "absolute") && pane(el);
    return !!p && r.width >= 0.9 * p.getBoundingClientRect().width;
  };
  // the boxes of the bars marked: a row against one of them, held there
  // (its top or bottom offset; not a sticky row the flow put there before
  // it sticks elsewhere), is stacked
  const rows = [];
  const stacked = (el, r) => {
    const style = getComputedStyle(el);
    return rows.some((b) => (Math.abs(r.top - b.bottom) <= EDGE && Math.abs(parseFloat(style.top) - r.top) <= EDGE)
      || (Math.abs(r.bottom - b.top) <= EDGE && Math.abs(parseFloat(style.bottom) - (h - r.bottom)) <= EDGE));
  };
  const along = (el) => {
    const r = el.getBoundingClientRect();
    return Math.min(r.width, r.height) >= BAR_MIN
      && ((across(el, r) && r.height <= 0.35 * h
          && (r.top <= EDGE || r.bottom >= h - EDGE || stacked(el, r) || paneTop(el, r)))
        || sideBar(r, w, h));
  };
  // held at the top of the scroller under it
  const paneTop = (el, r) => {
    const p = pane(el);
    if (!p)
      return false;
    const b = p.getBoundingClientRect();
    return (Math.abs(r.top - b.top) <= EDGE || (r.top <= b.top + EDGE && r.bottom > b.top)) && pinned(el);
  };
  const backed = (el) => {
    if (alpha(getComputedStyle(el).backgroundColor) >= OWN_BG || risers.has(el))
      return true;
    const r = el.getBoundingClientRect();
    for (const kid of layered(el)) {
      const k = kid.getBoundingClientRect();
      // a scrim faded out (opacity 0, a drawer's) paints nothing
      if (k.width * k.height >= FILL_COVER * r.width * r.height && (kid.hasAttribute(UNDER)
          || ((kid.getAttribute(CANVAS) === FILL || alpha(getComputedStyle(kid).backgroundColor) >= OWN_BG)
            && kid.checkVisibility({visibilityProperty: true, opacityProperty: true}))))
        return true;
    }
    return pageRow(el);
  };
  // fixed, sticky, or absolute over a scroller (pane) its containing
  // block is not in: an absolute box placed inside the scroller scrolls
  // with the content
  const pinned = (el) => {
    const position = getComputedStyle(el).position;
    if (position === "fixed" || position === "sticky")
      return true;
    if (position !== "absolute")
      return false;
    const p = pane(el);
    return !!p && !p.contains(el.offsetParent || document.body);
  };
  // a pinned bar along an edge
  const take = (el) => {
    // a bar markFloats took as a layer before the bar it is stacked
    // against was marked (Apple's nav under its locale banner): a bar
    if (floats.delete(el))
      rows.push(el.getBoundingClientRect());
    if (!el.hasAttribute(BAR) && (backed(el) || (!blank(el) && (over(el, w, h) || navSide(el, w, h))))) {
      barColors.set(el, new Set([...(barColors.get(el) || []), ...painted(el), ...rowColors(el)]));
      mark(el, BAR);
      snap(el);
      rows.push(el.getBoundingClientRect());
    }
  };
  // a pinned bar along an edge at a point; under a side drawer taken
  // there, the page's own fixed sidebar it covers too (its links would
  // show through the drawer's veil bare)
  const probe = (px, py) => {
    let drawer = null;
    for (const el of stackAt(px, py)) {
      if (el === root || el === document.body)
        break;
      if (drawer) {
        if (!holds(el, drawer) && !holds(drawer, el) && pinned(el)
            && sideBar(el.getBoundingClientRect(), w, h) && along(el)) {
          take(el);
          break;
        }
      } else if (along(el) && pinned(el)) {
        take(el);
        if (!sideBar(el.getBoundingClientRect(), w, h))
          break;
        drawer = el;
      }
    }
  };
  // a marked bar shows the veil, not its own background: only its place
  // is checked again
  const kept = marked("[" + BAR + "]").filter((el) => !floats.has(el));
  rows.push(...kept.map((el) => el.getBoundingClientRect()));
  for (const el of kept)
    if (!(((pinned(el) || (heads.has(el) && headShape(el, w, h, false))) && along(el))
        || (heads.has(el) && (underHead(el, w, h) || el === slotHead(w, h))))
        || (blank(el) && !(barColors.get(el) || new Set()).size)) {
      el.removeAttribute(BAR);
      snap(el);
      heads.delete(el);
    }
  rows.length = 0;
  const covers = new Map();
  // a modal makes the page inert: no hit test reaches its bars, they are
  // looked for by their style too (inertBars)
  const under = pageInert(w) ? inertBars(pinned) : [];
  for (const el of under)
    markHead(el, w, h, pinned);
  for (let i = 0; i < GRID; i++)
    markHead(unwalled(stackAt((i + 0.5) * w / GRID, EDGE), w, h, covers), w, h, pinned);
  // a header inside a bar (Galaxus's, in its sticky wrapper) has the
  // bar's veil already: it is not made a bar again
  const low = slotHead(w, h);
  if (low && !inBar(low) && !floats.has(low))
    markHeadAs(low);
  underHeads(w, h, covers);
  rows.push(...marked("[" + BAR + "]").map((el) => el.getBoundingClientRect()));
  for (const el of under)
    if (pinned(el) && along(el))
      take(el);
  for (let i = 0; i < GRID; i++) {
    const x = (i + 0.5) * w / GRID, y = (i + 0.5) * h / GRID;
    // a sidebar may stand in a gutter (SIDE_GUTTER) off the window's edge
    for (const [px, py] of [[x, EDGE], [x, h - EDGE], [EDGE, y], [w - EDGE, y],
      [SIDE_GUTTER + EDGE, y], [w - SIDE_GUTTER - EDGE, y]])
      probe(px, py);
  }
  // the rows stacked against a bar, then against those (the list grows)
  for (let k = 0; k < rows.length; k++)
    for (let i = 0; i < GRID; i++) {
      const x = rows[k].left + (i + 0.5) * rows[k].width / GRID;
      for (const py of [rows[k].bottom + EDGE, rows[k].top - EDGE])
        if (py > EDGE && py < h - EDGE)
          probe(x, py);
    }
  // and under the pinned bars found then
  underHeads(w, h, covers);
  // one veil per bar: an inner one marked before its outer one was in place
  const bars = marked("[" + BAR + "]").filter((el) => !floats.has(el));
  for (const el of bars)
    if (outer(el, "[" + BAR + "]")) {
      el.removeAttribute(BAR);
      snap(el);
    }
  const shown = bars.filter((el) => el.hasAttribute(BAR));
  tuckBars(shown, tuckedRows(shown, pinned), w, h);
  markTops(shown, pinned, w, h);
  if (stackMemo)
    stackMemo.clear();
  if (glassPage)
    for (const el of bars)
      if (el.hasAttribute(BAR))
        fillBar(el);
  // a side drawer's sections in a colour of their own
  if (glassPage)
    for (const el of bars)
      if (el.hasAttribute(BAR) && sideBar(el.getBoundingClientRect(), w, h))
        fillSections(el);
  settleRisers();
  markFloats();
}

// Whether the page is inert under a modal, left out of every hit test
// (elementsFromPoint lists the modal and the root alone): a modal dialog
// (showModal) is open, or an inert element across the window at its top
// (Booking's page root, made inert under its own sheet).
// shortcut: a modal dialog in a shadow tree is not seen; look in shadows
// if a site opens one there.
function pageInert(w) {
  if (document.querySelector("dialog:modal"))
    return true;
  for (const el of document.querySelectorAll("[inert]")) {
    const r = el.getBoundingClientRect();
    if (r.width >= 0.6 * w && r.top <= EDGE && r.bottom > EDGE)
      return true;
  }
  return false;
}

// The page's bars under a modal, found by their style instead of a hit
// test: its fixed or sticky elements and its headers (HEAD_BLOCKS), in
// the INERT_SCAN first elements of the body at most, none in a dialog.
const INERT_SCAN = 4000;

function inertBars(pinned) {
  const found = [];
  const all = document.body.getElementsByTagName("*");
  for (let i = 0; i < all.length && i < INERT_SCAN; i++) {
    const el = all[i];
    if (!el.closest("dialog, [role=dialog], [aria-modal=true]") && (el.matches(HEAD_BLOCKS) || pinned(el)))
      found.push(el);
  }
  return found;
}

// The site's header at the top of the page (heads): in the flow, or
// sticky (or fixed) before anything scrolls under it, it gets the bar's
// veil too, even see-through, never bare glass at the top and a veil only
// once scrolled. Up from the element on top at a point of the top edge,
// the outermost element shaped as a header (headShape) holding the site's
// menus (siteMenus: its own header or nav, or one inside it, a web
// component's in its shadow tree), shown. Its rows across it in a colour
// of their own (a promo strip, a brand row, a white nav row) are
// see-through with the bar's (rowColors, fillBar): one veil; its buttons
// and logos keep their colours. A fixed header is the last one up: the
// wrapper in the flow it sits in (Figma's, its placeholder) scrolls off
// with the page, the header stays, bare glass under a veil gone.
const heads = new Set();

function markHead(top, w, h, pinned) {
  let pick = null, menus = false;
  for (let el = top; el && el !== document.body && el !== document.documentElement; el = up(el)) {
    menus = menus || siteChrome(el);
    if (headShape(el, w, h, pinned(el))) {
      pick = el;
      if (getComputedStyle(el).position === "fixed")
        break;
    }
  }
  if (!pick || pick.hasAttribute(BAR) || floats.has(pick) || !(menus || siteMenus(pick) || linkRow(pick))
      || !pick.checkVisibility({visibilityProperty: true, opacityProperty: true}))
    return;
  markHeadAs(pick);
}

// The site's header in the flow under a slot at the top of the page (NZZ's:
// an ad's placeholder 258px high, empty or not, above it): the page's
// first header (HEAD_BLOCKS) outside its main content and its dialogs,
// across the window, low (BAND_LOW), holding the site's menus, shown, its
// top HEAD_SLOT of the window's height at most from the page's top. It
// gets the veil itself, its white container's colour see-through
// (rowColors), never that container's lighter block veil alone. Not one
// holding a fixed header of its own shape (Le Figaro's header.fh, its rows
// in a fixed div): markHead veils that one, the last one up, and a veil on
// the header in the flow would scroll off with it, the fixed rows left bare.
// shortcut: its children only are read; look deeper if a site nests one.
const HEAD_SLOT = 0.5;

function slotHead(w, h) {
  const el = [...document.querySelectorAll(HEAD_BLOCKS)]
    .find((e) => !e.closest("main, article, [role=main], dialog, [role=dialog], [aria-modal=true]"));
  if (!el)
    return null;
  const r = el.getBoundingClientRect();
  const fits = r.width >= 0.6 * w && r.height >= BAR_MIN && r.height <= BAND_LOW * h
    && r.top + window.scrollY <= HEAD_SLOT * h && /^(static|relative)$/.test(getComputedStyle(el).position)
    && !layered(el).some((c) => getComputedStyle(c).position === "fixed" && headShape(c, w, h, true));
  return fits && siteMenus(el) && el.checkVisibility({visibilityProperty: true, opacityProperty: true}) ? el : null;
}

// The headers and rows in the flow under a bar at the top (underHead).
function underHeads(w, h, covers) {
  for (const el of document.querySelectorAll(HEAD_BLOCKS))
    if (!el.hasAttribute(BAR) && underHead(el, w, h))
      markHeadAs(el);
  markUnder(w, h, covers);
}

// A header given the veil: its rows' colours see-through (rowColors), the
// lighter veils Dark Reader's blocks got in it gone (markBlocks leaves
// what a bar holds alone, as in a pinned bar).
function markHeadAs(el) {
  for (const b of [el, ...el.querySelectorAll("[" + BLOCK + "]")])
    b.removeAttribute(BLOCK);
  barColors.set(el, new Set([...(barColors.get(el) || []), ...painted(el), ...rowColors(el)]));
  mark(el, BAR);
  snap(el);
  heads.add(el);
}

// A row of the site's links with no nav around them (Arch Linux's
// archnavbar: a list of LINK_ROW links at least).
const LINK_ROW = 3;

function linkRow(el) {
  return el.querySelectorAll("li a[href]").length >= LINK_ROW;
}

// The element on top in a stack once what lies in a wrapper over the
// whole window (windowCover, fixed: a consent wall, a dialog's backdrop)
// is set aside: the header under it. `covers` caches the verdicts.
function unwalled(stack, w, h, covers) {
  const covered = (el) => {
    if (!el || el === document.body || el === document.documentElement)
      return false;
    if (!covers.has(el)) {
      const style = getComputedStyle(el);
      covers.set(el, (style.position === "fixed" && windowCover(el, style, w, h)) || covered(up(el)));
    }
    return covers.get(el);
  };
  return stack.find((el) => !covered(el));
}

// A row in the flow right under a bar at the top of the window, or a
// header under it (the
// mega-menu row under Swissinfo's sticky header, GitHub's repository
// header under its top bar), near the page's top: a header too
// (underHead). Up from the element on top just under the bar, the
// outermost one whose top is the bar's bottom, BAND_LOW low at most.
function markUnder(w, h, covers) {
  for (const bar of marked("[" + BAR + "]")) {
    const b = bar.getBoundingClientRect();
    if (floats.has(bar) || (b.top > EDGE && !heads.has(bar)) || b.bottom + EDGE >= h)
      continue;
    for (let i = 0; i < GRID; i++) {
      let pick = null;
      const top = unwalled(stackAt(b.left + (i + 0.5) * b.width / GRID, b.bottom + EDGE), w, h, covers);
      for (let el = top; el && el !== document.body && el !== document.documentElement && !holds(el, bar); el = up(el)) {
        const r = el.getBoundingClientRect();
        if (Math.abs(r.top - b.bottom) <= EDGE && r.height <= BAND_LOW * h && r.top + window.scrollY <= BAND_LOW * h)
          pick = el;
      }
      if (pick && !pick.hasAttribute(BAR) && !floats.has(pick) && underHead(pick, w, h))
        markHeadAs(pick);
    }
  }
}

// The shape of a header at the top: across the window, low (BAND_LOW),
// its top at the top of the page, or at the window's top edge when held
// there (fixed, sticky).
function headShape(el, w, h, held) {
  const r = el.getBoundingClientRect();
  return r.width >= 0.6 * w && r.height >= BAR_MIN && r.height <= BAND_LOW * h && r.top <= EDGE
    && (held || r.top + window.scrollY <= EDGE);
}

// A header in the flow right under the header at the top (heads), as
// wide, holding the site's menus, at most the window's height, outside
// the page's main content (Python's: a strip of site links, then its
// brand header holding the main menu and a hero): the bar's veil too, one
// chrome. Its hero's own panels keep their fills (not rows of it).
// As wide means both sides within HEAD_ALIGN of the bar's: a row in the
// page's column under a header across the window (DuckDuckGo's filters,
// 158 px in from the left) stays in the page, or its veil would step out
// of the bar's on both sides.
// shortcut: compared in the window, so a header under a sticky one loses
// the veil once scrolled under it; fine for headers in the flow.
const HEAD_BLOCKS = "header, [role=banner]";
const HEAD_ALIGN = 4;

function underHead(el, w, h) {
  const r = el.getBoundingClientRect();
  if (r.width < 0.6 * w || r.height < BAR_MIN || r.height > h || el.closest("main, article, [role=main]")
      || !/^(static|relative)$/.test(getComputedStyle(el).position) || !siteMenus(el))
    return false;
  for (const bar of marked("[" + BAR + "]")) {
    const b = bar.getBoundingClientRect();
    if (bar !== el && !floats.has(bar) && !holds(el, bar) && Math.abs(b.bottom - r.top) <= EDGE
        && Math.abs(b.left - r.left) <= HEAD_ALIGN && Math.abs(b.right - r.right) <= HEAD_ALIGN)
      return true;
  }
  return false;
}

function siteMenus(el) {
  return !!(el.querySelector(BAND_MENUS) || (el.shadowRoot && el.shadowRoot.querySelector(BAND_MENUS)));
}

// The colours of a bar's rows: an element inside it across FILL_COVER of
// its width, or ROW_COVER of it and as tall as the bar (a page column's
// row: Swissinfo's mega-menu row, 86 % of its row; not a hero's panel),
// opaque, shown, neither a control nor kept for its text.
const ROW_COVER = 0.8;

function rowColors(bar) {
  const box = bar.getBoundingClientRect();
  const colors = [];
  const kids = inside(bar);
  for (let i = 0; i < kids.length && i < FILL_NODES; i++) {
    const el = kids[i];
    if (NOT_FILLS.has(el.localName) || el.matches(BRANDS) || el.hasAttribute(KEPT))
      continue;
    const r = el.getBoundingClientRect();
    const color = getComputedStyle(el).backgroundColor;
    const across = r.width >= FILL_COVER * box.width
      || (r.width >= ROW_COVER * box.width && r.height >= FILL_COVER * box.height);
    if (across && r.height > 0 && within(r, box) && alpha(color) >= SOLID
        && el.checkVisibility({visibilityProperty: true, opacityProperty: true}))
      colors.push(color);
  }
  return colors;
}

