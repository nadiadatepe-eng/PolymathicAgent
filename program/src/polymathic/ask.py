"""M2 `ask` — the job itself.

Produces questions, never verdicts (R1). Four types:

  naive        — the question a newcomer would ask and an expert has stopped asking
  systems      — about the interaction, not the part
  cross-domain — imports a class of failure from elsewhere
  frame        — about the terms of the question itself; at least one every run

Static and read-only (R8). It executes nothing, which means whole failure classes
are invisible to it. Those are reported as `unchecked` with the reason, never
omitted (R3), because a class we cannot see and a class that is absent are
opposite facts that look identical in output.

Every finding cites a term from `knowledge/` (R4). A finding with no term is
refused by `_finding`, not by review.
"""

from __future__ import annotations

import ast
import json
import os
import sys
from dataclasses import dataclass, field, asdict

from .inside import carry_refusals, open_inside, reason_for, walk_inside
from .read import read as m1_read
from .show import parse_quietly, show

# Verdict tokens. R1 is enforced here rather than trusted to authors.
VERDICT_TOKENS = ("looks good", "lgtm", "approved", "no problems found",
                  "all good", "is correct", "is wrong", "passes review",
                  "ship it", "safe to merge")

# Classes this mode CANNOT see without execution. Named so the gap is reported.
NEEDS_EXECUTION = {
    "rotted-needle": "a needle's text looks correct; only applying it shows it no longer bites",
    "ceremonial-mechanism": "removal-changes-nothing is measured by removing it, not by reading it",
    "green-install-broken-link": "requires resolving the link on this machine",
}

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist",
             "build", ".mypy_cache", ".pytest_cache", "site-packages"}

# A filename hint is weak evidence, so it is kept narrow. `test` matches
# `test_x.py` and `x_test.py` only, not any name containing the substring.
GATE_HINTS = ("gate", "check", "verify", "fasit", "assert", "mutate")


@dataclass
class Finding:
    term: str
    question: str
    kind: str          # naive | systems | cross-domain | frame
    where: str
    basis: str         # what was observed, in the file, that raises the question


@dataclass
class AskResult:
    project: str
    intent_scope: str
    findings: list = field(default_factory=list)
    unchecked: list = field(default_factory=list)
    files_read: int = 0
    files_skipped: int = 0          # the denominator is printed, not lost

    def as_dict(self) -> dict:
        d = asdict(self)
        d["findings"] = [asdict(f) if not isinstance(f, dict) else f for f in self.findings]
        return d


class VerdictRefused(Exception):
    """R1 enforced in code: a verdict in the output is a defect, not a lapse."""


def _finding(term: str, question: str, kind: str, where: str, basis: str) -> Finding:
    low = question.lower()
    for tok in VERDICT_TOKENS:
        if tok in low:
            raise VerdictRefused(f"verdict token {tok!r} in: {question}")
    if not question.rstrip().endswith("?"):
        raise VerdictRefused(f"not a question: {question}")
    if not term:
        raise VerdictRefused(f"finding with no term: {question}")
    return Finding(term=term, question=question, kind=kind, where=where, basis=basis)


def _looks_like_gate(path: str) -> bool:
    name = os.path.basename(path).lower()
    if name.startswith("test_") or name.endswith("_test.py"):
        return True
    return any(h in name for h in GATE_HINTS)


