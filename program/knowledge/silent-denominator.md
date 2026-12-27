# silent denominator

**Class.** A count that shrinks rather than reporting that it is short, so a
ratio stays high by losing its denominator instead of gaining a numerator.

**The question it asks.** *What was in the denominator that is no longer there,
and where is that number printed?*

**Shapes it takes.** Files skipped for being unreadable, then omitted from the
total. A `for` loop with a `continue` that does not increment a "skipped"
counter. A percentage computed over rows that survived a filter, reported as if
over all rows. A coverage figure over the files a parser could parse.

**False-positive condition.** A deliberately scoped denominator is not this, if
the scope is *stated in the same output as the number*. The defect is the
silence, not the filtering.

**Why it survives review.** The number goes up, and nothing in the output
contradicts it. It reads as improvement.

**Moves.** Responses that apply to this class. They are not ranked,
and not all of them fit any given project.

- `print-both-numbers` — Report checked and skipped side by side, so a ratio cannot improve by losing its denominator.
- `fail-on-skip` — Make a skip an error unless it is explicitly allowed, inverting the default from silence to noise.
- `name-each-skip` — List the skipped items rather than counting them; a count hides which ones and why.
- `freeze-the-denominator` — Record the expected total separately and compare, so a shrinking population is visible as a mismatch.
