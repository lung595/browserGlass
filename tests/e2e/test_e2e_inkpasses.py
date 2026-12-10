"""End-to-end: the ink passes while scrolling (liveControl). Text already
judged is not judged again on each scroll pass, and nothing is rewritten
when nothing changed; a text whose colour eases keeps its mark until the
transition ends; text deep in a very long page gets its ink; text after a
bar holding a closed menu of 2100 links gets its ink too (the bar's text
counted once against INK_NODES, not twice); a :hover recolour is still
inked. In a real headless Firefox (and LibreWolf with
BG_LIBREWOLF).

    BG_E2E=1 python3 -B -m unittest discover -s tests/e2e -p 'test_e2e_inkpasses.py' -v

Skipped unless BG_E2E=1 and a Firefox binary is found (see marionette.py).
"""

import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import marionette as mn  # noqa: E402
import test_e2e_readable as rd  # noqa: E402
import test_e2e_scroll_passes as sp  # noqa: E402
import test_e2e_tone as tone  # noqa: E402

bg = tone.bg
INK = bg.ATTR_INK
GREY = "rgb(68,68,68)"
GREYS = "".join('<p class="g" id="g%d">Grey text, hard to read on the dark page.</p>%s' % (i, rd.TEXT)
                for i in range(40))
GREY_PAGE = rd.HEAD % dict(rd.DARK, style=".g{color:%s}" % GREY) + "<main>" + GREYS + "</main></body></html>"
EASE_PAGE = (rd.HEAD % dict(rd.DARK, style="#ease{transition:color 0.6s; color:rgb(230,237,243)}"
                            " #ease.dim{color:%s}" % GREY)
             + '<main><p id="ease">A line that dims.</p>' + rd.TEXT * 30 + "</main></body></html>")
# 6000 lines in sections of 30, grey lines among twice as many light ones
# (the page's tone stays dark)
DEEP_PAGE = (rd.HEAD % dict(rd.DARK, style=".g{color:%s} p{margin:0}" % GREY) + "<main>"
             + "".join("<section>" + "".join('<p>Line %d of the page</p><p>Another line</p><p class="g">Line %d</p>'
                                             % (i, i) for i in range(k * 10, k * 10 + 10)) + "</section>"
                       for k in range(200)) + "</main></body></html>")
# a fixed bar over the top holding a closed menu of 2100 links, before
# the grey line in the page's order
BAR_PAGE = (rd.HEAD % dict(rd.DARK, style=".g{color:%s} #bar{position:fixed;top:0;left:0;right:0;height:48px;"
                           "background:rgb(30,34,40)} #menu{display:none} main{padding-top:64px}" % GREY)
            + '<header id="bar"><a href="#">Home</a><ul id="menu">'
            + "".join('<li><a href="#">Language %d</a></li>' % i for i in range(2100))
            + '</ul></header><main><p class="g" id="g0">Grey text after the bar.</p>' + rd.TEXT * 5
            + "</main></body></html>")
HOVER_PAGE = (rd.HEAD % dict(rd.DARK, style="#card{width:300px; padding:20px} #card:hover p{color:%s}" % GREY)
              + '<main><div id="card"><p id="hovered">A card that dims on hover.</p></div>' + rd.TEXT * 20
              + "</main></body></html>")
MUTATIONS = ("window.__n = 0; window.__names = {}; new MutationObserver((r) => { window.__n += r.length;"
             " for (const m of r) { const k = m.attributeName + ' ' + m.target.localName + ' '"
             " + String(m.oldValue).slice(0, 40) + ' > ' + String(m.target.getAttribute(m.attributeName)).slice(0, 40);"
             " window.__names[k] = (window.__names[k] || 0) + 1; } })"
             ".observe(document, {attributes: true, subtree: true, attributeOldValue: true});")
# the INK of arguments[0] each frame for arguments[1] ms: how often it changed
FLIPS = ("const el = document.getElementById(arguments[0]), attr = arguments[2];"
         "let last = el.getAttribute(attr), changes = 0; const end = performance.now() + arguments[1];"
         "return new Promise((done) => requestAnimationFrame(function step(now) {"
         "  const v = el.getAttribute(attr);"
         "  if (v !== last) { changes++; last = v; }"
         "  if (now > end) return done(changes);"
         "  window.scrollBy(0, (now | 0) % 2 ? 2 : -2);"
         "  requestAnimationFrame(step);"
         "}));")
