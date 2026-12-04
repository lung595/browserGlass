"""End-to-end: pictures and boards (liveControl). A photo of another site is
not downloaded a second time on a page not darkened, an icon is copied
with lite too (as without); a canvas app's board near mid-grey keeps its tone; a light page
with a background picture of another site still darkens. In a real
headless Firefox (and LibreWolf with BG_LIBREWOLF).

    BG_E2E=1 python3 -B -m unittest discover -s tests/e2e -p 'test_e2e_pictures.py' -v

Skipped unless BG_E2E=1 and a Firefox binary is found (see marionette.py).
"""

import os
import struct
import sys
import time
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import marionette as mn  # noqa: E402
import test_e2e_darken as dk  # noqa: E402
import test_e2e_tone as tone  # noqa: E402

bg = dk.bg


def png(w, h, pixel):
    """A w x h PNG of one RGBA `pixel` (4 bytes) with a clear border."""
    rows = b""
    for y in range(h):
        row = b"\0"
        for x in range(w):
            edge = x in (0, w - 1) or y in (0, h - 1)
            row += b"\0\0\0\0" if edge else pixel
        rows += row

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


ICON = png(16, 16, b"\x10\x10\x10\xff")
PHOTO = png(64, 48, b"\xe0\xe0\xe0\xff")
PICTURES_PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
html, body {margin:0; background:rgb(18,20,22); color:rgb(235,235,235)}
</style></head><body><p><img id="photo" src="FAR/photo.jpg" width="320" height="240" alt="">
<img id="icon" src="FAR/icon.png" width="16" height="16" alt=""> Settings</p>""" + dk.TEXT * 4 + """</body></html>"""
BOARD_PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
html, body {margin:0; background:transparent}
canvas {position:fixed; inset:0; width:100vw; height:100vh}
</style></head><body><canvas id="board" width="64" height="48"></canvas><div id="x"></div><script>
const g = document.getElementById('board').getContext('2d');
requestAnimationFrame(function draw() {
  const v = 118 + Math.round(Math.random() * 8 - 4);
  g.fillStyle = 'rgb(' + v + ',' + v + ',' + v + ')';
  g.fillRect(0, 0, 64, 48);
  requestAnimationFrame(draw);
});
</script></body></html>"""
# a click every 300 ms for 2 s, each changing the page a little: the
# tone attribute's changes
CLICKS = ("const root = document.documentElement, attr = arguments[0];"
          "let last = root.getAttribute(attr), changes = 0;"
          "new MutationObserver(() => { const v = root.getAttribute(attr); if (v !== last) { changes++; last = v; } })"
          ".observe(root, {attributes: true, attributeFilter: [attr]});"
          "const timer = setInterval(() => {"
          "  document.body.dispatchEvent(new MouseEvent('click', {bubbles: true}));"
          "  document.getElementById('x').classList.toggle('t');"
          "}, 300);"
          "return new Promise((done) => setTimeout(() => { clearInterval(timer); done(changes); }, 2000));")
FAR_BG_PAGE = dk.WRAPPED_PAGE.replace("#wrap {", "body {background-image:url(FAR/bg.png)} #wrap {")


@unittest.skipUnless(tone.E2E and tone.FIREFOX, "set BG_E2E=1 (and have a Firefox binary) to run")
class PicturesE2E(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        mn.install_signal_handlers()
        cls.content_js = dk.read("content.js")
        cls.darkreader_js = dk.read("vendor/darkreader.js")

    def requests(self, lite, check):
        counts = {}

        def delay(path, headers):
            counts[path] = counts.get(path, 0) + 1
            return 0
        routes = {"/photo.jpg": ("image/jpeg", PHOTO), "/icon.png": ("image/png", ICON)}
        for name, binary in tone.browsers():
            counts.clear()
            with self.subTest(browser=name, lite=lite), mn.TestServer(routes, delay=delay) as srv, \
                    mn.Browser(content_css=dk.stylesheet(False), prefs=tone.browser_prefs(), firefox=binary) as b:
                srv.routes["/p.html"] = ("text/html; charset=utf-8", PICTURES_PAGE.replace(
                    "FAR", "http://plain.test:%d" % srv.port).encode("utf-8"))
                tone.set_scheme(b, True)
                b.navigate(srv.url("/p.html", "dark.test"))
                b.js(dk.RUN, self.content_js, self.darkreader_js, [], None, lite)
                self.assertTrue(b.wait_for("return document.documentElement.getAttribute(arguments[0]) === 'dark';",
                                           mn.WAIT_TIMEOUT, tone.TONE), "tone not dark")
                b.js("window.scrollTo(0, 10);")
                time.sleep(3.5)
                check(counts)

    def test_photo_once(self):
        # a photo of another site on a page not darkened: the page's load only
        self.requests(False, lambda counts: self.assertEqual(counts.get("/photo.jpg"), 1, counts))

    def test_lite_icon_copied(self):
        # lite still copies a picture of another site (a CDN logo is
        # inked), only the photo is skipped
        def check(counts):
            self.assertEqual(counts.get("/icon.png"), 2, counts)
            self.assertEqual(counts.get("/photo.jpg"), 1, counts)
        self.requests(True, check)

    def test_board_near_grey(self):
        routes = {"/b.html": ("text/html; charset=utf-8", BOARD_PAGE.encode("utf-8"))}
        for name, binary in tone.browsers():
            with self.subTest(browser=name), mn.TestServer(routes) as srv, \
                    mn.Browser(content_css=dk.stylesheet(False), prefs=tone.browser_prefs(), firefox=binary) as b:
                tone.set_scheme(b, True)
                b.navigate(srv.url("/b.html", "dark.test"))
                b.js(dk.RUN, self.content_js, self.darkreader_js, [])
                self.assertTrue(b.wait_for("return document.documentElement.hasAttribute(arguments[0]);",
                                           mn.WAIT_TIMEOUT, tone.TONE), "tone never measured")
                changes = b.js(CLICKS, tone.TONE)
                self.assertLessEqual(changes, 1, "a mid-grey board flipped the tone %d times" % changes)

    def test_far_background_darkens(self):
        routes = {"/bg.png": ("image/png", PHOTO)}
        for name, binary in tone.browsers():
            with self.subTest(browser=name), mn.TestServer(routes) as srv, \
                    mn.Browser(content_css=dk.stylesheet(True), prefs=tone.browser_prefs(), firefox=binary) as b:
                srv.routes["/w.html"] = ("text/html; charset=utf-8", FAR_BG_PAGE.replace(
                    "FAR", "http://plain.test:%d" % srv.port).encode("utf-8"))
                tone.set_scheme(b, True)
                b.navigate(srv.url("/w.html", "light.test"))
                b.js(dk.RUN, self.content_js, self.darkreader_js, [], True)
                self.assertTrue(b.wait_for(dk.DARKENED, mn.WAIT_TIMEOUT), "not darkened")


if __name__ == "__main__":
    unittest.main()
