"""Project text on its way to a terminal.

A quote, a file name or a needle name can hold bytes the terminal obeys: colour
and cursor codes, a line break that forges a line of this report, or a
direction override that makes text read as something else. They are shown as
escapes instead. JSON output does not pass through here; json escapes it.
"""

from __future__ import annotations

import ast
import re
import warnings

# C0, DEL, C1, line and paragraph separators, bidirectional embeddings,
# overrides and isolates, and the lone surrogates that stand for undecodable
# bytes in a file name, which would otherwise crash the print.
_UNSAFE = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069"
                     "\ud800-\udfff]")


def visible(text: str) -> str:
    return _UNSAFE.sub(lambda m: m.group().encode("unicode_escape").decode("ascii"),
                       text)


def show(lines: list[str]) -> str:
    """Join the lines of a report. The breaks between them are the report's own;
    a break inside one came from the project and is escaped."""
    return "\n".join(visible(line) for line in lines)


def parse_quietly(src: str) -> ast.Module:
    """ast.parse without its warnings, which print project text to stderr."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return ast.parse(src)
