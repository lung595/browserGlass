#!/usr/bin/env python3
"""Joins the parts of src/ into the two files the plugin ships.

usage: python3 tools/build.py [--check]

  src/browserglass/*.py  ->  browserglass.py
  src/content/*.js       ->  extension/content.js

Both files have to be one file: browserglass.py also runs from its text alone
(the uninstall on stdin), and a page gets one content script. Their source is
cut at its sections. The parts are joined in name order, as they are, so they
share one namespace, and a name is defined once in a folder. The built files
are committed: the plugin is installed with git clone, nothing is built there.

Edit the parts, then run this. A built file that is neither the committed one
nor the last one built here (src/.built.tmp, not committed) was edited by
hand: it is not overwritten. --check writes nothing: exit 1 when a built file
is not what src/ gives (tests/py/test_build.py).
"""
import hashlib
import os
import re
import subprocess
import sys

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILT = (("src/browserglass", "browserglass.py"), ("src/content", "extension/content.js"))
PART = re.compile(r"\d\d-[a-z0-9-]+\.(py|js)")
STAMP = "src/.built.tmp"


def parts(folder):
    """The paths of a folder's parts, in order. ValueError for a file that is
    not named as one: it would be left out."""
    names = sorted(n for n in os.listdir(folder) if not n.startswith(".") and n != "__pycache__")
    for name in names:
        if not PART.fullmatch(name):
            raise ValueError("%s: not a part (NN-name.py or NN-name.js)" % os.path.join(folder, name))
    return [os.path.join(folder, name) for name in names]


def joined(folder):
    """The bytes of a built file. ValueError for a part cut inside a line."""
    texts = []
    for path in parts(folder):
        with open(path, "rb") as f:
            texts.append(f.read())
        if not texts[-1].endswith(b"\n"):
            raise ValueError("%s: no newline at the end" % path)
    return b"".join(texts)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def last_built(repo):
    """The digests of the files built here last."""
    try:
        with open(os.path.join(repo, STAMP), encoding="ascii") as f:
            return f.read().split()
    except (OSError, ValueError):
        return []


def committed(repo, target):
    """The bytes of `target` in the last commit, None when there is none."""
    try:
        done = subprocess.run(["git", "-C", repo, "show", "HEAD:./" + target],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None
    return done.stdout if done.returncode == 0 else None


def main(argv, repo=REPO_DIR):
    if argv not in ([], ["--check"]):
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    status = 0
    built = []
    for source, target in BUILT:
        folder, path = os.path.join(repo, source), os.path.join(repo, target)
        try:
            text = joined(folder)
            with open(path, "rb") as f:
                old = f.read()
        except (OSError, ValueError) as e:
            print("build: %s" % e, file=sys.stderr)
            status = 1
            continue
        if old == text:
            built.append(digest(text))
        elif argv:
            print("build: %s is not what %s/ gives: run python3 tools/build.py, after moving any change "
                  "made in %s itself to its part" % (target, source, target), file=sys.stderr)
            status = 1
        elif digest(old) not in last_built(repo) and old != committed(repo, target):
            print("build: %s was edited by hand, not overwritten: move the change to its part in %s/, "
                  "then git checkout -- %s and build" % (target, source, target), file=sys.stderr)
            status = 1
        else:
            with open(path, "wb") as f:
                f.write(text)
            built.append(digest(text))
            print("built %s" % target)
    if not argv:
        with open(os.path.join(repo, STAMP), "w", encoding="ascii") as f:
            f.write("\n".join(built) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
