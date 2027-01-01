# Implementation and contracts

## Local contracts

Use the existing Python standard library and unittest. Type hints and
docstrings stating the contract are required on public functions. Use
`with` for files and argument lists for subprocesses, never `shell=True`.
Preserve causes with `raise ... from err`. Report failures once at the
command boundary. Put comments only where the code cannot show the reason.

## Local replacement for R19

Scripts print progress and problems to stderr. Keep that interface and
report only safe details. There is no logging framework.

## Shared rules

### R03 — Simple, purposeful design and reuse

Prefer focused functions/modules and existing helpers over duplicated logic or
speculative abstractions. Add abstractions or wrappers for demonstrated reuse,
responsibility separation or meaningful readability, not by default. In code
you write or change, prefer plain, linear control flow over deep nesting, dense
one-liners or indirection a reader must trace. Choose new names that state what
the code does, within the project's naming conventions (R01, R04), and avoid
side effects a caller would not expect from the name. Keep truly local behavior
local; share genuinely reusable behavior with the right owner. Do not refactor
unrelated code merely because a reusable pattern was noticed.

Before duplicating task logic, identify suitable existing shared scripts,
libraries and helpers. Verify their contracts and ownership. Do not force reuse.
Using a suitable existing helper for the requested behavior is
normal task work. Refactor proportionately where it directly supports the agreed
task; broader consolidation, including in related code, follows R02. Guidance
adoption is not approval for repository-wide refactoring.

### R04 — Architecture, ownership and public contracts

Respect established package/layer boundaries, imports, naming and lifecycle or
configuration ownership. Keep implementation details out of orchestration or
public interfaces when the architecture already separates those concerns. New
top-level subsystems/extensions need the applicable coordinated wiring, docs and
validation; follow existing extension procedures rather than inventing a layout.
Preserve public APIs, CLI entry points, configuration formats, observable ordering
and package behavior unless the task requires a deliberate change. For such a
change, follow the project's existing deprecation, changelog and versioning
conventions and state the compatibility impact in the handoff. Do not impose a
source-directory layout, service pattern, async design or framework by taste.
Where boundaries are absent, or an existing pattern demonstrably causes defects
or blocks the task, do not extend it: give new or changed code a clear
responsibility and boundary (R03), following the closest consistent existing
convention. Restructure only within agreed scope; propose larger structural
fixes as follow-ups under R02, with evidence of their cost.

Place new code with the code it relates to, under specific names that a text
search finds; do not add catch-all modules such as `utils.py` or `common.py`
where the project has none. Prefer explicit imports and direct references over
names built at runtime, wildcard imports or long re-export chains, unless the
project's design relies on them, such as a plugin registry. Where the layout is
not yet established (the repository may already have files, some structure and
history, but its conventions are few, inconsistent or undocumented, and nothing
outside it depends on its import paths), propose a deliberate layout before
more code accumulates, as a follow-up under R02 rather than within the current
task unless the task is to set up the layout: package and module boundaries by
responsibility, where tests, configuration and documentation live, and the
packaging layout R08 implies, with the reason for each choice. Keep existing
parts that are consistent and deliberate, but not catch-all modules, and
propose moving the rest in commits that move files without changing them, so
version control can follow their history. Once approved, record the layout in
the owning guide; from then on it is the established convention.

For new or changed public functions, methods and classes, provide accurate
docstrings describing the contract in the project's existing convention. For
private ones, add a docstring only when the purpose or constraints are not
obvious from the name and signature. Include purpose, parameters, return values,
meaningful exceptions, side effects and important constraints where relevant; do
not invent behavior or repeat type annotations mechanically. Use module-level
docstrings when a file's responsibility or usage needs explanation, not a
boilerplate header in every file. Explain contracts or reasoning rather than
restating implementation. Whenever you change behavior, a signature or a
contract, update its docstring and every document that describes it in the same
change; a stale docstring is a defect. Do not introduce a docstring tool/style
migration or a repository-wide documentation sweep without separate approval.

Do not add comments that narrate what code does: make the code show it through
names and structure (R03), and put purpose and constraints in docstrings. Add an
inline comment only for a reason neither the code nor a docstring can show, such
as a workaround for a cited external bug or a non-obvious ordering constraint,
and state only that reason. In code you change, remove existing comments that
only narrate it. Tool directives such as `# noqa` are not prose comments.

### R05 — Explicit error handling

Catch specific exceptions for defined recovery, useful context or an application
boundary. Preserve causes, for example with `raise NewError(...) from err`, and
observable failure outcomes. Do not turn unexpected failures into success, silent
`pass`, unexplained defaults or misleading logs. Use existing error-reporting
conventions and avoid leaking sensitive data. Log or report each failure once, at
the boundary that handles it, not at every layer it passes through; logging is
not a substitute for returning or propagating the required outcome. Where the
project logs, follow R19 for what to record and at which severity.

### R06 — Boundary validation and resource handling

Validate relevant external inputs at appropriate boundaries using existing
facilities or the standard library. Use safe APIs for the operations involved;
do not introduce a validation dependency merely to express this principle. Use
context managers or explicit reliable cleanup for resources as appropriate.

Consider security at relevant trust boundaries. Use established safe APIs and
authorization controls where applicable; avoid unsafe handling of untrusted
commands, queries, paths or serialized data. Preserve existing protections and
address security requirements proportionately to the changed behavior and its
exposure. This does not mandate new scanners, tooling or a repository-wide
security overhaul; broader work needs risk-based justification and approval.

### R07 — Accurate Python typing

Use verified type hints for new or changed public APIs where consistent with the
project and supported Python versions. Establish real inputs, outputs, optional
values and errors rather than guessing. Preserve runtime/framework contracts;
annotations must not inadvertently change conversion, introspection or behavior.
Do not add blanket suppressions, misleading types or unrelated annotation sweeps
to hide problems. A new type checker or typing dependency needs its own scope
justification; annotations alone do not prove runtime correctness.
