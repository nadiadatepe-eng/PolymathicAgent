"""M5 `attack` — the only mode that executes, and only when applied.

Two questions, and they are different:

  audit  — does each needle still apply to the source it names? A needle whose
           anchor text has changed is never planted, and an unplanted needle is
           reported as SKIP and read as "fine". Reads files; runs nothing.

  apply  — plant a needle, run the suite, confirm it goes red, restore. This is
           the one place with real ground truth, which is why it is last: a
           mechanism with ground truth is tempting to over-trust, and it covers
           only the narrow band where truth is checkable.

`audit` is read-only. `apply` requires `--apply`, works in a **copy** of the
tree rather than the original, and verifies restoration by sha256 over every
file. There is no partial credit on restoration (E8).

Nothing here ranks or rules. A rotted needle is reported as a question about the
harness, not as a verdict on the project.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field, asdict

from .inside import Refused, open_inside, present, resolve, reason_for

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist",
             "build", ".mypy_cache", ".pytest_cache"}


@dataclass
class Needle:
    harness: str
    name: str
    target: str
    anchor: str
    applies: bool
    occurrences: int
    reason: str


@dataclass
class AttackResult:
    project: str
    harnesses: int = 0
    needles: list = field(default_factory=list)
    unchecked: list = field(default_factory=list)
    executed: bool = False
    restore_verified: str = "not attempted"

    def as_dict(self) -> dict:
        return asdict(self)


def tree_hash(root: str) -> dict:
    """sha256 per file. The referent for 'restored', which is not a feeling."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in sorted(filenames):
            p = os.path.join(dirpath, fn)
            try:
                with open_inside(root, os.path.relpath(p, root), encoding=None) as fh:
                    out[os.path.relpath(p, root)] = hashlib.sha256(fh.read()).hexdigest()
            except OSError:
                out[os.path.relpath(p, root)] = "unreadable"
    return out


def _literal(node) -> str | None:
    """Recover a source string from an AST node, including implicit joins."""
    import ast
    try:
        val = ast.literal_eval(node)
    except (ValueError, SyntaxError, TypeError):
        return None
    return val if isinstance(val, str) else None


def _target(root: str, strs: list, refused: list) -> str | None:
    """The first string naming a file in this tree. A path that leaves the tree
    goes to `refused` whether or not it exists there: the tuple is the project's
    text, and it must not steer a read outside."""
    for s in strs:
        if not s:
            continue
        pathish = re.fullmatch(r"[\w./-]+\.\w+", s)
        if not pathish and not present(root, s):
            continue
        try:
            if not os.path.isdir(resolve(root, s)) and present(root, s):
                return s
        except Refused as exc:
            # A bare "/" or ".." is an anchor or a directory, not a file named.
            if pathish or not os.path.isdir(os.path.join(root, s)):
                refused.append((s, str(exc)))
    return None


def find_needles(root: str, res: AttackResult) -> list[Needle]:
    """Parse MUTATIONS-style tables out of a project's harnesses.

    Shape assumed: a module-level list of tuples where one element names a file
    that exists in the tree and another is the anchor text to be replaced. That
    is a guess about someone else's convention, so a harness that does not match
    is reported as `unchecked` rather than silently contributing zero needles —
    a harness we cannot read looks exactly like a harness with no rot.
    """
    import ast
    out: list[Needle] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in sorted(filenames):
            if not fn.endswith(".py"):
                continue
            low = fn.lower()
            if not (low.startswith("mutate") or "needle" in low
                    or "mutant" in low or low.startswith("mut_")):
                # Files that LOOK like a harness by another convention are
                # reported rather than dropped: `mutate*.py` is one project's
                # naming, and a harness we do not recognise is indistinguishable
                # from a project with no harness. Found by our own `ask` running
                # on this file (CP-P6).
                if any(h in low for h in ("harness", "sabotage", "kill")):
                    res.unchecked.append(
                        (os.path.relpath(os.path.join(dirpath, fn), root),
                         "looks like a mutation harness by name but does not "
                         "match the recognised patterns; NOT audited"))
                continue
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, root)
            try:
                with open_inside(root, rel) as fh:
                    tree = ast.parse(fh.read())
            except (SyntaxError, UnicodeDecodeError, OSError) as exc:
                res.unchecked.append(
                    (rel, reason_for(exc, f"could not parse: {exc.__class__.__name__}")))
                continue
            found_here = 0
            unresolved: list[tuple[str, str]] = []
            for node in ast.walk(tree):
                if not isinstance(node, (ast.List, ast.Tuple)):
                    continue
                for elt in node.elts:
                    if not isinstance(elt, ast.Tuple) or len(elt.elts) < 3:
                        continue
                    strs = [_literal(e) for e in elt.elts]
                    if any(s is None for s in strs):
                        continue
                    # A tuple naming a file that does NOT exist is still a
                    # needle: it points at a path this tree does not have, and
                    # dropping it silently is a silent denominator inside the
                    # rot detector. It is reported as unresolved, not skipped.
                    refused: list[tuple[str, str]] = []
                    target = _target(root, strs, refused)
                    for named, reason in refused:
                        res.unchecked.append(
                            (f"{rel} :: {strs[0][:70]}", f"needle names {named!r}; {reason}"))
                    if target is None:
                        if refused:
                            continue
                        pathish = [s for s in strs
                                   if s and re.fullmatch(r"[\w./-]+\.\w+", s)]
                        if pathish:
                            unresolved.append((strs[0][:70], pathish[0]))
                        continue
                    ti = strs.index(target)
                    anchor = strs[ti + 1] if ti + 1 < len(strs) else None
                    if not anchor:
                        continue
                    name = strs[0] if strs[0] != target else "(unnamed)"
                    try:
                        with open_inside(root, target) as fh:
                            body = fh.read()
                    except (UnicodeDecodeError, OSError) as exc:
                        res.unchecked.append(
                            (target, reason_for(exc, "needle target unreadable")))
                        continue
                    n = body.count(anchor)
                    out.append(Needle(
                        harness=rel, name=name[:70], target=target, anchor=anchor[:60],
                        applies=n == 1, occurrences=n,
                        reason=("applies exactly once" if n == 1 else
                                "ROTTED: anchor text not present in the file it names"
                                if n == 0 else
                                f"AMBIGUOUS: anchor appears {n} times, so which one is "
                                f"mutated is not determined")))
                    found_here += 1
            for name, missing in unresolved:
                res.unchecked.append(
                    (f"{rel} :: {name}",
                     f"needle names {missing!r}, which is not in this tree — "
                     f"not audited, and not evidence of anything"))
            if found_here:
                res.harnesses += 1
            else:
                res.unchecked.append(
                    (rel, "looks like a harness but no needle table was recognised; "
                          "its needles are NOT covered by this audit"))
    return out


