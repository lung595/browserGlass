// A picture loaded after the last pass is looked at again (a style sheet
// loaded reads the tone again, recoloured): a lazy one
// (no width, so not near, until it is in: a shop's product photos
// scrolled into view), a source swapped, pixels not there to read. One
// listener for the document (load does not bubble, it is caught on its
// way down), nothing watched per picture.
function loaded(e) {
  dirty();
  if (off === false && e.target.localName === "img")
    ink();
  else if (sheetNode(e.target))
    recoloured();
}

// The passes run at most once per gap, the last request always served: the
// first request after a quiet time runs in the next frame, the next ones once
// the gap is over (a timer, then a frame; no frame polling). The gap grows
// with the time a pass takes (GAP_COST times it): a slow computer spends a
// third of its time on them at most, not all of it. A pass run at once
// (timed called directly: a hover menu just opened, a tab shown, a tone
// flipped) serves the request waiting for its gap, whose timer and frame
// are dropped (unqueue): it ran twice in one gap otherwise.
const GAP_COST = 3;

function throttled(state, run) {
  if (state.frame || state.timer)
    return;
  const wait = state.next - performance.now();
  if (wait <= 0)
    state.frame = requestAnimationFrame(() => timed(state, run));
  else
    state.timer = setTimeout(() => {
      state.timer = 0;
      state.frame = requestAnimationFrame(() => timed(state, run));
    }, wait);
}

function unqueue(state) {
  clearTimeout(state.timer);
  cancelAnimationFrame(state.frame);
  state.timer = state.frame = 0;
}

function timed(state, run) {
  unqueue(state);
  const start = performance.now();
  unheld(run);
  const end = performance.now();
  state.next = end + Math.max(INK_MS, GAP_COST * (end - start));
}

// Menus shown on hover: the floating layers looked for again (passFloats),
// the text judged only when they changed. A menu opening a while after the
// pointer came (a hover delay, an animation) with no other event: the pass
// runs again FLOAT_LATE_MS after the last hover, with the ink (a :hover
// recolour). The pointer moving
// inside a veiled menu changes nothing. While the pass waits for its gap,
// a menu just opened by the new target (a positioned child of it or of an
// ancestor, FLOAT_UP levels at most) is veiled in the next frame.
const FLOAT_LATE_MS = 500;
const FLOAT_UP = 12;
const floatState = {frame: 0, timer: 0, next: 0};
let lateTimer = 0, lastHover = null;

function hovered(e) {
  if (off !== false)
    return;
  const t = e && e.target;
  // inside a veiled menu no float pass, but a nested :hover flyout (no
  // DOM change) still needs its text judged
  let inside = false;
  if (t && t.nodeType === Node.ELEMENT_NODE) {
    if (t === lastHover)
      return;
    const was = lastHover && lastHover.isConnected ? lastHover.closest("[" + BAR + "]") : null;
    lastHover = t;
    inside = was !== null && floats.has(was) && t.closest("[" + BAR + "]") === was;
    dirty();
    if (!inside && floatState.next > performance.now())
      requestAnimationFrame(() => opened(t));
  }
  clearTimeout(lateTimer);
  lateTimer = setTimeout(() => {
    lateTimer = 0;
    if (off === false) {
      if (!inside)
        markFloats();
      ink();
    }
  }, FLOAT_LATE_MS);
  if (inside)
    ink();
  else
    passFloats();
}

function opened(t) {
  if (off !== false || !t.isConnected || !document.body)
    return;
  const w = document.documentElement.clientWidth, h = window.innerHeight;
  let n = 0;
  for (let a = t; a && a !== document.body && n < FLOAT_UP; a = up(a), n++)
    for (const kid of a.children) {
      if (floats.has(kid) || !/^(absolute|fixed)$/.test(getComputedStyle(kid).position)
          || !kid.checkVisibility({visibilityProperty: true, opacityProperty: true}))
        continue;
      const r = kid.getBoundingClientRect();
      if (r.width * r.height < FLOAT_AREA)
        continue;
      const layer = floatOf(kid, w, h);
      if (layer && !floats.has(layer)) {
        timed(floatState, floatsPass);
        return;
      }
    }
}