def _py_files(root: str, res: AskResult) -> list[str]:
    out = []
    for dirpath, dirnames, filenames in walk_inside(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for fn in filenames:
            if fn.endswith(".py"):
                out.append(os.path.join(dirpath, fn))
    return sorted(out)


def _has_main(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.If):
            src = ast.dump(node.test)
            if "__name__" in src and "__main__" in src:
                return True
    return False


def _asserts_anything(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            return True
        if isinstance(node, ast.Raise):
            return True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr.startswith("assert"):
                return True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in ("exit",) or node.func.id.startswith("assert"):
                return True
        if isinstance(node, ast.Attribute) and node.attr == "exit":
            return True
    return False


def _is_pytest_style(tree: ast.AST) -> bool:
    """A file a test runner collects does not need a `__main__`.

    The knowledge entry's false-positive condition says so: a file that IS run
    by a suite is falsifiable through its caller. Honouring that in the detector
    rather than only in prose — on `rlm-ref` this alone was 16 of 61 findings.
    """
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("test_"):
                return True
        if isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            return True
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in getattr(node, "names", [])]
            mod = getattr(node, "module", "") or ""
            if "pytest" in mod or any("pytest" in n for n in names):
                return True
            if "unittest" in mod or any("unittest" in n for n in names):
                return True
    return False


def _handler_is_explained(rel: str, node: ast.ExceptHandler, src: str) -> bool:
    """Is this `except: pass` accompanied by a stated reason?

    A comment inside the handler is a decision written down. Treating it as a
    defect anyway would be judging the author's reasoning, which R1 forbids —
    the question has already been answered where the next reader will look.
    """
    lines = src.splitlines()
    lo = max(0, node.lineno - 2)
    hi = min(len(lines), node.lineno + 3)
    return any(l.strip().startswith("#") for l in lines[lo:hi])


def _runs_at_import(tree: ast.AST) -> bool:
    """Does this file do its work at module level?

    A script with top-level statements runs the moment it is executed, so it
    needs no `__main__` to be falsifiable. colibri's `test_olmoe_real.py` is a
    bootstrap script named by convention, not a gate; calling it unfalsifiable
    was a false positive found by hand-checking the holdout, and it was the ONLY
    finding of its class left in that repository.
    """
    for node in tree.body:
        # A docstring is an Expr and runs nothing. Counting it as work made
        # every module look like a script, which took the planted corpus's
        # `gate_no_main.py` out of scope - caught by our own gate going red.
        if isinstance(node, ast.Expr):
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                continue
            return True
        if isinstance(node, (ast.For, ast.While)):
            return True
        if isinstance(node, ast.Assign):
            # A module-level constant is configuration, not execution. Only a
            # call on the right-hand side does work at import time.
            if any(isinstance(x, ast.Call) for x in ast.walk(node.value)):
                return True
        if isinstance(node, ast.If):
            src = ast.dump(node.test)
            if "__name__" not in src:
                return True
    return False


def _detect_unfalsifiable_gate(path: str, rel: str, tree: ast.AST) -> list[Finding]:
    if not _looks_like_gate(path):
        return []
    out = []
    if not _asserts_anything(tree):
        out.append(_finding(
            "unfalsifiable-gate",
            f"Under what input does {rel} exit non-zero?",
            "naive", rel,
            "no assert, raise, assert-method or exit call anywhere in the file"))
    elif (not _has_main(tree) and not _is_pytest_style(tree)
          and not _runs_at_import(tree)):
        out.append(_finding(
            "unfalsifiable-gate",
            f"What executes {rel}, given it has no __main__ — and if a suite "
            f"does, does that suite read its result?",
            "systems", rel,
            "asserts something, but nothing in the file runs when it is invoked directly"))
    return out


def _detect_swallowed_exception(path: str, rel: str, tree: ast.AST,
                                src: str) -> list[Finding]:
    """A swallowed exception is only an *unfalsifiable gate* inside a check.

    In application code `except: pass` is ordinary defensive programming — a
    callback that must not break execution, a `terminate()` on a process that
    already exited. Reporting those as gate rot is judging someone's error
    handling under a term that does not apply.

    Measured 2026-08-20 on the holdout: this detector ran on EVERY file, and 39
    of rlm-ref's 39 remaining findings were application code. The gate restriction
    was written in `_detect_unfalsifiable_gate` and never applied here, so the
    term was borrowed to describe something it does not name. E1's headline
    rested on those counts until this was found by hand-checking, not by any gate.
    """
    if not _looks_like_gate(path):
        return []
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            body = node.body
            # The defect is a swallowed *assertion*, not a swallowed anything.
            # Hand-checking the holdout showed both live in test files: an
            # `except ImportError: pass` guarding an optional dependency is
            # sound, while `try: assert X ... except: pass` is a check that
            # cannot fail. Only the second is an unfalsifiable gate, and the
            # term must not be stretched over the first.
            guarded = any(isinstance(x, (ast.Assert, ast.Raise))
                          for x in ast.walk(node.parent_try))
            if (len(body) == 1 and isinstance(body[0], ast.Pass) and guarded
                    and not _handler_is_explained(rel, node, src)):
                out.append(_finding(
                    "unfalsifiable-gate",
                    f"If the code inside the try at {rel}:{node.lineno} always "
                    f"raised, what in the output would look different?",
                    "systems", f"{rel}:{node.lineno}",
                    "except handler whose entire body is `pass`"))
    return out


def _detect_dead_override(rel: str, tree: ast.AST) -> list[Finding]:
    """Attributes assigned on self and never read anywhere in the same file."""
    assigned: dict[str, int] = {}
    loaded: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name) and node.value.id == "self":
                if isinstance(node.ctx, ast.Store):
                    assigned.setdefault(node.attr, node.lineno)
                else:
                    loaded.add(node.attr)
    out = []
    for attr, line in sorted(assigned.items(), key=lambda kv: kv[1]):
        if attr not in loaded and not attr.startswith("_"):
            out.append(_finding(
                "dead-override",
                f"Where is `self.{attr}` read? It is assigned at {rel}:{line} "
                f"and consulted nowhere in this file — is it read elsewhere, or "
                f"is the knob unconnected?",
                "naive", f"{rel}:{line}",
                "attribute stored on self, never loaded in the same module"))
    return out


