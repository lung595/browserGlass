"""End-to-end: a single-page app swapping its view (liveControl). The new
view keeps the glass and the veils of the one it replaces (same tag, id
and class) from its first frame, until the next pass judges it; a toast
added to the page runs no full layer pass. In a real headless Firefox (and
LibreWolf with BG_LIBREWOLF).

    BG_E2E=1 python3 -B -m unittest discover -s tests/e2e -p 'test_e2e_spaswap.py' -v

Skipped unless BG_E2E=1 and a Firefox binary is found (see marionette.py).
Checked:
  - a page-coloured wrapper (glass) replaced by a clone with new text,
    during a scroll: glass in the first frame after the swap;
  - a fixed toast added every 200 ms: at most one hit-tested frame;
  - on a darkened page, a veiled card replaced by a clone: veiled in the
    first frame;
  - a sticky header (a bar) replaced by a clone: a bar.
"""

import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import marionette as mn  # noqa: E402
import test_e2e_darken as dk  # noqa: E402
import test_e2e_heads as hd  # noqa: E402
import test_e2e_tone as tone  # noqa: E402

bg = dk.bg
BAR, CANVAS, BLOCK = bg.ATTR_BAR, bg.ATTR_CANVAS, bg.ATTR_BLOCK

APP_PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
html, body {margin:0; background:transparent; color:rgb(20,20,20)}
#app {background:rgb(255,255,255); min-height:200vh; padding:20px}
</style></head><body><div id="app" class="view"><p>%s</p></div></body></html>""" % (dk.TEXT * 4)

# Replace `arguments[0]` by a clone holding new text, and tell whether the
# clone has `arguments[1]` in the first animation frame after the swap.
SWAP = ("const old = document.getElementById(arguments[0]), attr = arguments[1];"
        "const copy = old.cloneNode(false);"
        "for (const a of [...copy.attributes]) if (a.name.startsWith('data-browserglass-')) copy.removeAttribute(a.name);"
        "copy.innerHTML = old.innerHTML.replace(/[a-z]+/, 'Fresh');"
        "for (const el of copy.querySelectorAll('*'))"
        "  for (const a of [...el.attributes]) if (a.name.startsWith('data-browserglass-')) el.removeAttribute(a.name);"
        "return new Promise((done) => {"
        "  if (arguments[2]) window.scrollBy(0, 50);"
        "  setTimeout(() => {"
        "    old.replaceWith(copy);"
        "    requestAnimationFrame(() => done(copy.hasAttribute(attr)));"
        "  }, 30);"
        "});")

TOASTS = ("const hits = {n: 0};"
          "for (const proto of [Document.prototype, ShadowRoot.prototype]) {"
          "  const f = proto.elementsFromPoint;"
          "  proto.elementsFromPoint = function (...a) { hits.n++; return f.apply(this, a); };"
          "}"
          "let made = 0;"
          "const timer = setInterval(() => {"
          "  const t = document.createElement('div');"
          "  t.style.cssText = 'position:fixed; right:20px; bottom:' + (20 + 40 * made) + 'px; width:220px; height:36px;"
          " background:rgb(50,50,50)';"
          "  document.body.append(t);"
          "  if (++made >= 6) clearInterval(timer);"
          "}, 200);"
          "return new Promise((done) => {"
          "  let busy = 0, seen = 0; const end = performance.now() + 1400;"
          "  requestAnimationFrame(function step(now) {"
          "    if (hits.n > seen) busy++;"
          "    seen = hits.n;"
          "    if (now > end) return done(busy);"
          "    requestAnimationFrame(step);"
          "  });"
          "});")


@unittest.skipUnless(tone.E2E and tone.FIREFOX, "set BG_E2E=1 (and have a Firefox binary) to run")
class SpaSwapE2E(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        mn.install_signal_handlers()
        cls.content_js = dk.read("content.js")
        cls.darkreader_js = dk.read("vendor/darkreader.js")

    def test_wrapper_swap(self):
        routes = {"/app.html": ("text/html; charset=utf-8", APP_PAGE.encode("utf-8"))}
        for name, binary in tone.browsers():
            with self.subTest(browser=name), mn.TestServer(routes) as srv, \
                    mn.Browser(content_css=dk.stylesheet(False), prefs=tone.browser_prefs(), firefox=binary) as b:
                tone.set_scheme(b, True)
                b.navigate(srv.url("/app.html", "light.test"))
                b.js(dk.RUN, self.content_js, self.darkreader_js, [])
                self.assertTrue(b.wait_for(dk.MARKED, mn.WAIT_TIMEOUT, "app", CANVAS), "the wrapper not glass")
                self.assertTrue(b.js(SWAP, "app", CANVAS, True), "the swapped wrapper opaque in its first frame")
                # the toasts: small fixed boxes, no full layer pass each
                time.sleep(3.5)
                busy = b.js(TOASTS)
                self.assertLessEqual(busy, 1, "toasts hit-tested %d frames" % busy)

    def test_block_swap(self):
        routes = {"/t.html": ("text/html; charset=utf-8", dk.TINTED_PAGE.encode("utf-8"))}
        for name, binary in tone.browsers():
            with self.subTest(browser=name), mn.TestServer(routes) as srv, \
                    mn.Browser(content_css=dk.stylesheet(True), prefs=tone.browser_prefs(), firefox=binary) as b:
                tone.set_scheme(b, True)
                b.navigate(srv.url("/t.html", "light.test"))
                b.js(dk.RUN, self.content_js, self.darkreader_js, [], True)
                self.assertTrue(b.wait_for(dk.DARKENED, mn.WAIT_TIMEOUT), "not darkened")
                self.assertTrue(b.wait_for(dk.TILED_IS, mn.WAIT_TIMEOUT, "tinted0", BLOCK, "veil"), "card not veiled")
                self.assertTrue(b.js(SWAP, "tinted0", BLOCK, False), "the swapped card unveiled in its first frame")

    def test_header_swap(self):
        routes = {"/h.html": ("text/html; charset=utf-8", hd.page_of("dark", "sticky").encode("utf-8"))}
        for name, binary in tone.browsers():
            with self.subTest(browser=name), mn.TestServer(routes) as srv, \
                    mn.Browser(content_css=dk.stylesheet(False), prefs=tone.browser_prefs(), firefox=binary) as b:
                tone.set_scheme(b, True)
                b.navigate(srv.url("/h.html", "dark.test"))
                b.js(dk.RUN, self.content_js, self.darkreader_js, [])
                self.assertTrue(b.wait_for(dk.MARKED, mn.WAIT_TIMEOUT, "sticky", BAR), "the header not a bar")
                b.js(SWAP, "sticky", BAR, False)
                self.assertTrue(b.wait_for(dk.MARKED, mn.WAIT_TIMEOUT, "sticky", BAR), "the new header not a bar")


if __name__ == "__main__":
    unittest.main()
