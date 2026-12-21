"""privacy.resistFingerprinting: pages always get the light colour scheme.

LibreWolf turns it on by default (librewolf.cfg defaultPref), so on a fresh
LibreWolf the darkening colours (under prefers-color-scheme: dark) never
apply and a light page sits on the dark glass. Status and sync warn
("resist_fingerprinting") for each profile that runs with it on, while the
glass is active with pages transparent. The pref is set to false only in the
profiles listed in rfpOffProfiles (the checklist's Fix, FixTest).

Run: python3 -B -m unittest discover -s tests/py -v
"""

import json
import os
import unittest

import test_contract
from fakehome import FakeHome, LockHolder, kill_strays, load_script, prefs_js, wait_until

bg = load_script()
parse = bg.parse_prefs
SCHEMA = test_contract.SCHEMA
DEFS = test_contract.DEFS

LW = ".config/librewolf/librewolf"
LW_LEGACY = ".librewolf"
FF = ".mozilla/firefox"
FOLDER = "a1b2c3d4.default-release"
RFP = "privacy.resistFingerprinting"
FAST = {"BG_LOCK_TIMEOUT": "0.3", "BG_POLL_INTERVAL": "0.05"}


def settings(**over):
    doc = dict(test_contract.load_json("settings-default.json"))
    doc.update({"opacityOverride": True, "opacity": 0.5}, **over)
    return doc


class RfpCase(unittest.TestCase):

    maxDiff = None

    def setUp(self):
        self.fh = FakeHome()
        self.addCleanup(self.fh.cleanup)

    def profile(self, root=LW, prefs=None, files=None):
        self.fh.make_profile(root, FOLDER, prefs=prefs or {"browser.startup.page": 3}, files=files)
        self.fh.write_profiles_ini(root, [{"name": "default-release", "path": FOLDER, "default": True}])
        return str(self.fh.resolve(root + "/" + FOLDER))


