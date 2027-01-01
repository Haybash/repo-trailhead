# Feature scope

### R22 — Adding and retiring features

Before designing a feature, option or parallel workflow, identify who needs
to do what and check whether they can already do it. If an existing setting
gives the same consumers the same result, use it instead of adding a second
configuration flag.

Add behavior only for a concrete unmet need. Compare reuse, extension and
simplification with a separate path for that same need. Prefer adapting
or reusing existing behavior when it fits (R03–R04).
Weigh ongoing user effort, implementation upkeep, dependencies, testing,
documentation and compatibility against the benefit. Keep optional behavior
isolated where practical. Avoid speculative switches, extension points and
abstractions.

Explain any meaningful overlap that must remain. For example, keep the old
flag alongside the new setting if a supported client can use only the flag.
For each temporary flag, workaround or compatibility path, record its purpose
and a verifiable retirement condition where the path is maintained. Review
the flag for retirement when the support policy drops the last client that
needs it. Meeting the condition alone never authorizes removal.

At completion (R18), check what the change supersedes. Limit the review
to the affected behavior and its consumers. Trace the code, interfaces,
configuration, flags, scripts and dependencies involved. For example, follow
the old flag from the public interface through its wrapper to the setting
it controls. Check the tests, documentation and examples for both paths
and review affected agent rules and project memory under R16.

Recheck any retirement condition and confirm who still relies on the path.
A local search with no matches cannot establish disuse. Keep any path
with supported consumers or uncertain use. Retire only confirmed redundancy
within the authorized scope. Propose broader cleanup separately
(R02). Preserve public contracts, supported migrations, deprecation commitments
and recovery paths (R04, R08). Keep distinct test coverage even if the code
changes (R09–R10). Preserve critical instructions and approved exceptions
(R14–R16).
