// The Dark Reader theme the glass styles give this page, null when it
// stays as it is. The page's own CSS can set these colours too: the dark
// theme, which it cannot fake here, is checked as well.
function darkTheme() {
  const root = document.documentElement;
  if (!root || off !== false || !helperDark || !window.matchMedia("(prefers-color-scheme: dark)").matches)
    return null;
  const style = getComputedStyle(root);
  const bg = style.getPropertyValue(DARKEN_BG).trim();
  const fg = style.getPropertyValue(DARKEN_FG).trim();
  if (!bg || !fg)
    return null;
  if (!drReady()) {
    if (tone === "light")
      drLoad();
    return null;
  }
  return {darkSchemeBackgroundColor: muted(bg), darkSchemeTextColor: muted(fg)};
}

// Dark Reader gives grey text (and grey backgrounds) the hue and
// saturation of its two colours: a near-white with a hint of blue
// (#f7f9ff, a saturation of 100%) turns mid-grey text bright blue. Their
// saturation is capped at POLE_SAT (that of Dark Reader's own text
// colour, #e8e6e3), hue and lightness kept (a near-white stays one).
const POLE_SAT = 0.1;
function muted(color) {
  const m = /^#([0-9a-f]{6})$/i.exec(color);
  if (!m)
    return color;
  const c = [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16) / 255);
  const hi = Math.max(...c), lo = Math.min(...c), l = (hi + lo) / 2;
  const s = hi === lo ? 0 : (hi - lo) / (1 - Math.abs(2 * l - 1));
  if (s <= POLE_SAT)
    return color;
  // each channel drawn towards the lightness: the chroma, so the
  // saturation, scales by k, the hue and the lightness stay
  const k = POLE_SAT / s;
  return "#" + c.map((v) => Math.round((l + (v - l) * k) * 255).toString(16).padStart(2, "0")).join("");
}

// Dark Reader reads the page's cross-origin stylesheets with this script's
// fetch (the add-on's host permission), and the page can read what it
// copies: no cookies, no referrer, and only a stylesheet. The fetches in
// flight, their text read too, are counted (fetching): a restart of Dark
// Reader waits for none (restyle).
let fetching = 0;

function fetchStylesheet(url) {
  fetching++;
  // a body that is no stylesheet is not downloaded
  const controller = new AbortController();
  return fetch(url, {credentials: "omit", cache: "force-cache", referrerPolicy: "no-referrer",
    signal: controller.signal})
    .then((r) => {
      if (!r.ok || !/^text\/css\b/i.test(r.headers.get("Content-Type") || "")) {
        controller.abort();
        throw new Error("not a stylesheet");
      }
      return r.text().then((text) => new Response(text, {headers: r.headers}));
    })
    .finally(() => {
      fetching--;
      dirty();
      if (!fetching && restyleWaits) {
        restyleWaits = false;
        settle();
      }
    });
}

// The marks of a page's own dark theme set on <html> (the ones the glass
// styles read as a page with a dark version: _DARK_PAGE_MARKERS).
const NATIVE_CLASSES = ["dark", "dark-mode", "theme-dark"];
const NATIVE_ATTRS = [["data-theme", "dark"], ["data-bs-theme", "dark"], ["data-color-mode", "dark"],
  ["data-theme-mode", "dark"], ["data-mode", "dark"], ["dark", ""]];
const NO_TRANSITIONS = "*, *::before, *::after { transition: none !important; }";

// The marks of a dark theme the page set on <html> itself, while Dark
// Reader runs: a mark of NATIVE_CLASSES or NATIVE_ATTRS, or any attribute
// data-*-theme or data-*-scheme holding dark (DSFR's data-fr-theme, set
// by a module script run once the page is parsed); Dark Reader's own and
// ours aside. Their names, "" when none.
const OWN_DARK = /^data-(?!darkreader-|browserglass-)([\w-]+-)?(theme|scheme)$/;

function ownDark() {
  const marks = ownMarks();
  return marks.classes.concat(marks.attrs.map(([name]) => name)).join(" ");
}

