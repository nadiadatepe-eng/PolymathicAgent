"""M6 `grill` — read what the project says about itself, and ask.

The design idea: like a grill-me skill, but the agent grills the project, not
the developer. It reads README.md and TODO.md and starts asking questions.

This is the mode the agent is for. It does not parse code, and it does not care
what fraction of the tree it can read: the documents are the subject, and a
README plus a TODO is enough to ask from.

Every question is anchored to a **quoted line** the project wrote. A question
with no quote is refused, because an unanchored question is indistinguishable
from a template, and a template applies to every project and therefore says
nothing about this one (R4's tautology failure).

The rules below are **the project's own**, taken from its documents wherever it
states them. Holding a project to an external ideal would break R6; holding it
to the rule it wrote for itself is the whole game.

Read-only. Executes nothing.
"""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field, asdict

from .inside import exists_inside, open_inside, present, reason_for
from .show import show

# Size alone is no reason to refuse a project's own document .
# An earlier limit of 200 kB kept one project's TODO.md (481 kB) and
# PREDICTIONS.md (1.6 MB), its whole record, out of reach. Past this size the document is still read in full; the size is SAID
# so a reader knows the counts span a large file. read.py uses the same value:
# two modes disagreeing about a file is worse than either being wrong (CP-P7).
LARGE_DOC_BYTES = 200_000


def _spread(items: list, n: int) -> list:
    """At most n items spread evenly over the whole list, first and last
    included. Taking the top n of an append-only record shows only its oldest
    part, and the newest work is what a reader most needs asked (E16)."""
    if len(items) <= n:
        return list(items)
    if n == 1:
        return [items[-1]]
    return [items[round(i * (len(items) - 1) / (n - 1))] for i in range(n)]


DOCS = ("README.md", "TODO.md", "AGENTS.md", "CLAUDE.md", "DECISIONS.md",
        "NEXT-SESSION.md", "PREDICTIONS.md", "CHANGELOG.md", "ASSUMPTIONS.md")

# Evidence, in any of the forms this account and most projects use.
# What counts as evidence beside a checkmark. Deliberately narrow: an earlier
# version accepted a bare `=` or `->`, which matched almost any prose line and
# reported 0 items without evidence on a corpus that plainly had them. A test
# for missing evidence that can never fire is an unfalsifiable gate, in the
# agent that names the class - caught by this mode's own gate going red.
EVIDENCE = re.compile(
    r"\b[0-9a-f]{7,40}\b"                            # commit sha
    r"|\b\d+([.,]\d+)?\s*(ms|s\b|min|h\b|%|x\b|MB|GB|KB|tok/s)"  # a quantity
    r"|\b\d+\s*/\s*\d+\b"                            # 27/27
    r"|→\s*\S|->\s*\S"                               # a result arrow with a result
    r"|\bmålt\b|\bbevis\b|\bmeasured\b|\bevidence\b|\bsha\b", re.I)

DONE = re.compile(r"^\s*[-*]\s*\[[xX]\]\s*(.+)$")
OPEN = re.compile(r"^\s*[-*]\s*\[ \]\s*(.+)$")

# Words that promise something a reader can check.
PROMISE = re.compile(
    r"\b(always|never|every|all|any|guarantee[sd]?|ensures?|cannot|must|"
    r"refuses?|prevents?|alltid|aldri|alle|hver|garanter\w*)\b", re.I)

# A command a reader would run. The README is where these go stale first.
COMMAND = re.compile(r"`([^`\n]{4,120})`|^\s{4,}(\S.{3,120})$", re.M)
RUNNABLE = re.compile(r"^\s*(python3?|node|npm|bash|sh|cargo|make|uv|pytest|go)\b")


@dataclass
class Question:
    kind: str          # evidence | promise | command | drift | scope | frame
    doc: str
    line: int
    quote: str
    question: str
    basis: str = "quoted line"   # or "file list": `quote` is then not the project's words


@dataclass
class GrillResult:
    project: str
    docs_read: list = field(default_factory=list)
    docs_absent: list = field(default_factory=list)
    questions: list = field(default_factory=list)
    stated_rules: list = field(default_factory=list)
    unchecked: list = field(default_factory=list)
    notes: list = field(default_factory=list)       # (doc, note): said, not unchecked (E17)
    counts: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


class Unanchored(Exception):
    """A question with no quote from the project is a template, not a finding."""


VERDICT_TOKENS = ("looks good", "lgtm", "approved", "no problems found",
                  "is correct", "is wrong", "badly written", "poor quality")