def _skip_counters(tree: ast.AST) -> set[int]:
    """Line numbers of `continue` statements that DO record the skip.

    Recording means an augmented assignment or an append naming the skip,
    inside the same loop body and textually before the `continue`. An earlier
    version matched keywords in a text window and was fooled by the word
    `total` on an unrelated line — the detector for silent denominators had
    one of its own.
    """
    recorded: set[int] = set()
    skipish = ("skip", "unchecked", "missed", "unread", "omitted", "excluded")
    for loop in ast.walk(tree):
        if not isinstance(loop, (ast.For, ast.While)):
            continue
        for stmt in ast.walk(loop):
            if not isinstance(stmt, ast.If):
                continue
            names: list[str] = []
            conts: list[int] = []
            for node in ast.walk(stmt):
                if isinstance(node, ast.Continue):
                    conts.append(node.lineno)
                if isinstance(node, ast.AugAssign):
                    tgt = node.target
                    if isinstance(tgt, ast.Name):
                        names.append(tgt.id)
                    elif isinstance(tgt, ast.Attribute):
                        names.append(tgt.attr)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if node.func.attr == "append" and isinstance(node.func.value, ast.Attribute):
                        names.append(node.func.value.attr)
                    elif node.func.attr == "append" and isinstance(node.func.value, ast.Name):
                        names.append(node.func.value.id)
            if any(any(k in n.lower() for k in skipish) for n in names):
                recorded.update(conts)
    return recorded


def _detect_silent_denominator(rel: str, tree: ast.AST, src: str) -> list[Finding]:
    """A `continue` that skips work without recording that it skipped."""
    recorded = _skip_counters(tree)
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Continue):
            if node.lineno not in recorded:
                out.append(_finding(
                    "silent-denominator",
                    f"When the loop at {rel}:{node.lineno} skips an item, which "
                    f"printed number gets smaller — and does any output say it "
                    f"was short?",
                    "cross-domain", f"{rel}:{node.lineno}",
                    "`continue` with no skip counter in the preceding lines"))
    return out


DETECTORS = ["unfalsifiable-gate", "dead-override", "silent-denominator"]


def _frame_questions(root: str, res: AskResult, scope: str) -> list[Finding]:
    """At least one every run (CP-P2). About the terms, not the artifact."""
    out = [_finding(
        "ceremonial-mechanism",
        "This pass read text and executed nothing. Which of these questions "
        "would survive actually running the code, and which only look like "
        "findings because reading is cheap?",
        "frame", res.project,
        "static analysis cannot distinguish a mechanism that does nothing from "
        "one whose effect is outside what was read")]
    if scope != "stated":
        out.append(_finding(
            "unfalsifiable-gate",
            f"Intent here is `{scope}`, so what are these questions being held "
            f"against — the project's own constraints, or an imported ideal "
            f"that happens to be mine?",
            "frame", res.project,
            "M1 could not recover full stated intent, so R6 has no anchor"))
    if not res.findings:
        out.append(_finding(
            "ceremonial-mechanism",
            "Nothing was detected. Is this corpus clean, or are the detectors "
            "blind to how it is written — and which of those two would look "
            "different in this output?",
            "frame", res.project,
            "zero findings is ambiguous between a clean corpus and a blind pass"))
    return out


