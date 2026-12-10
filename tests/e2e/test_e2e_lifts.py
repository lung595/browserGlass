"""End-to-end: how a veiled header keeps its layers in place and how a
floating layer closes, in a real headless Firefox (and LibreWolf with BG_LIBREWOLF).

Opt-in (needs a Firefox binary, a few seconds per browser):

    BG_E2E=1 python3 -B -m unittest discover -s tests/e2e -p 'test_e2e_lifts.py' -v

Skipped unless BG_E2E=1 and a Firefox binary is found (see marionette.py).
Checked, on a dark page under a dark theme, a light page under a light
theme, and a light page Dark Reader darkens:
  - a header in the flow holding a fixed header at a z-index of 25 and its
    mega menu (Figma): the fixed header gets the veil, not its wrapper (it
    keeps it once the page scrolls the wrapper away), and its menu stays
    over a hero at 10 after it once veiled, with no blur;
  - a header in the flow holding its rows in a fixed div (Le Figaro): the
    fixed div gets the veil, not the header, and keeps it once scrolled;
  - a static header holding an absolute nav placed by the page, 100% of the
    window wide (Apple), keeps that nav's width;
  - a mega menu shown a while after the pointer came, with no other event,
    gets the veil; hidden by its content's opacity (Shopify), it loses it;
  - a header (a skip link placed by the body, IKEA, Amazon) holding a
    fixed sheet at 400 keeps no stacking context of its own: the sheet
    stays over the hero cards at 98 after it;
  - a header whose site adds a flyout at 300 later: the flyout stays over
    the hero at 200 after it;
  - a header holding a hidden part at a high z-index (GitHub's idle loading
    bar: fixed, opacity 0, at 99999): the menu the page
    opens in its portal at 1000 (the user menu) stays over the header's tabs.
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
BAR = bg.ATTR_BAR
VEILS = {tone_: "rgba(%d, %d, %d, %s)" % (bg.surface_rgb(None, tone_) + (bg.NAV_BAR_OPACITY,))
         for tone_ in ("dark", "light")}


def lifts_page(page, text):
    return """<!doctype html><html><head><meta charset="utf-8"><style>
html, body {margin:0; background:%(page)s; color:%(text)s}
#hwrap {height:64px}
#hwrap::before {content:""; position:absolute; left:0; top:0; width:100%%; height:30px}
#fhead {position:fixed; top:0; left:0; right:0; height:64px; z-index:25; display:flex; gap:24px;
  align-items:center; background:%(page)s}
#mega {position:absolute; top:64px; left:0; width:100%%; height:300px; background:%(page)s}
#hero {position:absolute; top:64px; left:0; width:100%%; height:600px; z-index:10; background:%(page)s}
#long {height:300vh}
</style></head><body>
<div id="hwrap"><header id="fhead"><nav><a href="#">Products</a> <a href="#">Resources</a></nav>
<div id="mega" role="menu"><a href="#">Webinars</a> <a href="#">Help center</a></div></header></div>
<div id="hero"><h1>Hero</h1></div>
<div id="long">%(lorem)s</div>
</body></html>""" % {"page": page, "text": text, "lorem": dk.TEXT * 10}


def held_page(page, text):
    return """<!doctype html><html><head><meta charset="utf-8"><style>
html, body {margin:0; background:%(page)s; color:%(text)s}
#owrap {position:relative; height:120px}
#orows {position:fixed; top:0; left:0; right:0; height:120px}
#orows nav {height:40px; display:flex; gap:24px; align-items:center}
#long {height:300vh}
</style></head><body>
<header id="owrap"><div id="orows"><nav><a href="#">Menu</a> <a href="#">Rechercher</a></nav>
<nav><a href="#">Politique</a> <a href="#">Sport</a> <a href="#">Culture</a></nav></div></header>
<div id="long">%(lorem)s</div>
</body></html>""" % {"page": page, "text": text, "lorem": dk.TEXT * 10}


def flat_page(page, text):
    return """<!doctype html><html><head><meta charset="utf-8"><style>
