// Blocks Dark Reader darkens: the white cards, panels and strips of a light
// page turn into opaque near-black panels on the glass. On a page it
// darkens, the text near the window is followed up to the page's
// background (CANVAS, the body): the elements on the way that paint an
// opaque plain colour on the page's side (plain: low chroma, dark, no
// picture, no player over half of it) and do not float (floats: fixed,
// sticky, a popup) are its blocks; any other element painting something
// (a coloured button, a brand block, a picture) ends the way up, keeping
// its colours. A block as wide as the window or down a page column
// (column) is a layer of the page's background: CANVAS, as markCanvas
// marks them. Of the others, the outermost gets BLOCK "veil", a light
// veil of the glass's colour (lighter than a bar's), its border kept; the
// blocks inside it BLOCK "glass", see-through: veils do not stack, but a
// button or a field (FIELDS) keeps a veil of its own; sibling blocks whose
// veils would overlap give theirs to their parent (mergeVeils). An
// outermost block laid over a picture (overPicture: a teaser's caption
// card over the foot of its photo) gets BLOCK "solid" instead: no rule,
// Dark Reader's opaque fill stays, since its text was drawn on an opaque
// card, not on a photo.
// So does one laid over a band of a saturated colour, or over a layer it
// hides (overBand: Le Figaro's radio card over its loading skeleton,
// whose light shine would sweep across a veil: hides).
// A block flush with the page (flush: the page's own colour, FLUSH_NEAR
// each way at most, no shadow and no border, right on the page, over no
// band nor picture, neither a control, a link nor a label: SBB's section
// in a centred column, its journey form on it) was never seen as a block:
// it is a layer of the page's background, BLOCK "glass flush", and ends
// the way up as CANVAS does; a card on it is the outermost block. A veil
// would draw a box the page never showed, and its card would be
// see-through, half on the red band, half on the veil.
// An empty ::before or ::after of a block painting its colour (a band
// along the top of a card: bands) is named in BLOCK too, and cleared, or
// it stays an opaque dark band on the veil. The
// marks stay while Dark Reader darkens the page (a block marked reads as
// see-through: nothing to measure again) and go with it. The text is
// that of markInk (shownText).
const VEILED = "veil";
const SEE_THROUGH = "glass";
const OPAQUE = "solid";
const FLUSH = "flush";
const FLUSH_NEAR = 6;
const FIELDS = "button, [role=button], select, textarea";

