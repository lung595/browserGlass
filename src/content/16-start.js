// appliedKey: the inputs of the last apply; the same ones again (a sync
// that changed nothing, a page back from the back/forward cache) change
// nothing and run no pass.
let appliedKey = null;

function asleep() {
  if (document.hidden && darkened) {
    hiddenSkipped = true;
    return true;
  }
  return false;
}

// A tab shown: what waited runs in the next frame, after Dark Reader's own
// listener swapped its fallback for the real styles, before the first
// paint; while the fallback is still there, a frame later (DR_TRIES). The
// ink pass queued while hidden (a frame Firefox holds for a hidden tab)
// is dropped: it would run first in that frame, against the fallback.
const DR_TRIES = 3;

function tabShown() {
  if (document.hidden || !(hiddenSkipped || pendingScheme))
    return;
  unqueue(inkState);
  let tries = 0;
  requestAnimationFrame(function wake() {
    if (document.querySelector(".darkreader--fallback") && ++tries < DR_TRIES) {
      requestAnimationFrame(wake);
      return;
    }
    if (pendingScheme && themeCfg && typeof themeRun === "function")
      themeRun(themeCfg, false);
    hiddenSkipped = pendingScheme = false;
    dirty();
    update();
    timed(inkState, markInk);
  });
}

function apply(domains, dark, themes) {
  const key = JSON.stringify([Array.isArray(domains) ? domains : null, dark === true, themes && themes.rev || ""]);
  if (key === appliedKey)
    return;
  appliedKey = key;
  unheld(() => applied(domains, dark, themes));
}

function applied(domains, dark, themes) {
  dirty();
  helperDark = dark === true;
  off = Array.isArray(domains) && hostExcluded(location.hostname.toLowerCase().replace(/\.$/, ""), domains);
  themeCfg = {dark: helperDark, excluded: Array.isArray(domains) ? domains : [], themes: themes || {}};
  if (typeof themeRun === "function")
    themeRun(themeCfg, false);
  darken();
  paint();
  watchLayers();
  markCanvas();
  markBars();
  markFills();
  ink();
}

// Storage has no list until the helper sent its first one (a fresh
// install): off then stays null, so LIVE waits for that first list instead
// of turning on the live styles of a site excluded at sync. darken is
// stored with it (no darken stored: an older add-on's list, false).
function load() {
  browser.storage.local.get(["excluded", "darken", "themes", "verdicts"]).then((s) => {
    const v = s.verdicts && s.verdicts[location.hostname];
    verdict = v && typeof v.at === "number" && Date.now() - v.at < VERDICT_MS ? v : null;
    if (!fromMessage && Array.isArray(s.excluded))
      apply(s.excluded, s.darken, s.themes);
  }, () => {});
}

// A page that rewrites the attributes of <html>, or replaces <html> itself,
// gets them back. Only those two things are watched: the attributes of the
// root element, and the children of the document (not its subtree), so DOM
// insertions inside the page never wake this script. A change other than
// to our own attributes (a theme switch: a class, data-theme...) measures
// the tone again; ours only repaint, so setting them never loops. Inline
// style is not a theme switch: pages rewrite it on scroll or pointer
// moves (CSS variables), and measuring forces a style flush.
let watched = null;

// A theme switch measures the tone again in the next frame, then at most
// once per gap (throttled): a page rewriting a class on every scroll event
// does not measure on each. A value written again the same, or a bare
// number becoming another (a scroll counter, data-scroll="120"), is no
// theme switch, unless the name speaks of a theme (data-dark="1" to "0").
const retoneState = {frame: 0, timer: 0, next: 0};
const COUNTER = /^-?\d+(\.\d+)?$/;
const THEMED = /theme|dark|light|night|mode|scheme/i;

function retone() {
  throttled(retoneState, () => {
    dirty();
    measure();
    darken();
    paint();
    layers();
  });
}

function rewritten(r) {
  const value = r.target.getAttribute(r.attributeName);
  if (value === r.oldValue)
    return false;
  if (!COUNTER.test(value || "") || !COUNTER.test(r.oldValue || ""))
    return true;
  return THEMED.test(r.attributeName);
}

const observer = new MutationObserver((records) => {
  watch();
  if (records.some((r) => r.type === "childList")) {
    watchLayers();
    retone();
  } else if (records.some((r) => r.attributeName !== "style" && !r.attributeName.startsWith(OWN) && rewritten(r))) {
    retone();
  }
  paint();
});

