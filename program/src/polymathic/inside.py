"""The one way a mode opens a file of the project it inspects.

A project is untrusted input: a document may be a symlink to a file elsewhere,
a table may name an absolute path, and a FIFO blocks whoever opens it. Only
regular files whose resolved path is inside the resolved root are opened.
Everything else raises `Refused`, and the caller lists it under `unchecked`.

A hard link to an outside file has no outside path to see, so it is read.
"""

from __future__ import annotations

import errno
import os
import stat
from collections.abc import Iterator

PREFIX = "refused: "
OUTSIDE = PREFIX + "resolves outside the project root, not opened"
NO_FILE = PREFIX + "no file there, or a link that leads to none"
NOT_DIR = PREFIX + "uses a file as if it were a directory"
MAX_LINKS = 40      # as Linux; one more is taken for a loop


class Refused(OSError):
    """Present, and deliberately not opened. `str()` is the reason."""


class NoSuchPath(Refused):
    """The operating system would not find this path either."""


def _split(path: str) -> tuple[str, list[str]]:
    """The anchor ("" if relative) and every component as spelled. An empty one,
    from a doubled or trailing separator, is kept: it asks for a directory."""
    drive, sep, tail = os.path.splitroot(path)
    return (drive + os.sep if drive or sep else ""), tail.split(os.sep)


def _root_parts(path: str) -> list[str]:
    anchor, names = _split(path)
    return [anchor] + [n for n in names if n]


def resolve(root: str, rel: str) -> str:
    """The real path of `rel`, or Refused when it leaves the project.

    Walks as the operating system does, one component at a time: whatever is
    followed by anything, if only a separator or `.`, must exist and be a
    directory, and `..` after a link is the parent of the link's target. The
    last component may be missing; then the path says where it would be.

    Nothing outside is ever looked at: not opened, and not asked whether it
    exists. The answer is the same whether or not it does. A path is therefore
    refused as soon as it names something outside, even if it would come back,
    and an absolute path is known to lead inside only when it is spelled with
    the root as given or as resolved, not through a third name for it.
    """
    if not rel:
        raise NoSuchPath(NO_FILE)
    base = _root_parts(os.path.realpath(root))
    given = _root_parts(os.path.abspath(root))
    if os.path.realpath(os.path.join(*given)) != os.path.join(*base):
        given = base            # abspath misreads a root such as "link/.."
    at = list(base)
    kind = "directory"          # what `at` is: directory, file or missing
    links = 0
    anchor, names = _split(rel)
    todo = names[::-1]
    if anchor:
        at = [anchor]
    while todo:
        name = todo.pop()
        if kind != "directory":
            raise NoSuchPath(NOT_DIR if kind == "file" else NO_FILE)
        if name in ("", "."):
            continue
        if name == "..":
            if not _on_the_way(at, base):
                # Coming back from outside, where nothing is known to exist, or
                # from inside `given`, where a link may have another parent.
                raise Refused(OUTSIDE)
            at = at[:-1] or at          # the top is its own parent
            continue
        at.append(name)
        if at[:len(base)] != base or at == base:
            # Above the root, at it, or outside: not looked at.
            if at == given:
                at = list(base)
            continue
        here = os.path.join(*at)
        try:
            mode = os.lstat(here).st_mode
            target = os.readlink(here) if stat.S_ISLNK(mode) else None
        except FileNotFoundError:
            kind = "missing"
            continue
        except (OSError, ValueError) as exc:    # no permission, too long, a null byte
            raise NoSuchPath(f"{PREFIX}cannot be looked up "
                             f"({exc.__class__.__name__})") from exc
        if target is None:
            kind = "directory" if stat.S_ISDIR(mode) else "file"
            continue
        links += 1
        if links > MAX_LINKS:
            raise Refused(NO_FILE)
        at.pop()
        anchor, names = _split(target)
        if anchor:
            at = [anchor]
        todo += names[::-1]
    if at[:len(base)] != base:
        raise Refused(OUTSIDE)
    return os.path.join(*at)


def _on_the_way(at: list[str], root: list[str]) -> bool:
    """Is `at` the root, below it, or one of the directories above it?"""
    n = min(len(at), len(root))
    return at[:n] == root[:n]


def present(root: str, rel: str) -> bool:
    """Is there something here to open or to refuse? A link counts, wherever it
    leads, and so does a path through a directory that leads outside."""
    head, name = os.path.split(rel)
    if name in ("", ".", ".."):
        head, name = rel, ""
    try:
        parent = resolve(root, head or ".")
    except NoSuchPath:
        return False
    except Refused:
        return True
    return os.path.lexists(os.path.join(parent, name) if name else parent)


def exists_inside(root: str, rel: str) -> bool:
    """Is there a file or directory here, inside the project?"""
    try:
        return os.path.exists(resolve(root, rel))
    except Refused:
        return False


def open_inside(root: str, rel: str, encoding: str | None = "utf-8"):
    """Open for reading; `encoding=None` gives bytes.

    The type is checked before opening, since opening a device can have effects,
    and again on the open descriptor, since the path may have been replaced.
    O_NONBLOCK keeps a FIFO swapped in between from hanging the run.
    """
    real = resolve(root, rel)
    not_regular = PREFIX + "not a regular file, not opened"
    try:
        mode = os.stat(real).st_mode
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.ELOOP):
            raise Refused(NO_FILE) from exc
        raise
    if not stat.S_ISREG(mode):
        raise Refused(not_regular)
    fd = os.open(real, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0)
                 | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0))
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise Refused(not_regular)
        return os.fdopen(fd, "rb") if encoding is None else os.fdopen(fd, encoding=encoding)
    except BaseException:
        os.close(fd)
        raise


def list_inside(root: str, rel: str) -> list[str] | None:
    """Sorted names in a directory of the project; None if it is not one."""
    real = resolve(root, rel)
    return sorted(os.listdir(real)) if os.path.isdir(real) else None


def walk_inside(root: str) -> Iterator[tuple[str, list[str], list[str]]]:
    """os.walk, except that it never asks what an outside link points to.

    os.walk sorts such a link under files or directories by looking at its
    target. Here it is always a file name, and is refused when opened. A link
    to a directory inside the project is left out, since the walk reaches that
    directory by its own name.
    """
    todo = [root]
    while todo:
        dirpath = todo.pop()
        try:
            with os.scandir(dirpath) as found:
                entries = list(found)
        except OSError:
            continue
        dirs, files = [], []
        for e in entries:
            if e.is_dir(follow_symlinks=False):
                dirs.append(e.name)
            elif not (e.is_symlink() and _is_dir_inside(root, e.path)):
                files.append(e.name)
        yield dirpath, dirs, files
        todo += [os.path.join(dirpath, d) for d in reversed(dirs)]


def _is_dir_inside(root: str, path: str) -> bool:
    try:
        return os.path.isdir(resolve(root, os.path.relpath(path, root)))
    except Refused:
        return False


def reason_for(exc: Exception, otherwise: str) -> str:
    """The reason for `unchecked`: the refusal itself, or the caller's words."""
    return str(exc) if isinstance(exc, Refused) else otherwise


def carry_refusals(source: list, target: list) -> None:
    """Copy refusals from a mode this one called, so they are not lost."""
    for where, reason in source:
        if reason.startswith(PREFIX) and (where, reason) not in target:
            target.append((where, reason))
