# rotted needle

**Class.** A deliberate fault, planted to prove a detector works, that no longer
applies to the code it points at, reported as SKIP and read as "fine".

**The question it asks.** *When did this needle last actually get planted, and
what did the detector do that time?* A needle never successfully applied has
proven nothing, however long it has been in the suite.

**Shapes it takes.** A mutation harness matching a string that a refactor
renamed. A patch whose context lines no longer exist. A test fixture pointing at
a deleted symbol. Anything that distinguishes "the detector passed the test" from
"the test never ran" only in output nobody reads.

**False-positive condition.** A needle skipped for a *stated and current*
reason — an unsupported platform, a feature behind a flag — is not rotted. The
class is about skips whose reason has expired.

**Why it survives review.** SKIP is not red. A suite of thirty needles with four
rotted still prints a reassuring summary line.

**Detection cost.** This class is usually invisible without execution: the text
looks correct, and only applying the mutation shows it no longer bites.

**Moves.** Responses that apply to this class. They are not ranked,
and not all of them fit any given project.

- `assert-the-plant` — Fail when a needle cannot be applied, instead of reporting SKIP. An unplantable needle proved nothing.
- `count-the-reds` — Require that each needle produced a red at least once, and print when it last did.
- `anchor-on-structure` — Match on the AST or a symbol rather than a string, so a rename does not silently disarm the needle.
- `expire-the-skip` — Give every allowed skip a stated reason and a date; an expired reason becomes a failure.
