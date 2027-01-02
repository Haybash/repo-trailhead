# Maintaining checkout guidance

## Local maintenance

The clients are listed in [the root](../../AGENTS.md). A local Claude
instruction file can block native discovery. Decline proposals that recreate
one without a verified need. Check both root and nested launches on matching
and unrelated tasks. Record diagnostics, reads before work and observed
behavior separately. Do not assume an import works from a subfolder.

Use a verified external toolkit release. After comparing complete rules and
local requirements, update affected section digests in the [lock](ai-guidance.lock.json)
and record decisions and evidence in the [ledger](ledger.md). Preserve
history. Do not run old versions expecting root records here.

### R16 — Effective, agent-aware instruction delivery

Keep root `AGENTS.md` focused on entry points, required reads and safeguards
agents must see even if a read fails. Keep those safeguards in full there,
including critical local variations and approval boundaries. Put the complete
shared rules for every task in `.agent-rules/core.md`. Give them one owner.
Keep scope, test integrity, validation, reporting, safety and documentation
ownership mandatory for every task.

Near the top of root `AGENTS.md`, before guidance links, begin
`## Required on every task` with these two lines verbatim, in order.
Use a separate paragraph for each.

“A link never proves that a file loaded. Open it. Read adjoining files, callers and the documents that refer to the change.”

“Before every task, you must read `.agent-rules/core.md` in full.”

Require this before planning, investigation, edits or review, even for a
question or a one-line change. Stop and report missing or unreadable required
guidance. A link, a client import or the existence of a file is not evidence
of a complete read. Verify this route before moving existing rules.

Keep one owner for each shared detail. Use `.agent-rules/<topic>.md` across
folders and a nested `AGENTS.md` for rules limited to one folder. Keep this
maintenance rule in `.agent-rules/ai-guidance/maintenance.md`. Keep adoption
records separate. Under **File-specific guidance** in root `AGENTS.md`, give
each scoped rule file in `.agent-rules/` and each nested `AGENTS.md` its own “must read”
line naming the action, affected files and exact repository-relative path
in backticks or as a link destination. Require all matching reads before
work, even for a one-line change.

Tell required reads apart from optional navigation. A required read names the
action, its scope and the exact path, and says “must read”. Put one for another
owner, such as a release procedure, beside the root rule it supports. A link
that only helps someone find a file never replaces a required read.

When you move or shorten guidance, separate locations from obligations. Keep
each obligation complete, with its trigger, conditions, exceptions, approval
gates and required reads, where agents see it before the work it governs.
Compare the result with the source. Working links do not show that a
requirement survived. Leave conflicts and unclear ownership for a decision.

Treat memory files the repository maintains for agents as part of its guidance.
Personal, user-global and provider-managed memory is outside this rule. Do not
require a new memory file. Before persisting anything, name the future decision
it will improve, then update the owner of that topic. Deliver detail for one
feature through a scoped read. Keep temporary task steps and session
observations in the task or session, and completed work in the task history.
Changes belong in the changelog or version control. Keep the reasons behind
current decisions in the decision record or beside the rule. Record a temporary
exception with its owner, reason and the condition that ends it.

When a feature or rule changes, review the instructions and project memory it
affects. Look for duplicate and superseded entries. Keep essential reminders,
critical warnings, supported migrations, active exceptions, adoption history
and approvals. Show the evidence and get approval before removing an entry, and
check that required reads survive. Keep it if its authority or use is uncertain.
Do not set length targets or remove entries automatically.

Root `AGENTS.md` is the one shared entry point for every client by default. Add
or keep a client file only where a client recorded in the root needs it, for
example because it cannot discover `AGENTS.md` or has instructions of its own.
Selecting a client is not a reason. Record each exception beside the client list
with the client and mode, the affected workflow, the reason and how it was
verified. Where a client needs an import, keep one minimal import beside each
`AGENTS.md`, such as `@AGENTS.md` on its own line in `CLAUDE.md`. If neither
discovery nor imports work, require explicit reading or attachment and state the
limit. Native discovery never replaces a required read.

Keep client-only instructions in their own files. Never copy or symlink shared
rules into client folders. Optional task instructions can point to shared
detail. Keep critical rules in the root even when a task has its own trigger.
When moving shared text out of client files, keep its wording, scope,
exclusions and triggers. Leave the source in place while scopes conflict or the
new delivery is unverified. Removing it needs approval.

Rely on native discovery and imports only where verified. Discovery, inclusion
and compliance are different: links, filenames and valid frontmatter do not prove
loading or adherence. Test actual clients/scopes when feasible and report limits.
Instructions guide behavior; they are not deterministic enforcement, universal
autocomplete settings or substitutes for review, permissions and existing gates.
