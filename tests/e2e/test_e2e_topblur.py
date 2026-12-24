"""End-to-end: a bar at the top of the page gets the blur that fades out
below it (liveControl), the look of the Abyss theme's header in Jellyfin.
In a real headless Firefox (and LibreWolf with BG_LIBREWOLF).

    BG_E2E=1 python3 -B -m unittest discover -s tests/e2e -p 'test_e2e_topblur.py' -v

Skipped unless BG_E2E=1 and a Firefox binary is found (see marionette.py).
Checked, on a dark page under a dark theme and a light page under a light
theme:
  - a sticky header: no fill, line nor shadow of its own, the blur, the
    tint and the mask on its free pseudo-element, 125 % of its height,
    under its content; its fixed scrim still covers the window, its menu
    below it is on top and what lies under the fade takes the clicks;
  - a header drawing text in its ::before: that text stays, the blur is on
    ::after; one drawing in both keeps the plain veil;
  - a header cutting its overflow: the fade ends inside it;
  - a blur, a fill and a line of the site's own across the header: gone;
  - a row stuck under a masthead: one fade over both, in two slices;
  - a sidebar, a bottom bar and an open menu keep the plain veil.
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import marionette as mn  # noqa: E402
import test_e2e_darken as dk  # noqa: E402
import test_e2e_tone as tone  # noqa: E402

bg = dk.bg
BAR = bg.ATTR_BAR
VEILS = {t: "rgba(%d, %d, %d, %s)" % (bg.surface_rgb(None, t) + (bg.NAV_BAR_OPACITY,)) for t in ("dark", "light")}
PAGES = {"dark": ("rgb(18, 20, 22)", "rgb(235, 235, 235)"), "light": ("rgb(255, 255, 255)", "rgb(20, 20, 20)")}
LINKS = "".join('<a href="#">Section %d</a> ' % i for i in range(5))
STYLE = """<!doctype html><html><head><meta charset="utf-8"><style>
html, body {margin:0; background:%(page)s; color:%(text)s}
a {color:inherit}
#top, #row {position:sticky; top:0; z-index:20; box-sizing:border-box; height:60px; display:flex; gap:20px;
  align-items:center; background:%(page)s; border-bottom:1px solid rgb(128, 128, 128); box-shadow:0 2px 4px black}
