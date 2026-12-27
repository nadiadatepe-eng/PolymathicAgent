# ceremonial mechanism

**Class.** Machinery whose removal changes no observable output, retained
because its presence is read as diligence.

**The question it asks.** *If I deleted this and ran everything, what would
differ?* If the honest answer is "nothing", the mechanism is ceremonial
regardless of how sophisticated it is.

**Shapes it takes.** A dependency whose result is discarded or stubbed. A cache
that is written and never read. A validation whose result feeds nothing. A gate
that checks a string appears rather than that the claim holds — the ceremonial
form of a gate, and the hardest to see, because it *is* the reviewing apparatus.

**False-positive condition.** Machinery with an effect outside the observed
surface — a security control, an audit trail, an assertion that has simply never
fired — is not ceremonial. Absence of an effect *in the outputs you happened to
look at* is not absence of effect. State which outputs were observed.

**Why it survives review.** Removing it feels like a loss of rigour, and nobody
is rewarded for measuring that it does nothing.

**Moves.** Responses that apply to this class. They are not ranked,
and not all of them fit any given project.

- `remove-and-measure` — Delete it, run everything, and diff the observable output. Nothing different means nothing done.
- `stub-it-to-a-constant` — Replace it with a fixed return and compare byte-for-byte; cheaper than deletion and equally decisive.
- `name-the-observed-surface` — State which outputs were compared. 'No effect' is only meaningful against a named surface.
- `keep-it-and-say-why` — If the effect is outside the observed surface, record that reason where the next reader will look.
