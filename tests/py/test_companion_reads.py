"""What content.js keeps of the page to not read it twice is bounded, and is
dropped when a mark changes it."""
import re
import unittest

from test_companion import read, strip_comments


def function(js, name):
    return re.search(r"^function %s\(.*?^}$" % name, js, re.M | re.S).group()


class CompanionReadsTest(unittest.TestCase):
    def setUp(self):
        self.js = strip_comments(read("content.js"))

    def test_colours_kept_are_bounded(self):
        once = function(self.js, "readOnce")
        self.assertLess(once.index("values.size >= COLORS_MAX"), once.index("values.set("))
        for name in ("luminance", "alpha", "channels"):
            self.assertIn("return readOnce(", function(self.js, name))

    def test_styles_kept_for_one_pass(self):
        mark = function(self.js, "markInk")
        kept = mark[mark.index("readings = new Map();"):mark.index("\n  readings = null;")]
        # dropped even when the pass throws
        self.assertIn("queueMicrotask(() => { readings = null; });", kept)
        self.assertIn("inkText(el, style);\n    readings.delete(el);", kept)

    def test_marks_changing_a_background_drop_the_styles(self):
        # set while the texts are judged, on an element another text is on
        for name, change in (("kept", 'p.setAttribute(KEPT, "");'), ("clearStrips", "el.setAttribute(CANVAS, FILL);")):
            js = function(self.js, name)
            self.assertGreater(js.count(change), 0)
            self.assertEqual(js.count(change), len(re.findall(re.escape(change) + r"\n\s+reread\(\);", js)), name)


if __name__ == "__main__":
    unittest.main()