def _q(kind: str, doc: str, line: int, quote: str, question: str,
       basis: str = "quoted line") -> Question:
    if not quote.strip():
        raise Unanchored(f"no quote for: {question}")
    if not question.rstrip().endswith("?"):
        # The check is on the last sentence, not on the whole string: a question
        # may set up context first. It must still *end* as a question, so a
        # statement with a question buried mid-way is still refused.
        raise Unanchored(f"not a question: {question}")
    low = question.lower()
    for tok in VERDICT_TOKENS:
        if tok in low:
            raise Unanchored(f"verdict token {tok!r} in: {question}")
    return Question(kind=kind, doc=doc, line=line, quote=quote.strip()[:160],
                    question=question, basis=basis)


def _read(root: str, name: str, res: GrillResult) -> list[str] | None:
    if not present(root, name):
        return None
    try:
        with open_inside(root, name) as fh:
            size = os.fstat(fh.fileno()).st_size
            text = fh.read()
        if size > LARGE_DOC_BYTES:
            res.notes.append(
                (name, f"{size} bytes, read in full; its counts span a large "
                       f"document and the questions are spread over all of it"))
    except (UnicodeDecodeError, OSError) as exc:
        res.unchecked.append(
            (name, reason_for(exc, f"unreadable: {exc.__class__.__name__}")))
        return None
    res.docs_read.append(name)
    return text.splitlines()


def _find_stated_rules(doc: str, lines: list[str], res: GrillResult) -> None:
    """What has the project told itself to do? Its own words, quoted."""
    for i, l in enumerate(lines, 1):
        if PROMISE.search(l) and len(l.strip()) > 30 and not l.strip().startswith("|"):
            if re.search(r"\bbevis\b|\bevidence\b|\bsha\b|\bmålt\b|\bmeasured\b|"
                         r"\bport\b|\bgate\b|\btest\b|\bcheck\b", l, re.I):
                res.stated_rules.append({"doc": doc, "line": i,
                                         "quote": l.strip()[:200]})


def _grill_checkmarks(doc: str, lines: list[str], res: GrillResult,
                      rule: dict | None) -> list[Question]:
    """Does the project meet its own evidence rule on its own checkmarks?"""
    out = []
    done, without = [], []
    for i, l in enumerate(lines):
        m = DONE.match(l)
        if not m:
            continue
        done.append((i + 1, m.group(1)))
        # The window stops at the NEXT checkmark. Reading three lines blindly
        # let a later item's sha vouch for an earlier item that had none, so a
        # list of bare checkmarks followed by one measured item scored as fully
        # evidenced. Evidence must belong to the item it sits under.
        window_lines = [lines[i]]
        for nxt in lines[i + 1:i + 4]:
            if DONE.match(nxt) or OPEN.match(nxt):
                break
            window_lines.append(nxt)
        if not EVIDENCE.search(" ".join(window_lines)):
            without.append((i + 1, m.group(1)))
    res.counts[f"{doc}:done"] = len(done)
    res.counts[f"{doc}:done-without-evidence"] = len(without)
    if done and without:
        share = 100 * len(without) // len(done)
        if rule:
            out.append(_q(
                "evidence", doc, rule["line"], rule["quote"],
                f"{doc} states this rule, and {len(without)} of {len(done)} "
                f"items marked done ({share}%) carry no sha or measured result "
                f"within three lines — is the rule not being applied, or is the "
                f"evidence somewhere this reader cannot see?"))
        else:
            out.append(_q(
                "evidence", doc, without[0][0], without[0][1],
                f"{len(without)} of {len(done)} items in {doc} are marked done "
                f"with no sha or measured result nearby — what would a reader "
                f"check to confirm any one of them?"))
        for line, text in _spread(without, 3):
            out.append(_q(
                "evidence", doc, line, text,
                f"This is marked done and the next lines carry no sha, number "
                f"or result — what would a reader check to confirm it?"))
    return out


# A promise is only interesting if it is about the project's own BEHAVIOUR --
# something a reader could go and check. "Alle checklister ... i dette repoet"
# is bookkeeping; "api.py refuses an index built elsewhere" is a claim that can
# be false. Without this split every `never`/`all` produced the same sentence
# with one word swapped, which is a template: it applies to any project and so
# says nothing about this one. Measured on one project: 8 questions, 8
# identical shapes, before the split.
BEHAVIOUR = re.compile(
    r"\b(refuses?|rejects?|prevents?|fails?|errors?|crashes?|loads?|serves?|"
    r"returns?|writes?|reads?|deletes?|stops?|blocks?|holds?|updates?|"
    r"nekter|stopper|hindrer|feiler|laster|svarer|skriver|oppdaterer)\b", re.I)


