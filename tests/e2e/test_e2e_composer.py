"""End-to-end: a text field's own box as wide as a narrow window makes it
(a chat's composer, duck.ai's in a window 640px wide) keeps its fill, as
in a wide window: never made glass as a band of the page (column()). A
band of the same colour with no field is still glass. In a real headless
Firefox (and LibreWolf with BG_LIBREWOLF).

    BG_E2E=1 python3 -B -m unittest discover -s tests/e2e -p 'test_e2e_composer.py' -v

Skipped unless BG_E2E=1 and a Firefox binary is found (see marionette.py).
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
CANVAS = bg.ATTR_CANVAS
TEXTS = "".join("<p>%s</p>" % dk.TEXT for _ in range(12))
PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
html, body {margin:0; background:rgb(18,20,22); color:rgb(235,235,235)}
.wide {width:96vw; margin:24px 2vw; background:rgb(51,51,51); border-radius:16px}
textarea {display:block; width:100%%; height:56px; background:transparent; color:inherit; border:0}
</style></head><body>%s
<div id="box" class="wide"><textarea placeholder="Ask anything"></textarea><button>Ask</button></div>
<div id="band" class="wide" style="height:120px"><p>A row of the page.</p></div>%s</body></html>""" % (TEXTS, TEXTS)
BG = "return getComputedStyle(document.getElementById(arguments[0])).backgroundColor;"


@unittest.skipUnless(tone.E2E and tone.FIREFOX, "set BG_E2E=1 (and have a Firefox binary) to run")
class ComposerE2E(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        mn.install_signal_handlers()
        cls.content_js = dk.read("content.js")
        cls.darkreader_js = dk.read("vendor/darkreader.js")

    def test_field_box(self):
        routes = {"/f.html": ("text/html; charset=utf-8", PAGE.encode("utf-8"))}
        for name, binary in tone.browsers():
            with self.subTest(browser=name), mn.TestServer(routes) as srv, \
                    mn.Browser(content_css=dk.stylesheet(False), prefs=tone.browser_prefs(), firefox=binary) as b:
                tone.set_scheme(b, True)
                b.navigate(srv.url("/f.html", "dark.test"))
                b.js(dk.RUN, self.content_js, self.darkreader_js, [])
                self.assertTrue(b.wait_for(dk.MARKED, mn.WAIT_TIMEOUT, "band", CANVAS), "the plain band not glass")
                time.sleep(1)
                self.assertFalse(b.js(dk.MARKED, "box", CANVAS), "the field's box made glass")
                self.assertEqual(b.js(BG, "box"), "rgb(51, 51, 51)")


if __name__ == "__main__":
    unittest.main()
