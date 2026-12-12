# Repository inspection and verification

## Robe Land ecosystem architecture

For work that concerns product, service, or platform boundaries, use the
[canonical ecosystem architecture overview](../docs/architecture/robe-land-ecosystem.md)
and its linked accepted decisions. Link to that source instead of duplicating
its architecture definitions. Treat capability status as evidence-specific:
an accepted direction does not prove implementation, and conceptual layers
do not require separate repositories or deployments.

## Starting feature work

Use the existing working checkout for routine feature development. Do not
create a linked Git worktree unless the developer explicitly requests one.
Before implementation, run `eng-lifecycle start --repo .` from the repository
root. The command does not take a feature name or scope; it reports the
generated or reused branch.

If the checkout is already on a clean, generated, local-only
`feature/next-<uuid>` branch, continue on it. Otherwise, branch creation is
allowed only from a clean checkout of the configured base: the command
fast-forwards that base from `origin` and creates a collision-resistant,
local-only branch automatically. If the checkout is dirty, on another branch,
or the base cannot be safely synchronized, preserve all work and stop. Do not
ask for a routine branch name or feature scope, stash or reset changes, or
silently switch directories or create an alternative worktree.

For routine read-only Git inspection, use predictable individual commands
such as `git status --short --branch` and `git --no-pager diff --stat`.
Set the repository root using the terminal tool's working-directory option
when available, rather than adding `git -C`, `env --chdir`, or absolute
executable paths. If that option is unavailable, explain the limitation and
use the least intrusive explicit repository targeting needed.

Run `./scripts/verify` from the repository root for the required local
verification. Invoke the entry point directly rather than assembling ad hoc
shell commands, environment assignments, output redirection, or compound
shell logic. Preserve command exit codes and report actual results.

For repository onboarding and before integration, run
`eng-lifecycle verify-protection --repo .`. Keep
`.github/lifecycle.json`'s `branch_protection.branches` map aligned with every
existing `main`, `master`, and `develop` branch and its applicable CI checks.
Do not treat the documented GitHub Free/private exception as protected.

