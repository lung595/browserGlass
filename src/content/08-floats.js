// Floating layers: a menu, a mega menu, a popover, a drawer, a dialog, a
// cookie banner laid over the page get the bar's veil too (BAR), never
// bare glass (their text printed over the page's) nor the site's opaque
// panel. One is found at FLOAT_GRID by FLOAT_GRID points over the window:
// up from the element on top there, the outermost one lifted over the
// page (lifted), shown, holding text, FLOAT_AREA large at least, not one
// a bar would take (fixed along an edge: markBars). A wrapper lifted over
// the whole window (a dialog's, a z-index above the page) is skipped for
// its panel on the way down to the point. A scrim holds no text and is
// left alone, and so are the cards of the page (not lifted). The layer's
// rows in its colour are see-through (fillBar): one veil. A layer no
// longer shown loses the mark. Also run on pointerover (hover menus).
const FLOAT_GRID = 8;
const FLOAT_AREA = 96 * 96;
const FLOAT_WINDOW = 0.9;
const FLOAT_ROLES = "[role=dialog], [role=alertdialog], [role=menu], [role=listbox], [aria-modal=true]";
const floats = new Set();

function markFloats() {
  const root = document.documentElement;
  if (!root || off !== false || !document.body)
    return false;
  let changed = false;
  const w = root.clientWidth, h = window.innerHeight;
  for (const el of floats)
    if (!el.isConnected || !el.hasAttribute(BAR) || !shownFloat(el)) {
      el.removeAttribute(BAR);
      snap(el);
      floats.delete(el);
      changed = true;
    }
  overs.clear();
  const found = new Set(tips());
  for (let i = 0; i < FLOAT_GRID; i++)
    for (let j = 0; j < FLOAT_GRID; j++) {
      const top = stackAt((i + 0.5) * w / FLOAT_GRID, (j + 0.5) * h / FLOAT_GRID)[0];
      const layer = top && floatOf(top, w, h);
      if (layer)
        found.add(layer);
    }
  const all = [...floats, ...found];
  for (const el of all) {
    // one veil per layer: the outermost, but a panel of it laid mostly
    // beside its box (python.org's side panel by its menu) gets its own:
    // the layer's veil stops at its box
    if (all.some((o) => o !== el && holds(o, el) && !beside(el, o))) {
      if (floats.delete(el)) {
        el.removeAttribute(BAR);
        snap(el);
        changed = true;
      }
      continue;
    }
    if (!floats.has(el)) {
      // made see-through as a row of the bar it hangs from: the veil now
      el.removeAttribute(CANVAS);
      barColors.set(el, new Set([...(barColors.get(el) || []), ...painted(el)]));
      mark(el, BAR);
      snap(el);
      floats.add(el);
      changed = true;
    }
    fillBar(el);
    fillSections(el);
    clearBacking(el);
  }
  return changed;
}

// Whether a part of a layer lies mostly (BESIDE of its area) out of the
// layer's box.
const BESIDE = 0.5;

function beside(part, layer) {
  const a = part.getBoundingClientRect(), b = layer.getBoundingClientRect();
  const x = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
  const y = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
  return x * y < (1 - BESIDE) * a.width * a.height;
}

// A layer's backing: an empty panel the site lays apart behind it (no
// text, often inert: Digitec's white search panel behind its suggestion
// list, across the window), absolute or fixed, opaque, covering the
// layer, in one of its FLOAT_BACKING nearest parents. It is see-through
// (CANVAS FILL): the layer's veil is the one surface there, not a veil
// over the site's opaque slab.
const FLOAT_BACKING = 3;

function clearBacking(layer) {
  const box = layer.getBoundingClientRect();
  let p = up(layer);
  for (let n = 0; n < FLOAT_BACKING && p && p !== document.body; n++, p = up(p))
    for (const el of layered(p)) {
      if (holds(el, layer) || el.hasAttribute(CANVAS) || el.hasAttribute(BAR) || texted(el)
          || !/^(absolute|fixed)$/.test(getComputedStyle(el).position))
        continue;
      const paint = paintOf(el);
      if (paint && !paint.pseudo && within(box, el.getBoundingClientRect()) && !scrim(el)
          && el.checkVisibility({visibilityProperty: true, opacityProperty: true}))
        el.setAttribute(CANVAS, FILL);
    }
}

// A scrim: the site's dimming layer, over the whole window, faded
// (opacity) or in a see-through colour; it keeps its colour.
function scrim(el) {
  const style = getComputedStyle(el), r = el.getBoundingClientRect();
  const root = document.documentElement;
  return parseFloat(style.opacity) < 1 || alpha(style.backgroundColor) < SOLID
    || (r.width >= FLOAT_WINDOW * root.clientWidth && r.height >= FLOAT_WINDOW * window.innerHeight);
}

