# green install, broken link

**Class.** A success exit code over a state that cannot work, where the tool
being invoked reports on its own action rather than on the resulting state.

**The question it asks.** *What did this command verify, as opposed to perform?*
Most installers verify that they finished, not that what they produced resolves.

**Shapes it takes.** A package manager resolving a path spelling that produces a
link to nowhere. A build emitting an artifact nothing can load. A migration
reporting success over a schema no query matches. A symlink created to a target
that does not exist.

**False-positive condition.** A state that is broken only for a use case the
project does not have is not this. Hold the link against what the project
actually loads, and name that use.

**Why it survives review.** Exit code 0 is the strongest reassurance a pipeline
can emit, and it is a statement about the command, not about the world.

**Moves.** Responses that apply to this class. They are not ranked,
and not all of them fit any given project.

- `verify-the-state-not-the-command` — Check that the produced thing loads or resolves, rather than that the producing command returned zero.
- `load-it-once` — Import, open or resolve the artifact immediately after creating it, in the same run.
- `compare-against-a-known-good` — Hash or diff the result against a state known to work, so 'succeeded' has a referent.
- `name-the-use-it-must-support` — State which use the link must serve; broken for an unused purpose is not broken.