function markBlocks(near, texts) {
  if (!darkened)
    return;
  const kinds = new Map(), floating = new Map();
  // fixed, sticky, or a popup (absolute over the page, a z-index set),
  // itself or an ancestor
  const floats = (el) => {
    if (!el || el === document.body)
      return false;
    if (!floating.has(el)) {
      const style = getComputedStyle(el);
      floating.set(el, style.position === "fixed" || style.position === "sticky" || el.hasAttribute(BAR)
        || (style.position === "absolute" && style.zIndex !== "auto") || floats(up(el)));
    }
    return floating.get(el);
  };
  // true for a block, null for an element that paints nothing, false for
  // one that ends the way up
  const fill = (el) => {
    const style = getComputedStyle(el);
    const color = style.backgroundColor;
    if (alpha(color) < CLEAR && style.backgroundImage === "none")
      return null;
    if (MEDIA.has(el.localName) || alpha(color) < SOLID || floats(el) || !plain(el, color, BLOCK_CHROMA))
      return false;
    if (!column(el, color))
      return flush(el, style, color) ? FLUSH : true;
    pageColors.add(color);
    mark(el, CANVAS);
    return false;
  };
  // the page's own colour: the body's (or the root's) as Dark Reader
  // paints it, the generic style off for the read; read once per pass
  let page;
  const flush = (el, style, color) => {
    // a control, a link or a label keeps its look
    if (el.matches(FIELDS) || el.localName === "a"
        || [...el.childNodes].some((node) => node.nodeType === Node.TEXT_NODE && node.data.trim()))
      return false;
    const c = channels(color);
    const close = (other) => {
      const o = channels(other);
      return !!c && !!o && c.every((v, i) => Math.abs(v - o[i]) <= FLUSH_NEAR);
    };
    if (page === undefined)
      page = unstyled(document.body) || unstyled(document.documentElement);
    if (!((page && close(page)) || [...pageColors].some(close))
        || (style.boxShadow.match(PAINT) || []).some((s) => alpha(s) > 0)
        || SIDES.some((s) => style["border" + s + "Style"] !== "none" && parseFloat(style["border" + s + "Width"]) > 0
          && alpha(style["border" + s + "Color"]) > 0 && !close(style["border" + s + "Color"])))
      return false;
    // right on the page: nothing on the way up paints but its layers, and
    // nothing under it shows it as a box (a band, a photo it overlaps)
    for (let p = up(el); p && p !== document.body; p = up(p)) {
      const value = kind(p);
      if (value !== null && value !== FLUSH && !p.hasAttribute(CANVAS))
        return false;
    }
    return !overPicture(el, null, media) && !overBand(el);
  };
  const kind = (el) => {
    if (!kinds.has(el)) {
      const had = el.getAttribute(BLOCK);
      kinds.set(el, had !== null ? (had.split(" ").includes(FLUSH) ? FLUSH : true)
        : el.hasAttribute(CANVAS) ? false : fill(el));
    }
    return kinds.get(el);
  };
  const overs = new Map(), veiled = new Set();
  let pictures = null;
  const media = () => pictures || (pictures = nearMedia(near));
  for (const el of texts) {
    const blocks = [];
    let stop = null;
    for (let p = el; p && p !== document.body; p = up(p)) {
      const value = kind(p);
      if (value === FLUSH && !p.hasAttribute(BLOCK))
        p.setAttribute(BLOCK, [SEE_THROUGH, FLUSH, ...bands(p)].join(" "));
      if (value === false || value === FLUSH) {
        stop = p;
        break;
      }
      if (value)
        blocks.push(p);
    }
    blocks.forEach((b, j) => {
      const outermost = j === blocks.length - 1 && !b.matches(FIELDS);
      if (!overs.has(b) && !b.matches(FIELDS))
        overs.set(b, (outermost && overPicture(b, stop, media)) || overBand(b));
      // a button keeps a veil of its own, on its card's; a card inside a
      // veiled panel laid over a band of the panel's (SBB's journey form
      // on its results panel) keeps its fill, or the band shows through
      const role = outermost || overs.get(b) ? (overs.get(b) ? OPAQUE : VEILED)
        : b.matches(FIELDS) ? VEILED : SEE_THROUGH;
      if (role === VEILED && outermost)
        veiled.add(b);
      const value = [role, ...bands(b)].join(" ");
      if (b.getAttribute(BLOCK) !== value)
        b.setAttribute(BLOCK, value);
    });
  }
  mergeVeils(veiled, (el) => kind(el) === null && !floats(el));
}

// Sibling blocks whose veils overlap (PyPI's "verified" source above its
// data block, which a negative margin pulls up 10 px under it) would stack
// two veils into a darker strip where they meet. Their parent, painting
// nothing and not floating (bare), gets the one veil instead and they
// "glass" in it, when their boxes together cover MERGE_SHARE of its box
// at least (no veil spread over what else it holds). Marked, the parent is
// a block of its own on the next pass: the outermost one.
const MERGE_SHARE = 0.9;

function mergeVeils(veiled, bare) {
  const siblings = new Map();
  for (const b of veiled) {
    const p = up(b);
    if (p && p !== document.body)
      siblings.set(p, [...(siblings.get(p) || []), b]);
  }
  for (const [parent, blocks] of siblings) {
    const boxes = blocks.map((b) => b.getBoundingClientRect());
    if (!boxes.some((r, i) => boxes.slice(i + 1).some((o) => crosses(r, o))) || !bare(parent))
      continue;
    const r = parent.getBoundingClientRect();
    if (overlap(r, union(boxes)) < MERGE_SHARE * r.width * r.height)
      continue;
    parent.setAttribute(BLOCK, VEILED);
    for (const b of blocks)
      b.setAttribute(BLOCK, [SEE_THROUGH, ...bands(b)].join(" "));
  }
}

// Whether two boxes share more than a pixel each way.
function crosses(a, b) {
  return Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1
    && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
}

// The box round boxes.
function union(boxes) {
  return {
    left: Math.min(...boxes.map((o) => o.left)), top: Math.min(...boxes.map((o) => o.top)),
    right: Math.max(...boxes.map((o) => o.right)), bottom: Math.max(...boxes.map((o) => o.bottom)),
  };
}

// Whether a block lies over a picture: the element that ends its way up
// paints a background picture sized to its box (as onPicture reads one: a
// hero's photo), or an <img> or a <video> near the window, larger than an
// icon (ICON_SIDE) and not inside it, lies under OVER_SHARE of it at least
// (media), by the part of it shown (shownBox): what its ancestors clip
// (overflow) is not under the block (a cover image cut down to its card,
// its box running over the cards above and below).
const OVER_SHARE = 0.1;
const OVER_MEDIA = "img, video";