function shownFloat(el) {
  const r = el.getBoundingClientRect();
  return r.width * r.height >= (tipped.has(el) ? TIP_AREA : FLOAT_AREA)
    && el.checkVisibility({visibilityProperty: true, opacityProperty: true}) && textShown(el);
}

// Toasts and tooltips: too small for the grid (FLOAT_AREA), laid in the
// body (one of its children, or theirs, or in their shadow trees), fixed
// or absolute at a z-index of TIP_Z at least (over the page's own panels
// laid at 10) or with a tooltip's or a status' role, TIP_AREA large at
// least, holding
// text and painted in an opaque plain colour of their own (at most
// BLOCK_CHROMA: not a brand's chat button, not a control). Each one is a
// floating layer (tipped).
const TIP_AREA = 40 * BAR_MIN;
const TIP_Z = 20;
const TIP_ROLES = "[role=tooltip], [role=status], [role=alert]";
const tipped = new WeakSet();

function tips() {
  const found = [];
  const look = (el, depth) => {
    for (const kid of layered(el)) {
      if (tip(kid)) {
        tipped.add(kid);
        found.push(kid);
      } else if (depth)
        look(kid, depth - 1);
    }
  };
  look(document.body, 1);
  return found;
}

function tip(el) {
  if (el.hasAttribute(BAR) && !floats.has(el))
    return false;
  const style = getComputedStyle(el);
  const z = parseInt(style.zIndex, 10);
  if (!/^(absolute|fixed)$/.test(style.position) || !(z >= TIP_Z || (z > 0 && el.matches(TIP_ROLES)))
      || style.backgroundImage !== "none" || alpha(style.backgroundColor) < SOLID
      || chroma(style.backgroundColor) > BLOCK_CHROMA || el.matches(FIELD_BOXES + ", a"))
    return false;
  const r = el.getBoundingClientRect();
  return r.width * r.height >= TIP_AREA && r.width * r.height < FLOAT_AREA && r.bottom > 0 && r.right > 0
    && el.checkVisibility(SHOWN) && texted(el) && textShown(el);
}

// Whether some text in an element is shown: a menu its site hides by its
// content's opacity or visibility (Shopify's mega menu, its wrapper left
// as it was) is closed. Text in a shadow tree counts as shown.
const SHOWN = {visibilityProperty: true, opacityProperty: true};

function textShown(el) {
  if (el.shadowRoot)
    return true;
  const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  for (let node = walk.nextNode(); node; node = walk.nextNode())
    if (node.data.trim() && node.parentElement.checkVisibility(SHOWN))
      return true;
  // the text a slot of it shows (Reddit's user menu, slotted from the page)
  return slotted(el).some((node) => node.nodeType === Node.TEXT_NODE
    ? !!node.data.trim() && !!node.parentElement && node.parentElement.checkVisibility(SHOWN)
    : node.nodeType === Node.ELEMENT_NODE && textShown(node));
}

// The nodes the slots in a shadow tree's element show, from the page.
function slotted(el) {
  if (el.getRootNode() === document)
    return [];
  const slots = [...el.querySelectorAll("slot")];
  if (el.localName === "slot")
    slots.push(el);
  return slots.flatMap((slot) => slot.assignedNodes({flatten: true}));
}

