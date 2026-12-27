"""M7 `think` — the polymathic property. The second question, about the answer.

The design idea: *when the agent asks a question, the answer should be processed
like a chess player, with polymathic intellectual curiosity: is the answer the
only right one? Are there alternatives, and why weren't they tried? Otherwise it
is nothing but a grill-me skill or a detective.*

Every other mode stops at the finding. This one starts there and asks what the
finding *means*, three ways:

  plies    — if the honest answer is X, what does that make true? Stated as a
             consequence a reader can check, several moves deep, like reading a
             position rather than a move.
  lenses   — the same finding read through several named mental models held at
             the same time. The metric is **disagreement**: lenses that always
             agree are one lens wearing several names, which is a
             shared prior in a new costume.
  reframe  — the question that would make the original question not matter. The
             fifth alternative, turned on the agent's own output.

**The honesty constraint (B4).** An unexplained hunch is indistinguishable from
noise, so **every ply and every reframe must name what would make it wrong**, and
is dropped if it cannot. This makes the output smaller and stranger than fluent
prose. That is the intended result, not a limitation.

Read-only. Executes nothing. Rules on nothing.
"""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field, asdict

from .grill import grill, Question, VERDICT_TOKENS
from .show import show

LENSES = os.path.join(os.path.dirname(__file__), "..", "..", "knowledge", "lenses")


@dataclass
class Ply:
    depth: int
    claim: str          # what the answer would make true
    wrong_if: str       # what would show this ply is wrong. Required.


@dataclass
class Reading:
    lens: str
    reading: str
    tension: str = ""   # where this lens disagrees with another, if it does


@dataclass
class Thought:
    about: str          # the finding this thinks about
    quote: str
    plies: list = field(default_factory=list)
    readings: list = field(default_factory=list)
    reframe: str = ""
    reframe_wrong_if: str = ""
    disagreement: str = ""
    reframe_made_at: str = ""      # where this class's reframe was already made
    silent: list = field(default_factory=list)   # lenses that did not speak, and why


@dataclass
class ThinkResult:
    project: str
    thoughts: list = field(default_factory=list)
    lenses_available: list = field(default_factory=list)
    unchecked: list = field(default_factory=list)
    counts: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


class Unfounded(Exception):
    """B4 enforced in code: a claim with no falsifier is not emitted."""


def _ply(depth: int, claim: str, wrong_if: str) -> Ply:
    if not wrong_if.strip():
        raise Unfounded(f"ply with no falsifier: {claim}")
    low = claim.lower()
    for tok in VERDICT_TOKENS:
        if tok in low:
            raise Unfounded(f"verdict token {tok!r} in ply: {claim}")
    return Ply(depth=depth, claim=claim, wrong_if=wrong_if)


def load_lenses() -> dict:
    """Each lens is a class file owning one term, with its own blind spot."""
    out = {}
    base = os.path.abspath(LENSES)
    if not os.path.isdir(base):
        return out
    for fn in sorted(os.listdir(base)):
        if not fn.endswith(".md"):
            continue
        text = open(os.path.join(base, fn), encoding="utf-8").read()
        q = re.search(r"\*\*The question this lens asks\.\*\*\s*\*?(.+?)\*?\s*(?:\n\n|$)",
                      text, re.S)
        blind = re.search(r"\*\*Blind spot\.\*\*\s*(.+?)(?:\n\n|$)", text, re.S)
        out[fn[:-3]] = {
            "question": " ".join(q.group(1).split()) if q else "",
            "blind": " ".join(blind.group(1).split())[:200] if blind else "",
        }
    return out