function nearMedia(near) {
  return everywhere(OVER_MEDIA).filter((m) => {
    const r = m.getBoundingClientRect();
    return near(m) && r.width > ICON_SIDE && r.height > ICON_SIDE;
  });
}

function overPicture(block, stop, media) {
  if (stop) {
    const style = getComputedStyle(stop);
    if (/url\(/.test(style.backgroundImage) && /cover|contain/.test(style.backgroundSize))
      return true;
  }
  const r = block.getBoundingClientRect();
  // the whole box first: most pictures are elsewhere, and what their
  // ancestors let show of them (shownBox) is only a part of it
  return media().some((m) => overlap(r, m.getBoundingClientRect()) >= OVER_SHARE * r.width * r.height
    && !holds(block, m) && overlap(r, shownBox(m)) >= OVER_SHARE * r.width * r.height);
}

// Whether a block lies over a band of a saturated colour (SBB's journey
// form, a white card pulled up half over the red band of its hero, a
// sibling before it): at one of OVER_POINTS points down the middle of its
// box, the first element behind it painting anything paints an opaque
// colour of OVER_CHROMA at least, no picture, under OVER_SHARE of the
// block at least. A veil would take the band's colour (a dark red box,
// its grey text lost on it). So is one over a layer it hides (hides).
const OVER_CHROMA = 0.4;
const OVER_POINTS = [0.25, 0.5, 0.75];

function overBand(block) {
  const r = block.getBoundingClientRect();
  const root = block.getRootNode();
  const at = root.elementsFromPoint ? root : document;
  for (const y of OVER_POINTS) {
    const stack = at.elementsFromPoint(r.left + r.width / 2, r.top + y * r.height);
    const i = stack.indexOf(block);
    const behind = i < 0 ? null : stack.slice(i + 1).find((el) => {
      const style = getComputedStyle(el);
      return alpha(style.backgroundColor) >= CLEAR || style.backgroundImage !== "none";
    });
    if (behind && (saturatedBand(behind, r) || hides(block, behind, r)))
      return true;
  }
  return false;
}

function saturatedBand(el, r) {
  const style = getComputedStyle(el);
  return style.backgroundImage === "none" && alpha(style.backgroundColor) >= SOLID
    && chroma(style.backgroundColor) >= OVER_CHROMA
    && overlap(r, el.getBoundingClientRect()) >= OVER_SHARE * r.width * r.height;
}

// Whether a block hides an element painted behind it (Le Figaro's radio
// card, opaque white over its loading skeleton, a light shine sweeping
// across it): not one it lies in, its box HIDE_SHARE inside the block's at
// least. The site never shows it; a veil would.
const HIDE_SHARE = 0.9;

function hides(block, el, r) {
  const o = el.getBoundingClientRect();
  return !holds(el, block) && overlap(r, o) >= HIDE_SHARE * o.width * o.height;
}

function overlap(a, b) {
  return Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left))
    * Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
}

// The part of an element's box its ancestors leave shown: each one hiding
// its overflow (along either axis) cuts it to its own box.
function shownBox(el) {
  const r = el.getBoundingClientRect();
  let {left, top, right, bottom} = r;
  for (let p = up(el); p && p !== document.body; p = up(p)) {
    const style = getComputedStyle(p);
    const x = style.overflowX !== "visible", y = style.overflowY !== "visible";
    if (!x && !y)
      continue;
    const box = p.getBoundingClientRect();
    if (x)
      left = Math.max(left, box.left), right = Math.min(right, box.right);
    if (y)
      top = Math.max(top, box.top), bottom = Math.min(bottom, box.bottom);
  }
  return {left, top, right, bottom};
}

// The empty ::before and ::after of a block painting its colour, opaque,
// no picture (a white band along the top of a card, darkened with it),
// read once: a block marked keeps those it named (its colour is the
// veil's then, and theirs cleared).
function bands(block) {
  const had = block.getAttribute(BLOCK);
  if (had !== null)
    return PSEUDOS.filter((p) => had.split(" ").includes(p));
  const color = getComputedStyle(block).backgroundColor;
  return PSEUDOS.filter((p) => {
    const style = getComputedStyle(block, "::" + p);
    return style.content === "\"\"" && style.display !== "none" && style.backgroundImage === "none"
      && alpha(style.backgroundColor) >= SOLID && near(style.backgroundColor, color);
  });
}