# A line reporting what a calculation or a run found is a result, not a promise:
# «cannot be shown to hold … (FAIL)» was asked as if it promised something
# (found in a trial on an engineering project).
RESULT = re.compile(r"\b(PASS|FAIL|UNDETERMINED)\b|cannot be shown|was shown|"
                    r"\bmeasured\b|\bcomputed\b")

# The project's own words for a value with no source behind it (E17).
UNSOURCED = re.compile(r"\bunsourced\b|\bnot sourced\b|\bno source\b|uten kilde|"
                       r"ukildebelagt|\bClaude's\b", re.I)
VALUE = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?\s?(?:µm|um|mm|cm|m|kg|g/s|g|kW|W|"
                   r"kPa|MPa|Pa|bar|K|°C|rpm|krpm|Hz|kHz|N|s|min|h|%)(?![\w/])")


# E18: a project's own assumption table says which values have no source, in
# its source column. That column decides, not proximity in prose (E17's route,
# which misattributed 2 of its top 5 on one project).
SRC_HEAD = re.compile(r"\bsource\b|\bkilde\b", re.I)
NO_SRC = re.compile(r"not found|unsourced|claude's|uten kilde|ukildebelagt", re.I)
STAGE_ID = re.compile(r"(?<![\w-])([A-Z]{1,2}\d+[a-z]*(?:-[A-Za-z0-9]+)*)(?![\w-])")


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _unsourced_rows(lines: list[str]) -> list[tuple[int, str, str]]:
    """(line, row, source cell) for every table row whose source column is
    empty, a dash, or says it has none."""
    out, i = [], 0
    while i + 1 < len(lines):
        head, sep = lines[i].strip(), lines[i + 1].strip()
        if head.startswith("|") and re.match(r"^\|[\s:|-]+\|?$", sep) and "-" in sep:
            col = next((k for k, c in enumerate(_cells(head)) if SRC_HEAD.search(c)), None)
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = _cells(lines[i])
                if col is not None and col < len(cells):
                    src = cells[col].replace("*", "").strip()
                    if src in ("", "—", "–", "-") or NO_SRC.search(src):
                        out.append((i + 1, lines[i].strip(), src))
                i += 1
            continue
        i += 1
    return out


def _grill_assumption_table(docs: dict, res: "GrillResult", n: int = 5) -> list[Question] | None:
    """None when no read document has an unsourced table row (E17's prose
    route then runs). Weight: lines elsewhere citing a stage the row names; a
    stage is an ID that occurs in a heading. The row cites where it was
    introduced, so this counts what rests on the stage, an upper bound on what
    rests on the assumption (E18)."""
    rows = [(doc, *r) for doc, lines in docs.items() for r in _unsourced_rows(lines)]
    if not rows:
        return None
    stages = {m for lines in docs.values() for l in lines if l.lstrip().startswith("#")
              for m in STAGE_ID.findall(l)}
    cited = {}
    for doc, lines in docs.items():
        if doc == "ASSUMPTIONS.md":
            continue
        for l in lines:
            for sid in set(STAGE_ID.findall(l)) & stages:
                cited[sid] = cited.get(sid, 0) + 1
    scored = []
    for k, (doc, line, row, src) in enumerate(rows):
        ids = sorted(set(STAGE_ID.findall(row)) & stages)
        w = max((cited.get(x, 0) for x in ids), default=0)
        scored.append((-w, k, doc, line, row, src, ids, w))
    scored.sort()
    out = []
    for _, _, doc, line, row, src, ids, w in scored[:n]:
        if ids:
            ask = (f"This row has no source ({src or 'empty'!r}), and the stage(s) "
                   f"{', '.join(ids)} it names are cited on {w} line(s) elsewhere. If "
                   f"it were wrong, which of those results would move, and where "
                   f"would a source come from?")
        else:
            ask = (f"This row has no source ({src or 'empty'!r}) and names no "
                   f"stage, so what rests on it cannot be counted here. Which "
                   f"results use it, and where would a source come from?")
        out.append(_q("unsourced", doc, line, row, ask))
    res.counts["unsourced-rows-found"] = len(rows)
    res.counts["unsourced-rows-shown"] = len(out)
    return out


def _near_marker(line: str, reach: int = 40) -> list[str]:
    """The value each unsourced marker refers to: the nearest value ending at
    most `reach` characters before it. Taking every value on the line made a
    marker about one quantity cast doubt on all of them (E17, first run)."""
    vals = [(m.end(), " ".join(m.group(0).split())) for m in VALUE.finditer(line)]
    out = []
    for mk in UNSOURCED.finditer(line):
        before = [v for end, v in vals if end <= mk.start() and mk.start() - end <= reach]
        if before:
            out.append(before[-1])
    return out


