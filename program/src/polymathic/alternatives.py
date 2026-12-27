"""M3 `alternatives` and M4 `propose`.

M3 generates; it does not adjudicate. Alternatives are not invented per finding
— that would make novelty unmeasurable. Each knowledge entry carries a set of
**moves** that apply to its *class*, and this mode subtracts the moves the
project has already named in its own documents. "Outside the set the project
considered" therefore means "not present in the project's own prose", which any
reader can check, rather than a claim about what was in anyone's head.

The weakness in that, stated in the output rather than hidden: a project that
considered an option and never wrote it down looks identical to one that never
considered it. Reading harder does not fix it (E5).

M4 turns a chosen move into a concrete proposal with the evidence it rests on
and what it would cost. When cost cannot be read from evidence, the proposal is
emitted **marked as cost-unknown** rather than carrying an invented number (E6).

Both modes are read-only (R8) and rank nothing (R1).
"""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field, asdict

from .ask import ask, AskResult, VerdictRefused, VERDICT_TOKENS
from .inside import carry_refusals, list_inside, open_inside, present, reason_for
from .read import SOURCES, read as m1_read
from .show import show

KNOWLEDGE = os.path.join(os.path.dirname(__file__), "..", "..", "knowledge")

# Ranking words. M3 must not order alternatives, so these are refused too.
RANK_TOKENS = ("best", "worst", "recommended", "preferred", "optimal",
               "should instead", "the right way", "ideal choice")

# Words too common to carry evidence that a move was considered.
STOPWORDS = {"that", "this", "with", "from", "into", "them", "then", "than",
             "have", "been", "does", "make", "each", "over", "just", "only",
             "what", "when", "very", "must", "will", "they", "some", "more"}
WINDOW = 300


@dataclass
class Move:
    term: str
    name: str
    description: str
    considered: str           # "named" | "uncertain" | "not-found"
    evidence: str             # where it was named, or why we say it was not


@dataclass
class Proposal:
    term: str
    move: str
    where: str
    change: str
    rests_on: str
    cost: str                 # "unknown" is a legitimate value, never invented


@dataclass
class AltResult:
    project: str
    intent_scope: str
    moves: list = field(default_factory=list)
    proposals: list = field(default_factory=list)
    unchecked: list = field(default_factory=list)
    doc_chars: int = 0

    def as_dict(self) -> dict:
        return asdict(self)


def load_moves(skipped: list | None = None) -> dict:
    """Parse `- \\`name\\` — description` lines out of each knowledge entry."""
    out: dict[str, list[tuple[str, str]]] = {}
    base = os.path.abspath(KNOWLEDGE)
    if not os.path.isdir(base):
        return out
    for fn in sorted(os.listdir(base)):
        if not fn.endswith(".md"):
            continue
        term = fn[:-3]
        text = open(os.path.join(base, fn), encoding="utf-8").read()
        found = re.findall(r"^- `([a-z0-9-]+)` — (.+)$", text, re.M)
        if found:
            out[term] = found
        else:
            # An entry with no parsable moves contributed nothing and said
            # nothing, so a malformed entry looked exactly like an absent one.
            # Found by our own `ask` on this file (CP-P6).
            skipped.append(term)
    return out


def _unchecked_once(res: AltResult, where: str, reason: str) -> None:
    if (where, reason) not in res.unchecked:
        res.unchecked.append((where, reason))


def _add_prose(root: str, rel: str, parts: list, res: AltResult) -> None:
    try:
        with open_inside(root, rel) as fh:
            parts.append(fh.read().lower())
    except (UnicodeDecodeError, OSError) as exc:
        _unchecked_once(res, rel, reason_for(exc, "could not read as UTF-8"))


