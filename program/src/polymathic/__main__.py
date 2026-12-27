"""CLI entry point. `python3 -m polymathic <mode> [path]`.

One dispatch table, one help text. Modes arrive as they are built; a mode that
does not exist yet says so rather than silently doing nothing.
"""

from __future__ import annotations

import sys

from . import alternatives as m34
from . import attack as m5
from . import ask as m2
from . import grill as m6
from . import read as m1
from . import think as m7
from . import survey as m0

MODES = {
    "grill": m6.main,
    "think": m7.main,
    "survey": m0.main,
    "read": m1.main,
    "ask": m2.main,
    "alternatives": m34.main_alternatives,
    "propose": m34.main_propose,
    "attack": m5.main,
}

PLANNED: list[str] = []


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print("polymathic <mode> [path] [--json]")
        print("  built  : " + ", ".join(sorted(MODES)))
        if PLANNED:
            print("  planned: " + ", ".join(PLANNED) + " (not built yet)")
        print("  START WITH `grill`, then `think`: grill asks, think works out "
              "what the answer would mean.")
        print("  `survey` states the denominator the code-reading modes count "
              "over.")
        print("  attack only audits from the command line: it runs nothing and "
              "changes nothing, and --apply is refused.")
        print("  every mode is read-only.")
        return 0
    mode = argv[1]
    if mode in PLANNED:
        print(f"mode '{mode}' is not built yet — CP-P4 onward. "
              f"Reporting that, rather than returning an empty result.")
        return 2
    if mode not in MODES:
        print(f"unknown mode '{mode}'. built: {', '.join(sorted(MODES))}")
        return 2
    return MODES[mode](argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
