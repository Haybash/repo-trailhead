# Testing

### R09 — Meaningful tests of behavior

Use the existing test organization, fixtures and lifecycle conventions. If no
suitable test setup exists, disclose the gap and propose a scoped approach;
introducing infrastructure requires approval under R02. If the project has no
snapshot or golden-file convention, propose one under R02 before adding snapshot
tests. Assert observable outcomes, not merely that an action ran or a mock was
called when that does not establish the contract. Add or update relevant
coverage for changed behavior in the existing setup, including important failure
behavior when applicable. Keep tests deterministic and isolated: unless the
existing setup deliberately controls them, do not depend on real network access,
wall-clock time, timezone or locale, unseeded randomness, sleeps, test order,
machine-specific environment variables or paths, or shared mutable state, and
create files only in temporary directories.

Before adding a test or case, identify the meaningful behaviour or realistic
regression it protects against and check whether existing tests already cover
it. If it adds no meaningful protection, omit it. Extend an existing test when
cases share a contract and failures remain easy to identify. Create a separate
focused test when no existing test fits or when setup or expected outcomes
differ enough to obscure a failure. A cosmetic review comment alone requires
no new test.

Include negative checks where they meaningfully verify the affected contract:
relevant invalid/boundary inputs, rejected operations and failure outcomes.
Assert the intended rejection, error or state/resource effects, not merely that
any exception occurred. Derive expectations from approved requirements and
contract evidence. If missing context materially affects the expected behavior
or feasibility of relevant negative coverage, ask the requirement owner rather
than inventing outcomes; do not ask about every omitted case.

Check other inputs and code paths governed by the same rule. Fix and test
confirmed instances within the agreed scope together. Raise wider changes
under R02.

For new or changed reusable helpers, scripts, plugins and libraries, add or update
appropriate unit-level coverage of input/output contracts, relevant side effects
and failure behavior in the existing setup, unless existing tests already
establish that contract (name them). Use integration or other suitable coverage
where isolation would not meaningfully establish correctness; explain the choice
and material gaps. Unit tests alone do not prove integration or end-to-end
validity.

Before refactoring code in the agreed scope whose current behavior is not
meaningfully tested, capture that behavior with focused characterization tests
where feasible. They record existing behavior, not correctness: flag behavior
that looks wrong rather than canonizing it as intended. After the refactor, keep
those that verify meaningful contract behavior as regression tests and drop those
that pin only incidental details. A characterization test that fails after the
refactor signals a behavior change: handle it under R10 rather than dropping it.
Use existing golden-file or snapshot-test conventions where present, keep stored
outputs small and contract-relevant, and normalize nondeterministic values such
as timestamps and generated identifiers. If current behavior cannot be captured,
keep the refactor minimal or obtain a scope decision under R02.

Do not mandate a separate test for every function, script or trivial wrapper, a
blanket new class of tests, a coverage percentage or a framework migration without
requirements. Judge adequacy by meaningful contract and risk coverage, which
existing higher-level tests may already provide; this is not an exemption from
testing meaningful behavior.

Apply these expectations to requested new or changed behavior. Do not retrofit
the entire repository merely because guidance was adopted. Legacy gaps outside
that scope are follow-up candidates, not automatic work; broader remediation
needs separate bounded approval under R02. Preserve applicable stronger approved
local requirements.

At handoff, identify unfinished tests, what remains to complete them and which
tests were not run, with reasons.
