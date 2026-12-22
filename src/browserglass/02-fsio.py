# ============================================================================
# fsio
# ============================================================================


class _LazyPattern:
    """re.compile(`pattern`), compiled on first use: the CSS scanners take
    ~14 ms to compile, and only a sync that renders needs them."""

    def __init__(self, pattern):
        self._pattern = pattern

    def __getattr__(self, name):  # each method looked up once, then kept
        value = getattr(re.compile(self._pattern), name)
        setattr(self, name, value)
        return value


# Upper bound for the small text inputs we read (profiles.ini, KDL, JSON):
# a runaway file must not make a sync slow or eat memory.
READ_LIMIT = 4 * 1024 * 1024


def read_text(path, limit=READ_LIMIT):
    """Text of the regular file `path`, decoded as UTF-8 with surrogateescape
    (undecodable bytes survive a later write unchanged).

    Follows symlinks, but opens non-blocking and refuses anything that is not
    a regular file (a FIFO must never hang a sync). A file longer than
    `limit` bytes (None = no limit) raises OSError(EFBIG): it is never
    returned truncated, so an edit of what was read can never write back a
    prefix and lose the tail. Raises OSError.
    """
    fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise OSError(errno.EINVAL, "not a regular file", path)
        data = f.read() if limit is None else f.read(limit + 1)
    if limit is not None and len(data) > limit:
        raise OSError(errno.EFBIG, "file larger than %d bytes" % limit, path)
    return data.decode("utf-8", "surrogateescape")


# Temporary files of write_if_changed() are named
# TMP_PREFIX + <target name> + "." + <8 mkstemp characters> + TMP_SUFFIX: the
# prefix is ours alone, so sweep_stale_tmp() never mistakes a user's file
# (".config.kdl.20260101.tmp") for one of ours.
TMP_PREFIX = ".browserglass-"
TMP_SUFFIX = ".tmp"
# Upper bound for the embedded data files (styles.json is ~1 MB today).
DATA_READ_LIMIT = 64 * 1024 * 1024
# prefs.js grows with the user's own prefs and is never truncated: a cap
# that is too low would make sync skip the profile.
PREFS_READ_LIMIT = DATA_READ_LIMIT
# errno values that mean "we may not write here": the file is skipped with a
# "read_only" warning instead of failing the whole sync.
_READ_ONLY_ERRNOS = (errno.EACCES, errno.EPERM, errno.EROFS)
WARN_READ_ONLY = "read_only"


def make_warning(code, message, family=None, profile=None):
    """A warning object of the contract (schema.json defs.warning)."""
    return {"code": code, "message": message, "family": family, "profile": profile}


def _new_file_mode():
    """Mode of a newly created file: 0666 minus the process umask."""
    mask = os.umask(0o022)
    os.umask(mask)
    return 0o666 & ~mask


def _fsync_dir(folder):
    """Best effort: make a rename in `folder` durable."""
    try:
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def write_if_changed(path, text, warnings=None, family=None, profile=None,
                     mode=None, make_dirs=True, follow_links=True):
    """Write `text` to `path` unless it already holds exactly that. Returns
    True when the file was written, False when it was left alone (unchanged,
    or skipped as read-only).

    - The text is encoded as UTF-8 with surrogateescape, the inverse of
      read_text(), so undecodable bytes read earlier are written back as is.
    - A symlink is followed: its final target is written and the link stays.
      With follow_links=False, a symlink at `path` is never followed (nor
      read): it is replaced by a regular file, and its target is untouched.
    - The write is atomic: a temporary file in the target's own folder, then
      os.replace(). The permissions of an existing file are kept (user.js is
      often 600); a new file gets `mode`, default 0666 minus the umask.
    - A target we may not write (no write permission on the file, or on its
      folder, or a read-only filesystem) is skipped: a "read_only" warning
      (with `family` / `profile`) is appended to `warnings` when given.
      Other errors raise OSError.
    - make_dirs creates the missing folders above the target (for a
      dangling symlink, above the file it points to).
    - os.replace() gives the file a new inode: a hard link to the old file
      keeps the old content (as with most editors).
    """
    return write_bytes_if_changed(path, text.encode("utf-8", "surrogateescape"),
                                  warnings, family, profile, mode, make_dirs, follow_links)


def write_bytes_if_changed(path, data, warnings=None, family=None, profile=None,
                           mode=None, make_dirs=True, follow_links=True):
    """write_if_changed() for `data` (bytes), compared byte for byte."""
    target = os.path.realpath(path) if follow_links else os.path.abspath(path)

    def skipped():
        if warnings is not None:
            warnings.append(make_warning(
                WARN_READ_ONLY, "%s is read-only, left unchanged" % os.path.basename(path),
                family, profile))
        return False

    try:
        try:
            st = os.stat(target) if follow_links else os.lstat(target)
        except FileNotFoundError:
            st = None
        if st is not None and stat.S_ISLNK(st.st_mode):
            st = None  # not followed: os.replace() swaps the link itself
        if st is not None:
            if not stat.S_ISREG(st.st_mode):
                raise OSError(errno.EINVAL, "not a regular file", path)
            if st.st_size == len(data):
                flags = os.O_RDONLY | os.O_CLOEXEC | (0 if follow_links else os.O_NOFOLLOW)
                with os.fdopen(os.open(target, flags), "rb") as f:
                    if f.read(len(data) + 1) == data:
                        return False
            if not os.access(target, os.W_OK):
                return skipped()
            new_mode = stat.S_IMODE(st.st_mode)
        else:
            new_mode = _new_file_mode() if mode is None else mode
        folder = os.path.dirname(target)
        if make_dirs:
            os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=TMP_PREFIX + os.path.basename(target) + ".",
                                   suffix=TMP_SUFFIX, dir=folder)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
                f.flush()
                os.fchmod(f.fileno(), new_mode)
                os.fsync(f.fileno())
            os.replace(tmp, target)
            _fsync_dir(folder)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
    except OSError as exc:
        if exc.errno in _READ_ONLY_ERRNOS:
            return skipped()
        raise
    return True


def _remove_file(path):
    """Delete a file we own; True when it was there."""
    try:
        os.unlink(path)
        return True
    except (FileNotFoundError, ValueError):
        return False


def _oserror_text(exc):
    return exc.strerror or str(exc) or exc.__class__.__name__