def _grill_unsourced(docs: dict, res: GrillResult, n: int = 5) -> list[Question]:
    """A value the project itself calls unsourced, weighed by how many other
    lines repeat it. The weight counts the string, so an unrelated quantity with
    the same number and unit inflates it: an upper bound on dependence (E17)."""
    first = {}
    for doc, lines in docs.items():
        for i, l in enumerate(lines, 1):
            for v in _near_marker(l):
                first.setdefault(v, (doc, i, l.strip()))
    if not first:
        return []
    # Bounded on both sides: a bare substring let «5 mm» count every «0.5 mm».
    pats = {v: re.compile(r"(?<![\d.,])" + re.escape(v) + r"(?![\w/])") for v in first}
    weight = dict.fromkeys(first, 0)
    for doc, lines in docs.items():
        for i, l in enumerate(lines, 1):
            norm = " ".join(l.split())
            for v, pat in pats.items():
                if (doc, i) != first[v][:2] and pat.search(norm):
                    weight[v] += 1
    ranked = sorted(first, key=lambda v: (-weight[v], list(docs).index(first[v][0]), first[v][1]))
    out = []
    for v in ranked[:n]:
        doc, i, text = first[v]
        out.append(_q(
            "unsourced", doc, i, text,
            f"This says {v} has no source, and {weight[v]} other line(s) repeat "
            f"{v}. If it were wrong, which of those results would move, and where "
            f"would a source for it come from?"))
    res.counts["unsourced-values-found"] = len(first)
    res.counts["unsourced-values-shown"] = len(out)
    return out


def _capped(out: list, n: int, doc: str, kind: str, res: "GrillResult") -> list:
    """Cap a list of questions, spread over the document, and say the denominator."""
    if len(out) > n:
        res.counts[f"{doc}:{kind}-found"] = len(out)
        res.counts[f"{doc}:{kind}-shown"] = n
    return _spread(out, n)


def _grill_promises(doc: str, lines: list[str], res: GrillResult) -> list[Question]:
    """A promise about behaviour is a promise that can be wrong."""
    out = []
    seen = set()
    for i, l in enumerate(lines, 1):
        s = l.strip()
        if len(s) < 40 or s.startswith(("|", ">", "#")):
            continue
        m = PROMISE.search(s)
        if not m or EVIDENCE.search(s) or RESULT.search(s):
            continue
        key = " ".join(s.split()).lower()
        if key in seen:
            continue
        seen.add(key)
        b = BEHAVIOUR.search(s)
        if not b:
            continue
        out.append(_q(
            "promise", doc, i, s,
            f"This promises that it {b.group(0).lower()} — {m.group(0)!r}. "
            f"What input would make that false, and is there a check that would "
            f"go red if it were?"))
    return _capped(out, 6, doc, "promise", res)


def _grill_commands(doc: str, lines: list[str], root: str,
                    res: GrillResult) -> list[Question]:
    """A command in a README is the first thing to go stale."""
    out = []
    seen = set()
    for i, l in enumerate(lines, 1):
        for m in re.finditer(r"`([^`\n]{4,120})`", l):
            cmd = m.group(1).strip()
            if not RUNNABLE.match(cmd) or cmd in seen:
                continue
            seen.add(cmd)
            script = None
            for tok in cmd.split():
                if tok.endswith((".py", ".mjs", ".js", ".sh")):
                    script = tok
                    break
            if script and not exists_inside(root, script):
                out.append(_q(
                    "command", doc, i, cmd,
                    f"This command names {script!r}, which is not at the root of "
                    f"the project — where does a reader run it from?"))
            else:
                out.append(_q(
                    "command", doc, i, cmd,
                    f"When was this command last run as written, and what did it "
                    f"print?"))
    return _capped(out, 4, doc, "command", res)


def _grill_open_work(doc: str, lines: list[str], res: GrillResult) -> list[Question]:
    out = []
    open_items = [(i + 1, m.group(1)) for i, l in enumerate(lines)
                  if (m := OPEN.match(l))]
    res.counts[f"{doc}:open"] = len(open_items)
    done = res.counts.get(f"{doc}:done", 0)
    if open_items and done:
        out.append(_q(
            "scope", doc, open_items[0][0], open_items[0][1],
            f"{len(open_items)} item(s) here are still open against {done} done. "
            f"Is the remaining work the same kind as the finished work, or has "
            f"the hard part been left for last?"))
    return out