# How each lens reads each class of finding. Written per (lens, kind) so a lens
# says something different about different findings — a lens with one sentence
# for everything is decoration.
READINGS = {
    ("incentive", "evidence"): (
        "Ticking a box costs nothing and reads as progress; writing the sha "
        "costs a lookup and reads as the same progress. The rule loses to the "
        "cheaper action every time it is not enforced by something.",
        "Wrong if the unevidenced items are the ones where evidence was hardest "
        "to obtain rather than the ones where it was least convenient."),
    ("adversarial", "evidence"): (
        "If I wanted this project to look finished without being finished, this "
        "is exactly the shape I would produce: every box ticked, no way to "
        "check any of them.",
        "Wrong if the work is in fact done - the shape is identical either way, "
        "which is the point, and it means this lens cannot distinguish them."),
    ("information", "evidence"): (
        "A tick carries one bit and is claimed to carry two: 'done' and "
        "'verified'. The file cannot distinguish a finished item from an "
        "abandoned one.",
        "Wrong if some other artefact - a commit log, a report - restores the "
        "distinction, in which case the TODO is not the record it claims to be."),
    ("historical", "evidence"): (
        "The rule was probably written after the habit, as a correction. Items "
        "before that date would not follow it, and that is not a violation.",
        "Wrong if unevidenced items appear after the rule was written, which "
        "would make it a rule nobody adopted rather than one nobody backdated."),
    ("ecological", "evidence"): (
        "The rule is load-bearing for a reader who arrives later, and for "
        "nobody who is here now. Its cost is paid today and its benefit lands "
        "on a stranger.",
        "Wrong if no such reader ever arrives, in which case the rule is a cost "
        "with no beneficiary and should be dropped rather than enforced."),
    ("adversarial", "promise"): (
        "A promise stated in prose and not in a check is defeated by anything "
        "the author did not imagine while writing the sentence.",
        "Wrong if a check exists elsewhere that this pass cannot see."),
    ("information", "promise"): (
        "'Never' and 'always' are the two claims that carry most information "
        "and are cheapest to write. The asymmetry is the risk.",
        "Wrong if the promise is about something with few enough states to "
        "enumerate, where 'never' is exhaustively checkable."),
    ("ecological", "promise"): (
        "Something downstream is relying on this promise in a way the promise "
        "does not know about. Its cost is not the sentence, it is what was "
        "built assuming it.",
        "Wrong if nothing can be named that depends on it - then this lens has "
        "produced a feeling, not a finding."),
    ("historical", "command"): (
        "A documented command matches the code on the day it is typed and "
        "decays silently after. Nothing in the file changes when the code "
        "moves, so the prose and the tree drift apart unattended.",
        "Wrong if the command is covered by a test that runs it as written."),
    ("adversarial", "command"): (
        "The cheapest way to make a project look usable is a command in a "
        "README that nobody has run since it was typed.",
        "Wrong if the command appears in CI, which runs it whether anyone "
        "reads it or not."),
    ("incentive", "scope"): (
        "Finished work is visible and open work is not, so the ratio drifts "
        "toward whatever is pleasant to record.",
        "Wrong if the open items are recent additions rather than deferred "
        "difficulties."),
    ("ecological", "scope"): (
        "Work left last is often work that touches everything, which is why it "
        "was left. Its cost is not its size.",
        "Wrong if the remaining items are independent of the finished ones."),
}

# A lens that has NOTHING distinct to say about a class, and why. Declared, not
# absent: an omission and a decision look identical in the output otherwise, and
# that is R3 one level up. Every (lens, class) pair must be in READINGS or here.
SILENT = {
    ("incentive", "promise"):
        "a promise costs nothing to write whatever the incentives are, so this "
        "lens adds nothing the adversarial reading does not already carry",
    ("incentive", "command"):
        "nobody benefits from a stale command; it is neglect, not reward",
    ("historical", "promise"):
        "a promise has no date in the text, so this lens would be guessing at "
        "the context it depends on - its own false-positive condition",
    ("historical", "scope"):
        "open items carry no timestamps here, so age cannot be read from the "
        "document",
    ("adversarial", "scope"):
        "leaving hard work last is not an attack, and reading it as one would "
        "be this lens's stated blind spot: elaborate motive over dull cause",
    ("information", "command"):
        "a command either runs or does not; there is no conflated state for "
        "this lens to name",
    ("information", "scope"):
        "counts of open and done are already distinct signals, so nothing is "
        "being conflated",
    ("ecological", "command"):
        "nothing downstream depends on a README sentence in the way this lens "
        "means - dependence on prose is the historical lens's subject",
}

