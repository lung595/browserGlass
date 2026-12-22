"""tools/build.py: the two built files are what src/ gives, and a change just
made to one by hand is not overwritten."""
import contextlib
import importlib.util
import io
import os
import shutil
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("build", os.path.join(REPO, "tools", "build.py"))
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def run(argv, repo):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = build.main(argv, repo)
    return code, out.getvalue()


class BuildTest(unittest.TestCase):
    def test_built_files_are_up_to_date(self):
        self.assertEqual(run(["--check"], REPO), (0, ""))

    def test_a_name_is_defined_once(self):
        # the parts share one namespace: a second definition would silently
        # replace the first, in another file
        for source, _ in build.BUILT:
            seen = {}
            for path in build.parts(os.path.join(REPO, source)):
                with open(path, encoding="utf-8") as f:
                    for name in build.re.findall(r"^(?:async )?(?:def|class|function|const|let) (\w+)", f.read(), build.re.M):
                        self.assertNotIn(name, seen, "%s: also in %s" % (path, seen.get(name)))
                        seen[name] = path


class BuildFolderTest(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.repo)
        os.makedirs(os.path.join(self.repo, "extension"))
        for source, target in build.BUILT:
            os.makedirs(os.path.join(self.repo, source))
            ext = os.path.splitext(target)[1]
            self.put(os.path.join(source, "20-b" + ext), "b\n", 100)
            self.put(os.path.join(source, "10-a" + ext), "a\n", 100)
            self.put(target, "a\nb\n", 50)

    def put(self, name, text, mtime):
        path = os.path.join(self.repo, name)
        with open(path, "w") as f:
            f.write(text)
        os.utime(path, (mtime, mtime))

    def text(self, name):
        with open(os.path.join(self.repo, name)) as f:
            return f.read()

    def test_joins_in_name_order(self):
        self.assertEqual(run(["--check"], self.repo), (0, ""))
        self.put("src/browserglass/10-a.py", "A\n", 200)
        code, out = run(["--check"], self.repo)
        self.assertEqual((code, self.text("browserglass.py")), (1, "a\nb\n"))
        self.assertIn("run python3 tools/build.py", out)
        self.assertEqual(run([], self.repo), (0, "built browserglass.py\n"))
        self.assertEqual(self.text("browserglass.py"), "A\nb\n")
        self.assertEqual(run([], self.repo), (0, ""))

    def test_an_edit_of_the_built_file_is_kept(self):
        self.put("extension/content.js", "a\nedited\n", 300)
        code, out = run([], self.repo)
        self.assertEqual((code, self.text("extension/content.js")), (1, "a\nedited\n"))
        self.assertIn("extension/content.js is not what src/content/ gives: move its change", out)

    def test_bad_parts(self):
        for name, text, message in (("src/content/30-c.js", "c", "no newline at the end"),
                                    ("src/content/c.js", "c\n", "not a part")):
            with self.subTest(name):
                self.put(name, text, 200)
                code, out = run([], self.repo)
                self.assertEqual((code, self.text("extension/content.js")), (1, "a\nb\n"))
                self.assertIn(message, out)
                os.unlink(os.path.join(self.repo, name))


if __name__ == "__main__":
    unittest.main()
