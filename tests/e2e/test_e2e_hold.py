"""End-to-end: no white page before a light page is darkened (darkPages,
the hold). Under a dark theme the companion add-on sets
data-browserglass-hold on <html> from its first script, and the style file
keeps the root and the body see-through and the root hidden while it is
there: the window shows the glass, then the page once dark. With the real
add-on installed, in a real headless Firefox (and LibreWolf with
BG_LIBREWOLF).

Opt-in (needs a Firefox binary):

    BG_E2E=1 python3 -B -m unittest discover -s tests/e2e -p 'test_e2e_hold.py' -v

Checked, a script right after <body> reading the page as it is parsed:
  - a light page: held while parsed (the root drawn at no opacity by a
    filter, root and body see-through), shown once darkened, the hold
    gone;
  - a light page whose darkening waits for a late picture (little text,
    so it waits for the load): shown after HOLD_MS anyway, not darkened
    yet, darkened once the picture is in;
  - a page dark by its own style (prefers-color-scheme, no meta): held,
    then shown once measured dark, never darkened;
  - an excluded page and a page under a light theme: never hidden.
"""

import json
import os
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import marionette as mn  # noqa: E402
import test_e2e_tone as tone  # noqa: E402
import test_e2e_theme as th  # noqa: E402
import test_e2e_darken as dk  # noqa: E402

bg = tone.bg
HOLD = bg.ATTR_HOLD
HOSTS = ["hold%d.test" % i for i in range(6)]
LATE = 3.0  # seconds the late picture keeps the load waiting

# the page as parsed: read by a script right after <body>
EARLY = ("<script>const r = document.documentElement, b = document.body;"
         "window.__early = {hold: r.hasAttribute('" + HOLD + "'), filter: getComputedStyle(r).filter,"
         " root: getComputedStyle(r).backgroundColor, body: getComputedStyle(b).backgroundColor};</script>")
HEAD = ('<!doctype html><html><head><meta charset="utf-8"><style>'
        "html, body {margin:0; background:rgb(255,255,255); color:rgb(20,20,20)}")
LIGHT_PAGE = HEAD + "</style></head><body>" + EARLY + dk.TEXT * 4 + "</body></html>"
LATE_PAGE = HEAD + "</style></head><body>" + EARLY + '<p>Hi</p><img src="/late.png" width="10" height="10"></body></html>'
OWN_DARK_PAGE = (HEAD + "@media (prefers-color-scheme: dark) {html, body {background:rgb(18,18,18);"
                 " color:rgb(230,230,230)}}</style></head><body>" + EARLY + dk.TEXT * 4 + "</body></html>")
PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d4944415478da63f8ffff3f0005fe02fea7d6a4b30000000049454e44ae426082")
SHOWN = ("const r = document.documentElement;"
         "return !r.hasAttribute(arguments[0]) && getComputedStyle(r).filter === 'none';")


@unittest.skipUnless(tone.E2E and tone.FIREFOX, "set BG_E2E=1 (and have a Firefox binary) to run")
class HoldE2E(unittest.TestCase):

    maxDiff = None

    @classmethod
    def setUpClass(cls):
        mn.install_signal_handlers()

    def test_hold(self):
        for name, binary in tone.browsers():
            with self.subTest(browser=name):
                self.check(binary)

    def early(self, b):
        self.assertTrue(b.wait_for("return !!window.__early;"), "page not parsed")
        return b.js("return window.__early;")

    def check(self, binary):
        root = tempfile.mkdtemp(prefix="bg-e2e-hold-")
        self.addCleanup(shutil.rmtree, root, True)
        ext = th.test_extension(root)
        prefs = tone.browser_prefs()
        prefs.update(mn.test_host_prefs(HOSTS))
        routes = {"/light.html": ("text/html; charset=utf-8", LIGHT_PAGE.encode("utf-8")),
                  "/late.html": ("text/html; charset=utf-8", LATE_PAGE.encode("utf-8")),
                  "/own.html": ("text/html; charset=utf-8", OWN_DARK_PAGE.encode("utf-8")),
                  "/late.png": ("image/png", PNG)}
        with mn.TestServer(routes, delay=lambda path, headers: LATE if path == "/late.png" else 0) as srv, \
                mn.Browser(content_css=dk.stylesheet(True), prefs=prefs, firefox=binary) as b:
            b.send("Addon:Install", {"path": ext, "temporary": True})
            tone.set_scheme(b, True)
            # the list, stored by the add-on: hold5.test excluded
            b.navigate(srv.url("/own.html", "hold0.test"))
            b.js("window.postMessage({bgTestList: arguments[0], n: 1}, '*');",
                 json.dumps({"domains": ["hold5.test"], "darken": True, "themes": th.themes_doc()}))
            self.assertTrue(b.wait_for("return document.documentElement.getAttribute("
                                       "'data-browserglass-test-ack') === '1';"), "list not applied")

            b.navigate(srv.url("/light.html", "hold1.test"))
            e = self.early(b)
            self.assertTrue(e["hold"], e)
            self.assertEqual(e["filter"], "opacity(0)", e)
            self.assertEqual(dk.alpha(e["root"]), 0, e)
            self.assertEqual(dk.alpha(e["body"]), 0, e)
            self.assertTrue(b.wait_for(dk.DARKENED), "not darkened")
            self.assertTrue(b.wait_for(SHOWN, mn.WAIT_TIMEOUT, HOLD), "still held once darkened")

            # WebDriver:Navigate waits for the load: the late page is opened
            # from a script, and read while its picture is on its way
            b.js("location.href = arguments[0];", srv.url("/late.html", "hold2.test"))
            self.assertTrue(b.wait_for("return location.hostname === 'hold2.test' && !!window.__early;"),
                            "late page not parsed")
            self.assertEqual(b.js("return window.__early.filter;"), "opacity(0)")
            started = time.monotonic()
            self.assertTrue(b.wait_for(SHOWN, LATE, HOLD), "held past HOLD_MS")
            self.assertLess(time.monotonic() - started, LATE - 1)
            self.assertFalse(b.js(dk.DARKENED.replace("return ", "return document.readyState === 'complete' || ")),
                             "darkened before its load")
            self.assertTrue(b.wait_for(dk.DARKENED, mn.WAIT_TIMEOUT + LATE), "not darkened once loaded")

            b.navigate(srv.url("/own.html", "hold3.test"))
            e = self.early(b)
            self.assertTrue(e["hold"], e)
            self.assertEqual(e["filter"], "opacity(0)", e)
            self.assertTrue(b.wait_for(SHOWN, mn.WAIT_TIMEOUT, HOLD), "own dark page still held")
            self.assertEqual(b.js(dk.TONE_OF + ";", tone.TONE), "dark")
            self.assertFalse(b.js(dk.DARKENED), "own dark page darkened")

            b.navigate(srv.url("/light.html", "hold5.test"))
            e = self.early(b)
            self.assertEqual(e["filter"], "none", "excluded page hidden: %s" % e)

            tone.set_scheme(b, False)
            b.navigate(srv.url("/light.html", "hold4.test"))
            e = self.early(b)
            self.assertFalse(e["hold"], e)
            self.assertEqual(e["filter"], "none", e)


if __name__ == "__main__":
    unittest.main()