function floatsPass() {
  if (markFloats())
    ink();
}

function passFloats() {
  if (off === false)
    throttled(floatState, floatsPass);
}

const inkState = {frame: 0, timer: 0, next: 0};

function ink() {
  throttled(inkState, markInk);
}

// The layers are looked for again, once per gap at most (each pass runs
// hit-test grids and style reads, too much for every frame of a long
// scroll; the last request is still served): when the window or a tall
// scroller scrolls, or one holding or in a bar (scrolled: a carousel
// alone wakes nothing), the page is resized or has loaded, a fixed,
// sticky or marked element ends a transition that moves or shows it (a
// bar fading in), when the size of the document, the body, one of its
// children or a marked element changes, and when the body loses a child
// holding a layer. A single-page app swaps its view once its data is in:
// after a navigation or the page's load, or a click or a form sent that
// changes the page (armSettle), a few more passes, the last
// SETTLE_MS[SETTLE_MS.length - 1] ms later. They measure the tone again
// too: an app's text may get its colours only once its components are
// drawn, after the load (YouTube's dark theme starts as black text), and a
// view may have another tone. Dark Reader starting gets these passes too,
// which look for shadow trees it left light (restyle).
const layerState = {frame: 0, timer: 0, next: 0};
let scrollBars = new WeakMap();

function layers() {
  throttled(layerState, () => {
    scrollBars = new WeakMap();
    stackMemo = new Map();
    // the layers or the page's colours changed: the text is judged again
    const before = layerKey();
    try {
      frameSchemes();
      markCanvas();
      markBars();
      markFills();
    } finally {
      stackMemo = null;
    }
    if (layerKey() !== before)
      dirty();
    ink();
  });
}

function layerKey() {
  return document.querySelectorAll(LAYER_MARKS).length + "|" + [...pageColors].join(",");
}

function scrollHasBar(t) {
  if (!scrollBars.has(t))
    scrollBars.set(t, !!t.querySelector("[" + BAR + "]"));
  return scrollBars.get(t);
}

function scrolled(e) {
  const t = e.target;
  if (t === document || t === document.documentElement || t === document.body
      || (t.nodeType === Node.ELEMENT_NODE
        && (t.clientHeight >= window.innerHeight / 2 || t.closest("[" + BAR + "]") || scrollHasBar(t))))
    layers();
}

const MOVES = /^(opacity|transform|translate|scale|rotate|visibility|top|bottom|left|right|inset|height|max-height|width|background|background-color|filter|clip-path)$/;

function transitioned(e) {
  const t = e.target, root = document.documentElement;
  if (t === root || t === document.body) {
    dirty();
    layers();
    return;
  }
  if (!MOVES.test(e.propertyName) || t.nodeType !== Node.ELEMENT_NODE)
    return;
  for (let el = t; el && el !== document.body && el !== root; el = up(el))
    if (el.hasAttribute(BAR) || el.hasAttribute(CANVAS) || /^(fixed|sticky)$/.test(getComputedStyle(el).position)) {
      dirty();
      layers();
      return;
    }
}

// A size report: a target gone from the page is no longer watched (the
// pass still runs: a removal is how a swapped view is looked at again).
// A small out-of-flow box with a size (a tooltip, a toast) is no layer,
// bar or column: only its text is judged (ink).
const LAYER_MARKS = "[" + CANVAS + "], [" + BAR + "], [" + FILLED + "], [" + UNDER + "]";