#long {height:300vh}
%(css)s
</style></head><body>
"""
PLAIN = """<header id="top"><b>Brand</b><nav>%(links)s</nav>
<div id="scrim" style="position:fixed; inset:0; visibility:hidden"></div>
<ul id="menu" style="position:absolute; top:100%%; left:0; margin:0; padding:8px; width:300px; display:none">
<li><a id="item" href="#">Entry one</a></li><li>Entry two</li><li>Entry three</li></ul></header>
<nav id="side" style="position:fixed; top:80px; bottom:60px; left:0; width:180px; background:%(page)s">%(links)s</nav>
<div id="foot" style="position:fixed; left:0; right:0; bottom:0; height:50px; background:%(page)s">%(links)s</div>
"""
HEAD = '<header id="top"><b>Brand</b><nav>%(links)s</nav></header>'
STACK = HEAD + '<nav id="row" style="top:60px; height:40px">%(links)s</nav>'
CASES = {
    "plain": ("", PLAIN),
    "before": ('#top::before {content:"Beta"}', HEAD),
    "both": ('#top::before {content:"Beta"} #top::after {content:"New"}', HEAD),
    "cut": ("#top {overflow:hidden}", HEAD),
    "stack": ("", STACK),
    "own": ("#fill {position:absolute; inset:0; z-index:-1; backdrop-filter:blur(48px); background:rgba(99, 99, 99, 0.3)}"
            " #line {position:absolute; inset:0; border-bottom:2px solid red; z-index:-1}"
            " #line::after {content:''; position:absolute; bottom:0; left:0; width:100%; height:1px; background:lime}",
            HEAD.replace("<b>", '<div id="fill"></div><div id="line"></div><b>')),
}


def page(case, t):
    css, head = CASES[case]
    fill = {"page": PAGES[t][0], "text": PAGES[t][1], "links": LINKS, "css": css}
    return (STYLE + head + '<div id="long">' + dk.TEXT * 60 + "</div></body></html>") % fill


ATTR = "return document.getElementById(arguments[0]).getAttribute(arguments[1]);"
HAS = ATTR[:-1] + " === arguments[2];"
READ = """
const el = document.getElementById(arguments[0]), s = getComputedStyle(el, arguments[1] ? "::" + arguments[1] : null);
return Object.fromEntries(["content", "backgroundColor", "backgroundImage", "backdropFilter", "maskImage", "height",
  "position", "zIndex", "pointerEvents", "borderBottomColor", "boxShadow", "maskPositionY", "maskSize"]
  .map((p) => [p, s[p]]));"""
BOX = "const r = document.getElementById(arguments[0]).getBoundingClientRect(); return [r.x, r.y, r.width, r.height];"
CLEAR = "rgba(0, 0, 0, 0)"


@unittest.skipUnless(tone.E2E and tone.FIREFOX, "set BG_E2E=1 (and have a Firefox binary) to run")
class TopBlurE2E(unittest.TestCase):

    maxDiff = None

    @classmethod
    def setUpClass(cls):
        mn.install_signal_handlers()
        cls.content_js = dk.read("content.js")
        cls.darkreader_js = dk.read("vendor/darkreader.js")

    def test_top_blur(self):
        routes = {"/%s-%s.html" % (case, t): ("text/html; charset=utf-8", page(case, t).encode("utf-8"))
                  for case in CASES for t in PAGES}
        for name, binary in tone.browsers():
            for t in PAGES:
                with mn.TestServer(routes) as srv, \
                        mn.Browser(content_css=dk.stylesheet(False), prefs=tone.browser_prefs(), firefox=binary) as b:
                    tone.set_scheme(b, t == "dark")
                    for case in CASES:
                        with self.subTest(browser=name, tone=t, case=case):
                            b.navigate(srv.url("/%s-%s.html" % (case, t), "%s.test" % t))
                            b.js(dk.RUN, self.content_js, self.darkreader_js, [])
                            b.js("window.scrollTo(0, 400);")
                            getattr(self, "check_" + case)(b, t)

    def marked(self, b, el, value):
        self.assertTrue(b.wait_for(HAS, mn.WAIT_TIMEOUT, el, BAR, value),
                        "%s: %r, not %r" % (el, b.js(ATTR, el, BAR), value))

    def blurred(self, b, t, el, pseudo, height):
        bar, blur = b.js(READ, el, ""), b.js(READ, el, pseudo)
        self.assertEqual((bar["backgroundColor"], bar["backgroundImage"], bar["backdropFilter"]), (CLEAR, "none", "none"))
        self.assertEqual((bar["borderBottomColor"], bar["boxShadow"]), (CLEAR, "none"))
        ink = "0, 0, 0" if t == "dark" else "255, 255, 255"
        self.assertEqual(blur["backgroundImage"], "linear-gradient(rgba(%s, 0.55) 0%%, rgba(%s, 0.28) 55%%, rgba(%s, 0) 100%%)"
                         % (ink, ink, ink))
        self.assertEqual(blur["maskImage"], "linear-gradient(rgb(0, 0, 0) 0%, rgb(0, 0, 0) 55%, rgba(0, 0, 0, 0) 100%)")
        self.assertEqual((blur["backdropFilter"], blur["position"], blur["zIndex"], blur["pointerEvents"]),
                         ("blur(15px)", "absolute", "-1", "none"))
        self.assertAlmostEqual(float(blur["height"][:-2]), height, delta=1.5)

    def veiled(self, b, t, el):
        self.marked(b, el, "")
        style = b.js(READ, el, "")
        self.assertEqual((style["backgroundColor"], style["backdropFilter"]), (VEILS[t], "none"), el)
        for pseudo in ("before", "after"):
            self.assertEqual(b.js(READ, el, pseudo)["backdropFilter"], "none", el)

    def check_plain(self, b, t):
        self.marked(b, "top", "top before")
        self.blurred(b, t, "top", "before", 75)
        self.veiled(b, t, "side")
        self.veiled(b, t, "foot")
        # the bar is no containing block of its fixed parts
        self.assertEqual(b.js(BOX, "scrim"), b.js("return [0, 0, document.documentElement.clientWidth, innerHeight];"))
        # under the bar, the fade takes no click
        self.assertEqual(b.js("return document.elementFromPoint(400, 66).closest('#long, #top').id;"), "long")
        b.js("document.getElementById('menu').style.display = 'block';")
        x, y, w, h = b.js(BOX, "item")
        self.assertGreaterEqual(y, 60)
        self.assertEqual(b.js("return document.elementFromPoint(arguments[0], arguments[1]).id;", x + w / 2, y + h / 2),
                         "item")

    def check_before(self, b, t):
        self.marked(b, "top", "top after")
        self.assertEqual(b.js(READ, "top", "before")["content"], '"Beta"')
        self.blurred(b, t, "top", "after", 75)

    def check_both(self, b, t):
        self.veiled(b, t, "top")

    def check_cut(self, b, t):
        self.marked(b, "top", "top before")
        self.assertTrue(b.wait_for("return getComputedStyle(document.getElementById('top'), '::before').height === '60px';"))
        self.blurred(b, t, "top", "before", 60)

    def check_own(self, b, t):
        self.marked(b, "top", "top before")
        for el, part in (("fill", "fill"), ("line", "line after")):
            self.assertTrue(b.wait_for(HAS, mn.WAIT_TIMEOUT, el, bg.ATTR_SHEER, part), b.js(ATTR, el, bg.ATTR_SHEER))
        fill = b.js(READ, "fill", "")
        self.assertEqual((fill["backdropFilter"], fill["backgroundColor"]), ("none", CLEAR))
        self.assertEqual(b.js(READ, "line", "")["borderBottomColor"], CLEAR)
        self.assertEqual(b.js(READ, "line", "after")["backgroundColor"], CLEAR)

    def check_stack(self, b, t):
        self.marked(b, "top", "top before")
        self.marked(b, "row", "top before")
        self.assertTrue(b.wait_for("return getComputedStyle(document.getElementById('row'), '::before').height === '65px';"),
                        b.js(READ, "row", "before"))
        self.blurred(b, t, "top", "before", 60)
        self.blurred(b, t, "row", "before", 65)
        self.assertEqual([b.js(READ, el, "before")["maskPositionY"] for el in ("top", "row")], ["0px", "-60px"])
        self.assertEqual([b.js(READ, el, "before")["maskSize"] for el in ("top", "row")], ["100% 125px"] * 2)


if __name__ == "__main__":
    unittest.main()
