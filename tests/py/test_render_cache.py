"""The content render cache (state folder render/, _render_content_cached):
a sync that changes nothing reuses the last render, byte for byte and with
the same site style warnings; any change of an input renders again; a sync
without --plugin-dir (tests, dev runs) never uses it.

Run: python3 -B -m unittest discover -s tests/py -v
"""

import contextlib
import io
import json
import os
import shutil
import stat
import unittest
from unittest import mock

import test_contract
from fakehome import FIXTURES, REPO, FakeHome, kill_strays, load_script

bg = load_script()

ROOT = ".mozilla/firefox"
PROFILE = ROOT + "/a1b2c3d4.default-release"
CONTENT = PROFILE + "/chrome/dms-glass-content.css"
RENDER = ".local/state/dms/browserGlass/" + bg.RENDER_DIR
FAST = {"BG_LOCK_TIMEOUT": "0.3", "BG_POLL_INTERVAL": "0.05"}


class RenderCacheTest(unittest.TestCase):

    def setUp(self):
        self.fh = FakeHome()
        self.addCleanup(self.fh.cleanup)
        self.addCleanup(kill_strays, self.fh)
        root, folder = PROFILE.rsplit("/", 1)
        self.fh.make_profile(root, folder, prefs={"browser.startup.page": 3})
        self.fh.write_profiles_ini(root, [{"name": "default-release", "path": folder, "default": True}])
        self.fh.write(".config/niri/config.kdl", 'input {\n}\n\ninclude "dms/windowrules.kdl"\n')
        self.fh.write(".config/niri/dms/windowrules.kdl", "window-rule {\n    opacity 0.9\n}\n")
        # the fixture data holds invalid site styles: a site style warning
        self.data = str(self.fh.resolve("data"))
        shutil.copytree(str(FIXTURES / "sites"), self.data)
        os.mkdir(os.path.join(self.data, "sites"))
        self.own = os.path.join(self.data, "sites", "a.test.css")
        with open(self.own, "w", encoding="utf-8") as f:
            f.write("body { color: red; }\n")

    def sync(self, plugin_dir=True, **over):
        doc = dict(test_contract.load_json("settings-default.json"), **over)
        argv = ["sync", "--settings", json.dumps(doc), "--data", self.data]
        if plugin_dir:
            argv += ["--plugin-dir", str(REPO)]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(bg.main(argv, env=self.fh.env(FAST)), bg.EXIT_OK, out.getvalue())
        doc = json.loads(out.getvalue())
        site = [w for w in doc["warnings"] if w["code"] == bg.WARN_SITE_STYLE]
        return self.fh.read(CONTENT), site

    def renders(self):
        folder = self.fh.resolve(RENDER)
        return sorted(os.listdir(str(folder))) if folder.is_dir() else []

    def test_hit_is_identical(self):
        content, warnings = self.sync()
        self.assertTrue(warnings)
        self.assertEqual(len(self.renders()), 1)
        calls = []
        real = bg.sites_build_css

        def counted(*args, **kwargs):
            calls.append(1)
            return real(*args, **kwargs)

        os.unlink(str(self.fh.resolve(CONTENT)))  # written again from the cache
        with mock.patch.object(bg, "sites_build_css", counted):
            self.assertEqual(self.sync(), (content, warnings))
        self.assertEqual(calls, [])
        self.assertEqual(stat.S_IMODE(os.stat(str(self.fh.resolve(RENDER))).st_mode), 0o700)
        for name in self.renders():
            self.assertEqual(stat.S_IMODE(os.stat(str(self.fh.resolve(RENDER + "/" + name))).st_mode),
                             0o600)
        # a changed setting renders again; the restart render of an
        # exclusion list (no exclusion) is the first render, read back
        calls.clear()
        with mock.patch.object(bg, "sites_build_css", counted):
            excluded, _ = self.sync(excluded=["a.test"])
        self.assertNotEqual(excluded, content)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(self.renders()), 2)

    def test_new_opacity_reuses_the_site_blocks(self):
        # same text and warnings as a render without the cache
        self.sync(opacityOverride=True, opacity=0.5)
        with mock.patch.object(bg, "sites_build_css", side_effect=AssertionError("built again")):
            reused = self.sync(opacityOverride=True, opacity=0.6)
        self.assertEqual(reused, self.sync(plugin_dir=False, opacityOverride=True, opacity=0.6))
        self.assertTrue(reused[1])
        # other site blocks are never taken for them
        changed = self.sync(opacityOverride=True, opacity=0.6, disabledStyles=["a.test.css"])
        self.assertEqual(changed, self.sync(plugin_dir=False, opacityOverride=True, opacity=0.6,
                                            disabledStyles=["a.test.css"]))

    def test_unreadable_data_is_not_kept(self):
        with open(os.path.join(self.data, "styles.json"), "w", encoding="utf-8") as f:
            f.write("{")
        self.sync()
        self.assertEqual(self.renders(), [])

    def test_data_change_misses(self):
        content, _ = self.sync()
        with open(self.own, "w", encoding="utf-8") as f:
            f.write("body { color: blue; }\n")
        changed, _ = self.sync()
        self.assertNotEqual(changed, content)
        self.assertIn("color: blue", changed)

    def test_broken_entry_is_a_miss(self):
        content, warnings = self.sync()
        for name in self.renders():
            self.fh.write(RENDER + "/" + name, '{"content": 1}')
        self.assertEqual(self.sync(), (content, warnings))

    def test_pruned(self):
        for number in range(bg.RENDER_KEEP + 2):
            self.sync(excluded=["n%d.test" % number])
        self.assertLessEqual(len(self.renders()), bg.RENDER_KEEP)

    def test_pruned_least_recently_used(self):
        # the bare render, read back by every exclusion edit for the restart
        # hash, outlives RENDER_KEEP edits: pruning drops the least used
        self.sync()
        calls = []
        real = bg.sites_build_css

        def counted(*args, **kwargs):
            calls.append(1)
            return real(*args, **kwargs)

        with mock.patch.object(bg, "sites_build_css", counted):
            for number in range(bg.RENDER_KEEP + 2):
                self.sync(excluded=["n%d.test" % number])
        self.assertEqual(len(calls), bg.RENDER_KEEP + 2)  # each edit's own render only

    def test_no_plugin_dir_no_cache(self):
        self.sync(plugin_dir=False)
        self.assertEqual(self.renders(), [])

    def test_no_script_no_cache(self):
        # a plugin folder without the script: its code is not known
        empty = self.fh.resolve("empty-plugin")
        empty.mkdir()
        self.assertIsNone(bg._render_cache_base(str(empty), self.data))
        self.assertIsNotNone(bg._render_cache_base(str(REPO), self.data))

    def test_uninstall_removes_it(self):
        self.sync()
        self.assertTrue(self.renders())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            bg.main(["uninstall"], env=self.fh.env(FAST))
        self.assertFalse(self.fh.resolve(RENDER).exists())


if __name__ == "__main__":
    unittest.main()
