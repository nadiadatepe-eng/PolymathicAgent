# adversarial

**The question this lens asks.** *If I wanted this to pass while being wrong,
what would I do?* The reader becomes the attacker of the check rather than the
defender of the code.

**Applied to a check.** To defeat a count, keep the count and change the
identity. To defeat a coverage number, shrink the denominator. To defeat a
mutation suite, rename the anchor.

**What it sees that others miss.** The gap between what a check measures and
what it is believed to measure, which is exactly where a defect can live
undisturbed.

**Blind spot.** It assumes an intelligent opponent. Most defects are accidents,
and an accident does not choose the cleverest path — so this lens over-weights
elaborate failure modes and can miss the dull one that actually happens.

**False-positive condition.** If the attack requires access or effort nobody in
this project's situation has, the finding is theatre.
