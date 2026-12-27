"""M1 `read` — intent recovery.

Reads what a project *states* about itself. It never infers intent from code,
and it never reports a verdict (R1). What it looked for and did not find is an
output of equal standing to what it found (R2, R3).

Read-only: no subprocess, no writes (R8). `git log` is deliberately not read by
shelling out; commit messages come from `.git` only if a plain-file source
exists, otherwise they are reported as unchecked.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field, asdict

from .inside import (Refused, list_inside, open_inside, present, reason_for,
                     resolve)
from .show import show

# Sources of *stated* intent, in the order a reader would consult them.
SOURCES = [
    ("plan", ["docs/plan.md", "docs/plan.html", "PLAN.md", "docs/PLAN.md"]),
    ("todo", ["TODO.md"]),
    ("contract", ["AGENTS.md", "CLAUDE.md"]),
    ("decisions", ["DECISIONS.md", "PREDICTIONS.md"]),
    ("handoff", ["NEXT-SESSION.md"]),
    ("readme", ["README.md"]),
]

GOLD_DIRS = ["tests/gold", "tests/fasit"]

# No size limit (E16); kept equal to grill.LARGE_DOC_BYTES, where the size is said.
LARGE_BYTES = 200_000


@dataclass
class ReadResult:
    project: str
    intent: list = field(default_factory=list)      # (source, path, excerpt)
    not_found: list = field(default_factory=list)   # sources with no file
    unchecked: list = field(default_factory=list)   # (path, reason)
    notes: list = field(default_factory=list)       # (path, note): read, but said (E17)
    scope: str = "none"                             # none | reduced | stated

    def as_dict(self) -> dict:
        return asdict(self)


def _excerpt(text: str, limit: int = 400) -> str:
    lines = [ln.rstrip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln.strip() and not ln.strip().startswith("<!--")]
    out = " ".join(lines[:12])
    return out[:limit]


def _read_file(root: str, rel: str, res: ReadResult) -> str | None:
    path = os.path.join(root, rel)
    try:
        with open_inside(root, rel) as fh:
            size = os.fstat(fh.fileno()).st_size
            if size > LARGE_BYTES:
                res.notes.append((path, f"{size} bytes, read in full"))
            return fh.read()
    except UnicodeDecodeError:
        res.unchecked.append((rel, "not valid UTF-8, could not parse"))
    except OSError as exc:
        res.unchecked.append((rel, reason_for(exc, f"unreadable: {exc.__class__.__name__}")))
    return None


def _has_git(root: str) -> bool:
    """A .git that leads outside counts: there may be history, and it is not read."""
    try:
        return os.path.isdir(resolve(root, ".git"))
    except Refused:
        return True


def read(root: str) -> ReadResult:
    res = ReadResult(project=os.path.abspath(root))

    if not os.path.isdir(root):
        res.unchecked.append((root, "not a directory"))
        return res

    for source, candidates in SOURCES:
        hit = False
        for rel in candidates:
            if present(root, rel):
                hit = True
                text = _read_file(root, rel, res)
                if text is not None:
                    res.intent.append((source, rel, _excerpt(text)))
        if not hit:
            res.not_found.append(source)

    # Answer keys: their presence is intent, their content is not summarised.
    keys = []
    for rel in GOLD_DIRS:
        try:
            keys += [os.path.join(rel, f) for f in list_inside(root, rel) or []
                     if f.lower().endswith(".md")]
        except OSError as exc:
            res.unchecked.append(
                (rel, reason_for(exc, f"unreadable: {exc.__class__.__name__}")))
    if keys:
        res.intent.append(("answer-keys", ", ".join(keys),
                           f"{len(keys)} answer key(s) present"))
    else:
        res.not_found.append("answer-keys")

    # Commit messages are stated intent, but reading them needs execution (R8).
    if _has_git(root):
        res.unchecked.append((".git", "commit messages not read: M1 executes nothing (R8)"))
    else:
        res.not_found.append("commit-messages")

    if not res.intent:
        res.scope = "none"
    elif len(res.not_found) > len(res.intent):
        res.scope = "reduced"
    else:
        res.scope = "stated"
    return res


def render(res: ReadResult) -> str:
    lines = [f"POLYMATHIC AGENT — {res.project}", "mode        : read (M1)"]
    if res.scope == "none":
        lines.append("intent      : I could not determine intent")
    else:
        for source, path, excerpt in res.intent:
            lines.append(f"intent      : [{source}] {path} :: {excerpt[:160]}")
    lines.append("scope       : " + res.scope)
    lines.append("not found   : " + (", ".join(res.not_found) or "-"))
    if res.unchecked:
        for path, reason in res.unchecked:
            lines.append(f"unchecked   : {path} — {reason}")
    else:
        lines.append("unchecked   : 0 item(s)")
    for path, note in res.notes:
        lines.append(f"note        : {path} — {note}")
    lines.append("note        : M1 reports stated intent only. It rules on nothing.")
    return show(lines)


def main(argv: list[str]) -> int:
    root = argv[1] if len(argv) > 1 else "."
    as_json = "--json" in argv
    res = read(root)
    print(json.dumps(res.as_dict(), indent=2) if as_json else render(res))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