def _project_prose(root: str, res: AltResult) -> str:
    """Everything the project states about itself, lowercased, concatenated."""
    parts = []
    for _source, candidates in SOURCES:
        for rel in candidates:
            if present(root, rel):
                _add_prose(root, rel, parts, res)
    for rel in ("DECISIONS.md", "PREDICTIONS.md", "docs"):
        try:
            names = list_inside(root, rel) or []
        except OSError as exc:
            _unchecked_once(res, rel, reason_for(exc, "could not list the directory"))
            continue
        for fn in names:
            if fn.endswith(".md"):
                _add_prose(root, f"{rel}/{fn}", parts, res)
    text = "\n".join(parts)
    res.doc_chars = len(text)
    return text


def _considered(move_name: str, description: str, prose: str) -> tuple[str, str]:
    """Has the project named this move in its own words?

    Three states, not two. A verbatim phrase is evidence. Words co-occurring in
    a window is a *hint*, and calling a hint "considered" would be exactly the
    verdict this agent refuses to issue: an earlier binary version credited this
    repository with having considered `remove-and-measure` on the strength of
    "remove" and "measure" landing in one paragraph about recall on unseen code.
    Uncertain matches are reported as uncertain, with the snippet, so the reader
    rules instead of the agent.
    """
    if not prose:
        return "not-found", ("project states nothing readable; cannot tell "
                             "considered from unconsidered")
    phrase = move_name.replace("-", " ")
    if phrase in prose:
        return "named", f"phrase {phrase!r} appears verbatim in the project's documents"

    # Words must co-occur inside one window, not merely exist somewhere in the
    # corpus. An earlier version accepted 'state', 'input', 'that' and 'fails'
    # scattered across a large document set, which makes every big project look
    # like it considered everything: the bigger the docs, the fewer alternatives
    # survive, for reasons of size rather than thought.
    words = [w for w in phrase.split() if len(w) > 3 and w not in STOPWORDS]
    if len(words) >= 2:
        first = words[0]
        for m in re.finditer(re.escape(first), prose):
            lo = max(0, m.start() - WINDOW)
            window = prose[lo:m.start() + WINDOW]
            if all(w in window for w in words):
                snippet = " ".join(window[WINDOW // 2:WINDOW // 2 + 90].split())
                return "uncertain", (f"{words} co-occur within {WINDOW} chars, which "
                                     f"may be coincidence — judge from: ...{snippet}...")
    return "not-found", "not found in the project's own documents (textual test only)"


def alternatives(root: str, framing: str = "neutral") -> AltResult:
    intent = m1_read(root)
    res = AltResult(project=os.path.abspath(root), intent_scope=intent.scope)
    asked: AskResult = ask(root)

    prose = _project_prose(root, res)
    carry_refusals(asked.unchecked, res.unchecked)
    no_moves: list[str] = []
    catalogue = load_moves(no_moves)
    for term in no_moves:
        res.unchecked.append(
            (f"knowledge/{term}.md",
             "entry has no parsable moves, so this class offers no alternatives "
             "— malformed and absent look identical without this line"))
    if not catalogue:
        res.unchecked.append(("knowledge/", "no move catalogue found; M3 has nothing to offer"))
        return res

    terms = sorted({f.term for f in asked.findings})
    if not terms:
        res.unchecked.append(("findings", "M2 named no term, so no class-level moves apply"))

    for term in terms:
        for name, desc in catalogue.get(term, []):
            was, why = _considered(name, desc, prose)
            res.moves.append(Move(term=term, name=name, description=desc,
                                  considered=was, evidence=why))

    if not prose:
        res.unchecked.append(("considered-set",
                              "no project prose read: every move below is 'not considered' "
                              "by default, which is an absence of evidence, not evidence"))
    else:
        res.unchecked.append(("considered-set",
                              "the test is textual: an option considered but never written "
                              "down reads here as never considered (E5, unfixable by reading)"))
    return res


def _refuse(text: str) -> None:
    low = text.lower()
    for tok in VERDICT_TOKENS + RANK_TOKENS:
        if tok in low:
            raise VerdictRefused(f"verdict or ranking token {tok!r} in: {text}")


def propose(root: str, framing: str = "neutral") -> AltResult:
    """M4. Concrete changes as text. Writes nothing (R8)."""
    res = alternatives(root, framing=framing)
    asked = ask(root)
    by_term: dict[str, list] = {}
    for f in asked.findings:
        by_term.setdefault(f.term, []).append(f)

    for mv in res.moves:
        # Only propose what the project has not named. An `uncertain` match is
        # not evidence of consideration, so it stays proposable and carries its
        # doubt into the proposal rather than silently removing it.
        if mv.considered == "named":
            continue
        for f in by_term.get(mv.term, []):
            if f.kind == "frame":
                continue
            change = f"At {f.where}: apply `{mv.name}` — {mv.description}"
            rests = f"{f.basis} (observed by M2, statically)"
            # Cost is read from evidence or declared unknown. Never invented.
            cost = ("unknown: not readable without running the project's own suite"
                    if mv.term in ("rotted-needle", "ceremonial-mechanism",
                                   "green-install-broken-link")
                    else f"one edit in {f.where.split(':')[0]}, no new dependency")
            _refuse(change)
            res.proposals.append(Proposal(term=mv.term, move=mv.name, where=f.where,
                                          change=change, rests_on=rests, cost=cost))
    return res


def render(res: AltResult, mode: str = "alternatives") -> str:
    considered = [m for m in res.moves if m.considered == "named"]
    uncertain = [m for m in res.moves if m.considered == "uncertain"]
    outside = [m for m in res.moves if m.considered == "not-found"]
    lines = [f"POLYMATHIC AGENT — {res.project}",
             f"mode        : {mode} (M3/M4)",
             f"intent      : scope={res.intent_scope}, "
             f"{res.doc_chars} char(s) of stated prose read"]
    for m in outside:
        lines.append(f"[outside the considered set] {m.term} :: {m.name}")
        lines.append(f"    move    : {m.description}")
        lines.append(f"    basis   : {m.evidence}")
    for m in uncertain:
        lines.append(f"[may already be considered — you judge] {m.term} :: {m.name}")
        lines.append(f"    move    : {m.description}")
        lines.append(f"    basis   : {m.evidence}")
    for m in considered:
        lines.append(f"[already named by the project] {m.term} :: {m.name}")
        lines.append(f"    basis   : {m.evidence}")
    for p in res.proposals:
        lines.append(f"[proposal] {p.where} :: {p.move}")
        lines.append(f"    change  : {p.change}")
        lines.append(f"    rests on: {p.rests_on}")
        lines.append(f"    cost    : {p.cost}")
    for where, why in res.unchecked:
        lines.append(f"unchecked   : {where} — {why}")
    lines.append(f"alternatives: {len(res.moves)} ({len(outside)} outside the set, "
                 f"{len(uncertain)} uncertain, {len(considered)} already named)")
    if res.proposals:
        unknown = sum(1 for p in res.proposals if p.cost.startswith("unknown"))
        lines.append(f"proposals   : {len(res.proposals)} ({unknown} with cost unknown)")
    lines.append("note        : nothing here is ranked and nothing is applied. "
                 "Which of these fits is the project's call, not this agent's.")
    return show(lines)


def main_alternatives(argv: list[str]) -> int:
    root = argv[1] if len(argv) > 1 and not argv[1].startswith("-") else "."
    res = alternatives(root)
    print(json.dumps(res.as_dict(), indent=2) if "--json" in argv
          else render(res, "alternatives"))
    return 0


def main_propose(argv: list[str]) -> int:
    root = argv[1] if len(argv) > 1 and not argv[1].startswith("-") else "."
    res = propose(root)
    print(json.dumps(res.as_dict(), indent=2) if "--json" in argv
          else render(res, "propose"))
    return 0


if __name__ == "__main__":
    sys.exit(main_alternatives(sys.argv))