html, body {margin:0; background:%(page)s; color:%(text)s}
#ghead {width:70%%; height:44px; margin:0 auto}
#gnav {position:absolute; top:0; left:0; width:100%%; min-width:320px; height:44px; display:flex; gap:24px}
#long {height:300vh}
</style></head><body>
<div id="ghead"><nav id="gnav"><a href="#">Store</a> <a href="#">Mac</a> <a href="#">iPad</a></nav></div>
<main id="long">%(lorem)s</main>
</body></html>""" % {"page": page, "text": text, "lorem": dk.TEXT * 10}


def hover_page(page, text):
    return """<!doctype html><html><head><meta charset="utf-8"><style>
html, body {margin:0; background:%(page)s; color:%(text)s}
#shead {position:sticky; top:0; z-index:5; height:48px; display:flex; gap:24px; align-items:center;
  background:%(page)s}
#lvl2 {display:none; position:absolute; top:48px; left:0; width:100%%; height:300px; background:%(page)s}
#long {height:300vh}
</style></head><body>
<header id="shead"><nav><a href="#" id="products">Products</a> <a href="#">Pricing</a></nav>
<div id="lvl2"><div id="lvl2in"><a href="#">Online store</a> <a href="#">Point of sale</a></div></div></header>
<div id="long"><p id="para">%(lorem)s</p></div>
</body></html>""" % {"page": page, "text": text, "lorem": dk.TEXT * 10}


def sheet_page(page, text):
    return """<!doctype html><html><head><meta charset="utf-8"><style>
html, body {margin:0; background:%(page)s; color:%(text)s}
#khead {height:120px}
#skip {position:absolute; left:-9999px}
#sheet {position:fixed; top:0; left:0; width:480px; height:100vh; z-index:400; background:%(page)s}
.card {position:relative; height:400px; margin:16px}
.card a {position:absolute; inset:0; z-index:98}
#long {height:300vh}
</style></head><body>
<div id="khead"><a id="skip" href="#long">Skip</a><nav><a href="#">Products</a> <a href="#">Rooms</a>
<a href="#">Offers</a></nav><div id="sheet" role="dialog"><a href="#">English</a> <a href="#">Deutsch</a></div></div>
<div class="card"><a id="card" href="#">Hero card</a></div>
<div id="long">%(lorem)s</div>
</body></html>""" % {"page": page, "text": text, "lorem": dk.TEXT * 10}


def flyout_page(page, text):
    return """<!doctype html><html><head><meta charset="utf-8"><style>
html, body {margin:0; background:%(page)s; color:%(text)s}
#zhead {height:64px; display:flex; gap:24px; align-items:center; position:relative}
#fly {position:absolute; top:64px; left:0; width:400px; height:300px; z-index:300; background:%(page)s}
#zhero {position:absolute; top:64px; left:0; width:100%%; height:600px; z-index:200; background:%(page)s}
#long {height:300vh}
</style></head><body>
<header id="zhead"><nav><a href="#">Products</a> <a href="#">Pricing</a></nav>
<span style="position:relative; z-index:5">Cart</span></header>
<div id="zhero"><h1>Hero</h1></div>
<div id="long">%(lorem)s</div>
</body></html>""" % {"page": page, "text": text, "lorem": dk.TEXT * 10}


def portal_page(page, text):
    return """<!doctype html><html><head><meta charset="utf-8"><style>