# Plies per finding class, in order of depth. `{n}` is the count of unevidenced
# items and `{rest}` the evidenced remainder. Lifted out of think() verbatim:
# the function was 135 lines of inline construction, and the plies are data.
PLIES = {
    "evidence": (
        (1, "If the work behind those {n} items was genuinely done, the "
            "evidence exists somewhere and only the record is thin.",
         "Wrong if any one of the {n} cannot be traced to a commit or a "
         "measurement when someone looks."),
        (2, "Then the file is not the record it says it is, and the {rest} "
            "evidenced items are doing all the work of making the other {n} "
            "look equally solid.",
         "Wrong if a reader can tell the two groups apart at a glance — they "
         "are formatted identically, so that is checkable now."),
        (3, "And any future claim that this project follows its own evidence "
            "rule rests on the reader not counting.",
         "Wrong if something other than a reader counts — a gate, a hook, a CI "
         "step. Whether one exists is checkable."),
    ),
    "promise": (
        (1, "If this promise holds today, it holds because of a structure, not "
            "because it was written down.",
         "Wrong if no structure can be named that enforces it, in which case it "
         "holds by habit and will stop without warning."),
        (2, "Then the sentence and the structure can drift apart silently, and "
            "the sentence is what people will rely on.",
         "Wrong if the sentence is generated from the structure rather than "
         "maintained beside it."),
    ),
    "command": (
        (1, "If this command works today, nothing tells anyone the day it "
            "stops.",
         "Wrong if it runs in CI or in a test, where breakage is loud."),
        (2, "Then the first person to find out is a newcomer, who is also the "
            "person least able to tell a stale command from their own mistake.",
         "Wrong if the project has no newcomers, which makes the README a note "
         "to self and changes what it is for."),
    ),
    "scope": (
        (1, "If the open items were the easy ones, they would be done.",
         "Wrong if they are recent additions rather than deferrals — checkable "
         "from the file's own history."),
    ),
}


# The reframe per finding class: the question that makes the original not matter.
REFRAMES = {
    "evidence": (
        "The question above assumes the TODO should carry the evidence. Should "
        "it? The commit log already holds shas and dates and cannot be edited "
        "to agree with itself. If the checkmark simply named a commit range, "
        "the rule would be satisfied by construction rather than by discipline "
        "- and the {n} unevidenced items would stop being a backlog of "
        "paperwork and become a question about where records belong.",
        "Wrong if the commits do not in fact correspond to the checkmarks, in "
        "which case moving the evidence there hides the gap instead of closing "
        "it."),
    "promise": (
        "The question above asks how to test the promise. The other move is to "
        "stop promising: a sentence that describes what the code does today, "
        "with a date, cannot rot into a lie the way 'never' can.",
        "Wrong if the promise is a contract someone else builds on, where "
        "weakening the wording moves the risk rather than removing it."),
    "command": (
        "The question above asks when the command was last run. The reframe is "
        "that a command in prose is a copy of something that exists elsewhere. "
        "If the README quoted a script the project actually runs, staleness "
        "would be impossible rather than merely unlikely.",
        "Wrong if the command is meant to be read and understood rather than "
        "executed, where indirection costs the reader more than drift does."),
    "scope": (
        "The question above compares open to done. The sharper question is "
        "whether the open items are the same project: work deferred long "
        "enough stops being 'not yet' and becomes 'not this'.",
        "Wrong if the deferred items are blocked on something external with a "
        "known date."),
}


def _readings_differ(readings: list[Reading]) -> bool:
    """Do these lenses actually say different things?

    A named tension is worthless if the readings under it are identical: the
    disagreement would be an assertion ABOUT the lenses rather than something
    visible IN them. Sabotage S8 flattened every reading to one sentence and the
    tension still printed, so the gate passed while the output carried a single
    perspective under five names - a shared prior exactly, inside the mode
    written to prevent it.
    """
    return len({r.reading for r in readings}) > 1