// Those marks: {classes, attrs: [[name, value]]}, none while ours are set.
function ownMarks() {
  const root = document.documentElement;
  const marks = {classes: [], attrs: []};
  if (!root || native)
    return marks;
  marks.classes = NATIVE_CLASSES.filter((c) => root.classList.contains(c));
  for (const {name, value} of root.attributes)
    if (OWN_DARK.test(name) ? value.toLowerCase().split(/\s+/).includes("dark")
        : NATIVE_ATTRS.some(([n, v]) => n === name && v === value))
      marks.attrs.push([name, value]);
  return marks;
}

// Under a light theme, a page showing a dark version of its own on <html>
// (ownMarks: html.dark set by its own toggle) is tried without those
// marks, the mirror of nativeDark: they are taken off with the transitions
// held, the tone measured at once, and left off only if the text turned
// dark (the page has a light version); else they go back at once. Each
// set of marks is tried once (liftTried): a page setting them again keeps
// them, its own toggle followed. They are put back once the theme turns
// dark or the page is excluded.
let liftedMarks = null, liftTried = "";

function lighten() {
  const root = document.documentElement;
  if (!root || off !== false || window.matchMedia("(prefers-color-scheme: dark)").matches) {
    liftTried = "";
    if (liftedMarks)
      steady(() => {
        liftRestore();
        measure();
      });
    return;
  }
  const marks = ownMarks(), key = ownDark();
  if (darkened || tone !== "dark" || !key || key === liftTried)
    return;
  liftTried = key;
  liftedMarks = marks;
  steady(() => {
    if (marks.classes.length)
      root.classList.remove(...marks.classes);
    for (const [name] of marks.attrs)
      root.removeAttribute(name);
    measure();
  });
  if (tone === "light")
    return;
  steady(() => {
    liftRestore();
    measure();
  });
}

// Puts back the marks lighten() took off, the ones the page did not set
// again itself.
function liftRestore() {
  const root = document.documentElement;
  if (liftedMarks && root) {
    if (liftedMarks.classes.length)
      root.classList.add(...liftedMarks.classes);
    for (const [name, value] of liftedMarks.attrs)
      if (!root.hasAttribute(name))
        root.setAttribute(name, value);
  }
  liftedMarks = null;
}

// Runs fn with the page's transitions held, so the colours it measures
// are the final ones.
function steady(fn) {
  const hold = document.createElement("style");
  hold.className = "browserglass-hold";
  hold.textContent = NO_TRANSITIONS;
  (document.head || document.documentElement).append(hold);
  fn();
  hold.remove();
}

// Takes back what nativeDark() added, leaving alone what the page changed
// since (a class of its own, a value it set).
function nativeRestore() {
  const root = document.documentElement;
  if (native && root) {
    root.classList.remove(...native.classes);
    for (const [name, value] of native.attrs)
      if (root.getAttribute(name) === NATIVE_ATTRS.find(([n]) => n === name)[1])
        value === null ? root.removeAttribute(name) : root.setAttribute(name, value);
  }
  native = null;
}

// Sets an inline property only when it changes: a write Dark Reader
// watches (style attributes) is a restyle of that element for nothing.
function setStyle(el, name, value, priority = "") {
  if (el.style.getPropertyValue(name) !== value || el.style.getPropertyPriority(name) !== priority)
    el.style.setProperty(name, value, priority);
}

// Turns on the page's own dark theme if it has one: the marks are set, the
// tone measured at once (transitions held, so the colours are the final
// ones), and kept only if the text turned light and no light text laid
// over a picture turned dark (onPicture: Gymshark's tokens darken its
// white hero headline on its video, a theme made for its cards and menus
// only); true then. Else they go
// with the transitions held too: the page's colours are back at once, not
// easing back from those of its dark theme while the brand buttons are
// read (markBrands: a crimson button kept coral).
function nativeDark() {
  const root = document.documentElement;
  native = {classes: NATIVE_CLASSES.filter((c) => !root.classList.contains(c)),
    attrs: NATIVE_ATTRS.map(([name]) => [name, root.getAttribute(name)])};
  const before = voted, pictures = new Map();
  steady(() => {
    root.classList.add(...NATIVE_CLASSES);
    for (const [name, value] of NATIVE_ATTRS)
      root.setAttribute(name, value);
    measure();
  });
  const turned = (p, y) => y > 0.179 && voted.get(p) != null && voted.get(p) <= 0.179 && onPicture(p, pictures);
  if (tone === "dark" && ![...before].some(([p, y]) => turned(p, y)))
    return true;
  steady(() => {
    nativeRestore();
    measure();
  });
  return false;
}

