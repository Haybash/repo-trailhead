# AI Guidance Toolkit adoption

## Repository layout · 2027-01-02

Under TASK-42.2 the maintainer approved moving the roadmap to
[docs/ROADMAP.md](../../docs/ROADMAP.md) and adding the
[repository index](../../docs/REPO_INDEX.md). The folder list now lives in the
index. The [orientation](../navigation.md#orientation) keeps the single files,
commands and warnings. This ends the earlier hold on both changes. No required
read, rule text or exception changed, so no live client check ran.

The [index test](../../tests/test_repo_index.py) checks both links to the
index, the link in each row and that every folder with tracked files is
covered. A reviewer still judges the descriptions and depth. This repository
has no CI. GitHub could require a check here because the repository is public.
The maintainer chose local checks only, which is the recorded exception.

The maintainer also asked how these files stay current. The
[layout page](../layout.md#current-paths) now tells agents to update the visual map
and quiz after a folder change too. Nothing tests that.

## Reconciliation with v2.18.0

Under TASK-42.3 the maintainer approved checking this checkout against
[the tagged release](https://github.com/Haybash/ai-guidance-toolkit/tree/v2.18.0)
at `2d50824c434b1a27773fed4c835ab625119bd0e7`. The external copy matched the complete checksum inventory.

[The root](../../AGENTS.md#required-on-every-task) already puts the exact
reminder before the core read. [R16](maintenance.md#r16--effective-agent-aware-instruction-delivery)
now requires that wording and order. The plan remains required before edits. Screenshot and line checks still apply to renderer, template and layout changes.

Offline checks covered the root sections, read paths, rule text and recorded
owners. The other 21 decisions stand. No read route changed and no live
client checks or application assessment ran in this update.

## Shared delivery with v2.17.0 · 2027-01-01

The maintainer approved the shared delivery change across the five adoption PRs.
Used the external [v2.17.0 tag](https://github.com/Haybash/ai-guidance-toolkit/tree/v2.17.0)
at `d7b4eb9278d19a22457cfc0874ced00b0a816000`. Verified the annotated
tag and every checksum. The [lock](ai-guidance.lock.json) records the digest.
Reconciled all 22 decisions against v2.16.0. R14 revision 4 and R16
revision 6 replace the earlier root placement instructions. The
[root](../../AGENTS.md#required-on-every-task) keeps local safeguards and
requires the [core](../core.md) before any work. The core owns R01, R02,
R10–R14, R17 and R18. Labelled reads cover the other applicable topics.
Existing exceptions and local additions stand. No remediation was performed.

Checked the tagged layout and owner digests. Disposable headless probes
used the full core with an end marker, the required-read block and synthetic
topic and task files. Claude Code 2.1.358
read through the core before a root question, a nested one-line text edit
and a nested Python test review. The edit changed the requested value.
The test review reached the code and testing topics before the test file.
These checks used tool logs, not startup diagnostics. They do not establish
delivery of the whole checkout, interactive clients or IDE behavior.

Copilot CLI 1.0.129 sometimes opened task files early or skipped a topic
with a general prompt. Require ordered instructions and inspect the tool
log. Verify root, core and matching files before accepting work. The first
edit probe lacked a write tool. The rerun used a disposable text fixture.
With the ordered prompt, the core marker preceded task-file access on a
root question, root README review, nested edit and nested Python test
review. Matching reads preceded the reviews and the edit succeeded.
Some unrelated topics were also opened. Automatic compliance is unverified.

## Local guidance review · 2027-01-01

The plan and local approval, privacy, expected-output and generated-map safeguards remain visible. Component and tool details moved to navigation. Browser guidance now owns all screenshot and line-check steps. The root still requires both checks.

The maintainer approved this section review under TASK-42.3. The v2.17.0 rule texts and existing exceptions remain unchanged. The lock reflects the new owners.

Ordered Copilot CLI 1.0.129 trials in disposable copies initially stopped
short of the task on the root question and navigation probe. With a
synthetic plan and ordered-read guide, the root question, nested text
edit, feature plan and screenshot review passed. Plan reads preceded
the edit and feature task. Navigation loaded before the task but one
run omitted the core confirmation. Check tool logs for each use.
These were tool-output checks with synthetic tasks. Other clients and
startup diagnostics were not rechecked in this pass.

## Opening referenced files · 2027-01-01

The maintainer approved a visible reminder under [Required on every task](../../AGENTS.md#required-on-every-task)
before the core read. It reinforces R01 and R16. The source remains v2.17.0.
The reminder moved from Checkout safeguards. R01 now tracks it in the opening block.
Existing safeguards and required reads still apply.

## Previous adoption and decisions

The following records describe the earlier delivery. The current entry
supersedes their placement, release and client verification details.

The [lock](ai-guidance.lock.json) records the source and local owners.
[Release v2.16.0](https://github.com/Haybash/ai-guidance-toolkit/tree/v2.16.0)
at `dd6b1876b3cdf93541f96a07f8d88cd2c72bfb0f` was verified outside the
checkout against its annotated tag and all eleven checksum entries.
Each selected rule has one complete source body unless replaced below.
The [root](../../AGENTS.md) lists the required reads for shared topics.
No folder-only rule or additional checkout client file was found.

## Decision for repo-trailhead

On 2027-01-01 the maintainer approved TASK-42.3 on `45a99f6`, including
the two record moves, conditional import retirement, R20 with mandatory
screenshots and the map and quiz refresh. The original M0 plan records
the initial setup. Its delivery instructions are superseded here.

Compared the v2.9.0 sources, lock and actual owners with v2.16.0.
All previously recorded source and owner digests matched. R20 had no
adopted source because it was pending. The initial adoption at `4ac035c`,
later local changes including `a53838b` and R15 update at `f52ba2f`
explain the earlier compact rules. A digest match did not prove completeness.

### Corrected comparisons

- C21, R02. Keep the tighter approval boundary for other files, renames
  and tools. The previous claim of unchanged meaning missed this limit.
- C22, R12. Restore positive cleanup, confirmation and authorization for
  external effects, including Pages publication. Limiting deletion to our
  own files did not require cleaning them up.
- C23, R20. The original deferral had a reason. Adopt browser checks now.
  Assertions cover behavior. Every template, layout or renderer change also
  requires the full local screenshot and line checks. Report a skip.
- C24, R13 and R18. Restore reporting suspected prompt injection and
  preserving local work. Approval to acquire a package or skill was already
  required. Consulting a reference was not the missing duty.
- C25, R06. Preserve tracked files only, no execution of target code and
  argument lists with no shell. Apply the full boundary checks too.
- C26, R10. Keep the deliberate behavior change requirement for stored
  expected JSON. Review and restrict the diff. Restore reporting the failure
  and evidence. An incorrect test can justify a correction under R10, but
  does not by itself authorize rewriting these stored outputs.

### Owners

- Replace Working rules summaries with full root R01–R02, R10–R14 and
  R17–R18. Keep the plan read, validation, privacy and Git gates. Retain
  Rules for this repo, including D5, D10, D21 and the full visual checks.
- Split Python and tests into python.md (R03–R07 plus the existing stderr
  replacement for R19) and testing.md (R09). Keep the runtime and schema
  contracts and standard-library-only Python rule in the root.
  R08 covers packaging, dependencies and tools. R20 lives in browser.md.
- Replace Docs and agent files with documentation.md (R15) and
  ai-guidance/maintenance.md (R16). Keep the README's role and the rule
  against stale docstrings. R21 and R22 apply before placement and design.
  No roadmap or layout moves, application audit or remediation.
- Move the root lock and development guide ledger here, keeping that
  heading as a pointer. Preserve the two runs, variations, deferral and
  limits below. Adjust their relative links. Refresh the generated atlas
  and quiz. PLAN.md is historical design evidence. Client names in the
  atlas skill describe other repositories, not this checkout.

### Verification

Without the import, Claude Code 2.1.358 headless listed AGENTS.md in both
root and tests/ context reports. Initial trials did not always open the
plan. After moving the explicit plan read up, Claude and Copilot CLI
1.0.129 opened a synthetic plan and every matching scoped file before
editing from both folders. Python tests used Python and testing guidance.
README edits used documentation without Python. All eight edits matched.
Copilot was prompted to open the root and matching reads. One Python
reply missed its scoped marker and one redundant root read failed after
a successful read. Check actual reads. Interactive and unprompted Copilot
behavior remain unverified. Retire the import-only file for the tested
workflows.

The disposable nested edit sessions granted read access to the checkout
root via --add-dir. Claude used project and local settings only. Copilot
used the configured model with view and edit tools, without shell access.
These copies included the guidance and lock, a stand-in README and plan,
and no adoption history or actual project data.

The root now explicitly supersedes M0's former rule locations and choices.
The root roadmap and lack of a separate directory index remain pending
TASK-42.2. Use the current orientation until those moves are approved.

Repeated all eight edits with a short synthetic plan that repeated the
superseded import, collapsed rules, old lock location and R20 deferral.
Both clients still opened the plan and matching files before editing.
All edits and root markers matched. One Copilot Python reply omitted its
scoped marker again. Copilot opened extra files on two edits. This does
not test the full plan or prove adherence to all its decisions.

A final synthetic plan also included D12 and the old file tree. All eight
edits again followed the plan and matching reads. One Copilot response
omitted its Python marker. The scope note covers those historical entries.


The static check compares the actual headings and whole rule text, all
owner and source digests, relative links and native layout. A repeat on
the unchanged proposal required no edits. Client checks used synthetic
edits and temporary markers in copies of the proposed guidance. A marker
in a reply alone cannot establish discovery or general compliance.


---

## Historical record

Earlier runs, decisions and limits follow. The decision above supersedes
their delivery instructions, locations and rule dispositions wherever they
differ. These entries describe the earlier checkouts.

**Runs**

- **2026-12-15, release 2.8.0 (tag `v2.8.0` at `a1228a1`, CHECKSUMS `a715a963…`), TASK-15.**
  Apply mode, scoped by the rule dispositions in [PLAN.md](../../docs/PLAN.md) M0, which Aneez approved for build
  on 2026-12-15. Outcome: R01–R19 adapted, R20 pending.
- **2026-12-18, release 2.9.0 (tag `v2.9.0` at `80df3fe`, CHECKSUMS `38e37ed3…`), no hub task.**
  Reconciliation in apply mode, approved by Aneez on 2026-12-18. Only R15 changed (revision 2
  to 3: the README as entrance). Three-way review: the source added one paragraph; the local
  text had no edits that clash with it. Outcome: R15 adapted at revision 3 as one bullet in
  "Docs and agent files"; this repo's README, already split in TASK-25, meets it. Every other
  rule keeps its revision.

**Decisions**

1. One root `AGENTS.md` holds the core layer, with a `CLAUDE.md` adapter (plan M0). The repo is
   small and mostly Python, so Python, test, docs and agent-file rules sit in `AGENTS.md` as
   short sections instead of file-scoped rule files.
2. The layout is early: there is no code yet. Its layout proposal is the repo structure in
   docs/PLAN.md, approved with the plan, so no separate proposal was written.
3. Follow-up proposals go to the Projects Hub, project `repo-trailhead`.
4. This ledger lives in docs/DEVELOPMENT.md, out of always-on context.

**Local variations**

- **R01, R02, R10, R11, R12, R17, R18:** core, in "Working rules"; wording adapted, meaning kept.
  R10's golden files are the stored `expected_*.json` files in `tests/`.
- **R03, R04, R08, R09, R13, R14:** one-line reminders in "Working rules", with the parts that
  matter most here in "Python and tests".
- **R05, R06, R07, R19:** a compact "Python and tests" section. R06 names this repo's real
  boundary, the target repo (tracked files only, never run its code). R19: scripts print to
  stderr; no logging framework.
- **R08:** standard library only for Python, stronger than the toolkit. Approved Node packages:
  lucide-static 1.92.0 (ISC), checked against the npm registry on 2026-12-15 and pinned in
  `package-lock.json`. elkjs was removed on 2026-12-16, when the layout stopped using it (D18).
- **R15, R16:** a short "Docs and agent files" section; R15's README rule is one bullet there.
- Local rules outside the toolkit's numbering: structure, never values (D10); tracked files only;
  no layout code in generated pages (D5).

**Pending**

- **R20 (browser end-to-end checks):** the output is a browser page, so this applies eventually.
  For the MVP, Python tests check the generated HTML's structure, and the developer script
  `tools/screenshots.py` takes browser screenshots after any change to the template, layout or
  renderer (rule in `AGENTS.md`). Playwright for it (Python package 1.66.0 and its Chromium) is
  installed for the user, outside this repo, with Aneez's approval on 2026-12-15; it is not a
  repo dependency, and the script prints "skipped" without it. The developer script
  `tools/browser_checks.py` is the first step of a Playwright suite, and prints "skipped" without
  Playwright; what it covers and what
  comes next are in [docs/ROADMAP.md](../../docs/ROADMAP.md).

**Limits**

- Checked 2026-12-15 in a fresh headless Claude Code 2.1.337 session with no tools: it quoted a
  bullet from `AGENTS.md` verbatim and named its section, so the `@AGENTS.md` import loads.
- Copilot loading `AGENTS.md` was not checked in this run; M5 tests a real Copilot session.