class DetectionTest(RfpCase):

    def test_librewolf_default_is_on(self):
        self.assertTrue(bg.resist_fingerprinting(self.profile(), "librewolf"))

    def test_firefox_default_is_off(self):
        self.assertFalse(bg.resist_fingerprinting(self.profile(FF), "firefox"))

    def test_user_pref(self):
        cases = [
            ("librewolf", LW, {RFP: False}, None, False),
            ("firefox", FF, {RFP: True}, None, True),
            # user.js is applied last, at startup
            ("librewolf", LW, {RFP: True}, 'user_pref("%s", false);\n' % RFP, False),
            ("firefox", FF, {RFP: False}, 'user_pref("%s", true);\n' % RFP, True),
        ]
        for family, root, prefs, userjs, expected in cases:
            with self.subTest(family=family, prefs=prefs, userjs=userjs):
                self.setUp()
                path = self.profile(root, prefs, {"user.js": userjs} if userjs else None)
                self.assertIs(bg.resist_fingerprinting(path, family), expected)

    def test_librewolf_overrides(self):
        cases = [
            # beside the profiles folder (XDG) or in it (legacy, Flatpak)
            (LW, ".config/librewolf/librewolf.overrides.cfg", 'defaultPref("%s", false);', None, False),
            (LW_LEGACY, ".librewolf/librewolf.overrides.cfg", "pref('%s', false);", None, False),
            # a user_pref still wins over a default
            (LW, ".config/librewolf/librewolf.overrides.cfg", 'defaultPref("%s", false);', {RFP: True}, True),
            # a lockPref wins over everything
            (LW, ".config/librewolf/librewolf.overrides.cfg", 'lockPref("%s", true);', {RFP: False}, True),
            (LW, ".config/librewolf/librewolf.overrides.cfg", '// defaultPref("other.pref", false);', None, True),
        ]
        for root, cfg, line, prefs, expected in cases:
            with self.subTest(cfg=cfg, line=line, prefs=prefs):
                self.setUp()
                path = self.profile(root, prefs)
                self.fh.write(cfg, (line % RFP if "%s" in line else line) + "\n")
                self.assertIs(bg.resist_fingerprinting(path, "librewolf"), expected)

    def test_librewolf_overrides_commented_out(self):
        cfg = ".config/librewolf/librewolf.overrides.cfg"
        off = 'defaultPref("%s", false);' % RFP
        cases = [
            ("// " + off, True),
            ("/* " + off + "\n" + off + " */", True),
            # a comment after the line, and a URL that is no comment
            (off + " // off for dark pages", False),
            ('pref("a.b", "https://example.com"); ' + off, False),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.setUp()
                path = self.profile()
                self.fh.write(cfg, text + "\n")
                self.assertIs(bg.resist_fingerprinting(path, "librewolf"), expected)

    def test_never_raises(self):
        self.assertTrue(bg.resist_fingerprinting(str(self.fh.resolve(LW + "/gone")), "librewolf"))
        self.assertFalse(bg.resist_fingerprinting(str(self.fh.resolve(FF + "/gone")), "firefox"))


class CommandTest(RfpCase):

    def run_ok(self, args, spec):
        proc = self.fh.run_script(args, extra_env=FAST)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        doc = json.loads(proc.stdout)
        self.assertEqual(test_contract.validate(doc, SCHEMA[spec], DEFS), [], proc.stdout)
        return doc

    def rfp(self, doc):
        return [w for w in doc["warnings"] if w["code"] == "resist_fingerprinting"]

    def home(self, prefs=None):
        path = self.profile(prefs=prefs)
        self.fh.write(".config/niri/config.kdl", "input {\n}\n")
        self.fh.write_dms_colors()
        return bg.profile_id(path)

    def test_status_and_sync_warn(self):
        pid = self.home()
        expected = [bg.rfp_warning("librewolf", pid)]
        out = self.run_ok(["sync", "--settings", json.dumps(settings())], "sync")
        self.assertEqual(self.rfp(out), expected)
        self.assertEqual(self.rfp(self.run_ok(["status", "--json"], "status")), expected)

    def test_no_warning_once_off(self):
        self.home({RFP: False})
        out = self.run_ok(["sync", "--settings", json.dumps(settings())], "sync")
        self.assertEqual(self.rfp(out), [])
        self.assertEqual(self.rfp(self.run_ok(["status", "--json"], "status")), [])

    def test_no_warning_without_transparent_pages(self):
        self.home()
        for over in ({"pagesTransparent": False}, {"glassEnabled": False}):
            with self.subTest(over=over):
                out = self.run_ok(["sync", "--settings", json.dumps(settings(**over))], "sync")
                self.assertEqual(self.rfp(out), [])


class FixTest(RfpCase):
    """The checklist's Fix: rfpOffProfiles lists the profiles where the pref
    is set to false (an owned pref: its original comes back on revert and
    uninstall)."""

    STATE = ".local/state/dms/browserGlass"
    run_ok, rfp, home = CommandTest.run_ok, CommandTest.rfp, CommandTest.home
    LINE = 'user_pref("%s", false);' % RFP

    def setUp(self):
        super().setUp()
        self.addCleanup(kill_strays, self.fh)

    def sync(self, *pids, **over):
        return self.run_ok(["sync", "--settings", json.dumps(settings(rfpOffProfiles=list(pids), **over))],
                           "sync")

    def record(self, pid):
        return json.loads(self.fh.read(self.STATE + "/state.json"))["profiles"][pid]

    def userjs(self):
        return self.fh.read(LW + "/" + FOLDER + "/user.js")

    def prefs(self):
        return self.fh.read(LW + "/" + FOLDER + "/prefs.js")

    def browser_wrote(self, value):
        """The browser copies the user.js line into prefs.js when it runs."""
        self.fh.write(LW + "/" + FOLDER + "/prefs.js", prefs_js({"browser.startup.page": 3, RFP: value}))

    def test_fix_sets_it_false(self):
        pid = self.home()
        out = self.sync(pid)
        self.assertIn(self.LINE, self.userjs())
        self.assertEqual(self.rfp(out), [], "our block turns it off")
        record = self.record(pid)
        self.assertIn(RFP, record["owned_prefs"])
        self.assertEqual(record["prefs_original"][RFP], {"absent": True})
        self.assertEqual(self.rfp(self.run_ok(["status", "--json"], "status")), [])

    def test_revert_puts_the_original_back(self):
        pid = self.home({RFP: True})
        self.sync(pid)
        self.assertEqual(self.record(pid)["prefs_original"][RFP], {"value": "true"})
        self.browser_wrote(False)
        out = self.sync()
        self.assertNotIn(RFP, self.userjs())
        self.assertIn('user_pref("%s", true);' % RFP, self.prefs())
        self.assertNotIn(RFP, self.record(pid)["owned_prefs"])
        self.assertEqual(len(self.rfp(out)), 1, "on again: the warning is back")

    def test_unlisted_or_firefox_untouched(self):
        # Not listed: the user's choice stays. Listed Firefox without RFP: nothing to fix.
        self.home()
        out = self.sync("0123456789ab")
        self.assertNotIn(RFP, self.userjs())
        self.assertEqual(len(self.rfp(out)), 1)
        self.setUp()
        path = self.profile(FF)
        self.fh.write(".config/niri/config.kdl", "input {\n}\n")
        self.fh.write_dms_colors()
        self.sync(bg.profile_id(path))
        self.assertNotIn(RFP, self.fh.read(FF + "/" + FOLDER + "/user.js"))

    def test_sticky_after_a_browser_run(self):
        # prefs.js then holds our false: the profile stays owned, no flip.
        pid = self.home()
        self.sync(pid)
        self.browser_wrote(False)
        self.sync(pid)
        self.assertIn(self.LINE, self.userjs())
        self.assertIn(RFP, self.record(pid)["owned_prefs"])
        self.assertEqual(self.record(pid)["prefs_original"][RFP], {"absent": True})

    def test_revert_while_running_guards(self):
        pid = self.home()
        self.sync(pid)
        self.browser_wrote(False)
        holder = LockHolder(self.fh, LW + "/" + FOLDER + "/.parentlock")
        self.addCleanup(holder.stop)
        self.sync()
        self.assertIn('user_pref("%s", true);' % RFP, self.userjs(), "guard: the default until it closes")
        self.assertEqual(self.record(pid)["restore_prefs"], [RFP])
        self.assertIn('user_pref("%s", false);' % RFP, self.prefs(), "prefs.js left while running")
        holder.release()
        holder.stop()
        self.sync()
        self.assertNotIn(RFP, self.userjs())
        self.assertNotIn(RFP, self.prefs(), "absent original: the line goes")
        self.assertEqual(self.record(pid)["restore_prefs"], [])

    def test_locked_on_keeps_the_users_false(self):
        # A lockPref wins: the Fix cannot help and the warning stays. The
        # user's own prefs.js false, equal to ours, is the original.
        pid = self.home({RFP: False})
        self.fh.write(".config/librewolf/" + bg.LIBREWOLF_OVERRIDES, 'lockPref("%s", true);\n' % RFP)
        self.sync()
        out = self.sync(pid)
        self.assertIn(self.LINE, self.userjs())
        self.assertEqual(len(self.rfp(out)), 1)
        self.assertEqual(self.record(pid)["prefs_original"][RFP], {"value": "false"})
        self.sync()
        self.assertIn('user_pref("%s", false);' % RFP, self.prefs(), "the user's line stays")

    def test_uninstall_restores(self):
        for prefs, expected in (({}, None), ({RFP: True}, "true")):
            with self.subTest(prefs=prefs):
                self.setUp()
                pid = self.home(dict(prefs, **{"browser.startup.page": 3}))
                self.sync(pid)
                self.browser_wrote(False)
                self.run_ok(["uninstall"], "uninstall")
                self.assertEqual(parse(self.prefs()).get(RFP), expected)
                self.assertFalse(self.fh.exists(LW + "/" + FOLDER + "/user.js"), "our block went")

    def test_uninstall_while_running_defers(self):
        pid = self.home()
        self.sync(pid)
        self.browser_wrote(False)
        holder = LockHolder(self.fh, LW + "/" + FOLDER + "/.parentlock")
        self.addCleanup(holder.stop)
        out = self.run_ok(["uninstall"], "uninstall")
        self.assertEqual(out["pending"], [pid])
        plan = json.loads(self.fh.read("%s/%s/%s.json" % (self.STATE, bg.PENDING_DIR, pid)))["plan"]
        self.assertIn([RFP, None], plan)
        holder.release()
        self.assertTrue(wait_until(lambda: RFP not in self.prefs()), self.prefs())

    def test_lost_state(self):
        # The backup records RFP on first contact even when it was never
        # ours: uninstall restores it only when our block still sets it.
        pid = self.home()
        self.sync()
        self.browser_wrote(False)  # the user's own about:config change
        os.unlink(str(self.fh.resolve(self.STATE + "/state.json")))
        self.run_ok(["uninstall"], "uninstall")
        self.assertEqual(parse(self.prefs()).get(RFP), "false", "the user's value stays")
        self.setUp()
        pid = self.home()
        self.sync(pid)
        self.browser_wrote(False)
        os.unlink(str(self.fh.resolve(self.STATE + "/state.json")))
        self.run_ok(["uninstall"], "uninstall")
        self.assertNotIn(RFP, self.prefs(), "ours: back to absent")
        # RFP turned on by the user after install, then fixed: the backup
        # follows the original taken at the Fix, not the one at install.
        self.setUp()
        pid = self.home()
        self.sync()
        self.browser_wrote(True)
        self.sync(pid)
        self.browser_wrote(False)
        os.unlink(str(self.fh.resolve(self.STATE + "/state.json")))
        self.run_ok(["uninstall"], "uninstall")
        self.assertEqual(parse(self.prefs()).get(RFP), "true", "the user's true comes back")
        # Nothing recorded at all: the block's value is deleted.
        self.assertEqual(bg.prefs_plan_lost(prefs_js({RFP: False}), {RFP: "false"}), [(RFP, None)])
        self.assertEqual(bg.prefs_plan_lost(prefs_js({RFP: False}), {}), [])


if __name__ == "__main__":
    unittest.main()