html, body {margin:0; background:%(page)s; color:%(text)s}
#gwrap {position:relative}
#loader {position:fixed; top:0; left:0; width:100%%; height:2px; z-index:99999; opacity:0; background:blue}
#ghead {height:104px; background:%(page)s}
#gbar, #gtabs {height:52px; display:flex; gap:24px; align-items:center}
#portal {position:absolute; top:0; left:0; width:100%%; z-index:1000}
#umenu {position:absolute; top:40px; left:40px; width:300px; height:300px; background:%(page)s}
#long {height:300vh}
</style></head><body>
<div id="gwrap"><span id="loader"></span><header id="ghead">
<div id="gbar"><nav><a href="#">Home</a> <a href="#">Explore</a></nav></div>
<nav id="gtabs"><a href="#">Code</a> <a href="#">Issues</a> <a href="#">Insights</a></nav></header></div>
<div id="long">%(lorem)s</div>
<div id="portal"><div id="umenu" role="menu"><a href="#">Set status</a> <a href="#">Profile</a></div></div>
</body></html>""" % {"page": page, "text": text, "lorem": dk.TEXT * 10}


BG = "return getComputedStyle(document.getElementById(arguments[0])).backgroundColor;"
HAS_BG = BG[:-1] + " === arguments[1];"
BEFORE = "return getComputedStyle(document.getElementById(arguments[0]), '::before')[arguments[1]];"
TOP_AT = "return document.elementFromPoint(arguments[0], arguments[1]).closest('#mega, #hero').id;"
ON_TOP = "return document.elementFromPoint(arguments[0], arguments[1]).closest(arguments[2]).id;"
WIDTH = "return document.getElementById(arguments[0]).getBoundingClientRect().width;"
HOVER = ("document.getElementById(arguments[0]).dispatchEvent("
         "new PointerEvent('pointerover', {bubbles: true}));")
# the settle passes after load (SETTLE in content.js) over, so only the
# hover pass may find the menu
SETTLED_S = 3.5


@unittest.skipUnless(tone.E2E and tone.FIREFOX, "set BG_E2E=1 (and have a Firefox binary) to run")
class LiftsE2E(unittest.TestCase):

    maxDiff = None

    @classmethod
    def setUpClass(cls):
        mn.install_signal_handlers()
        cls.content_js = dk.read("content.js")
        cls.darkreader_js = dk.read("vendor/darkreader.js")

    def run_cases(self, make, check):
        routes = {"/d.html": ("text/html; charset=utf-8", make("rgb(18,20,22)", "rgb(235,235,235)").encode("utf-8")),
                  "/l.html": ("text/html; charset=utf-8", make("rgb(255,255,255)", "rgb(20,20,20)").encode("utf-8"))}
        cases = [("/d.html", True, False, "dark"), ("/l.html", False, False, "light"),
                 ("/l.html", True, True, "dark")]
        for name, binary in tone.browsers():
            for page, dark, darken, veil in cases:
                with self.subTest(browser=name, page=page, darken=darken), mn.TestServer(routes) as srv, \
                        mn.Browser(content_css=dk.stylesheet(darken), prefs=tone.browser_prefs(),
                                   firefox=binary) as b:
                    tone.set_scheme(b, dark)
                    b.navigate(srv.url(page, "dark.test" if page == "/d.html" else "light.test"))
                    if darken:
                        b.js(dk.RUN, self.content_js, self.darkreader_js, [], True)
                        self.assertTrue(b.wait_for(dk.DARKENED, mn.WAIT_TIMEOUT), "not darkened")
                    else:
                        b.js(dk.RUN, self.content_js, self.darkreader_js, [])
                    self.assertTrue(b.wait_for("return document.documentElement.hasAttribute(arguments[0]);",
                                               mn.WAIT_TIMEOUT, bg.ATTR_TONE), "the tone never measured")
                    check(b, VEILS[veil])

    def test_lifted_head(self):
        self.run_cases(lifts_page, self.check_lifted)

    def check_lifted(self, b, veil):
        self.assertTrue(b.wait_for(dk.MARKED, mn.WAIT_TIMEOUT, "fhead", BAR), "the header not veiled")
        self.assertTrue(b.wait_for(HAS_BG, mn.WAIT_TIMEOUT, "fhead", veil), "the header: %r" % b.js(BG, "fhead"))
        self.assertFalse(b.js(dk.MARKED, "hwrap", BAR), "the wrapper in the flow veiled")
        self.assertEqual(b.js(TOP_AT, 100, 200), "mega", "the header's menu under the hero")
        self.assertNotIn("blur(", b.js(BEFORE, "fhead", "backdropFilter"))
        # scrolled, the wrapper gone off the top: the fixed header keeps its veil
        b.js("window.scrollTo(0, 1500);")
        time.sleep(SETTLED_S)
        self.assertTrue(b.js(dk.MARKED, "fhead", BAR), "the scrolled header lost its veil")
        self.assertEqual(b.js(BG, "fhead"), veil, "the scrolled header")

    def test_held_head(self):
        self.run_cases(held_page, self.check_held)

    def check_held(self, b, veil):
        self.assertTrue(b.wait_for(dk.MARKED, mn.WAIT_TIMEOUT, "orows", BAR), "the fixed rows not veiled")
        self.assertTrue(b.wait_for(HAS_BG, mn.WAIT_TIMEOUT, "orows", veil), "the rows: %r" % b.js(BG, "orows"))
        self.assertFalse(b.js(dk.MARKED, "owrap", BAR), "the header in the flow veiled")
        # scrolled, the header gone off the top: the fixed rows keep the veil
        b.js("window.scrollTo(0, 1500);")
        time.sleep(SETTLED_S)
        self.assertTrue(b.js(dk.MARKED, "orows", BAR), "the scrolled rows lost their veil")
        self.assertFalse(b.js(dk.MARKED, "owrap", BAR), "the scrolled header in the flow veiled")

    def test_flat_head(self):
        self.run_cases(flat_page, self.check_flat)

    def check_flat(self, b, veil):
        self.assertTrue(b.wait_for(dk.MARKED, mn.WAIT_TIMEOUT, "ghead", BAR), "the header not veiled")
        self.assertTrue(b.wait_for(HAS_BG, mn.WAIT_TIMEOUT, "ghead", veil), "the header: %r" % b.js(BG, "ghead"))
        self.assertEqual(b.js(WIDTH, "gnav"), b.js("return document.documentElement.clientWidth;"),
                         "the nav placed by the page shrunk to the header")

    def test_late_hover(self):
        self.run_cases(hover_page, self.check_hover)

    def check_hover(self, b, veil):
        time.sleep(SETTLED_S)
        b.js(HOVER + "setTimeout(() => { document.getElementById('lvl2').style.display = 'block'; }, 150);",
             "products")
        self.assertTrue(b.wait_for(dk.MARKED, mn.WAIT_TIMEOUT, "lvl2", BAR), "the late menu not veiled")
        self.assertTrue(b.wait_for(HAS_BG, mn.WAIT_TIMEOUT, "lvl2", veil), "the menu: %r" % b.js(BG, "lvl2"))
        # closed by its content's opacity, the wrapper left as it was
        b.js("document.getElementById('lvl2in').style.opacity = '0';" + HOVER, "para")
        self.assertTrue(b.wait_for("return !" + dk.MARKED[7:], mn.WAIT_TIMEOUT, "lvl2", BAR),
                        "the closed menu still veiled")

    def test_flat_sheet(self):
        self.run_cases(sheet_page, self.check_sheet)

    def check_sheet(self, b, veil):
        self.assertTrue(b.wait_for(dk.MARKED, mn.WAIT_TIMEOUT, "khead", BAR), "the header not veiled")
        self.assertEqual(b.js(ON_TOP, 200, 300, "#sheet, #card"), "sheet", "the header's sheet under the hero cards")

    def test_late_flyout(self):
        self.run_cases(flyout_page, self.check_flyout)

    def check_flyout(self, b, veil):
        self.assertTrue(b.wait_for(dk.MARKED, mn.WAIT_TIMEOUT, "zhead", BAR), "the header not veiled")
        self.assertTrue(b.wait_for(HAS_BG, mn.WAIT_TIMEOUT, "zhead", veil), "the header: %r" % b.js(BG, "zhead"))
        time.sleep(SETTLED_S)
        # the site's suggestions, added as its search field takes the focus
        b.js("document.getElementById('zhead').insertAdjacentHTML('beforeend',"
             " '<div id=\"fly\" role=\"listbox\"><a href=\"#\">testing tools</a></div>');"
             "document.querySelector('#zhead a').dispatchEvent(new FocusEvent('focusin', {bubbles: true}));")
        self.assertTrue(b.wait_for("return document.elementFromPoint(100, 200).closest('#fly, #zhero').id === 'fly';",
                                   mn.WAIT_TIMEOUT), "the late flyout under the hero")

    def test_hidden_part_no_lift(self):
        self.run_cases(portal_page, self.check_portal)

    def check_portal(self, b, veil):
        self.assertTrue(b.wait_for("return !!document.querySelector('#gwrap[%s], #ghead[%s]');" % (BAR, BAR),
                                   mn.WAIT_TIMEOUT), "the header not veiled")
        time.sleep(SETTLED_S)
        # the user menu over the header's tabs row (y 78)
        self.assertEqual(b.js(ON_TOP, 100, 78, "#umenu, #ghead"), "umenu", "the portal menu under the header")


if __name__ == "__main__":
    unittest.main()
