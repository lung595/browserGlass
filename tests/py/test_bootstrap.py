"""The daemon's cached-bytecode start (components/logic.js IMPORT_BOOTSTRAP).

The daemon runs status, sync, sites, active-site and report as
`python3 -I -X pycache_prefix=DIR -c IMPORT_BOOTSTRAP <script> <command>...`:
the script is imported from its exact path, so python3 keeps its bytecode in
DIR instead of compiling the 400 KB file on each call. This runs that argv in
a fake home and checks it answers as the script form does, that the bytecode
lands in DIR only and that nothing is written in the plugin folder.

Run: python3 -B -m unittest discover -s tests/py -p 'test_bootstrap.py'
"""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakehome import FakeHome, REPO, SCRIPT  # noqa: E402
from test_contract import DEFS, SCHEMA, validate  # noqa: E402


def bootstrap():
    text = (REPO / "components" / "logic.js").read_text(encoding="utf-8")
    m = re.search(r'\nvar IMPORT_BOOTSTRAP = ("(?:[^"\\]|\\.)*");\n', text)
    return json.loads(m.group(1))


class CachedStartTest(unittest.TestCase):
    def run_cached(self, fh, cache, args):
        argv = [sys.executable, "-I", "-X", "pycache_prefix=" + str(cache), "-c", bootstrap(), str(SCRIPT)]
        return subprocess.run(argv + list(args), env=fh.env(), cwd=str(fh.home),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=60)

    def test_status_as_the_script_gives_it(self):
        before = set(REPO.iterdir())
        with FakeHome() as fh, tempfile.TemporaryDirectory() as cache:
            cached = self.run_cached(fh, cache, ["status", "--json"])
            self.assertEqual(cached.returncode, 0, cached.stderr)
            doc = json.loads(cached.stdout)
            self.assertEqual(validate(doc, SCHEMA["status"], DEFS), [])
            plain = fh.run_script(["status", "--json"])
            self.assertEqual(plain.returncode, 0, plain.stderr)
            self.assertEqual(doc, json.loads(plain.stdout))
            pyc = [p.name for p in Path(cache).rglob("*.pyc")]
            self.assertTrue(any(n.startswith("browserglass.") for n in pyc), pyc)
            # A second run reads that bytecode and answers the same
            again = self.run_cached(fh, cache, ["status", "--json"])
            self.assertEqual(json.loads(again.stdout), doc)
        self.assertFalse((REPO / "__pycache__").exists())
        self.assertEqual(set(REPO.iterdir()), before)

    def test_unknown_command(self):
        with FakeHome() as fh, tempfile.TemporaryDirectory() as cache:
            proc = self.run_cached(fh, cache, ["no-such-command"])
            self.assertEqual(proc.returncode, 2)
            self.assertIn("error", json.loads(proc.stdout.strip().splitlines()[-1]))

    def test_a_file_beside_the_script_shadows_nothing(self):
        with FakeHome() as fh, tempfile.TemporaryDirectory() as cache, \
                tempfile.TemporaryDirectory() as plugin:
            script = Path(plugin) / "browserglass.py"
            script.write_bytes(SCRIPT.read_bytes())
            (Path(plugin) / "json.py").write_text("raise SystemExit('shadowed')\n", encoding="utf-8")
            argv = [sys.executable, "-I", "-X", "pycache_prefix=" + cache, "-c", bootstrap(), str(script),
                    "status", "--json"]
            proc = subprocess.run(argv, env=fh.env(), cwd=str(fh.home), stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, universal_newlines=True, timeout=60)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertNotIn("shadowed", proc.stderr)
            self.assertEqual(sorted(p.name for p in Path(plugin).iterdir()), ["browserglass.py", "json.py"])


if __name__ == "__main__":
    unittest.main()