IN_VIEW_INKED = ("const ps = [...document.querySelectorAll('p.g')].filter((p) => {"
                 "  const r = p.getBoundingClientRect(); return r.top > 0 && r.bottom < innerHeight; });"
                 "return ps.length > 0 && ps.every((p) => p.hasAttribute(arguments[0]));")


@unittest.skipUnless(tone.E2E and tone.FIREFOX, "set BG_E2E=1 (and have a Firefox binary) to run")
class InkPassesE2E(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        mn.install_signal_handlers()
        with open(os.path.join(tone.REPO, "extension", "content.js"), encoding="utf-8") as f:
            cls.content_js = f.read()

    def run_page(self, page, check):
        routes = {"/p.html": ("text/html; charset=utf-8", page.encode("utf-8"))}
        prefs = tone.browser_prefs()
        prefs.update(mn.test_host_prefs(list(tone.HOSTS)))
        for name, binary in tone.browsers():
            with self.subTest(browser=name), mn.TestServer(routes) as srv, \
                    mn.Browser(content_css=rd.stylesheet(), prefs=prefs, firefox=binary) as b:
                tone.set_scheme(b, True)
                b.navigate(srv.url("/p.html", "plain.test"))
                b.js(tone.RUN_CONTENT, self.content_js)
                self.assertTrue(b.wait_for("return document.documentElement.getAttribute(arguments[0]) === 'dark';",
                                           mn.WAIT_TIMEOUT, tone.TONE), "tone not dark")
                time.sleep(3.5)
                check(b)

    def test_no_churn_while_scrolling(self):
        def check(b):
            self.assertTrue(b.js("return document.getElementById('g0').hasAttribute(arguments[0]);", INK),
                            "the grey text not inked")
            b.js(MUTATIONS)
            b.js(sp.SCROLL)
            n = b.js("return window.__n;")
            self.assertLessEqual(n, 10, "%d attribute writes while scrolling: %r" % (n, b.js("return window.__names;")))
        self.run_page(GREY_PAGE, check)

    def test_mid_transition(self):
        def check(b):
            b.js("document.getElementById('ease').classList.add('dim');")
            changes = b.js(FLIPS, "ease", 1000, INK)
            self.assertLessEqual(changes, 1, "the ink of a dimming text blinked (%d changes)" % changes)
        self.run_page(EASE_PAGE, check)

    def test_deep_page(self):
        def check(b):
            b.js("window.scrollTo(0, document.documentElement.scrollHeight);")
            self.assertTrue(b.wait_for(IN_VIEW_INKED, mn.WAIT_TIMEOUT, INK), "text deep in the page not inked")
        self.run_page(DEEP_PAGE, check)

    def test_bar_counted_once(self):
        def check(b):
            self.assertTrue(b.js("return document.getElementById('bar').hasAttribute(arguments[0]);", bg.ATTR_BAR),
                            "the header not a bar")
            self.assertTrue(b.wait_for("return document.getElementById('g0').hasAttribute(arguments[0]);",
                                       mn.WAIT_TIMEOUT, INK), "the grey text after the bar not inked")
        self.run_page(BAR_PAGE, check)

    def test_hover_recolour(self):
        def check(b):
            b.send("WebDriver:PerformActions", {"actions": [{"type": "pointer", "id": "mouse",
                                                             "parameters": {"pointerType": "mouse"},
                                                             "actions": [{"type": "pointerMove", "x": 0, "y": 0,
                                                                          "origin": b.js("return document."
                                                                                         "getElementById('card');")}]}]})
            self.assertTrue(b.wait_for("return document.getElementById('hovered').hasAttribute(arguments[0]);",
                                       2, INK), "a :hover recolour not inked")
        self.run_page(HOVER_PAGE, check)


if __name__ == "__main__":
    unittest.main()