// Link cards a site paints itself: on a see-through page Dark Reader
// leaves alone (the site's own dark theme, or its light one), a row of
// teasers or link cards in an opaque colour sits on the glass as full
// panels (SRF's teasers, the Docker docs' link cards, crates.io's crate
// cards, 72 px high). A link near the window leads to its card (cardOf):
// the link itself or the box painted round it. So does text near the
// window not in a link (panelOf): the outermost box painted under it on
// its layer (a module of Heise's in its card colour, a heading over a
// list of links; PyPI's tinted sidebar cards), a box of links alone
// staying a menu. A card drawn in faces of one colour (cardFaces: PyPI's
// source line over its data block) is the box round them, if that box
// reads as a card. A card at least CARD_LOW px each way and CARD_SIDE px
// one way, not a layer of the page (wide, large), painting an opaque
// colour on the page's side, tinted BLOCK_CHROMA at most (plain; thin
// gradient lines framing it allowed: the French state's DSFR tiles), not in
// anything floating over the page (afloat), holding at most CARD_LINKS
// links (a link's: not a box of a list of links) and no picture over
// CARD_PICTURE of it (a photo's card: the photo is the card) nor one set
// on it as on a mat (cardLike: a shop's product tile), not laid over a
// saturated band (overBand), and
// one of CARD_ROW cards at least in that colour and of one width or
// height (a row of cards, not a lone panel: YouTube's notice card keeps its own fill, unless light and
// right on the glass: lone) or a module
// across MODULE_WIDE of the window at least and lower than a page column
// (COLUMN_TALL: Heise's promotion, alone in view; a section's card taller
// than the window keeps its fill), and not a box outlined by a border
// (framed), gets BLOCK "veil"; a code block (pre) gets it at any height,
// outlined or alone (PyPI's grey code blocks, a one-line command too)
// as Dark Reader's darkened cards do: the surface of the page's tone at
// BLOCK_VEIL_OPACITY, its border kept. A
// box inside it in its colour gets "glass" (veils do not stack), unless
// it holds a picture (CARD_MEDIA: a photo's frame keeps its colour behind
// it); so do the faces cardOf found filling it. At most BRAND_ELEMENTS
// links and FILL_NODES boxes in a card are looked at, and each element on
// the way up from the text once (panelOf). The marks are
// judged again once the tone changes (a site following the system's
// scheme repaints its cards), and go when the page is darkened or not
// glass.
const CARD_SIDE = 120;
const CARD_LOW = 64;
const CARD_ROW = 2;
const CARD_LINKS = 4;
const CARD_PICTURE = 0.9;
const CARD_MEDIA = "img, picture, video, canvas";
const MODULE_WIDE = 0.7;
let cards = new Map(), cardTone = null;