def audit(root: str) -> AttackResult:
    """Read-only. Executes nothing."""
    res = AttackResult(project=os.path.abspath(root))
    if not os.path.isdir(root):
        res.unchecked.append((root, "not a directory"))
        return res
    res.needles = find_needles(root, res)
    if not res.needles:
        res.unchecked.append(("needles",
                              "no needle table found anywhere; this is silence, "
                              "not a clean result"))
    return res


def apply_one(root: str, needle: Needle, command: list[str],
              timeout: int = 300) -> dict:
    """Plant one needle in a COPY, run `command`, restore, verify by hash.

    The original tree is never edited. Working in a copy makes restoration a
    property of the filesystem rather than of this code being careful, and the
    hash check then measures the copy, so a bug here cannot damage the project.
    """
    before = tree_hash(root)
    with tempfile.TemporaryDirectory() as tmp:
        work = os.path.join(tmp, "tree")
        shutil.copytree(root, work,
                        ignore=shutil.ignore_patterns(*SKIP_DIRS), symlinks=True)
        target = os.path.join(work, needle.target)
        body = open(target, encoding="utf-8").read()
        if body.count(needle.anchor) != 1:
            return {"needle": needle.name, "planted": False,
                    "reason": "anchor no longer applies; nothing was run"}
        open(target, "w", encoding="utf-8").write(
            body.replace(needle.anchor, "__POLYMATHIC_MUTATED__", 1))
        try:
            p = subprocess.run(command, cwd=work, capture_output=True,
                               text=True, timeout=timeout)
            rc, note = p.returncode, ""
        except subprocess.TimeoutExpired:
            rc, note = None, f"timed out after {timeout}s"
        except OSError as exc:
            rc, note = None, f"could not run: {exc.__class__.__name__}"
    after = tree_hash(root)
    return {"needle": needle.name, "planted": True, "returncode": rc, "note": note,
            "went_red": rc not in (0, None),
            "original_untouched": before == after}


def render(res: AttackResult) -> str:
    rotted = [n for n in res.needles if n.occurrences == 0]
    ambig = [n for n in res.needles if n.occurrences > 1]
    lines = [f"POLYMATHIC AGENT — {res.project}", "mode        : attack (M5, audit)",
             f"harnesses   : {res.harnesses} read, {len(res.needles)} needle(s) recognised"]
    for n in rotted:
        lines.append(f"[rotted needle] {n.harness} :: {n.name}")
        lines.append(f"    target  : {n.target}")
        lines.append(f"    anchor  : {n.anchor!r}")
        lines.append(f"    Q       : this needle names text that is not in the file — "
                     f"when was it last planted, and what did it do that time?")
    for n in ambig:
        lines.append(f"[ambiguous needle] {n.harness} :: {n.name}")
        lines.append(f"    Q       : the anchor appears {n.occurrences} times in "
                     f"{n.target} — which occurrence is the one being tested?")
    for where, why in res.unchecked:
        lines.append(f"unchecked   : {where} — {why}")
    lines.append(f"needles     : {len(res.needles)} recognised, {len(rotted)} rotted, "
                 f"{len(ambig)} ambiguous")
    lines.append(f"unchecked   : {len(res.unchecked)} item(s)")
    lines.append(f"executed    : {res.executed}; restoration {res.restore_verified}")
    lines.append("note        : a rotted needle is a question about the harness, "
                 "not a verdict on the project.")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    root = argv[1] if len(argv) > 1 and not argv[1].startswith("-") else "."
    if "--apply" not in argv:
        res = audit(root)
        print(json.dumps(res.as_dict(), indent=2) if "--json" in argv else render(res))
        return 0
    print("--apply requires an explicit command to run, which this CLI does not\n"
          "yet accept. Use polymathic.attack.apply_one() from a script, so the\n"
          "command being trusted with execution is written down by a human.")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