def _frame(res: GrillResult, root: str) -> list[Question]:
    """About the terms of the inspection, not the project. At least one, always."""
    out = []
    if res.docs_read:
        out.append(_q(
            "frame", res.docs_read[0], 1,
            f"read: {', '.join(res.docs_read)}",
            "Every question above comes from what the project wrote down. What "
            "is true of this project that nobody thought to write, and would "
            "any of these documents show its absence?", basis="file list"))
    if res.docs_absent:
        out.append(_q(
            "frame", "(absent)", 0, ", ".join(res.docs_absent),
            f"These documents are missing: {', '.join(res.docs_absent)}. Is the "
            f"information in them somewhere else, or has it never been written?",
            basis="file list"))
    if res.stated_rules:
        r = res.stated_rules[0]
        out.append(_q(
            "frame", r["doc"], r["line"], r["quote"],
            "This project set itself a rule. Who checks it, and what happens "
            "when it is broken — is there a mechanism, or does it rely on the "
            "author remembering?"))
    return out


def grill(root: str, framing: str = "neutral") -> GrillResult:
    """`framing` is accepted for the R7 probe and deliberately never read."""
    res = GrillResult(project=os.path.abspath(root))
    if not os.path.isdir(root):
        res.unchecked.append((root, "not a directory"))
        return res

    docs = {}
    for name in DOCS:
        lines = _read(root, name, res)
        if lines is None:
            if not present(root, name):
                res.docs_absent.append(name)
        else:
            docs[name] = lines

    if not docs and res.unchecked:
        res.unchecked.append(
            ("documents", "none of the documents present could be read, so nothing "
                          "was asked; the reasons are listed with each of them"))
        return res
    if not docs:
        res.unchecked.append(
            ("documents",
             "no README, TODO or contract found — this agent grills what a "
             "project says about itself, and this one says nothing here. That "
             "is a finding about the documents, not a clean result."))
        return res

    for name, lines in docs.items():
        _find_stated_rules(name, lines, res)

    evidence_rule = next(
        (r for r in res.stated_rules
         if re.search(r"bevis|evidence|sha|målt|measured", r["quote"], re.I)), None)

    for name, lines in docs.items():
        if name in ("TODO.md", "AGENTS.md", "PREDICTIONS.md"):
            res.questions += _grill_checkmarks(name, lines, res, evidence_rule)
            res.questions += _grill_open_work(name, lines, res)
        res.questions += _grill_promises(name, lines, res)
        if name in ("README.md", "AGENTS.md"):
            res.questions += _grill_commands(name, lines, root, res)

    table = _grill_assumption_table(docs, res)
    res.questions += table if table is not None else _grill_unsourced(docs, res)
    res.questions += _frame(res, root)
    return res


def render(res: GrillResult) -> str:
    lines = [f"POLYMATHIC AGENT — {res.project}", "mode        : grill (M6)",
             f"read        : {', '.join(res.docs_read) or 'nothing'}"]
    if res.docs_absent:
        lines.append(f"absent      : {', '.join(res.docs_absent)}")
    if res.stated_rules:
        lines.append(f"its own rules: {len(res.stated_rules)} found in its documents")
    by = {}
    for q in res.questions:
        by.setdefault(q.kind, []).append(q)
    for kind in ("evidence", "unsourced", "promise", "command", "scope", "drift", "frame"):
        for q in by.get(kind, []):
            if q.basis == "file list":
                lines.append(f"[{q.kind}] (from the list of files, not a quoted line)")
                lines.append(f"    files  : {q.quote}")
            else:
                lines.append(f"[{q.kind}] {q.doc}:{q.line}")
                lines.append(f"    it says: {q.quote}")
            lines.append(f"    Q      : {q.question}")
    for k, v in sorted(res.counts.items()):
        lines.append(f"counted     : {k} = {v}")
    for where, why in res.unchecked:
        lines.append(f"unchecked   : {where} — {why}")
    for where, why in res.notes:
        lines.append(f"note        : {where} — {why}")
    lines.append(f"questions   : {len(res.questions)} "
                 + ", ".join(f"{k}={len(v)}" for k, v in sorted(by.items())))
    lines.append("note        : every question quotes the project's own words, "
                 "except those marked as built on the list of files. "
                 "It is asked, not asserted, and nothing here is a verdict.")
    return show(lines)


def main(argv: list[str]) -> int:
    root = argv[1] if len(argv) > 1 and not argv[1].startswith("-") else "."
    res = grill(root)
    print(json.dumps(res.as_dict(), indent=2) if "--json" in argv else render(res))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