// A light page is darkened once its tone is settled (enough text, or the
// page loaded): a single-page app still rendering may show little text.
// Its own dark theme is tried first; the marks are taken back with a light
// theme, once the page is excluded or once the helper stops the darkening.
// A page that turns its own dark theme on while darkened (new ownDark
// marks) gets Dark Reader off, and back at once if it still shows light.
function darken() {
  lighten();
  // the site's own stored theme was set before its scripts ran and the
  // page still shows light once loaded: the values go back, then the
  // marks or Dark Reader below
  let themeWait = false;
  if (typeof themeState !== "undefined" && themeState.early && tone === "light") {
    if (loadedAt && performance.now() - loadedAt >= THEME_JUDGE_MS)
      themeFailed();
    else
      themeWait = true;
  }
  // a light theme, an excluded page, the darkening stopped, or the page
  // took its dark theme back (it shows dark text again): taken back with
  // the transitions held, the brand buttons read below being the page's
  // own colours, not those of its dark theme it eases back from
  if (native && (off !== false || !helperDark || tone === "light"
      || !window.matchMedia("(prefers-color-scheme: dark)").matches)) {
    steady(() => {
      nativeRestore();
      measure();
    });
  }
  if (off !== false || !helperDark || !window.matchMedia("(prefers-color-scheme: dark)").matches)
    nativeTried = false;
  const theme = darkTheme();
  const own = darkened && theme ? ownDark() : "";
  if (darkened && (!theme || own && own !== darkMarks)) {
    darkMarks = own;
    darkened = false;
    dirty();
    DarkReader.disable();
    frameSchemes();
    for (const el of marked("[" + CANVAS + "], [" + FILLED + "], [" + BLOCK + "], [" + UNDER + "], [" + SEAM + "]"))
      el.removeAttribute(CANVAS), el.removeAttribute(FILLED), el.removeAttribute(BLOCK), el.removeAttribute(UNDER),
      el.removeAttribute(SEAM);
    unfade();
    unmarkBrands();
    unmarkInk();
    steady(measure);
  }
  if (!darkened && theme && tone === "light" && !themeWait
      && (sampled >= ENOUGH_TEXT || document.readyState === "complete" || verdict)) {
    if (!nativeTried) {
      nativeTried = true;
      nativeSkipped = !!verdict && verdict.native === false;
      if (!nativeSkipped && nativeDark()) {
        remember(true);
        return;
      }
    }
    darkened = true;
    dirty();
    darkMarks = ownDark();
    unkeep();
    markBrands();
    markPictured();
    markCodes();
    DarkReader.setFetchMethod(fetchStylesheet);
    DarkReader.enable(theme, DR_FIXES);
    restyleFull = true;
    remember(false);
    frameSchemes();
    measure();
    settle();
  }
}

// Keeps this site's verdict (background.js stores it per host): sent when
// none is known, it changed, or it is a day old.
function remember(nativeVerdict) {
  if (nativeSkipped)
    return;  // not tried: kept as it is, to expire (the site may get a dark theme)
  if (verdict && verdict.native === nativeVerdict && Date.now() - verdict.at < VERDICT_RENEW_MS)
    return;
  verdict = {native: nativeVerdict, at: Date.now()};
  ask({type: "verdict", native: nativeVerdict}).catch(() => {});
}

// A message to background.js. Dark Reader wraps runtime.sendMessage once
// in (its fetches), and its wrapper returns nothing: never a throw here.
function ask(msg) {
  try {
    return Promise.resolve(browser.runtime.sendMessage(msg));
  } catch (e) {
    return Promise.reject(e);
  }
}

// Dark Reader is not in every page: background.js registers it for every
// page while pages are darkened, and injects it on the first light measure
// of a page opened before (darkTheme). Once in, the darkening is looked at
// again.
let drLoading = null;