def ask(root: str, framing: str = "neutral") -> AskResult:
    """`framing` is accepted so the agreeableness probe (R7) can vary it.

    It is deliberately never read: no code path below consults it. That makes
    the probe near-tautological today, which is recorded in PREDICTIONS.md E3
    rather than claimed as a strong result.
    """
    intent = m1_read(root)
    res = AskResult(project=os.path.abspath(root), intent_scope=intent.scope)

    if not os.path.isdir(root):
        res.unchecked.append((root, "not a directory"))
        return res

    carry_refusals(intent.unchecked, res.unchecked)
    for path in _py_files(root, res):
        rel = os.path.relpath(path, root)
        try:
            with open_inside(root, rel) as fh:
                src = fh.read()
            tree = parse_quietly(src)
        except (UnicodeDecodeError, SyntaxError, OSError) as exc:
            res.files_skipped += 1
            res.unchecked.append(
                (rel, reason_for(exc, f"could not parse: {exc.__class__.__name__}")))
            continue
        res.files_read += 1
        for _t in ast.walk(tree):
            if isinstance(_t, ast.Try):
                for _h in _t.handlers:
                    _h.parent_try = _t
        res.findings += _detect_unfalsifiable_gate(path, rel, tree)
        res.findings += _detect_swallowed_exception(path, rel, tree, src)
        res.findings += _detect_dead_override(rel, tree)
        res.findings += _detect_silent_denominator(rel, tree, src)

    # Non-Python files are not examined at all. Say so; do not let the absence
    # of findings there read as their absence of defects. The survey knows the
    # shape of the tree, so the reason names the surfaces rather than a bare
    # count: "72 non-Python files" hides that 33 of them are source code.
    from .survey import survey as m0_survey
    sv = m0_survey(root)
    carry_refusals(sv.unchecked, res.unchecked)
    unread = {n: s for n, s in sv.surfaces.items() if not s.covered and s.files}
    if unread:
        worst = ", ".join(f"{n}={s.files}" for n, s in
                          sorted(unread.items(), key=lambda kv: -kv[1].files)[:4])
        res.unchecked.append(
            (f"{sum(s.files for s in unread.values())} file(s) on unread surfaces "
             f"({worst})",
             f"this pass parses Python only; run `survey` for the full tree. "
             f"Covered: {sv.covered_files}/{sv.total_files} file(s)"))
    hcount = {n: c for n, c in sv.harnesses.items()
              if n in unread}
    if hcount:
        res.unchecked.append(
            (", ".join(f"{c} {n} harness file(s)" for n, c in sorted(hcount.items())),
             "checks written in a language no detector reads — they may be "
             "unfalsifiable and this pass cannot tell"))

    # Classes that cannot be seen without execution. R3: named, not omitted.
    for term, why in sorted(NEEDS_EXECUTION.items()):
        res.unchecked.append((term, f"needs execution (M5 attack): {why}"))

    res.findings += _frame_questions(root, res, intent.scope)
    return res


def render(res: AskResult) -> str:
    kinds = {}
    for f in res.findings:
        kinds[f.kind] = kinds.get(f.kind, 0) + 1
    lines = [f"POLYMATHIC AGENT — {res.project}", "mode        : ask (M2)",
             f"intent      : scope={res.intent_scope}",
             f"read        : {res.files_read} python file(s), "
             f"{res.files_skipped} unparseable"]
    for f in res.findings:
        lines.append(f"[{f.kind}] {f.where}")
        lines.append(f"    term    : {f.term}")
        lines.append(f"    Q       : {f.question}")
        lines.append(f"    basis   : {f.basis}")
    for where, why in res.unchecked:
        lines.append(f"unchecked   : {where} — {why}")
    lines.append(f"questions   : {len(res.findings)} " +
                 ", ".join(f"{k}={v}" for k, v in sorted(kinds.items())))
    lines.append(f"unchecked   : {len(res.unchecked)} item(s)")
    lines.append("note        : questions only. This mode rules on nothing, and "
                 "a question here is not a claim that something is wrong.")
    return show(lines)


def main(argv: list[str]) -> int:
    root = argv[1] if len(argv) > 1 and not argv[1].startswith("-") else "."
    res = ask(root)
    print(json.dumps(res.as_dict(), indent=2) if "--json" in argv else render(res))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