function markCards(near, texts) {
  const on = !darkened && glassPage && tone !== null;
  if (!on || tone !== cardTone) {
    for (const el of cards.keys())
      el.removeAttribute(BLOCK);
    cards = new Map();
    cardTone = tone;
  }
  if (!on)
    return;
  // a box is looked at once from its links and once from its text (a
  // module holding more links than a link's card may)
  const found = new Map(), byLink = new Set(), byText = new Set();
  // whether a box (`r` its size) in `color` reads as a card; a code block
  // (pre) does at any height, outlined or not, and alone
  const fits = (el, r, color, link) => {
    const code = el.localName === "pre";
    return (code || Math.min(r.width, r.height) >= CARD_LOW) && Math.max(r.width, r.height) >= CARD_SIDE
      && !wide(el) && !large(el) && alpha(color) >= SOLID && plain(el, color, BLOCK_CHROMA, true) && !afloat(el)
      && cardLike(el, r, link ? CARD_LINKS : Infinity) && (code || !framed(el, link)) && !overBand(el);
  };
  const judge = (el, link, faces) => {
    const looked = link ? byLink : byText;
    if (!el || looked.has(el) || found.has(el))
      return;
    looked.add(el);
    const color = getComputedStyle(el).backgroundColor;
    // the box round the card's faces (cardFaces), or the face alone when
    // that box reads as no card
    const [box, size, parts] = cardFaces(el, color);
    if (found.has(box))
      return;
    let card = el, r = el.getBoundingClientRect();
    if (box !== el && !looked.has(box)) {
      looked.add(box);
      if (fits(box, size, color, link))
        card = box, r = size, faces = [...faces, ...parts];
    }
    if (card === el && !fits(el, r, color, link)) {
      if (lone(el, r, color))
        lones.set(el, color);
      return;
    }
    found.set(card, [color, faces, card.localName === "pre"]);
  };
  const lones = new Map();
  const links = everywhere("a[href]");
  for (let i = 0; i < links.length && i < BRAND_ELEMENTS; i++)
    if (near(links[i])) {
      const [el, faces] = cardOf(links[i]);
      judge(el, links[i], faces);
    }
  const outer = new Map();
  for (const el of texts)
    if (!el.closest("a[href]"))
      judge(panelOf(el, outer), null, []);
  const across = MODULE_WIDE * document.documentElement.clientWidth;
  const low = COLUMN_TALL * window.innerHeight;
  const module = (r) => r.width >= across && r.height < low;
  // a row: boxes of one colour sharing a width (a column, PyPI's sidebar
  // cards) or a height (a line of teasers); a notice in the cards' white
  // below them shares neither
  const sized = [];
  for (const [el, color] of cards)
    if (color !== null && !found.has(el))
      sized.push([color, el.getBoundingClientRect()]);
  for (const [el, [color]] of found)
    sized.push([color, el.getBoundingClientRect()]);
  const row = (color, r) => sized.filter(([c, o]) => c === color
    && (Math.abs(o.width - r.width) < 2 || Math.abs(o.height - r.height) < 2)).length >= CARD_ROW;
  for (const [el, [color, faces, code]] of found)
    if (code || module(el.getBoundingClientRect()) || row(color, el.getBoundingClientRect())) {
      veilCard(el, color);
      for (const face of faces)
        cards.set(face, null), face.setAttribute(BLOCK, SEE_THROUGH);
    } else if (lone(el, el.getBoundingClientRect(), color)) {
      lones.set(el, color);
    }
  for (const [el, color] of lones)
    if (!cards.has(el))
      veilCard(el, color);
}

// A panel alone on the glass in the page's tone: a box that reads as
// no card or is one alone in its colour (lower than CARD_LOW, outlined,
// narrower than a module: GitHub's #f6f8fa header of a file list, 54 px
// high; the French state's lone grey "France services" panel) but paints an opaque plain colour of the tone (under a light
// tone BRAND_LIGHT of luminance at least; under a dark one under LONE_DARK
// and lower than CARD_LOW, a strip rather than a card: GitHub's dark
// rgb(21, 27, 35) box of the latest commit, 54 px high, where YouTube's
// dark notice card and GitHub's dark pinned repositories keep their fill;
// BLOCK_CHROMA of
// chroma at most, thin lines allowed: plain) right
// on the glass (onGlass under it, no page layer, CANVAS, round it), a tint
// of its own (not white nor black, nor one of the page's colours, pageColors: a white
// card or a box in the page's colour left on the glass keeps its fill, as
// YouTube's sign-in nudge does), LONE_LOW px each way and CARD_SIDE one
// way at least, not a layer of the page (wide, large), floating (afloat),
// a picture's mat (cardLike) nor laid over a saturated band (overBand):
// it stands as a solid slab on the glass, and is veiled as cards are.
const LONE_LOW = 40;
const LONE_DARK = 0.05;

function lone(el, r, color) {
  const y = luminance(color);
  const toned = tone === "light" ? y >= BRAND_LIGHT && y < 1 : tone === "dark" && y !== null && y > 0 && y < LONE_DARK
    && Math.min(r.width, r.height) < CARD_LOW;
  return toned && Math.min(r.width, r.height) >= LONE_LOW && Math.max(r.width, r.height) >= CARD_SIDE
    && !wide(el) && !large(el) && alpha(color) >= SOLID && !pageColors.has(color) && !el.closest("[" + CANVAS + "]")
    && plain(el, color, BLOCK_CHROMA, true) && !afloat(el) && onGlass(up(el) || el)
    && cardLike(el, r, Infinity) && !overBand(el);
}