// The floating layer the element on top at a point lies in, null if none.
// The way up ends at a bar (markBars): a flyout hanging out of it (Apple's
// search under its nav) is a layer of its own, the bar never one; a list
// lying within the bar's box is on the bar's veil already, none, unless it
// covers the bar's own text (Discourse's "More" menu over its sidebar).
function floatOf(el, w, h) {
  const chain = [];
  let bar = null;
  for (let p = el; p && p !== document.body && p !== document.documentElement; p = up(p)) {
    if (p.hasAttribute(BAR) && !floats.has(p)) {
      bar = p;
      break;
    }
    chain.push(p);
  }
  let pick = null;
  chain.forEach((p, k) => {
    const style = getComputedStyle(p);
    // a painted layer holding a panel laid mostly beside its box: the panel
    // stays a layer of its own (markFloats gives it its own veil)
    if (!lifted(p, style) || (pick && painting(p) && beside(pick, p)))
      return;
    const r = p.getBoundingClientRect();
    // the panel in it: the outermost one large and less than the window
    // that paints itself (GitLab's search box, not the see-through column
    // around it as tall as the window), else the outermost one so large
    const panels = chain.slice(0, k).reverse().filter((q) => {
      const b = q.getBoundingClientRect();
      return b.width * b.height >= FLOAT_AREA && (b.width < FLOAT_WINDOW * w || b.height < FLOAT_WINDOW * h);
    });
    const paints = panels.find(painting);
    // a see-through panel holding a painted one is left to that one
    const holder = (q) => !painting(q) && layered(q).some((kid) => {
      const b = kid.getBoundingClientRect();
      return b.width * b.height >= FLOAT_AREA && painting(kid);
    });
    const panel = () => paints || panels.find((q) => !holder(q)) || pick;
    if (r.width >= FLOAT_WINDOW * w && r.height >= FLOAT_WINDOW * h) {
      if (windowCover(p, style, w, h) || (paints && seeThroughCover(chain.slice(0, k + 1))))
        pick = panel();
      // a drawer its expanded button shows, in the flow of the header
      // and taller than the window (admin.ch)
      else if (style.position === "static" && painting(p))
        pick = p;
      return;
    }
    // a positioner smaller than what it holds (Galaxus' header popovers)
    if (r.width * r.height < FLOAT_AREA) {
      pick = panel();
      return;
    }
    // left to markBars, unless a see-through positioner shaped as a bar
    // holding its painted panel (Galaxus' popovers, at the window's right)
    if (style.position === "fixed" && edgeBar(r, w, h) && !(paints && holder(p)))
      return;
    // a see-through positioner around its painted box (a popover's, a
    // popup's in a shadow tree): the box
    const b = paints && paints.getBoundingClientRect();
    if (!painting(p) && b && b.width * b.height >= FILL_COVER * r.width * r.height)
      pick = paints;
    else if (!holder(p))
      pick = p;
    // a see-through positioner holding its painted panel, in the flow
    // itself (Galaxus' header popovers, the French state's DSFR mega
    // menus): the panel, never left opaque
    else if (paints)
      pick = paints;
  });
  if (pick && bar && within(pick.getBoundingClientRect(), bar.getBoundingClientRect()) && !overText(pick, bar))
    return null;
  return pick && shownFloat(pick) && texted(pick) ? pick : null;
}

// Whether a layer lies over text of the bar it is in, its own aside.
// The parts not rendered (the closed menus of a long nav, python.org's)
// are skipped whole, and only the text counts against FILL_NODES: the
// text under the layer (a hero the bar holds) is reached.
function overText(layer, bar) {
  const r = layer.getBoundingClientRect();
  const skip = (node) => node.nodeType === Node.ELEMENT_NODE && (node === layer || !node.checkVisibility())
    ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT;
  const walk = document.createTreeWalker(bar, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, skip);
  const range = document.createRange();
  for (let n = 0, node = walk.nextNode(); node && n < FILL_NODES; node = walk.nextNode()) {
    if (node.nodeType !== Node.TEXT_NODE || !node.data.trim())
      continue;
    n++;
    range.selectNodeContents(node);
    const t = range.getBoundingClientRect();
    if (t.width && t.height && t.left < r.right && t.right > r.left && t.top < r.bottom && t.bottom > r.top)
      return true;
  }
  return false;
}

// Whether an element paints a panel: in an opaque colour of its own
// (paintOf), or did before it was made see-through (CANVAS: a layer of
// the page's colour, a row of a bar) or given the veil (a float).
function painting(el) {
  return floats.has(el) || el.hasAttribute(CANVAS) || !!paintOf(el);
}

// Whether an element is lifted over the page: fixed, an open modal
// <dialog>, absolute with a floating role, laid over the page (overPage)
// or hanging BAR_MIN out of the site's chrome it is in (a menu dropping
// from a header), or a painted drawer in that chrome its button shows.
function lifted(el, style) {
  if (style.position === "fixed" || el.matches("dialog:modal"))
    return true;
  const position = style.position;
  if (position === "static" ? !revealedBy(el) || !painting(el) : position !== "absolute")
    return false;
  if (position === "absolute" && (el.matches(FLOAT_ROLES) || revealed(el) || overPage(el, style)))
    return true;
  let chrome = up(el);
  while (chrome && chrome !== document.body && !siteChrome(chrome)
         && !(chrome.hasAttribute(BAR) && !floats.has(chrome)))
    chrome = up(chrome);
  if (!chrome || chrome === document.body)
    return false;
  // a painted drawer in the site's chrome its button names expanded, laid
  // in the flow of the header (admin.ch's authorities drawer)
  if (position === "static")
    return true;
  const r = el.getBoundingClientRect(), c = chrome.getBoundingClientRect();
  return r.bottom > c.bottom + BAR_MIN || r.top < c.top - BAR_MIN
    || r.right > c.right + BAR_MIN || r.left < c.left - BAR_MIN;
}

