"""End-to-end: a chat's title bar held over its own scrolling column
(an AI chat site) is a bar (liveControl). The column is narrower than the
window, between a sidebar and a side pane; its header is absolute over
the column's inner scroller, a see-through gradient: once text scrolls
under it, it gets the veil and the blur. In a real headless Firefox (and
LibreWolf with BG_LIBREWOLF).

    BG_E2E=1 python3 -B -m unittest discover -s tests/e2e -p 'test_e2e_panehead.py' -v

Skipped unless BG_E2E=1 and a Firefox binary is found (see marionette.py).
Checked, on a dark page under a dark theme and a light page under a light
theme:
  - the column's title bar, scrolled over: the veil and the blur; the
    scroller, the column and the side pane none;
  - an absolute header placed inside the scroller (it scrolls away with
    the text): no bar;
  - a sticky header with a fade of its background: marked with no fade
    running (its tint and its blur switch together).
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
PAGES = {"dark": ("rgb(18,20,22)", "rgb(235,235,235)"), "light": ("rgb(255,255,255)", "rgb(20,20,20)")}
HEAD = ('<header id="title" style="position:absolute; top:0; left:0; right:0; height:56px; z-index:5;'
        ' background:linear-gradient(rgba(255,255,255,0.0), transparent)"><span>Chat title</span>'
        ' <button>Share</button></header>')
TEXTS = "".join("<p>%s</p>" % dk.TEXT for _ in range(20))


def pane_page(tone_, inside):
    """The chat layout of tone `tone_`, its header over the scroller, or
    `inside` it."""
    page, text = PAGES[tone_]
    scroller = ('<div id="scroller" style="height:100%%; overflow-y:auto; padding-top:56px;%s">%s%s</div>'
                % (" position:relative" if inside else "", HEAD if inside else "", TEXTS))
    return """<!doctype html><html><head><meta charset="utf-8"><style>
html, body {background:%s; color:%s}
body {margin:0; display:flex; height:100vh; overflow:hidden}
</style></head><body>
<aside style="width:20vw"><a href="#">New chat</a> <a href="#">Chats</a> <a href="#">Projects</a></aside>
<main id="col" style="position:relative; width:40vw; height:100vh">%s%s</main>
<section id="pane" style="width:40vw"><p>%s</p></section>
</body></html>""" % (page, text, "" if inside else HEAD, scroller, dk.TEXT)


def fade_page(tone_):
    page, text = PAGES[tone_]
    return """<!doctype html><html><head><meta charset="utf-8"><style>
html, body {margin:0; background:%s; color:%s}
#title {position:sticky; top:0; z-index:10; height:64px; display:flex; gap:24px; align-items:center;
  background:%s; transition:background-color 0.5s}
</style></head><body>
<header id="title"><a href="#">Products</a> <a href="#">Docs</a> <a href="#">Pricing</a></header>
<div>%s</div></body></html>""" % (page, text, page, TEXTS)


BACKDROP = "return getComputedStyle(document.getElementById(arguments[0]), '::before').backdropFilter;"
FADES = ("return document.getElementById('title').getAnimations().filter((a) => /^background/.test(a.transitionProperty)"
         " && a.playState === 'running').length;")


@unittest.skipUnless(tone.E2E and tone.FIREFOX, "set BG_E2E=1 (and have a Firefox binary) to run")
class PaneHeadE2E(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        mn.install_signal_handlers()
        cls.content_js = dk.read("content.js")
        cls.darkreader_js = dk.read("vendor/darkreader.js")

    def open(self, b, srv, path, tone_):
        tone.set_scheme(b, tone_ == "dark")
        b.navigate(srv.url(path, "%s.test" % tone_))
        b.js(dk.RUN, self.content_js, self.darkreader_js, [])
        self.assertTrue(b.wait_for("return document.documentElement.hasAttribute(arguments[0]);",
                                   mn.WAIT_TIMEOUT, bg.ATTR_TONE), "the tone never measured")

    def test_pane_head(self):
        routes = {}
        for t in PAGES:
            routes["/%s-over.html" % t] = ("text/html; charset=utf-8", pane_page(t, False).encode("utf-8"))
            routes["/%s-inside.html" % t] = ("text/html; charset=utf-8", pane_page(t, True).encode("utf-8"))
            routes["/%s-fade.html" % t] = ("text/html; charset=utf-8", fade_page(t).encode("utf-8"))
        for name, binary in tone.browsers():
            for t in PAGES:
                with self.subTest(browser=name, tone=t), mn.TestServer(routes) as srv, \
                        mn.Browser(content_css=dk.stylesheet(False), prefs=tone.browser_prefs(),
                                   firefox=binary) as b:
                    self.open(b, srv, "/%s-over.html" % t, t)
                    b.js("document.getElementById('scroller').scrollTop = 600;")
                    self.assertTrue(b.wait_for(dk.MARKED, mn.WAIT_TIMEOUT, "title", BAR),
                                    "the column's title bar not veiled")
                    self.assertIn("blur(20px)", b.js(BACKDROP, "title"))
                    for other in ("scroller", "col", "pane"):
                        self.assertFalse(b.js(dk.MARKED, other, BAR), other + " veiled")

                    self.open(b, srv, "/%s-inside.html" % t, t)
                    b.js("document.getElementById('scroller').scrollTop = 600;")
                    b.js("return new Promise((done) => setTimeout(done, 1200));")
                    self.assertFalse(b.js(dk.MARKED, "title", BAR), "a header scrolling with the text veiled")

                    self.open(b, srv, "/%s-fade.html" % t, t)
                    b.js("window.scrollTo(0, 400);")
                    self.assertTrue(b.wait_for(dk.MARKED, mn.WAIT_TIMEOUT, "title", BAR), "the sticky header not veiled")
                    self.assertEqual(b.js(FADES), 0, "the header's tint fades while its blur is in place")


if __name__ == "__main__":
    unittest.main()
