# Documentation

## Writing here

Use plain language. Keep exact names and explain them once. Describe current
behavior. Keep history in the changelog. Do not add unrequested summaries
or reports. Keep the README focused on the quick start, outputs and
links to the owning docs.

## Shared rules

### R15 — Purposeful documents, navigation and clear prose

Each document needs a clear purpose, audience and scope. Reuse an existing owner
when content fits; justify separate maintenance for a new file without forcing
unrelated subjects together. Do not create documents nobody asked for, such as
task summaries, implementation notes or change reports. Give the handoff in
your reply (R18) and put lasting facts in the owning document. Keep navigation
shallow and new guidance discoverable from an appropriate index.
Propose consolidation/archive/removal of obsolete or
purposeless material only within approved scope. Write concrete, concise prose
without filler or unsupported claims. Preserve technical meaning, terminology,
executable examples, exact required wording and public names; prose cleanup must
not change behavior. Do not mistake every useful short reminder for duplication.

Keep each document on its purpose: include what its readers need, not everything
that is true. Use plain language: short sentences, common words, one idea at a
time. Keep exact technical terms, explaining them on first use for newcomers
rather than replacing them. In setup and beginner documents, favor
understanding: give numbered steps in order, say what each step does and how to
tell it worked, and keep the context a newcomer needs to follow them.

Treat the README as the repository's entrance, not its manual. It holds what a
first-time reader needs to decide whether the repository is for them and to run
it once: what it is, who it is for, a quick start, and links to where each kind
of detail lives. Detail needed only after that first run, or only on one path (a
platform, an option, publishing, edge cases), belongs in its owning document,
and the README links to it. Outside the quick start, a README summary must name
and link its owner (R14). When the README is the repository's only document, it
is the owner; split a topic out only when it gains a distinct reader or a second
document needs to link to it, not because the README grew. A fact stated in both
the README and another document is the signal to check.

Keep the README's links to key entry points and its guide to which document
answers each question. Judge a section by what it helps readers do, not by its
heading. Where a section also lists directories in detail, consolidate only that
inventory in the repository index (R21) and link to it. Do not copy the document
descriptions into the index. Shared links and brief summaries that point to
their owner are fine where they serve different readers (R14). Keep existing
links working when a heading changes.