// A wrapper over the whole window around a floating layer: lifted over
// the page (a z-index), a <dialog>, a floating role (Ars Technica's
// consent wall), or a scrim (a see-through colour of its own: GitHub's
// dialog backdrop). Not an app's shell in the page's colour.
function windowCover(el, style, w, h) {
  const r = el.getBoundingClientRect();
  if (r.width < FLOAT_WINDOW * w || r.height < FLOAT_WINDOW * h)
    return false;
  const a = alpha(style.backgroundColor);
  return parseInt(style.zIndex, 10) > 0 || el.localName === "dialog" || el.matches(FLOAT_ROLES)
    || (a > 0 && a < SOLID);
}

// A panel its menu button shows: the button naming it (aria-controls)
// expanded, or a popup toggle beside it expanded or checked (Vector's
// dropdowns: the language menu in a wiki's title bar).
const SHOWN_BY = ":scope > [aria-expanded=true], :scope > [aria-haspopup]:checked";

function revealed(el) {
  return revealedBy(el) || !!(el.parentElement && el.parentElement.querySelector(SHOWN_BY));
}

function revealedBy(el) {
  return !!el.id && !!document.querySelector("[aria-expanded=true][aria-controls~=\"" + CSS.escape(el.id) + "\"]");
}

// Whether a wrapper over the whole window, see-through (a web component's
// host: SBB's navigation, no z-index), dims the page under its panel: a
// scrim of its own or of what it holds on the way down (`chain`, the
// wrapper last), a see-through colour on an empty ::before or ::after, or
// on a child over the whole window.
function seeThroughCover(chain) {
  const top = chain[chain.length - 1];
  if (alpha(getComputedStyle(top).backgroundColor) > 0)
    return false;
  const dim = (color) => alpha(color) > 0 && alpha(color) < SOLID;
  return chain.some((q) => PSEUDOS.some((pseudo) => {
    const style = getComputedStyle(q, "::" + pseudo);
    return /^["']/.test(style.content) && style.display !== "none" && dim(style.backgroundColor);
  }) || layered(q).some((kid) => !chain.includes(kid) && dim(getComputedStyle(kid).backgroundColor) && scrim(kid)));
}

// An absolute layer laid over the page's content, not in its flow: a
// popover a portal put in the body (placed from it, not from a box of
// the page: a player's control bar; an empty anchor placing it counts as
// the body: DuckDuckGo's dropdowns from a 0x0 wrapper) at a z-index of FLOAT_Z at least
// (Discourse's menus at 1400; a page's own panel at 10 is no such
// layer), or a side panel along the window's left or right
// edge (SIDE_GUTTER) at a z-index of its own, painted, SIDE_PANEL of the
// window's height at least (OpenStreetMap's sidebar over its map). What lies under its middle is no ancestor of it
// (the page laid out absolutely) and not a box of its own size (its
// wrapper), and under a popover no picture (a caption over a teaser's
// photo). Asked once per element and pass (overs).
const FLOAT_Z = 100;
const SIDE_PANEL = 0.5;
const overs = new Map();

function overPage(el, style) {
  if (!overs.has(el))
    overs.set(el, overContent(el, style));
  return overs.get(el);
}

function overContent(el, style) {
  const z = parseInt(style.zIndex, 10), w = document.documentElement.clientWidth;
  const r = el.getBoundingClientRect();
  if (!(z > 0) || r.width * r.height < FLOAT_AREA)
    return false;
  const side = (r.left <= SIDE_GUTTER || r.right >= w - SIDE_GUTTER) && r.height >= SIDE_PANEL * window.innerHeight
    && painting(el);
  const from = el.offsetParent, anchor = from && from.getBoundingClientRect();
  const portal = z >= FLOAT_Z && (!from || from === document.body || anchor.width * anchor.height === 0);
  if (!portal && !side)
    return false;
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  if (x < 0 || y < 0 || x >= w || y >= window.innerHeight)
    return false;
  for (const under of stackAt(x, y)) {
    if (holds(el, under))
      continue;
    if (holds(under, el))
      return false;
    const u = under.getBoundingClientRect();
    if (Math.abs(u.width - r.width) <= EDGE && Math.abs(u.height - r.height) <= EDGE)
      return false;
    return side || !(PICTURES.has(under.localName) || getComputedStyle(under).backgroundImage !== "none");
  }
  return false;
}