function layersFrom(entries) {
  dirty();
  for (const e of entries)
    if (!e.target.isConnected) {
      layerSizes.unobserve(e.target);
      observedLayers.delete(e.target);
    }
  const w = document.documentElement.clientWidth, h = window.innerHeight;
  for (const e of entries) {
    const el = e.target, box = e.borderBoxSize && e.borderBoxSize[0];
    const bw = box ? box.inlineSize : e.contentRect.width, bh = box ? box.blockSize : e.contentRect.height;
    if (el === document.documentElement || el === document.body || el.localName === "canvas"
        || !el.isConnected || el.matches(LAYER_MARKS) || !(bw > 0 && bh > 0 && bw < 0.5 * w && bh < 0.35 * h)
        || !/^(fixed|absolute)$/.test(getComputedStyle(el).position)) {
      layers();
      return;
    }
  }
  ink();
}

const layerSizes = new ResizeObserver(layersFrom);

// Each element is observed once: observing it again would report it again
// (a second pass). Taken off together, once the add-on is off.
let observedLayers = new WeakSet();

function observeLayer(el) {
  if (!observedLayers.has(el)) {
    observedLayers.add(el);
    layerSizes.observe(el);
  }
}

function watchLayers() {
  if (off !== false) {
    layerSizes.disconnect();
    observedLayers = new WeakSet();
    canvasesWatched = new WeakSet();
    return;
  }
  if (!document.body)
    return;
  observeLayer(document.documentElement);
  observeLayer(document.body);
  for (const el of document.body.children)
    observeLayer(el);
  for (const el of marked("[" + CANVAS + "], [" + BAR + "]"))
    observeLayer(el);
  if (bodyKids.body !== document.body) {
    bodyKids.disconnect();
    bodyKids.body = document.body;
    bodyKids.observe(document.body, {childList: true});
  }
}

// A child added to the body is watched (its size reported, layersFrom); a
// child removed is no longer, and runs a pass only when it held a layer
// (a swapped view: what it covered is looked at again).
const bodyKids = new MutationObserver((records) => {
  if (off !== false)
    return;
  dirty();
  carryMarks(records);
  let gone = false;
  for (const r of records) {
    for (const n of r.addedNodes)
      if (n.nodeType === Node.ELEMENT_NODE)
        observeLayer(n);
    for (const n of r.removedNodes)
      if (n.nodeType === Node.ELEMENT_NODE) {
        layerSizes.unobserve(n);
        observedLayers.delete(n);
        gone ||= n.matches(LAYER_MARKS) || !!n.querySelector(LAYER_MARKS);
      }
  }
  if (gone)
    layers();
});

// A single-page app swaps a view for a new one (same element, new text):
// the new one keeps the glass and the veils of the one it replaces (same
// tag, id and class) until the next pass judges it, instead of showing
// opaque for a frame or more. Observers run before the next paint. Only
// when a removed subtree held a mark; CARRY_SCAN added elements at most.
// One to one: a key needs an id or a class, a key held by two removed
// elements is not carried, and each key goes to one added element (a
// bare <div> would mark every bare <div> of the new view).
// INK is not carried: it needs its colour read (inkFrom).
const CARRIED = "[" + CANVAS + "], [" + BAR + "], [" + BLOCK + "], [" + FILLED + "]";
const CARRY_SCAN = 200;

function carryKey(el) {
  const cls = (el.getAttribute("class") || "").trim();
  return el.id || cls ? el.localName + "#" + el.id + "." + cls : "";
}

