# unfalsifiable gate

**Class.** A check that cannot go red under any input, while occupying the place
in the process where a check is supposed to be.

**The question it asks.** *Under what input does this file exit non-zero?* If no
answer exists, the file is documentation of an intention, not a check.

**Shapes it takes.** A gate module with no `__main__`, so nothing runs when it is
invoked. A test that asserts nothing. A loop with no body over a list that is
always empty. An `except: pass` around the only assertion. A subprocess whose
return code is never read.

**False-positive condition.** Four, and every one of them was violated by our
own detector before the holdout of 2026-08-20 forced them to be honoured:

1. A library of helpers imported by a real runner is not a gate, and has no
   business having a `__main__`. A file that *is* run by a suite is falsifiable
   through its caller.
2. A file a test runner collects (`test_*` functions, a `Test*` class, a pytest
   or unittest import) needs no `__main__`.
3. A script that does its work at module level runs the moment it is executed,
   so it needs no `__main__` either — including one named `test_*` by convention
   that is really a bootstrap tool.
4. `except: pass` is not this class unless it swallows an **assertion**. Guarding
   an optional import, or a callback that must not break execution, is ordinary
   defensive code, and stretching the term over it is judging someone's error
   handling under a name that does not fit.

**Measured cost of ignoring them.** On six external repositories the detector
first reported 4 of 6 as having unfalsifiable gates. Honouring these four
conditions took it to **1 of 6** and refuted the project's own central claim.
The conditions were written here before the detector existed; the code simply
did not implement them.

**Why it survives review.** It is green, and green is what reviewers look for. It
fails only in the one direction nobody tests: the direction where it should have
failed.

**Moves.** Responses that apply to this class. They are not ranked,
and not all of them fit any given project.

- `sabotage` — Break what the gate guards and confirm it goes red, then restore. A gate never seen red has not been verified, only run.
- `assert-the-count` — Assert the number of things checked, not only their properties. A loop over an empty list passes every property test in it.
- `delete-it` — Remove the gate and see whether anything notices. A gate nobody would miss was reporting on nothing.
- `move-the-check-to-the-caller` — If a helper cannot be run alone, let the runner that imports it own the assertion, so one place can go red.
- `state-the-input-that-fails` — Write, in the file, the input under which it exits non-zero. If none can be written, that is the finding.