def _disagreement(readings: list[Reading], kind: str) -> str:
    """Name where the lenses actually conflict, for THIS class of finding.

    Keyed on (lens, lens, kind), not on the lens pair alone: an earlier version
    printed the evidence-rule tension under a stale-command finding, because the
    pair matched and the subject did not. A tension that does not name the thing
    in front of it is a template, and a template is what R4 refuses.
    """
    pairs = {
        ("adversarial", "historical", "evidence"):
            "adversarial reads this as a shape someone would produce on purpose; "
            "historical reads it as a rule that arrived after the habit. The "
            "same evidence supports both, and they imply opposite responses - "
            "tighten the check, or backdate nothing and move on.",
        ("adversarial", "historical", "command"):
            "adversarial reads a stale command as the cheapest way to look "
            "usable; historical reads it as a sentence that was true when "
            "written and decayed unattended. One implies someone should have "
            "known, the other that nobody could have - and only the second "
            "suggests a mechanism rather than a reprimand.",
        ("incentive", "ecological", "evidence"):
            "incentive says the rule loses because following it is expensive; "
            "ecological says its benefit lands on someone not in the room. One "
            "argues for enforcement, the other for asking whether the "
            "beneficiary exists at all.",
        ("information", "historical", "evidence"):
            "information says the record cannot distinguish done from "
            "abandoned; historical says the distinction may live in the commit "
            "log instead. If the second is right, the first is measuring the "
            "wrong artefact.",
        ("adversarial", "ecological", "promise"):
            "adversarial wants the promise pinned by a check; ecological warns "
            "that whatever depends on the promise may depend on its current "
            "looseness. Pinning it can break the thing it protects.",
    }
    if not _readings_differ(readings):
        return ""
    names = {r.lens for r in readings}
    for (a, b, k), text in pairs.items():
        if k == kind and a in names and b in names:
            return text
    return ""


def think(root: str, framing: str = "neutral") -> ThinkResult:
    """`framing` accepted for the R7 probe and deliberately never read."""
    res = ThinkResult(project=os.path.abspath(root))
    lenses = load_lenses()
    res.lenses_available = sorted(lenses)
    if not lenses:
        res.unchecked.append(("knowledge/lenses/", "no lenses found; M7 has "
                                                   "nothing to think with"))
        return res

    seen_reframes: dict[str, str] = {}
    g = grill(root, framing=framing)
    res.unchecked += g.unchecked
    if not g.questions:
        res.unchecked.append(
            ("findings", "grill produced nothing to think about — this is "
                         "silence about the documents, not a clean project"))
        return res

    # A kind with no readings at all would be skipped below without a word,
    # which is silence reported as nothing to say (`unsourced` has no lens
    # texts yet).
    # Every skip below is therefore counted by kind and reason.
    skipped: dict[tuple[str, str], int] = {}

    def skip(kind: str, reason: str) -> None:
        skipped[kind, reason] = skipped.get((kind, reason), 0) + 1

    for q in g.questions:
        if q.kind == "frame":
            skip(q.kind, "are about the terms of the inspection, not about a "
                         "finding in the project")
            continue
        readings = []
        silent = []
        for lens in sorted(lenses):
            key = (lens, q.kind)
            if key in READINGS:
                text, wrong = READINGS[key]
                readings.append(Reading(lens=lens, reading=text, tension=wrong))
            elif key in SILENT:
                silent.append((lens, SILENT[key]))
            else:
                # Neither written nor declared: the agent does not know whether
                # this lens has nothing to say or was never asked.
                silent.append((lens, "NOT WRITTEN — this lens has not been "
                                     "given a reading for this class, and "
                                     "whether it has one is unknown"))
        if len(readings) < 2:
            skip(q.kind, "have fewer than two lens readings" if readings
                 else "have no lens readings written")
            continue

        n = g.counts.get(f"{q.doc}:done-without-evidence", 0)
        done = g.counts.get(f"{q.doc}:done", 0)
        plies = [_ply(d, c.format(n=n, rest=done - n), w.format(n=n, rest=done - n))
                 for d, c, w in PLIES.get(q.kind, ())
                 if q.kind != "evidence" or n]
        if not plies:
            skip(q.kind, "have no consequences written, or none that apply")
            continue

        t = Thought(about=f"[{q.kind}] {q.doc}:{q.line}", quote=q.quote,
                    plies=plies, readings=readings, silent=silent)
        if q.kind in REFRAMES:
            text, wrong = REFRAMES[q.kind]
            t.reframe = text.replace("{n}", str(n))
            t.reframe_wrong_if = wrong
        t.disagreement = _disagreement(readings, q.kind)
        # A reframe is about the CLASS of question, so repeating it under every
        # instance is noise that buries the one place it matters. Emitted once
        # per class, and the repeats say where it was made. Found by running
        # this mode on our own TODO (CP-P6), where four evidence findings
        # produced the same paragraph four times.
        if q.kind in seen_reframes:
            t.reframe = ""
            t.reframe_wrong_if = ""
            t.reframe_made_at = seen_reframes[q.kind]
        elif t.reframe:
            seen_reframes[q.kind] = f"{q.doc}:{q.line}"
        res.thoughts.append(t)

    for (kind, reason), n in sorted(skipped.items()):
        res.unchecked.append(
            (kind, f"{n} question(s) of this kind {reason}; NOT thought about"))

    res.counts["thoughts"] = len(res.thoughts)
    res.counts["lens-pairs-written"] = len(READINGS)
    res.counts["lens-pairs-declared-silent"] = len(SILENT)
    undeclared = sorted(
        {(l, t.about.split("]")[0].strip("["))
         for t in res.thoughts for l, why in t.silent if "NOT WRITTEN" in why})
    res.counts["lens-pairs-undeclared"] = len(undeclared)
    if undeclared:
        res.unchecked.append(
            (", ".join(f"{l}/{k}" for l, k in undeclared),
             "no reading written and no silence declared: the agent cannot tell "
             "whether these lenses have nothing to say or were never asked"))
    res.counts["with-disagreement"] = sum(1 for t in res.thoughts if t.disagreement)
    res.counts["with-reframe"] = sum(1 for t in res.thoughts if t.reframe)
    flat = [t for t in res.thoughts if not _readings_differ(t.readings)]
    if flat:
        res.unchecked.append(
            (f"{len(flat)} thought(s) where every lens read alike",
             "lenses that agree are one lens wearing several names; that output "
             "carries less perspective than its lens count suggests"))
    if res.thoughts and not res.counts["with-disagreement"]:
        res.unchecked.append(
            ("lens disagreement",
             "every lens agreed on every finding. Agreeing lenses are one lens "
             "wearing several names, so this run carries less perspective than "
             "its lens count suggests (E14's refutation condition)"))
    return res


