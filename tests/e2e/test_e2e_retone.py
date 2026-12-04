"""End-to-end: a page rewriting the attributes of <html> does not measure
its tone on every write (liveControl). A bare number written again and
again (a scroll counter) measures nothing; a class flipping on every
scroll event measures at most once per pass gap; a real theme switch is
measured in the next frame. In a real headless Firefox (and LibreWolf
with BG_LIBREWOLF).

    BG_E2E=1 python3 -B -m unittest discover -s tests/e2e -p 'test_e2e_retone.py' -v

Skipped unless BG_E2E=1 and a Firefox binary is found (see marionette.py).
measure() is counted by its tally: a tree walker over the body showing
elements and text through a filter function (content.js runs in the page
here).
"""

import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import marionette as mn  # noqa: E402
import test_e2e_darken as dk  # noqa: E402
import test_e2e_tone as tone  # noqa: E402

bg = dk.bg
INK_MS = 300
PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
html, body {margin:0; background:rgb(255,255,255); color:rgb(20,20,20)}
html.night, html.night body, html[data-dark="1"], html[data-dark="1"] body {background:rgb(18,18,18);
  color:rgb(230,230,230)}
</style></head><body>""" + dk.TEXT * 6 + """</body></html>"""
COUNT = ("window.__measures = 0;"
         "const f = Document.prototype.createTreeWalker;"
         "Document.prototype.createTreeWalker = function (root, show, filter) {"
         "  if (root === document.body && show === (NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT)"
         "      && typeof filter === 'function') window.__measures++;"
         "  return f.apply(this, arguments);"
         "};")
# arguments[0](i) run every arguments[1] ms for arguments[2] ms
CHURN = ("const step = new Function('i', arguments[0]); let i = 0;"
         "const timer = setInterval(() => step(i++), arguments[1]);"
         "return new Promise((done) => setTimeout(() => { clearInterval(timer); done(); }, arguments[2]));")
# the tone attribute in the first frame after a theme switch
SWITCH = ("document.documentElement.classList.add('night');"
          "return new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() =>"
          "  done(document.documentElement.getAttribute(arguments[0])))));")


@unittest.skipUnless(tone.E2E and tone.FIREFOX, "set BG_E2E=1 (and have a Firefox binary) to run")
class RetoneE2E(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        mn.install_signal_handlers()
        cls.content_js = dk.read("content.js")
        cls.darkreader_js = dk.read("vendor/darkreader.js")

    def run_page(self, check):
        routes = {"/p.html": ("text/html; charset=utf-8", PAGE.encode("utf-8"))}
        for name, binary in tone.browsers():
            with self.subTest(browser=name), mn.TestServer(routes) as srv, \
                    mn.Browser(content_css=dk.stylesheet(False), prefs=tone.browser_prefs(), firefox=binary) as b:
                tone.set_scheme(b, False)
                b.navigate(srv.url("/p.html", "light.test"))
                b.js(dk.RUN, self.content_js, self.darkreader_js, [])
                self.assertTrue(b.wait_for("return document.documentElement.getAttribute(arguments[0]) === 'light';",
                                           mn.WAIT_TIMEOUT, tone.TONE), "tone not light")
                # the passes after the load (SETTLE_MS) are over
                time.sleep(3.5)
                b.js(COUNT)
                check(b)

    def test_counter(self):
        def check(b):
            b.js(CHURN, "document.documentElement.dataset.y = String(i);", 30, 1000)
            self.assertLessEqual(b.js("return window.__measures;"), 1, "a scroll counter measured the tone")
        self.run_page(check)

    def test_class_churn(self):
        def check(b):
            b.js(CHURN, "document.documentElement.className = i % 2 ? 'nav-up' : 'nav-down';", 50, 1000)
            n = b.js("return window.__measures;")
            self.assertLessEqual(n, 2 + 1000 // INK_MS, "a class flipping measured the tone %d times" % n)
        self.run_page(check)

    def test_theme_switch(self):
        def check(b):
            first = b.js(SWITCH, tone.TONE)
            time.sleep(1)
            self.assertEqual(first, "dark", "a theme switch not measured at once (later: %r, classes %r)"
                             % (b.js("return document.documentElement.getAttribute(arguments[0]);", tone.TONE),
                                b.js("return document.documentElement.className;")))
        self.run_page(check)

    def test_body_class_churn(self):
        # a class of the body flipping reads the body's own colour again
        # (OFF set on <html>) at most once per pass gap: it may be the
        # page's own dark theme (body.nightmode)
        def check(b):
            b.js("window.__offs = 0; const f = Element.prototype.setAttribute;"
                 "Element.prototype.setAttribute = function (name) {"
                 "  if (this === document.documentElement && name === arguments[0]) window.__offs++;"
                 "  return f.apply(this, arguments); };".replace("arguments[0]", repr(bg.ATTR_OFF)))
            b.js(CHURN, "document.body.classList.toggle('scrolled');", 100, 1000)
            n = b.js("return window.__offs;")
            self.assertLessEqual(n, 2 * (2 + 1000 // INK_MS), "OFF set on <html> %d times for a body class" % n)
        self.run_page(check)

    def test_number_theme(self):
        # a theme switch written as a bare number (data-dark="1" to "0") is
        # no scroll counter: measured again
        def check(b):
            b.js("document.documentElement.dataset.dark = '1';")
            self.assertTrue(b.wait_for("return document.documentElement.getAttribute(arguments[0]) === 'dark';",
                                       mn.WAIT_TIMEOUT, tone.TONE), "data-dark=1 not measured")
            b.js("document.documentElement.dataset.dark = '0';")
            self.assertTrue(b.wait_for("return document.documentElement.getAttribute(arguments[0]) === 'light';",
                                       mn.WAIT_TIMEOUT, tone.TONE), "data-dark=0 not measured")
        self.run_page(check)


if __name__ == "__main__":
    unittest.main()
