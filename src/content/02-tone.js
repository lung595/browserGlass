// Grey text between these two luminances (#666 to #aaa: Hacker News'
// #828282 meta lines, a dark theme's muted labels) reads on both a light
// and a dark page: it votes only when no other text does.
const MID_LOW = 0.15;
const MID_HIGH = 0.4;

// The site's own menus: a nav, the page's header and footer (not those of
// an article or a section), and their ARIA roles. A portal's dark header
// can hold hundreds of links before the light content: they vote only when
// no other text does.
function siteChrome(el) {
  const name = el.localName;
  if (name === "nav")
    return true;
  const role = el.getAttribute("role");
  if (role === "navigation" || role === "banner" || role === "contentinfo")
    return true;
  return (name === "header" || name === "footer")
    && !(el.parentElement && el.parentElement.closest("article, aside, main, nav, section"));
}

// A dialog laid over the page (a <dialog>, the roles dialog and
// alertdialog, aria-modal), shown or not: a promotion's white headline on
// its black backdrop tells the dialog's tone, not the page's under it. Its
// text votes as the site's menus do, only when no other text does.
function overlay(el) {
  const role = el.getAttribute("role");
  return el.localName === "dialog" || role === "dialog" || role === "alertdialog"
    || el.getAttribute("aria-modal") === "true";
}

// The text nodes read per measure, at most.
const SAMPLE_NODES = 400;
// The text nodes walked per measure (hidden and empty ones included), at
// most.
const SAMPLE_WALK = 2000;
// Characters of visible text that settle the tone; until then (a
// single-page app still rendering), each resize of the body measures again,
// at most RESIZE_MEASURES times.
const ENOUGH_TEXT = 200;
const RESIZE_MEASURES = 20;
let sampled = 0;
let resizeMeasures = 0;
// The text parents the last measure read, each with its luminance (null:
// not shown): nativeDark() compares them before and after its marks.
let voted = new Map();

// Text on a card: inside an element below the body that paints an opaque
// background colour of its own and is not a layer of the page's
// background (backdrop), as a news site's dark video cards on its white
// page. That text is read on its card, whatever the glass behind the page
// shows: it tells the card's tone, not the page's. A box painting the
// colour of the page layer it lies on (onLayer) is the page, not a card:
// Watson's teasers, white in its white rows, hold the page's text once
// the rows are glass (else only the pink section titles left on the rows
// would vote, and make the white page dark). The root, the body and
// <main> are the page. Looked up once per element and measure.
function onCard(el, cards) {
  if (!el || el === document.body || el === document.documentElement || el.localName === "main")
    return false;
  if (cards.has(el))
    return cards.get(el);
  const color = getComputedStyle(el).backgroundColor;
  const value = alpha(color) >= OWN_BG
    ? !backdrop(el) && !onLayer(el, color) : onCard(el.parentElement, cards);
  cards.set(el, value);
  return value;
}

// Whether the first element painting anything above `el` is a page layer
// (CANVAS) whose own colour is `color`: the colour it paints now, read
// with the mark off (a page switching its theme repaints its layers).
// Read once per layer and pass (layerFills, emptied once the pass is done).
const layerFills = new Map();

function onLayer(el, color) {
  for (let e = el.parentElement; e && e !== document.body && e !== document.documentElement; e = e.parentElement) {
    if (e.hasAttribute(CANVAS)) {
      if (!layerFills.size)
        queueMicrotask(() => layerFills.clear());
      if (!layerFills.has(e))
        layerFills.set(e, unmarked(e, CANVAS));
      return layerFills.get(e) === color;
    }
    if (alpha(getComputedStyle(e).backgroundColor) >= OWN_BG)
      return false;
  }
  return false;
}

// A layer of the page's background (CANVAS, or large and not yet marked)
// starts within the first screen of the document: a band as wide and
// almost as tall that starts below it is a card, as a shop's dark footer
// under its light page. A page panel not yet marked is one too: a column
// at least PANEL_WIDE of the window wide, as tall as most of it and down
// to its bottom (COLUMN_TALL, COLUMN_GAP), as ch.ch's white left half
// beside its see-through right one; column() cannot mark it before the
// tone is known, and its text is the page's.
const PANEL_WIDE = 0.4;

function backdrop(el) {
  return (el.hasAttribute(CANVAS) || large(el) || panel(el))
    && el.getBoundingClientRect().top + window.scrollY < window.innerHeight;
}

function panel(el) {
  const r = el.getBoundingClientRect();
  return r.width >= PANEL_WIDE * document.documentElement.clientWidth && tall(el)
    && r.bottom >= (1 - COLUMN_GAP) * window.innerHeight;
}