// The outermost element painting anything from an element up to the
// layer of the page under it (CANVAS) or the body, itself included, not
// a layer itself (wide, large: a wrapper in the page's colour markBands
// has not marked yet): the panel its text is drawn on; null when none,
// or when the way meets a bar, a block or a surface kept (the text is on
// those). Read once per element and pass (`outer`: that element, or
// false past such a mark).
function panelOf(el, outer) {
  const way = [];
  let p = el, found = null;
  for (; p && p !== document.body && !p.hasAttribute(CANVAS); p = up(p)) {
    if (outer.has(p)) {
      found = outer.get(p);
      break;
    }
    if (p.hasAttribute(BAR) || p.hasAttribute(BLOCK) || p.hasAttribute(KEPT) || cards.has(p)) {
      found = false;
      break;
    }
    way.push(p);
  }
  for (let i = way.length - 1; i >= 0; i--) {
    if (found === null) {
      const style = getComputedStyle(way[i]);
      if ((alpha(style.backgroundColor) >= CLEAR || style.backgroundImage !== "none")
          && !wide(way[i]) && !large(way[i]))
        found = way[i];
    }
    outer.set(way[i], found);
  }
  return found || null;
}

// A card drawn in several faces of one colour: PyPI's sidebar card, its
// source line (a pill label pulled up over its top edge) over its data
// block, in a box painting nothing. The box round them is the card, one
// veil for both (as mergeVeils gives on a darkened page), when two of its
// children at least paint the colour and cover MERGE_SHARE of it; its
// size is that of all it paints in the colour (FILL_NODES boxes, the pill
// included); its faces go see-through in it, a face holding a picture too
// (PyPI's maintainers and their avatars). A box of more than CARD_FACES
// children is a list, not a card's faces. [the element, its box, []]
// otherwise.
const CARD_FACES = 8;

function cardFaces(el, color) {
  const own = [el, el.getBoundingClientRect(), []];
  const box = up(el);
  if (!box || box === document.body || box.children.length > CARD_FACES)
    return own;
  const style = getComputedStyle(box);
  if (alpha(style.backgroundColor) >= CLEAR || style.backgroundImage !== "none")
    return own;
  const r = box.getBoundingClientRect();
  const parts = [...box.children].filter((child) => getComputedStyle(child).backgroundColor === color);
  const covered = parts.reduce((sum, child) => sum + overlap(r, child.getBoundingClientRect()), 0);
  if (parts.length < 2 || covered < MERGE_SHARE * r.width * r.height)
    return own;
  const boxes = [r], inside = box.getElementsByTagName("*");
  for (let i = 0; i < inside.length && i < FILL_NODES; i++)
    if (getComputedStyle(inside[i]).backgroundColor === color)
      boxes.push(inside[i].getBoundingClientRect());
  const u = union(boxes);
  return [box, {...u, width: u.right - u.left, height: u.bottom - u.top}, parts];
}

// The card a link is drawn on, and the faces filling it: the link, or the
// first of CARD_DEPTH elements up from it that paints anything (SBB's
// link stretched over its card from the shadow tree of a component in
// it, IKEA's title link in its card's text), then the outermost box of
// the same size (EDGE) round it painting an opaque colour (IKEA's grey
// service card filling a frame of another grey): that box is the card,
// the boxes painted inside it its faces. [null, []] when the way meets a
// layer of the page or a block marked, or nothing painting.
const CARD_DEPTH = 4;

function cardOf(link) {
  const taken = (el) => el.hasAttribute(CANVAS) || el.hasAttribute(BLOCK) || cards.has(el);
  const paints = (el) => alpha(getComputedStyle(el).backgroundColor) >= CLEAR
    || getComputedStyle(el).backgroundImage !== "none";
  let card = link;
  for (let i = 0; card && card !== document.body && !taken(card) && !paints(card); i++)
    card = i < CARD_DEPTH ? up(card) : null;
  if (!card || card === document.body || taken(card))
    return [null, []];
  const faces = [], r = card.getBoundingClientRect();
  for (let p = up(card); p && p !== document.body && !taken(p); p = up(p)) {
    const a = p.getBoundingClientRect();
    if (Math.abs(a.left - r.left) > EDGE || Math.abs(a.top - r.top) > EDGE
        || Math.abs(a.right - r.right) > EDGE || Math.abs(a.bottom - r.bottom) > EDGE)
      break;
    if (alpha(getComputedStyle(p).backgroundColor) >= SOLID)
      faces.push(card), card = p;
    else if (paints(p))
      break;
  }
  return [card, faces];
}

// Whether a box round a link, not the link itself, draws a border of its
// own: a panel the site outlines (GitHub's pinned repositories, in the
// page's colour), kept as painted; a link card painting itself keeps the
// veil with its border (Docker's tutorial cards).
function framed(el, link) {
  const style = getComputedStyle(el);
  return el !== link && style.borderTopStyle !== "none" && parseFloat(style.borderTopWidth) > 0;
}

