"""The README's one-line install, run with stand-ins for git, dms and sleep.

It clones into the plugins folder and turns the plugin on, saying so, or
says to turn it on in Settings when DMS never accepts it.

Run: python3 -B -m unittest discover -s tests/py -p 'test_readme_install.py'
"""

import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakehome import REPO  # noqa: E402

TOOLS = {
    # the clone: a folder holding a manifest
    "git": '#!/bin/sh\nfor a; do last=$a; done\nmkdir -p "$last" && echo "{}" > "$last/plugin.json"\n',
    # DMS's answer comes from $DMS_ANSWER; each call is logged
    "dms": '#!/bin/sh\necho "$*" >> "$HOME/dms.log"\necho "$DMS_ANSWER"\n',
    "sleep": "#!/bin/sh\nexit 0\n",
}


def install_line():
    text = (REPO / "README.md").read_text(encoding="utf-8")
    return re.search(r"```sh\n(d=\"\$\{XDG_CONFIG_HOME[^\n]*)\n```", text).group(1)


class ReadmeInstallTest(unittest.TestCase):
    def run_line(self, answer):
        home = Path(tempfile.mkdtemp(prefix="bg-readme-"))
        self.addCleanup(subprocess.run, ["rm", "-rf", str(home)])
        bin_dir = home / "bin"
        bin_dir.mkdir()
        for name, body in TOOLS.items():
            (bin_dir / name).write_text(body)
            (bin_dir / name).chmod(stat.S_IRWXU)
        env = {"HOME": str(home), "PATH": str(bin_dir) + os.pathsep + "/usr/bin:/bin", "DMS_ANSWER": answer}
        out = subprocess.run(["sh", "-c", install_line()], env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True, timeout=60)
        return home, out

    def test_enabled(self):
        home, out = self.run_line("SUCCESS")
        self.assertEqual(out.stdout, "Browser Glass enabled\n")
        self.assertTrue((home / ".config/dms/plugins/browserGlass/plugin.json").is_file())
        self.assertEqual((home / "dms.log").read_text(), "ipc call plugins enable browserGlass\n")
        self.assertEqual([p.name for p in (home / ".config/dms/plugins").iterdir()], ["browserGlass"])

    def test_never_enabled_says_so(self):
        home, out = self.run_line("PLUGIN_NOT_FOUND")
        self.assertEqual(out.stdout, "Browser Glass installed but not enabled: turn it on in Settings → Plugins\n")
        self.assertEqual(len((home / "dms.log").read_text().splitlines()), 20)

    def test_already_there_does_nothing(self):
        home = Path(tempfile.mkdtemp(prefix="bg-readme-"))
        self.addCleanup(subprocess.run, ["rm", "-rf", str(home)])
        (home / ".config/dms/plugins/browserGlass").mkdir(parents=True)
        out = subprocess.run(["sh", "-c", install_line()], env={"HOME": str(home), "PATH": "/usr/bin:/bin"},
                             stdout=subprocess.PIPE, universal_newlines=True, timeout=60)
        self.assertEqual(out.stdout, "")


if __name__ == "__main__":
    unittest.main()