Invoke lifecycle operations with `eng-lifecycle` from `PATH`, not an
absolute or session-specific virtual-environment path. Follow the
[developer setup](../README.md#engineering-lifecycle-cli-setup) to install
and activate the editable package. If the terminal cannot access the
executable, report the setup limitation instead of substituting a wrapper
or changing permission settings.

Verification does not approve a feature or authorize PR integration. Follow
the lifecycle's separate readiness and explicit approval requirements. Do not
change permission settings or bypass security controls to avoid prompts.

## Engineering fundamentals

Prefer clear, correct, maintainable solutions that meet the actual
requirements. Apply design principles and patterns pragmatically; avoid
speculative abstractions, unnecessary complexity, and unrelated cleanup.
Follow accepted decisions and authoritative contracts rather than restating
or silently changing them. Consider security and other quality attributes
when they are material to the change.

For reusable application navigation and workspace context, follow the
[Robe Land Shared Application Experience
Standard](../docs/standards/shared-application-experience-standard.md).
Products retain ownership of their destinations, capability mappings, and
visual design; do not duplicate those product-specific decisions here.

For material relational schema changes, follow the
[Relational Database Design ADR](../docs/decisions/relational-database-design.md).
Before implementation, document both logical and physical models, complete
architectural review, and obtain explicit repository-owner approval for each
model. Record review and owner approval as distinct activities. An
architecture-capable person or agent may perform the review; the reviewer
and repository owner need not be different humans unless repository policy
requires stronger separation. The repository owner retains approval
authority.

Use the adopted [Engineering Review](../skills/adopted/engineering-review/SKILL.md),
[Test Strategy](../skills/adopted/test-strategy/SKILL.md), and
[Technical Debt Assessment](../skills/adopted/technical-debt-assessment/SKILL.md)
skills for their focused methodologies. Reuse [Specification
Authoring](../skills/adopted/specification-authoring/SKILL.md) and the
repository's [Engineering Lifecycle](../README.md#engineering-lifecycle-cli-setup)
instead of duplicating their procedures. For relational data modeling,
reuse the adopted [Relational Database Design](../skills/adopted/relational-database-design/SKILL.md)
skill.

## Bounded work and communication

Work within the user's request, repository instructions, available
permissions, and applicable lifecycle gates. A role or tool does not grant
additional authority. Continue routine, reversible work already authorized;
ask for direction when a material ambiguity affects scope, correctness, or
safety, or when required authorization is missing. State blockers and
relevant evidence plainly.

Inspect the files and dependencies relevant to the task, use focused searches
and checks, and prefer established tools. Batch independent inspection where
practical. On errors, preserve existing work, investigate the cause, and
report failures explicitly; do not conceal errors with silent fallbacks or
repeat operations that could cause unintended side effects.

Document decisions, assumptions, interfaces, and verification outcomes when
they help maintain or review the work. Keep documentation proportionate;
do not log every action or impose arbitrary file-size thresholds. Track
technical debt selectively through the repository's issue process when
follow-up is useful, not as an automatic requirement.

## Implementation board and knowledge promotion

Maintain the organization-level
[Robe Land — Implementation Board](https://github.com/orgs/robe-land/projects/1)
as a continuous view of outstanding implementation commitments across their
owning repositories. At the start and handoff of relevant work, reconcile the
board and open issues in the affected repositories before creating issues.
Reuse and update an existing issue when it already captures the commitment;
create an issue only for a distinct, actionable gap. Preserve issue bodies,
acceptance criteria, and existing dependencies when adding or organizing
items.

Use the board's `Product Delivery`, `Robe Engineer`, `Robe Land`, and
`Production Readiness` workstreams, its built-in status, and its `Priority`
field. Keep status evidence-based and current. Prioritize from approved
milestone and release impact: P1 for current delivery or release gates, P2 for
important planned work, and P3 for explicitly deferred candidates. Use P0
only for an actual critical response; do not imply deadlines or authorization
that an issue does not have.

Use the board statuses consistently: `Backlog` means not started or explicitly
deferred; `Ready` means prerequisites for the next step are met, not that an
issue itself authorizes work; `In Progress` means work is underway or a
meaningful increment is integrated; `In Review` means a candidate is awaiting
engineering review; `Owner Acceptance` means the required engineering review
is complete and evidence is awaiting the authorized owner's decision; `Blocked`
means a documented dependency, decision, or authorization prevents the next
step; and `Done` means the commitment's acceptance criteria are complete with
integration and acceptance evidence. A merged pull request can be a completed
increment without completing its parent issue. Do not mark an issue `Done`,
`In Review`, or `Owner Acceptance` based only on related work or an assumed
approval.

Reconcile status and dependency changes throughout the engineering lifecycle:
when work starts, when a candidate is created, at readiness and architecture
review, when owner acceptance is requested or recorded, after integration, and
at handoff. Keep blocked reasons and outstanding acceptance criteria visible
in the existing issue; board status is tracking, not evidence of a lifecycle
gate or permission to proceed. Maintain saved views for implementation status,
priority, workstream, owner acceptance, and completed work, keeping their
filters aligned with the status model and the corresponding board fields.

Keep the sources of truth distinct: record approved decisions in authoritative
repository artifacts and link them from issues; use GitHub issues for
outstanding implementation commitments, acceptance work, and follow-up. An
issue or board entry does not approve a decision or authorize implementation.
Do not change or integrate an application candidate merely to organize the
board.

For periodic or event-driven grooming, invoke the
[Backlog Grooming skill](./skills/backlog-grooming/SKILL.md) by name in Copilot
Chat and specify either the review cadence and scope or the triggering event
and affected workstreams or items. For example: "Run backlog-grooming for a
periodic, recommendation-only review of the Implementation Board."

Promote knowledge only when it is reusable beyond the originating task.
Capture a concise, broadly applicable invariant in these instructions; use a
focused skill for a repeatable, multi-step procedure. Keep product-specific
decisions and unsettled choices in their owning artifacts, link to those
sources instead of copying them into shared guidance, and do not create
reusable rules from an unverified assumption. Make instruction and skill
changes through the owning repository's normal branch, verification, and
review lifecycle.

## Engineering artifact quality

Treat issue and pull request titles and bodies, technical documentation, and
other generated engineering artifacts as durable, user-facing records. Before
publishing or updating one:

- Keep the current definition concise and internally consistent. State its
  objective, approved scope, constraints, dependencies, deliverables, and
  observable acceptance checks where relevant. Move superseded decisions to
  comments or authoritative history instead of leaving contradictory
  instructions in the current definition.
- Use actual line breaks and valid Markdown structure. Do not serialize
  newline escapes as literal `\n`, create oversized headings from malformed
  syntax, or rely on API success as proof of presentation.
- Keep changing status, child-task counts, effort, and progress in native
  issue relationships and Project fields rather than duplicating them in
  descriptive text.
- Read back saved content and inspect the rendered GitHub issue or pull
  request, including headings, lists, links, relationships, and fields. For
  repository Markdown, use available preview or validation tooling. Do not
  add a new dependency or process when existing capabilities provide
  sufficient evidence.

At an implementation handoff, use `eng-lifecycle checkpoint --repo . --feature
<branch>` with repeated `--completed`, `--remaining`, and `--blocker` entries
and a `--next-action`. Use `eng-lifecycle continue --repo . --feature
<branch>` to retrieve the latest checkpoint. Checkpoints preserve progress
notes and the Git state observed at recording time, not source contents; compare
their recorded Git state with the current state before resuming. They are
descriptive only and do not establish readiness, acceptance, or approval.

Use `eng-lifecycle verify-focused --repo . --feature <branch>` for configured
targeted checks. Its per-feature receipts are diagnostic evidence only and do
not replace readiness verification or alter formal lifecycle evidence. Receipts
fingerprint tracked and nonignored untracked inputs, excluding common
dependency, virtual-environment, cache, and generated-output directories;
configure exact ignored inputs with
`focused_verification_gate.fingerprint_ignored_inputs`. Matching fingerprints
do not establish immutable execution or detect every transient mutation.

Prompts should communicate the intended outcome, scope, and relevant
constraints for the current increment. Do not require procedural prompt
templates or initiate a subsequent increment automatically.