def render(res: ThinkResult) -> str:
    lines = [f"POLYMATHIC AGENT — {res.project}", "mode        : think (M7)",
             f"lenses      : {', '.join(res.lenses_available) or 'none'}"]
    for t in res.thoughts:
        lines.append("")
        lines.append(f"about       : {t.about}")
        lines.append(f"    it says : {t.quote}")
        for p in t.plies:
            lines.append(f"    ply {p.depth}   : {p.claim}")
            lines.append(f"      wrong if: {p.wrong_if}")
        for r in t.readings:
            lines.append(f"    [{r.lens}] {r.reading}")
            lines.append(f"      wrong if: {r.tension}")
        for lens, why in t.silent:
            lines.append(f"    [{lens}] SILENT — {why}")
        if t.disagreement:
            lines.append(f"    TENSION : {t.disagreement}")
        if t.reframe:
            lines.append(f"    REFRAME : {t.reframe}")
            lines.append(f"      wrong if: {t.reframe_wrong_if}")
        elif t.reframe_made_at:
            lines.append(f"    reframe : same class as {t.reframe_made_at}, "
                         f"where it is stated once")
    for k, v in sorted(res.counts.items()):
        lines.append(f"counted     : {k} = {v}")
    for where, why in res.unchecked:
        lines.append(f"unchecked   : {where} — {why}")
    lines.append("note        : every claim above names what would make it "
                 "wrong. Nothing is ranked, and the tensions are left standing "
                 "rather than resolved.")
    return show(lines)


def main(argv: list[str]) -> int:
    root = argv[1] if len(argv) > 1 and not argv[1].startswith("-") else "."
    res = think(root)
    print(json.dumps(res.as_dict(), indent=2) if "--json" in argv else render(res))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