// Whether the engine is in: a script of the add-on may set a DarkReader of
// its own on the window first (its plugin hooks, as a test's fetch).
function drReady() {
  return typeof DarkReader !== "undefined" && typeof DarkReader.enable === "function";
}

function drLoad() {
  if (!drLoading)
    drLoading = ask({type: "darkreader"}).then((ok) => {
      if (!ok)
        drLoading = null;  // a failed injection is asked again on the next light measure
      else if (drReady()) {
        unheld(() => {
          darken();
          paint();
          layers();
        });
      }
    }, () => { drLoading = null; });
}

// Dark Reader darkens the style sheets a shadow tree adopts when it first
// meets the tree, and follows later changes through the page's array
// methods, which Firefox does not let a content script call back from
// ("Permission denied to access object"): a sheet adopted once the tree
// was met stays light (a Stencil component attaches its tree, then adopts
// its styles once its code is in: Swiss Post's header, nested trees of
// links and widgets). On a pass of settle() while darkened, an open shadow
// tree adopting a sheet with no override of Dark Reader after it (whose
// first rule is DR_OVERRIDE) restarts Dark Reader, which meets every tree
// again and darkens it, then gets passes of its own (the trees inside
// may adopt theirs later still): at most RESTARTS times a page, and a
// sheet seen once (restyled) never restarts it again. Not while Dark
// Reader fetches a stylesheet (fetching): a sheet whose fetch ends once
// its manager is gone is drawn all the same, by a manager no disable()
// reaches, which puts an empty style back in the page after the switch
// to light (Swiss Post); the restart waits (restyleWaits) for the last
// fetch, which settles the page again.
const DR_OVERRIDE = "#__darkreader__adoptedOverride";
const RESTARTS = 4;
const restyled = new WeakSet();
let restarts = 0, restyleWaits = false;

// Whether `sheet` is an override Dark Reader adopted.
function drOverride(sheet) {
  return !!sheet && sheet.cssRules.length > 0 && sheet.cssRules[0].selectorText === DR_OVERRIDE;
}

// The sheets adopted in the open shadow trees under `root` (the trees in
// them too) that Dark Reader left as they are, not seen before. The page's
// own array is read (wrappedJSObject: its items, by index), never its
// methods.
function undarkened(root, found = []) {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
  for (let el = walker.nextNode(); el; el = walker.nextNode())
    if (el.shadowRoot) {
      shadowHosts.add(el);
      adopted(el.shadowRoot, found);
      undarkened(el.shadowRoot, found);
    }
  return found;
}

function adopted(tree, found) {
  const list = tree.adoptedStyleSheets.wrappedJSObject || tree.adoptedStyleSheets;
  for (let i = 0; i < list.length; i++)
    if (!drOverride(list[i]) && !drOverride(list[i + 1]) && !restyled.has(list[i]) && list[i].cssRules.length)
      found.push(list[i]);
}

// The full walk of the document runs on the first and last step of a
// settle and on the first restyle after Dark Reader started; the steps in
// between read only the sheets of the shadow trees already known, each
// tree once, never walking into them (a walk there met the trees nested in
// it again, once per ancestor; a tree attached later is met by the next
// full walk).
const shadowHosts = new Set();
let restyleFull = true;

function restyle() {
  const theme = darkened && restarts < RESTARTS ? darkTheme() : null;
  let left = [];
  if (theme && (restyleFull || settleStep === 1 || settleStep === SETTLE_MS.length)) {
    restyleFull = false;
    left = undarkened(document);
  } else if (theme) {
    for (const tree of shadows)
      shadowHosts.add(tree.host);
    for (const host of shadowHosts)
      if (!host.isConnected)
        shadowHosts.delete(host);
      else if (host.shadowRoot)
        adopted(host.shadowRoot, left);
  }
  if (!left.length)
    return;
  if (fetching) {
    restyleWaits = true;
    return;
  }
  for (const sheet of left)
    restyled.add(sheet);
  restarts++;
  DarkReader.disable();
  DarkReader.enable(theme, DR_FIXES);
  restyleFull = true;
  measure();
  settle();
}