// Text drawn over a picture (an <img>, a <video>, a <canvas>, an <svg> or
// a background image sized to cover its box, not a texture nor an icon,
// under its middle: a shop's white headlines on its banners) is read on
// the picture, as on a card, in the tone's vote and by the ink (inkText),
// a dialog's scrim laid over both aside. One hit test per element in the
// window, at most PICTURE_TESTS elements per measure. Text out of the window cannot
// be hit tested: it is on a picture when, up to PICTURE_DEPTH parents up
// (not past a layer of the page or a card), a parent shows a background
// image sized to cover or holds a picture whose box takes in the text's
// (Watson's white bylines on the photos of the rows above the window,
// once those rows are glass); else it is on the page.
const PICTURES = new Set(["img", "picture", "video", "canvas", "svg"]);
const PICTURE_TESTS = 200;
const PICTURE_DEPTH = 4;

function onPicture(el, pictures) {
  if (pictures.has(el))
    return pictures.get(el);
  let value = false;
  const r = el.getBoundingClientRect();
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  if (r.width && pictures.size < PICTURE_TESTS
      && x >= 0 && y >= 0 && x < window.innerWidth && y < window.innerHeight) {
    const stack = stackAt(x, y);
    // what lies above the text is painted over it, not behind it (a
    // cookie dialog and its scrim): the walk starts at the text, or at
    // what it holds or what holds it below the body (text the pointer
    // passes through is not listed, nor are its parents: the whole stack)
    const at = stack.findIndex((e) => e !== document.body && e !== document.documentElement
      && (holds(el, e) || holds(e, el)));
    for (const e of at > 0 ? stack.slice(at) : stack) {
      if (e === document.body || e === document.documentElement || e.hasAttribute(CANVAS))
        break;
      if (holds(el, e))
        continue;
      const style = getComputedStyle(e);
      if ((/url\(/.test(style.backgroundImage) && /cover|contain/.test(style.backgroundSize))
          || (!holds(e, el) && PICTURES.has(e.localName))) {
        value = true;
        break;
      }
      // a card under the text: onCard's
      if (alpha(style.backgroundColor) >= OWN_BG)
        break;
    }
  } else if (r.width && pictures.size < PICTURE_TESTS) {
    value = pictureUnder(el, r);
  }
  pictures.set(el, value);
  return value;
}

const PICTURE_SELECTOR = [...PICTURES].join(", ");

function pictureUnder(el, r) {
  const covers = (b) => b.left <= r.left && b.right >= r.right && b.top <= r.top && b.bottom >= r.bottom;
  // a picture met at a lower level is not tested again higher up
  const tested = new Set();
  for (let e = el.parentElement, i = 0; e && e !== document.body && i < PICTURE_DEPTH;
       e = e.parentElement, i++) {
    if (e.hasAttribute(CANVAS))
      return false;
    const style = getComputedStyle(e);
    if (/url\(/.test(style.backgroundImage) && /cover|contain/.test(style.backgroundSize))
      return true;
    for (const p of e.querySelectorAll(PICTURE_SELECTOR)) {
      if (tested.has(p))
        continue;
      tested.add(p);
      if (covers(p.getBoundingClientRect()) && !holds(p, el) && !holds(el, p))
        return true;
    }
    if (alpha(style.backgroundColor) >= OWN_BG)
      return false;
  }
  return false;
}

// Text out of sight that checkVisibility still counts: the "visually
// hidden" pattern of a skip link or a label for screen readers, clipped
// to nothing (clip, clip-path inset(50%)), in a box of a pixel that hides
// its overflow, or placed above or left of the page until focused, on the
// element or up to HIDDEN_DEPTH - 1 of its parents. A dark app's black
// "Skip to main content" link does not vote. Nor does text whose middle
// lies left or right of the window: a carousel's next slide, laid beside
// the one shown (its white headline, meant for a picture not yet hit
// tested by onPicture, would make a white page dark).
const HIDDEN_DEPTH = 2;

function unseen(el) {
  const r = el.getBoundingClientRect();
  const x = r.left + r.width / 2;
  if (r.right + window.scrollX <= 0 || r.bottom + window.scrollY <= 0 || x < 0 || x >= window.innerWidth)
    return true;
  for (let e = el, i = 0; e && e !== document.body && i < HIDDEN_DEPTH; e = e.parentElement, i++) {
    const style = getComputedStyle(e);
    const box = e === el ? r : e.getBoundingClientRect();
    if ((box.width <= 1 || box.height <= 1) && style.overflow !== "visible")
      return true;
    const [top, right, bottom, left] = (/^rect\((.*)\)/.exec(style.clip) || ["", ""])[1]
      .split(/[\s,]+/).map(parseFloat);
    if (right - left <= 1 || bottom - top <= 1)  // NaN (auto) is not
      return true;
    const inset = /^inset\(([\d.]+)%/.exec(style.clipPath);
    if (inset && parseFloat(inset[1]) >= 50)
      return true;
  }
  return false;
}

// A drawing board (Excalidraw): a <canvas> filling the window
// (BOARD_COVER of it at least) paints the page's background itself, its
// white not seen in any style; what text the app shows lies over it (on a
// picture: its welcome screen's pale grey hints) or on its toolbars
// (cards). When no text on the page's background decides, the board's
// pixels do: one painted opaque (BOARD_CLEAR of its pixels see-through at
// most, not an app's empty top layer), unfiltered, gives the tone of its
// median luminance. Its pixels are read again at each measure (a board is
// redrawn without a mutation), on a canvas SAMPLE_SIDE px at most.
const BOARD_COVER = 0.8;
const BOARD_CLEAR = 0.1;

// A board's tone is read again once BOARD_MS old, at once when its size or
// the page's classes change, and on the first settle step; near mid-grey it
// keeps its side until the median passes BOARD_LIGHT or BOARD_DARK (no flip
// on each redraw).
const BOARD_MS = 400;
const BOARD_LIGHT = 0.20;
const BOARD_DARK = 0.16;
const boards = new WeakMap();

function boardTone() {
  const w = window.innerWidth, h = window.innerHeight;
  const key = document.documentElement.className + "|" + document.body.className;
  for (const c of document.body.getElementsByTagName("canvas")) {
    const r = c.getBoundingClientRect();
    if (seen(r, w, h) < BOARD_COVER * w * h || getComputedStyle(c).filter !== "none"
        || !c.checkVisibility({visibilityProperty: true, opacityProperty: true}))
      continue;
    const was = boards.get(c);
    const same = was && was.w === c.width && was.h === c.height && was.key === key;
    if (same && settleStep !== 1 && performance.now() - was.at < BOARD_MS)
      return was.tone;
    let s;
    try {
      s = pixels(c, r);
    } catch (e) {
      continue;  // a canvas another origin's picture tainted
    }
    if (s && s.clear <= BOARD_CLEAR) {
      const y = s.inks[INK_STEPS / 2];
      const tone = same && was.tone
        ? (was.tone === "dark" ? (y > BOARD_LIGHT ? "light" : "dark") : (y < BOARD_DARK ? "dark" : "light"))
        : y > 0.179 ? "light" : "dark";
      boards.set(c, {w: c.width, h: c.height, at: performance.now(), tone, key});
      return tone;
    }
    boards.delete(c);
  }
  return null;
}

// The page's own colour, when no text on the page's background decides
// (a portal whose sections fade in once scrolled to, at opacity 0 until
// then, its carousel's text over pictures): the opaque background colour
// the body paints without the add-on's styles (unstyled: the generic page
// rules skip KEPT), null when it paints none. A white body is a light
// page, whatever its cards and pictures hold. The root is not read: the
// tone's tint lies on it once measured. measure() reads the fill once and
// hands it to lightBody too: each read is a style flush of the body.
function paintTone(fill) {
  const light = fill !== null && alpha(fill) >= SOLID ? isLight(fill) : null;
  return light === null ? null : light ? "light" : "dark";
}

// Under a light theme, a body painting an opaque light colour of its own
// is a light page before the text votes, unless the page shows a dark
// version of its own (ownDark): the white text on its photos, its black
// cards and its brand sections that the page rules made see-through
// (frame.work's hero lines, rust-lang's coloured bands) tells their tone,
// not the page's. The colour is the body's without the generic style
// (unstyled, the one paintTone read when given: `own`), or, a site style
// clearing it whatever the marks (rust-lang's), without any of the add-on's
// styles (nativeBody). Under a dark theme the text decides, as before.
function lightBody(own) {
  if (window.matchMedia("(prefers-color-scheme: dark)").matches || ownDark())
    return false;
  const fill = (own === undefined ? unstyled(document.body) : own) || nativeBody();
  return fill !== null && alpha(fill) >= SOLID && isLight(fill) === true;
}

// The body's background colour with the add-on's styles off (OFF on the
// root for the read, the transitions held), null when it paints none. The
// transitions the styles start once back (a site style fading backgrounds
// in) are cancelled. Read again only once the classes of the root or the
// body, or the number of style sheets, change.
let nativeKey = null, nativeFill = null;

function nativeBody() {
  const root = document.documentElement, body = document.body;
  // a body class can be a page's own dark theme (body.nightmode): always
  // read again on a class change; retone() is throttled
  const key = root.className + "|" + body.className + "|" + document.styleSheets.length;
  if (key === nativeKey)
    return nativeFill;
  if (root.hasAttribute(OFF))
    return fillOf(getComputedStyle(body));
  const before = new Set(document.getAnimations());
  steady(() => {
    root.setAttribute(OFF, "");
    nativeFill = fillOf(getComputedStyle(body));
    root.removeAttribute(OFF);
    getComputedStyle(body).backgroundColor;
  });
  for (const a of document.getAnimations())
    if (a instanceof CSSTransition && !before.has(a))
      a.cancel();
  nativeKey = key;
  return nativeFill;
}

// A level of the vote decides with VOTE_NODES text nodes or VOTE_CHARS
// characters: a lone short line (a loading message left under the app,
// a skip link) gives way to the next level, the text on cards included.
const VOTE_NODES = 2;
const VOTE_CHARS = 40;

// The tone from the colour of the text shown, the site styles included:
// the visible text of the body votes, each node by its length (capped, so
// one long paragraph does not outweigh the page); the text on the page's
// background (not on a card nor a picture, onCard, onPicture), outside
// the site's menus and its dialogs (overlay), decides
// first, the mid-grey band aside (siteChrome, MID_LOW), then the text
// outside the menus, cards included (VOTE_NODES, VOTE_CHARS). Text out of
// sight does not vote (unseen). Text this script inked (INK, set as soon
// as the page renders, before its tone is known: dark text read on the
// dark glass of a dark theme) votes with the colour the page gave it
// (ownColor), not the readable one: else a light page's navy text, inked
// light, would make it a dark page. Without text on the page's background, a
// drawing board's pixels come before the other levels (boardTone), then
// the colour the body paints (paintTone): the text left on
// cards and pictures tells their tone, not the page's. They come first
// while a modal dialog is open (:modal).
// Many pages leave the body's own colour at the default black and colour
// their text through classes (YouTube's dark theme): the body alone would
// read as light. A
// page without visible text falls back to the body's colour (the root's
// before there is a body); an unknown colour keeps the last tone.
function measure() {
  // a darkened page shows light text on dark (Dark Reader's styles may
  // still be on their way)
  if (darkened) {
    tone = "dark";
    return;
  }
  if (document.readyState === "loading")
    return;
  const el = document.body || document.documentElement;
  if (!el)
    return;
  // [light text, dark text] in characters: all of it, the text outside
  // the mid-grey band, the same outside the site's menus, and the same
  // outside the menus, the cards and the pictures
  const all = [0, 0, 0], firm = [0, 0, 0], main = [0, 0, 0], mainFirm = [0, 0, 0];
  const page = [0, 0, 0], pageFirm = [0, 0, 0];
  // the length on its side, one node more
  const add = (t, side, len) => {
    t[side] += len;
    t[2]++;
  };
  if (document.body) {
    const parents = new Map(), cards = new Map(), pictures = new Map();
    voted = parents;
    let read = 0, walked = 0;
    // tallies the text under root; with menus, the site's menus and the
    // dialogs (overlay) met on the way are skipped whole (a portal's
    // header can hold thousands of text nodes before the content) and
    // listed there
    const tally = (root, menus) => {
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT,
        (node) => {
          if (node.nodeType === Node.TEXT_NODE)
            return NodeFilter.FILTER_ACCEPT;
          if (menus && (siteChrome(node) || overlay(node))) {
            menus.push(node);
            return NodeFilter.FILTER_REJECT;
          }
          return NodeFilter.FILTER_SKIP;
        });
      for (let n = walker.nextNode(); n && read < SAMPLE_NODES && walked < SAMPLE_WALK;
           walked++, n = walker.nextNode()) {
        const p = n.parentElement;
        const len = Math.min(n.data.trim().length, 80);
        if (!len || !p)
          continue;
        if (!parents.has(p)) {
          let y = null;
          if (p.checkVisibility({visibilityProperty: true, opacityProperty: true}) && !unseen(p))
            y = luminance(ownColor(p));
          parents.set(p, y);
        }
        const y = parents.get(p);
        if (y === null)
          continue;
        const side = y > 0.179 ? 0 : 1;
        const isFirm = y <= MID_LOW || y >= MID_HIGH;
        add(all, side, len);
        if (isFirm)
          add(firm, side, len);
        if (menus) {
          add(main, side, len);
          if (isFirm)
            add(mainFirm, side, len);
          if (!onCard(p, cards) && !onPicture(p, pictures)) {
            add(page, side, len);
            if (isFirm)
              add(pageFirm, side, len);
          }
        }
        read++;
      }
    };
    const menus = [];
    tally(document.body, menus);
    // the menus vote only on a page with no other text
    if (main[0] + main[1] === 0)
      for (const m of menus)
        tally(m, null);
  }
  const levels = [pageFirm, page, mainFirm, main, firm, all];
  const decides = (t) => t[2] >= VOTE_NODES || t[0] + t[1] >= VOTE_CHARS;
  sampled = all[0] + all[1];
  // no text on the page's background: a drawing board under the app, or
  // the page's own colour; the same first under a modal dialog, which
  // takes the page under it out of the hit tests (inert): its text over
  // pictures would count as on the page's background (onPicture)
  const modal = document.querySelector(":modal") !== null;
  let own; // the body's fill, read once for paintTone and lightBody
  const board = document.body && (modal || !decides(page)) ? boardTone() || paintTone(own = unstyled(document.body)) : null;
  if (board !== null) {
    tone = board;
    return;
  }
  if (lightBody(own)) {
    tone = "light";
    return;
  }
  const votes = levels.find(decides) || levels.find((t) => t[0] + t[1] > 0) || all;
  const [light, dark] = votes;
  const v = sampled ? light > dark : isLight(getComputedStyle(el).color);
  if (v !== null)
    tone = v ? "dark" : "light";
}

// A resize of the body measures again in the next frame, never inside the
// observer's callback: marks, styles and the layers observed there change
// sizes the browser is still delivering, and Firefox reports its loop
// error to the page (crates.io shows an error notice on any error).
const sizesState = {frame: 0, timer: 0, next: 0};

const sizes = new ResizeObserver(() => {
  if (sizesState.frame || sizesState.timer)
    return;
  if (++resizeMeasures > RESIZE_MEASURES)
    sizes.disconnect();
  else
    throttled(sizesState, update);
});

function update() {
  unheld(updated);
}

function updated() {
  dirty();
  watchSheets();
  measure();
  darken();
  paint();
  watchLayers();
  markCanvas();
  markBars();
  markFills();
  ink();
  if (darkened || sampled >= ENOUGH_TEXT || resizeMeasures >= RESIZE_MEASURES)
    sizes.disconnect();
  else if (document.body && document.readyState !== "loading")
    sizes.observe(document.body);
}

function paint() {
  const root = document.documentElement;
  if (!root || off === null)
    return;
  if (off !== root.hasAttribute(OFF))
    off ? root.setAttribute(OFF, "") : root.removeAttribute(OFF);
  if (!root.hasAttribute(LIVE))
    root.setAttribute(LIVE, "");
  // A page with a tone gets the site styles under a dark theme, and some
  // recolour its text (white on the glass): the tone is measured again at
  // once, so it is that of the text shown. They depend on the tone being
  // set, not on its value, so a second pass never changes it back.
  const before = root.getAttribute(TONE);
  for (let pass = 0; pass < 2 && tone !== null && root.getAttribute(TONE) !== tone; pass++) {
    root.setAttribute(TONE, tone);
    dirty();
    unkeep();
    measure();
  }
  // a tone flipped: the surfaces kept for their text are judged in the
  // same task, before a frame shows them unkept
  if (before !== null && root.getAttribute(TONE) !== before && off === false) {
    dirty();
    timed(inkState, markInk);
  }
  unhold();
}

// The page is decided once it is excluded, not to be darkened, under a
// light theme, or shown dark: by its own theme, or by Dark Reader once its
// fallback (everything one dark colour) gave way to its styles; it empties
// the fallback rather than removing it.
let holdFrame = 0;

function unhold() {
  const root = document.documentElement;
  if (!root || !held || holdFrame)
    return;
  if (off === null || off === false && helperDark && tone !== "dark"
      && window.matchMedia("(prefers-color-scheme: dark)").matches)
    return;
  const fallback = darkened && document.querySelector(".darkreader--fallback");
  if (fallback && fallback.textContent) {
    holdFrame = requestAnimationFrame(() => {
      holdFrame = 0;
      unhold();
    });
    return;
  }
  held = false;
  root.removeAttribute(HOLD);
}

function release() {
  held = false;
  if (document.documentElement)
    document.documentElement.removeAttribute(HOLD);
}

// `run` with the page as it is, not as held
function unheld(run) {
  const root = document.documentElement;
  if (!held || !root)
    return run();
  root.removeAttribute(HOLD);
  try {
    return run();
  } finally {
    if (held)
      root.setAttribute(HOLD, "");
  }
}

