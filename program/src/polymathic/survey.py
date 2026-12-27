"""M0 `survey` — what is in this tree, and what can the agent actually see?

Runs before anything else. Every other mode reports findings; this one reports
the **denominator**, because a finding count over an unstated population is a
silent denominator, and the agent must not commit the defect it is named after.

Answers three questions in one table:

  1. What surfaces exist here (languages, configs, data, docs, harnesses)?
  2. Which of them can any current detector read?
  3. What is therefore **out of scope, by construction** — not "clean"?

Read-only. Classifies by extension and name; it opens files only to count lines.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field, asdict

from .inside import open_inside, reason_for, walk_inside
from .show import show

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist",
             "build", ".mypy_cache", ".pytest_cache", "site-packages",
             ".next", "target", "vendor", ".tox", "htmlcov"}

# Surfaces the agent has a detector for today. Everything else is out of scope
# BY CONSTRUCTION, which is a different fact from "nothing was found there".
COVERED = {".py"}

SURFACES = {
    "python": (".py",),
    "javascript": (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx"),
    "c-family": (".c", ".h", ".cpp", ".hpp", ".cc", ".rs", ".go", ".java"),
    "shell": (".sh", ".bash", ".zsh", ".fish"),
    "config": (".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".lock"),
    "docs": (".md", ".rst", ".txt", ".html", ".adoc"),
    "data": (".csv", ".tsv", ".parquet", ".bin", ".npy", ".pkl", ".db",
             ".sqlite", ".jsonl"),
    "notebook": (".ipynb",),
    "build": (".mk", ".cmake", ".gradle", ".dockerfile"),
}

# Names that mark a check, whatever the language.
HARNESS_HINTS = ("test", "gate", "check", "verify", "mutate", "fasit", "spec",
                 "bench", "conftest")


@dataclass
class Surface:
    name: str
    files: int = 0
    lines: int = 0
    covered: bool = False
    harness_files: int = 0


@dataclass
class SurveyResult:
    project: str
    surfaces: dict = field(default_factory=dict)
    total_files: int = 0
    total_lines: int = 0
    covered_files: int = 0
    covered_lines: int = 0
    harnesses: dict = field(default_factory=dict)   # surface -> file count
    ci: list = field(default_factory=list)
    unchecked: list = field(default_factory=list)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["surfaces"] = {k: asdict(v) if not isinstance(v, dict) else v
                         for k, v in self.surfaces.items()}
        return d


def _surface_of(fn: str) -> str:
    ext = os.path.splitext(fn)[1].lower()
    low = fn.lower()
    if low in ("makefile", "dockerfile", "cmakelists.txt"):
        return "build"
    for name, exts in SURFACES.items():
        if ext in exts:
            return name
    return "other"


def _count_lines(root: str, rel: str, res: SurveyResult) -> int:
    try:
        with open_inside(root, rel, encoding=None) as fh:
            return fh.read().count(b"\n")
    except OSError as exc:
        res.unchecked.append((rel, reason_for(exc, f"unreadable: {exc.__class__.__name__}")))
        return 0


def survey(root: str) -> SurveyResult:
    res = SurveyResult(project=os.path.abspath(root))
    if not os.path.isdir(root):
        res.unchecked.append((root, "not a directory"))
        return res

    for dirpath, dirnames, filenames in walk_inside(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        if ".github" in dirpath and "workflows" in dirpath:
            res.ci += [os.path.relpath(os.path.join(dirpath, f), root)
                       for f in filenames]
        for fn in filenames:
            path = os.path.join(dirpath, fn)
            name = _surface_of(fn)
            s = res.surfaces.setdefault(name, Surface(name=name))
            ext = os.path.splitext(fn)[1].lower()
            s.covered = ext in COVERED or s.covered
            s.files += 1
            res.total_files += 1
            # Lines only for text-shaped surfaces; a 2 GB .bin is not read.
            if name in ("python", "javascript", "c-family", "shell", "docs",
                        "config", "build"):
                n = _count_lines(root, os.path.relpath(path, root), res)
                s.lines += n
                res.total_lines += n
                if ext in COVERED:
                    res.covered_files += 1
                    res.covered_lines += n
            if any(h in fn.lower() for h in HARNESS_HINTS):
                s.harness_files += 1
                res.harnesses[name] = res.harnesses.get(name, 0) + 1

    for name, s in res.surfaces.items():
        if s.files and not s.covered:
            res.unchecked.append(
                (f"{name}: {s.files} file(s), {s.lines} line(s)",
                 "no detector reads this surface — out of scope by construction, "
                 "which is not the same as clean"))
    return res


def render(res: SurveyResult) -> str:
    lines = [f"POLYMATHIC AGENT — {res.project}", "mode        : survey (M0)"]
    lines.append(f"{'surface':<14}{'files':>7}{'lines':>9}{'harness':>9}  seen?")
    for name, s in sorted(res.surfaces.items(), key=lambda kv: -kv[1].files):
        seen = "read" if s.covered else "NOT READ"
        ln = f"{s.lines:>9}" if s.lines else f"{'-':>9}"
        lines.append(f"{name:<14}{s.files:>7}{ln}{s.harness_files:>9}  {seen}")
    pf = 100 * res.covered_files / res.total_files if res.total_files else 0
    pl = 100 * res.covered_lines / res.total_lines if res.total_lines else 0
    lines.append(f"coverage    : {res.covered_files}/{res.total_files} files "
                 f"({pf:.0f}%), {res.covered_lines}/{res.total_lines} lines "
                 f"({pl:.0f}%)")
    if res.harnesses:
        lines.append("harnesses   : " + ", ".join(
            f"{k}={v}" for k, v in sorted(res.harnesses.items())))
    lines.append(f"CI          : {len(res.ci)} workflow file(s)")
    for where, why in res.unchecked:
        lines.append(f"unchecked   : {where} — {why}")
    lines.append("note        : this is the denominator, not a finding. Any "
                 "count from another mode is over the 'read' rows only.")
    return show(lines)


def main(argv: list[str]) -> int:
    root = argv[1] if len(argv) > 1 and not argv[1].startswith("-") else "."
    res = survey(root)
    print(json.dumps(res.as_dict(), indent=2) if "--json" in argv else render(res))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
