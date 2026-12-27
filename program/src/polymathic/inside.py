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

PREFIX = "refused: "


class Refused(OSError):
    """Present, and deliberately not opened. `str()` is the reason."""


def present(root: str, rel: str) -> bool:
    """Is there anything at this path, including a link that leads nowhere?"""
    return os.path.lexists(os.path.join(root, rel))


def resolve(root: str, rel: str) -> str:
    """The real path of `rel`, or Refused when it leaves the project. The root
    is resolved too, so a root that is itself a symlink works."""
    try:
        base = os.path.realpath(root)
        real = os.path.realpath(os.path.join(root, rel))
    except ValueError as exc:
        raise Refused(PREFIX + "not a valid path") from exc
    if real != base and not real.startswith(base.rstrip(os.sep) + os.sep):
        raise Refused(PREFIX + "resolves outside the project root, not opened")
    return real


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
            raise Refused(PREFIX + "a link that leads to no file") from exc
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


def list_inside(root: str, rel: str) -> list[str]:
    """Sorted names in a directory of the project."""
    return sorted(os.listdir(resolve(root, rel)))


def reason_for(exc: Exception, otherwise: str) -> str:
    """The reason for `unchecked`: the refusal itself, or the caller's words."""
    return str(exc) if isinstance(exc, Refused) else otherwise


def carry_refusals(source: list, target: list) -> None:
    """Copy refusals from a mode this one called, so they are not lost."""
    for where, reason in source:
        if reason.startswith(PREFIX) and (where, reason) not in target:
            target.append((where, reason))
