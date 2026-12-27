# dead override

**Class.** A value the caller can set that the code stores and never reads, so
the knob turns and nothing moves.

**The question it asks.** *Where is this value read?* Assignment is not use, and
a parameter threaded through three layers into a field nobody consults is a
promise the interface does not keep.

**Shapes it takes.** A configuration field written in a constructor and never
referenced. A CLI flag parsed into a variable used nowhere. An environment
variable read into a struct member consulted by no branch. A precision or
threshold argument that changes no output.

**False-positive condition.** Values read by reflection, by name from a
serialised config, or by an external process reading the same struct are used —
just not visibly. Say so rather than assuming absence.

**Why it survives review.** The interface documents the knob, and the
documentation is honest about intent. Only measurement shows the knob is not
connected.

**Moves.** Responses that apply to this class. They are not ranked,
and not all of them fit any given project.

- `read-it-or-remove-it` — Either connect the value to a branch or delete the parameter; an unconnected knob is a false promise in the interface.
- `assert-the-effect` — Test that two different values produce two different outputs. If they do not, the parameter is decorative.
- `fail-on-unknown-config` — Reject configuration keys nothing reads, so a dead knob is loud at startup rather than silent forever.
- `document-the-indirect-read` — If it is read by reflection or by another process, say where, since no reader can see that from the code.
