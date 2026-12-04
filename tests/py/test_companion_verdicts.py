"""The per-site darkening verdicts are forgotten when Dark pages goes off.

applyList (extension/background.js) runs in node with the browser APIs
stubbed; the test reads whether forgetVerdicts ran.
"""
import json
import os
import re
import shutil
import subprocess
import unittest

BG = os.path.join(os.path.dirname(__file__), "..", "..", "extension", "background.js")


def forgets(before, after):
    """Whether a list moving darken from `before` to `after` forgets the verdicts."""
    with open(BG, encoding="utf-8") as f:
        src = f.read()
    fn = re.search(r"^async function applyList\(.*?^\}", src, re.S | re.M).group(0)
    js = """
let excluded = [], themes = {rev: 1}, lite = false, stored = true, saved = true;
let themeKey = null, themeRegistered = true, port = null, forgot = false;
let darken = %s;
const TAB_WAIT_MS = 0;
const browser = {storage: {local: {set: async () => {}}}, tabs: {query: async () => []}};
async function replaceRegistration() {}
async function replaceThemeRegistration() {}
async function replaceDarkReader() {}
function send() {}
function forgetVerdicts() { forgot = true; }
%s
applyList([], %s, {rev: 1}, false, null, null)
  .then(() => process.stdout.write(JSON.stringify(forgot)));
""" % (json.dumps(before), fn, json.dumps(after))
    return json.loads(subprocess.run(["node", "-e", js], stdout=subprocess.PIPE, check=True).stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ForgetVerdicts(unittest.TestCase):
    def test_switched_off_forgets(self):
        self.assertTrue(forgets(True, False))

    def test_kept_on_or_switched_on_keeps(self):
        self.assertFalse(forgets(True, True))
        self.assertFalse(forgets(False, True))
        self.assertFalse(forgets(False, False))


if __name__ == "__main__":
    unittest.main()