function watch() {
  const root = document.documentElement;
  if (root && root !== watched) {
    watched = root;
    observer.observe(root, {attributes: true, attributeOldValue: true});
  }
}

// The page's own colours change without a reload and without touching
// <html>: a single-page app's style sheets land in <head> after its text
// was first measured (YouTube's black text, then its dark theme), a sheet
// finishes loading (loaded), or a theme class lands on <body>. The tone
// is read again in the next frame, and the bars, their veils and the ink
// follow it (layers): a bar never keeps the veil of the other tone. Dark
// Reader's own style elements are not the page's, nor is the inline style
// of the body (rewritten on scroll); a darkened page stays dark.
const SHEET_NODES = "style, link[rel~=stylesheet i]";
function recoloured() {
  if (darkened || off === true)
    return;
  retone();
}

function sheetNode(node) {
  return node.nodeType === Node.ELEMENT_NODE && node.matches(SHEET_NODES) && !node.classList.contains("darkreader")
    && !node.classList.contains("browserglass-hold");
}

const sheets = new MutationObserver((records) => {
  if (records.some((r) => r.type === "childList"
      ? [...r.addedNodes, ...r.removedNodes].some(sheetNode)
      : r.attributeName !== "style" && !r.attributeName.startsWith(OWN) && rewritten(r)))
    recoloured();
});

function watchSheets() {
  const head = document.head, body = document.body;
  if (head === sheets.head && body === sheets.body)
    return;
  sheets.disconnect();
  sheets.head = head;
  sheets.body = body;
  if (head)
    sheets.observe(head, {childList: true});
  if (body)
    sheets.observe(body, {attributes: true, attributeOldValue: true});
}

observer.observe(document, {childList: true});
watch();

browser.runtime.onMessage.addListener((msg) => {
  if (msg && msg.type === "excluded") {
    fromMessage = true;
    apply(msg.domains, msg.darken, msg.themes);
  }
});

// A page restored from the back/forward cache missed the messages sent
// while it was hidden.
window.addEventListener("pageshow", (e) => {
  if (e.persisted) {
    fromMessage = false;
    load();
  }
});

// The tone is measured once the document is parsed and loaded, when the
// colour scheme changes (a page following it), and at the end of a
// transition of the text colour of the root or the body (a theme switch
// that animates).
document.addEventListener("DOMContentLoaded", update);
document.addEventListener("visibilitychange", tabShown);
window.addEventListener("load", () => {
  loadedAt = performance.now();
  // a page whose theme was written early is judged once, a little later
  if (typeof themeState !== "undefined" && themeState.early)
    setTimeout(update, THEME_JUDGE_MS + 50);
});
window.addEventListener("load", update);
window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
  if (document.hidden) {
    pendingScheme = true;
    return;
  }
  dirty();
  if (themeCfg && typeof themeRun === "function")
    themeRun(themeCfg, false);
  update();
});
document.addEventListener("transitionend", (e) => {
  if (e.propertyName === "color"
      && (e.target === document.body || e.target === document.documentElement))
    update();
}, {capture: true, passive: true});
document.addEventListener("scroll", scrolled, {capture: true, passive: true});
document.addEventListener("transitionend", transitioned, {capture: true, passive: true});
document.addEventListener("load", loaded, {capture: true, passive: true});
for (const type of ["pointerover", "focusin"])
  document.addEventListener(type, hovered, {capture: true, passive: true});
for (const type of ["resize", "load"])
  window.addEventListener(type, () => {
    dirty();
    layers();
  }, {passive: true});
// A scroll at rest judges all the text again: SCROLL_REST_MS after the last
// scrollend (a scroll by steps, keys or a script, ends after each step).
const SCROLL_REST_MS = 150;
let scrollRest = 0;
window.addEventListener("scrollend", () => {
  clearTimeout(scrollRest);
  scrollRest = setTimeout(() => {
    scrollRest = 0;
    dirty();
    layers();
  }, SCROLL_REST_MS);
}, {passive: true});
for (const type of ["click", "submit"])
  document.addEventListener(type, armSettle, {capture: true, passive: true});
for (const type of ["popstate", "hashchange", "load"])
  window.addEventListener(type, settle, {passive: true});

if (document.documentElement && document.documentElement.hasAttribute(OFF))
  off = true;
else if (document.documentElement && window.matchMedia("(prefers-color-scheme: dark)").matches) {
  held = true;
  document.documentElement.setAttribute(HOLD, "");
  setTimeout(release, HOLD_MS);
}
update();
load();