// Whether a box painted round links reads as a card: at most `most`
// links in it (its own shadow tree too), no picture over CARD_PICTURE of
// its box `r`, and none over CARD_MAT of it set in from both its sides
// (more than EDGE) and centred in it (MAT_CENTRE of its width: a shop's
// product photo on the tile's colour, its white baked in, LDLC's; the
// tile is the photo's mat and keeps its fill, where a teaser's photo
// spans its card from side to side, SRF's, and a module's sits on one
// side of its text, Heise's promotion). A picture
// not in yet (pending) has no size to judge by (LDLC's lazy product
// photos, sized once loaded), and a veil once set stays: the box is left
// as painted until it loads (its load runs a new pass).
const CARD_MAT = 0.2;
const MAT_CENTRE = 0.1;

function cardLike(el, r, most) {
  let links = el.querySelectorAll("a[href]").length;
  if (el.shadowRoot)
    links += el.shadowRoot.querySelectorAll("a[href]").length;
  if (links > most)
    return false;
  const area = r.width * r.height;
  for (const media of el.querySelectorAll(CARD_MEDIA)) {
    if (pending(media))
      return false;
    const m = media.getBoundingClientRect(), shown = overlap(r, m);
    if (shown >= CARD_PICTURE * area
        || (shown >= CARD_MAT * area && m.left > r.left + EDGE && m.right < r.right - EDGE
          && Math.abs(m.left - r.left - (r.right - m.right)) <= MAT_CENTRE * r.width))
      return false;
  }
  return true;
}

// Whether a picture laid out in the page (not display:none) is still on
// its way: loading (a lazy one near the window), or no picture yet (a
// script's lazy loader not run, a broken one).
function pending(media) {
  return media.localName === "img" && media.getClientRects().length > 0
    && (!media.complete || !media.naturalWidth);
}

function veilCard(card, color) {
  cards.set(card, color);
  card.setAttribute(BLOCK, VEILED);
  const boxes = card.getElementsByTagName("*");
  for (let i = 0; i < boxes.length && i < FILL_NODES; i++) {
    const el = boxes[i];
    if (NOT_FILLS.has(el.localName) || el.hasAttribute(BLOCK) || el.querySelector(CARD_MEDIA)
        || getComputedStyle(el).backgroundColor !== color)
      continue;
    cards.set(el, null);
    el.setAttribute(BLOCK, SEE_THROUGH);
  }
}

// Bands of the page's background the grid of markCanvas steps over (SBB's
// white band under its hero, in the open shadow tree of a component,
// between two rows of the grid): on a see-through page Dark Reader leaves
// alone (glassPage), the text near the window is followed up to the body,
// as markBlocks follows it on a darkened page (shownText reads open shadow
// trees too), and the outermost element painting anything on the way is
// looked at, as the grid looks at the lowest of its stack: one painting an
// opaque plain colour on the page's side, covering the window or as wide
// as it or down a page column (large, column), not a picture (MEDIA) and
// not floating (afloat) nor a cover over a picture (hidesPicture), is a
// layer of the page's background: CANVAS, its
// colour one of the page's. A card or a header on a layer stays (the
// layer is the outermost), as does a layer marked or a surface kept, and
// a band that is the site's own bar (siteBand). A low band among those
// (BAND_LOW) has its rows in its colour filled (fillBar). A sticky row the
// text is in, in the flow still (not stuck: NZZ's row of sections under
// its masthead, an ad above it) and as a bar would be (across RISE_WIDE of
// the window, BAR_MIN to BAND_LOW of its height), painting a plain colour
// on the page's side (plain, not offGlass: NZZ's black row on its grey
// page) and in nothing else floating, is the page's header until it
// sticks: CANVAS (FILL), glass, its colour the bar's (barColors, for
// fillBar), and one of the risers, which markBars veils once stuck (a
// bar) or paints again (settleRisers).
const RISE_WIDE = 0.6;