function carryMarks(records) {
  let old = null;
  for (const r of records)
    for (const n of r.removedNodes)
      if (n.nodeType === Node.ELEMENT_NODE) {
        const found = n.querySelectorAll(CARRIED);
        if (!found.length && !n.matches(CARRIED))
          continue;
        old = old || new Map();
        for (const el of n.matches(CARRIED) ? [n, ...found] : found) {
          const key = carryKey(el);
          if (!key)
            continue;
          if (old.has(key))
            old.set(key, null);  // two removed: which one is not known
          else
            old.set(key, {canvas: el.getAttribute(CANVAS), filled: el.getAttribute(FILLED), bar: el.getAttribute(BAR),
              block: el.getAttribute(BLOCK), bars: barColors.get(el), layer: layerColors.get(el)});
        }
      }
  if (!old)
    return;
  dirty();
  if (![...old.values()].some(Boolean))
    return;
  let left = CARRY_SCAN;
  for (const r of records)
    for (const n of r.addedNodes) {
      if (n.nodeType !== Node.ELEMENT_NODE || !n.isConnected)
        continue;
      const walker = document.createTreeWalker(n, NodeFilter.SHOW_ELEMENT);
      for (let el = n; el && left > 0; el = walker.nextNode(), left--) {
        const key = carryKey(el), was = key && old.get(key);
        if (!was || el.matches(CARRIED))
          continue;
        old.delete(key);
        if (was.canvas !== null) {
          el.setAttribute(CANVAS, was.canvas);
          if (was.layer !== undefined)
            layerColors.set(el, was.layer);
        }
        if (was.filled !== null)
          el.setAttribute(FILLED, was.filled);
        if (was.block !== null)
          el.setAttribute(BLOCK, was.block);
        if (was.bar !== null) {
          mark(el, BAR);
          el.setAttribute(BAR, was.bar);
          if (was.bars)
            barColors.set(el, was.bars);
        }
      }
    }
}

const SETTLE_MS = [100, 500, 1500, 3000];
let settleStart = 0, settleStep = 0, settleFrame = 0, settleTimer = 0;

function settle() {
  if (off !== false)
    return;
  settleStart = performance.now();
  settleStep = 0;
  settleNext();
}

// the next step: a timer to its time, then a frame
function settleNext() {
  if (settleFrame || settleTimer)
    return;
  settleTimer = setTimeout(() => {
    settleTimer = 0;
    settleFrame = requestAnimationFrame(settleTick);
  }, Math.max(0, settleStart + SETTLE_MS[settleStep] - performance.now()));
}

function settleTick(now) {
  settleFrame = 0;
  if (now - settleStart >= SETTLE_MS[settleStep]) {
    settleStep++;
    unheld(() => {
      dirty();
      if (!darkened) {
        measure();
        darken();
        paint();
      } else {
        restyle();
      }
      layers();
    });
  }
  if (settleStep < SETTLE_MS.length)
    settleNext();
}

// A click or a form sent settles the page only once it changes the body
// (a child, a class, a style, a panel shown): a click that changes nothing
// runs no pass. Watched until the last step's time. A click on a form
// control or its label settles at once: a checkbox or a <details> may
// show a menu by CSS alone (:checked, [open] is seen), no change watched.
const SETTLE_ATTRS = ["class", "style", "hidden", "open", "aria-hidden", "aria-expanded"];
const SETTLE_NOW = "label, input, select, summary";
let settleWatch = null, settleWait = 0;

function armSettle(e) {
  if (off !== false || !document.body)
    return;
  const t = e && e.target;
  // a click in a shadow tree: its changes are not seen by the observer
  const shadow = e && e.composedPath && (e.composedPath()[0] || t);
  if (t && t.nodeType === Node.ELEMENT_NODE && t.closest(SETTLE_NOW)
      || shadow && shadow.getRootNode && shadow.getRootNode() !== document) {
    disarmSettle();
    settle();
    return;
  }
  if (settleWatch)
    return;
  settleWatch = new MutationObserver(() => {
    disarmSettle();
    settle();
  });
  settleWatch.observe(document.body, {childList: true, subtree: true, attributes: true, attributeFilter: SETTLE_ATTRS});
  settleWait = setTimeout(disarmSettle, SETTLE_MS[SETTLE_MS.length - 1]);
}

function disarmSettle() {
  if (settleWatch)
    settleWatch.disconnect();
  settleWatch = null;
  clearTimeout(settleWait);
}

