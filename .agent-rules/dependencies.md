# Compatibility and dependencies

### R08 — Compatibility, packaging and dependencies

Use actual metadata and CI as evidence for supported Python/platform versions;
flag mismatches. Preserve supported runtimes, build backend, installation model,
entry points, package data and published contracts unless deliberately changed.
Use the existing environment/dependency/lock workflow. Prefer existing facilities
before adding dependencies; justify necessary additions in scope. Before adding a
dependency or changing where one resolves from (such as a package index, extra
index, direct URL or VCS source), confirm from authoritative package metadata,
not generated text or memory alone, that its exact name and source identify the
intended project, and check its license against applicable policy.
Recommendations about a tool, framework or package manager do not authorize
migration, dependency upgrades, a higher Python minimum or new mandatory tooling.