function markBands(texts) {
  if (darkened || !glassPage)
    return;
  // a layer marked reads as see-through, but is one
  const paints = (el) => {
    const style = getComputedStyle(el);
    return el.hasAttribute(CANVAS) || alpha(style.backgroundColor) >= CLEAR || style.backgroundImage !== "none";
  };
  // the outermost element painting something from an element up to the
  // body, itself included (null: none), read once per element
  const outer = new Map();
  const lowest = (el) => {
    const way = [];
    let p = el;
    for (; p && p !== document.body && !outer.has(p); p = up(p))
      way.push(p);
    let found = p && outer.has(p) ? outer.get(p) : null;
    for (let i = way.length - 1; i >= 0; i--) {
      if (found === null && paints(way[i]))
        found = way[i];
      outer.set(way[i], found);
    }
    return found;
  };
  const layers = new Set(texts.map(lowest));
  for (const el of layers) {
    if (!el || el.hasAttribute(CANVAS) || el.hasAttribute(KEPT) || MEDIA.has(el.localName))
      continue;
    const color = getComputedStyle(el).backgroundColor;
    if (alpha(color) >= SOLID && (large(el) || (column(el, color) && !siteBand(el, color))) && !afloat(el)
        && !hidesPicture(el)) {
      pageColors.add(color);
      layerColors.set(el, color);
      mark(el, CANVAS);
    }
  }
  const h = window.innerHeight;
  for (const el of marked("[" + CANVAS + "=\"\"]"))
    if (layerColors.has(el) && wide(el) && el.getBoundingClientRect().height <= BAND_LOW * h)
      fillBar(el, [layerColors.get(el)]);
  // the sticky element an element is in, null for none, read once each
  const pins = new Map();
  const pin = (el) => {
    if (!el || el === document.body)
      return null;
    if (!pins.has(el))
      pins.set(el, getComputedStyle(el).position === "sticky" ? el : pin(up(el)));
    return pins.get(el);
  };
  for (const el of new Set(texts.map(pin)))
    if (el && rising(el, h)) {
      barColors.set(el, new Set([...(barColors.get(el) || []), getComputedStyle(el).backgroundColor]));
      el.setAttribute(CANVAS, FILL);
      risers.add(el);
      fillBar(el);
    }
  markSeams();
}

function rising(el, h) {
  if (MARKS.some((m) => el.hasAttribute(m)) || el.hasAttribute(KEPT) || stuck(el) || afloat(up(el)))
    return false;
  const color = getComputedStyle(el).backgroundColor;
  const r = el.getBoundingClientRect();
  return alpha(color) >= SOLID && plain(el, color) && !offGlass(color)
    && r.width >= RISE_WIDE * document.documentElement.clientWidth && r.height >= BAR_MIN && r.height <= BAND_LOW * h;
}

// Whether a band lower than a page column is the site's own bar, solid as
// the site drew it, not a band of the page: one along the top or the
// bottom edge of the page (GitHub's dark masthead in the flow, a footer),
// within EDGE px, or one holding the site's menus (BAND_MENUS, in its own
// shadow tree too) or in them (siteChrome). Only a bar as deep as the
// glass, or deeper on the page's side, stays: one off the glass towards
// the other side by more than BAND_GLASS of contrast (IKEA's grey utility
// bar in its dark theme, lighter than the dark glass; PyPI's grey tab band
// under its project header, darker than the light glass) would stand as an
// opaque slab on it, and is a band of the page.
const BAND_MENUS = "nav, header, footer, [role=navigation], [role=banner], [role=contentinfo]";
const BAND_GLASS = 1.1;

function siteBand(el, color) {
  if (tall(el) || offGlass(color))
    return false;
  const r = el.getBoundingClientRect(), y = window.scrollY;
  if (r.top + y <= EDGE || r.bottom + y >= document.documentElement.scrollHeight - EDGE)
    return true;
  if (el.querySelector(BAND_MENUS) || (el.shadowRoot && el.shadowRoot.querySelector(BAND_MENUS)))
    return true;
  for (let p = el; p && p !== document.body; p = up(p))
    if (siteChrome(p))
      return true;
  return false;
}

// Whether a colour lies off the glass (GLASS) towards the other side of the
// page's tone, by more than BAND_GLASS of contrast: lighter on a dark page,
// darker on a light one.
function offGlass(color) {
  const glass = luminance(getComputedStyle(document.documentElement).getPropertyValue(GLASS).trim());
  const y = luminance(color);
  if (glass === null || y === null)
    return false;
  return (tone === "dark" ? y > glass : y < glass) && contrast(y, glass) > BAND_GLASS;
}

// Whether an element floats over the page: fixed, sticky, or a popup
// (absolute over the page, a z-index set), itself or an ancestor.
function afloat(el) {
  for (let p = el; p && p !== document.body; p = up(p)) {
    const style = getComputedStyle(p);
    if (style.position === "fixed" || style.position === "sticky"
        || (style.position === "absolute" && style.zIndex !== "auto"))
      return true;
  }
  return false;
}

